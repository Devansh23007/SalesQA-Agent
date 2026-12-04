from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from io import BytesIO
import json

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies import current_user
from app.database.session import get_db
from app.models import Audit, Call, ComplianceFlag, User

router = APIRouter(prefix="/analytics", tags=["analytics"])


def _range(start: date | None, end: date | None):
    if start and end and start > end:
        raise HTTPException(422, "start_date must be on or before end_date")
    return (datetime.combine(start, time.min, timezone.utc) if start else None,
            datetime.combine(end, time.max, timezone.utc) if end else None)


def _approved_rows(db: Session, user: User, start_date: date | None = None, end_date: date | None = None,
                   label: str | None = None, scorecard_id: str | None = None) -> list[Audit]:
    start, end = _range(start_date, end_date)
    query = select(Audit).join(Call, Audit.call_id == Call.id).where(
        Audit.owner_id == user.id, Call.owner_id == user.id, Call.deleted_at.is_(None), Audit.status == "approved",
        Audit.transcript_revision == Call.transcript_revision, Audit.reviewed_overall_score.is_not(None))
    if label:
        query = query.where(Call.label == label)
    if scorecard_id:
        query = query.where(Audit.scorecard_id == scorecard_id)
    if start:
        query = query.where(Audit.created_at >= start)
    if end:
        query = query.where(Audit.created_at <= end)
    return db.scalars(query.order_by(Audit.created_at)).all()


def _filters(label: str | None, scorecard_id: str | None):
    return {"label": label, "scorecard_id": scorecard_id}


@router.get("/team")
def workspace_metrics(start_date: date | None = None, end_date: date | None = None,
                      label: str | None = None, scorecard_id: str | None = None,
                      db: Session = Depends(get_db), user: User = Depends(current_user)):
    start, end = _range(start_date, end_date)
    calls = select(func.count(Call.id)).where(Call.owner_id == user.id, Call.deleted_at.is_(None))
    pending = select(func.count(Audit.id)).join(Call, Audit.call_id == Call.id).where(
        Audit.owner_id == user.id, Call.owner_id == user.id, Call.deleted_at.is_(None), Audit.status == "draft")
    if label:
        calls = calls.where(Call.label == label)
        pending = pending.where(Call.label == label)
    if scorecard_id:
        pending = pending.where(Audit.scorecard_id == scorecard_id)
    for query_name, query in (("calls", calls), ("pending", pending)):
        if start:
            if query_name == "calls": query = query.where(Call.created_at >= start)
            else: query = query.where(Audit.created_at >= start)
        if end:
            if query_name == "calls": query = query.where(Call.created_at <= end)
            else: query = query.where(Audit.created_at <= end)
        if query_name == "calls": calls = query
        else: pending = query
    audits = _approved_rows(db, user, start_date, end_date, label, scorecard_id)
    scores = [float(a.reviewed_overall_score) for a in audits if a.reviewed_overall_score is not None]
    processed = calls.where(Call.transcript_json.is_not(None))
    return {"date_range": {"start": start_date, "end": end_date},
            "calls_received": db.scalar(calls) or 0, "calls_processed": db.scalar(processed) or 0,
            "audits_awaiting_review": db.scalar(pending) or 0, "approved_audits": len(audits),
            "average_approved_score": round(sum(scores) / len(scores), 2) if scores else None,
            "filters": _filters(label, scorecard_id),
            "metric_definition": "Mean reviewed score of approved, current-revision audits."}


@router.get("/trends")
def audit_trends(start_date: date | None = None, end_date: date | None = None, label: str | None = None,
                 scorecard_id: str | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    grouped: dict[date, list[float]] = defaultdict(list)
    for audit in _approved_rows(db, user, start_date, end_date, label, scorecard_id):
        created = audit.created_at
        if created:
            if created.tzinfo is None: created = created.replace(tzinfo=timezone.utc)
            week = created.astimezone(timezone.utc).date() - timedelta(days=created.weekday())
            grouped[week].append(float(audit.reviewed_overall_score))
    return {"date_range": {"start": start_date, "end": end_date}, "filters": _filters(label, scorecard_id),
            "period": "week", "metric": "mean reviewed score of approved audits",
            "rows": [{"period_start": week, "approved_audits": len(values),
                      "average_approved_score": round(sum(values) / len(values), 2)}
                     for week, values in sorted(grouped.items())]}


@router.get("/labels")
def label_metrics(start_date: date | None = None, end_date: date | None = None, label: str | None = None,
                  scorecard_id: str | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    start, end = _range(start_date, end_date)
    query = select(Call).where(Call.owner_id == user.id, Call.deleted_at.is_(None))
    if start: query = query.where(Call.created_at >= start)
    if end: query = query.where(Call.created_at <= end)
    if label: query = query.where(Call.label == label)
    calls = db.scalars(query).all()
    audits = _approved_rows(db, user, start_date, end_date, label, scorecard_id)
    grouped: dict[str, list[Audit]] = defaultdict(list)
    for audit in audits:
        call = next((c for c in calls if c.id == audit.call_id), None)
        if call: grouped[call.label or "Unlabeled"].append(audit)
    rows = []
    for group_label, group_audits in sorted(grouped.items()):
        rows.append({"label": group_label, "approved_audits": len(group_audits),
                     "average_approved_score": round(sum(float(a.reviewed_overall_score) for a in group_audits) / len(group_audits), 2),
                     "calls_received": sum((c.label or "Unlabeled") == group_label for c in calls),
                     "calls_processed": sum((c.label or "Unlabeled") == group_label and c.transcript_json is not None for c in calls)})
    return {"date_range": {"start": start_date, "end": end_date}, "filters": _filters(label, scorecard_id), "rows": rows}


@router.get("/criteria")
def criterion_metrics(start_date: date | None = None, end_date: date | None = None, label: str | None = None,
                      scorecard_id: str | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    grouped: dict[tuple[str, int, str, str, float], list[float]] = defaultdict(list)
    for audit in _approved_rows(db, user, start_date, end_date, label, scorecard_id):
        try: result = json.loads(audit.reviewed_result_json or audit.result_json)
        except (TypeError, json.JSONDecodeError): continue
        for criterion in result.get("criteria", []):
            if criterion.get("status") != "assessed" or criterion.get("score") is None: continue
            maximum = float(criterion.get("maximum", 0))
            if maximum <= 0: continue
            key = (audit.scorecard_id, audit.scorecard_version, criterion.get("criterion_id", ""), criterion.get("name", ""), maximum)
            grouped[key].append(float(criterion["score"]) / maximum * 100)
    return {"filters": _filters(label, scorecard_id), "metric": "mean reviewed criterion score as percent of maximum",
            "rows": [{"scorecard_id": k[0], "scorecard_version": k[1], "criterion_id": k[2], "name": k[3],
                      "maximum": k[4], "assessed_count": len(v), "average_percent": round(sum(v) / len(v), 2)}
                     for k, v in sorted(grouped.items())]}


@router.get("/compliance")
def compliance_metrics(start_date: date | None = None, end_date: date | None = None, label: str | None = None,
                       scorecard_id: str | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    audits = _approved_rows(db, user, start_date, end_date, label, scorecard_id)
    audit_ids = [a.id for a in audits]
    flags = db.scalars(select(ComplianceFlag).join(Audit, ComplianceFlag.audit_id == Audit.id).where(
        Audit.owner_id == user.id, ComplianceFlag.audit_id.in_(audit_ids))).all() if audit_ids else []
    by_status: dict[str, int] = defaultdict(int)
    by_severity: dict[str, int] = defaultdict(int)
    for flag in flags: by_status[flag.status] += 1; by_severity[flag.severity] += 1
    return {"date_range": {"start": start_date, "end": end_date}, "filters": _filters(label, scorecard_id),
            "total_flags": len(flags), "by_status": dict(sorted(by_status.items())), "by_severity": dict(sorted(by_severity.items()))}


def _export_rows(db: Session, user: User, start_date: date | None, end_date: date | None,
                 label: str | None, scorecard_id: str | None):
    return _approved_rows(db, user, start_date, end_date, label, scorecard_id)


@router.get("/reports/audits.xlsx")
def export_audits_xlsx(start_date: date | None = None, end_date: date | None = None, scorecard_id: str | None = None,
                       label: str | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    from openpyxl import Workbook
    book = Workbook(); sheet = book.active; sheet.title = "Approved audits"
    sheet.append(["Generated UTC", datetime.now(timezone.utc).isoformat()]); sheet.append(["Date range", f"{start_date or 'all'} to {end_date or 'all'}"])
    sheet.append(["Label filter", label or "all"]); sheet.append(["Scorecard filter", scorecard_id or "all versions"]); sheet.append([])
    sheet.append(["Audit ID", "Call ID", "Status", "Scorecard ID", "Scorecard version", "Score", "Denominator", "Created UTC"])
    for a in _export_rows(db, user, start_date, end_date, label, scorecard_id):
        sheet.append([a.id, a.call_id, a.status, a.scorecard_id, a.scorecard_version, a.reviewed_overall_score, a.denominator, a.created_at.isoformat() if a.created_at else ""])
    output = BytesIO(); book.save(output); output.seek(0)
    return StreamingResponse(output, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": "attachment; filename=salesqa-approved-audits.xlsx"})


@router.get("/reports/audits.pdf")
def export_audits_pdf(start_date: date | None = None, end_date: date | None = None, scorecard_id: str | None = None,
                      label: str | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas
    output = BytesIO(); page = canvas.Canvas(output, pagesize=letter)
    page.drawString(48, 752, "SalesQA AI — Approved audit report"); page.drawString(48, 734, f"Generated UTC: {datetime.now(timezone.utc).isoformat()}")
    page.drawString(48, 716, f"Date range: {start_date or 'all'} to {end_date or 'all'} | Label: {label or 'all'}")
    y = 690
    for a in _export_rows(db, user, start_date, end_date, label, scorecard_id):
        page.drawString(48, y, f"{a.id[:8]} | Call {a.call_id[:8]} | Score {a.reviewed_overall_score} | Card {a.scorecard_id[:8]} v{a.scorecard_version}")
        y -= 18
        if y < 50: page.showPage(); y = 750
    page.save(); output.seek(0)
    return StreamingResponse(output, media_type="application/pdf", headers={"Content-Disposition": "attachment; filename=salesqa-approved-audits.pdf"})
