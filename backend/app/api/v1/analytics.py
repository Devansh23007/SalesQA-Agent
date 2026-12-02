from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from io import BytesIO

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies import current_user
from app.database.session import get_db
from app.models import Audit, Call, ComplianceFlag, Representative, User, UserRole

router = APIRouter(prefix="/analytics", tags=["analytics"])


def _range(start: date | None, end: date | None):
    if start and end and start > end:
        raise HTTPException(422, "start_date must be on or before end_date")
    return (datetime.combine(start, time.min, timezone.utc) if start else None,
            datetime.combine(end, time.max, timezone.utc) if end else None)


def _scoped_team(user: User, requested_team_id: str | None) -> str | None:
    if user.role == UserRole.sales_manager:
        return user.team_id or "__no_team__"
    return requested_team_id


def _approved_rows(db: Session, user: User, start_date: date | None = None, end_date: date | None = None,
                   team_id: str | None = None, representative_id: str | None = None,
                   scorecard_id: str | None = None) -> list[Audit]:
    start, end = _range(start_date, end_date)
    scoped_team_id = _scoped_team(user, team_id)
    query = select(Audit).join(Call, Audit.call_id == Call.id).outerjoin(
        Representative, Call.representative_id == Representative.id).where(Audit.status == "approved")
    if scoped_team_id:
        query = query.where(Representative.team_id == scoped_team_id)
    if representative_id:
        query = query.where(Call.representative_id == representative_id)
    if scorecard_id:
        query = query.where(Audit.scorecard_id == scorecard_id)
    if start:
        query = query.where(Audit.created_at >= start)
    if end:
        query = query.where(Audit.created_at <= end)
    return db.scalars(query.order_by(Audit.created_at)).all()


def _report_rows(db: Session, user: User, start_date: date | None, end_date: date | None,
                 team_id: str | None, representative_id: str | None, scorecard_id: str | None) -> list[Audit]:
    start, end = _range(start_date, end_date)
    scoped_team_id = _scoped_team(user, team_id)
    query = select(Audit).join(Call, Audit.call_id == Call.id).outerjoin(
        Representative, Call.representative_id == Representative.id).where(Audit.status == "approved")
    if scoped_team_id:
        query = query.where(Representative.team_id == scoped_team_id)
    if representative_id:
        query = query.where(Call.representative_id == representative_id)
    if scorecard_id:
        query = query.where(Audit.scorecard_id == scorecard_id)
    if start:
        query = query.where(Audit.created_at >= start)
    if end:
        query = query.where(Audit.created_at <= end)
    return db.scalars(query.order_by(Audit.created_at)).all()


@router.get("/team")
def team_metrics(start_date: date | None = None, end_date: date | None = None,
                 team_id: str | None = None, representative_id: str | None = None,
                 scorecard_id: str | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    start, end = _range(start_date, end_date)
    scoped_team_id = _scoped_team(user, team_id)
    call_query = select(func.count(Call.id)).outerjoin(Representative, Call.representative_id == Representative.id)
    if start:
        call_query = call_query.where(Call.created_at >= start)
    if end:
        call_query = call_query.where(Call.created_at <= end)
    if scoped_team_id:
        call_query = call_query.where(Representative.team_id == scoped_team_id)
    if representative_id:
        call_query = call_query.where(Call.representative_id == representative_id)
    approved = select(Audit).join(Call, Audit.call_id == Call.id).outerjoin(Representative, Call.representative_id == Representative.id)
    if scoped_team_id:
        approved = approved.where(Representative.team_id == scoped_team_id)
    if representative_id:
        approved = approved.where(Call.representative_id == representative_id)
    if scorecard_id:
        approved = approved.where(Audit.scorecard_id == scorecard_id)
    if start:
        approved = approved.where(Audit.created_at >= start)
    if end:
        approved = approved.where(Audit.created_at <= end)
    approved = approved.where(Audit.status == "approved")
    audits = db.scalars(approved).all()
    scored = [a.reviewed_overall_score for a in audits if a.reviewed_overall_score is not None]
    avg_score = round(sum(scored) / len(scored), 2) if scored else None
    pending_query = select(func.count(Audit.id)).join(Call, Audit.call_id == Call.id).outerjoin(Representative, Call.representative_id == Representative.id).where(Audit.status == "draft")
    if scoped_team_id:
        pending_query = pending_query.where(Representative.team_id == scoped_team_id)
    if representative_id:
        pending_query = pending_query.where(Call.representative_id == representative_id)
    if start:
        pending_query = pending_query.where(Audit.created_at >= start)
    if end:
        pending_query = pending_query.where(Audit.created_at <= end)
    return {"date_range": {"start": start_date, "end": end_date}, "team_id": scoped_team_id,
            "calls_received": db.scalar(call_query) or 0,
            "calls_processed": db.scalar(call_query.where(Call.transcript_json.is_not(None))) or 0,
            "audits_awaiting_review": db.scalar(pending_query) or 0,
            "approved_audits": len(audits), "average_approved_score": avg_score,
            "filters": {"team_id": scoped_team_id, "representative_id": representative_id, "scorecard_id": scorecard_id},
            "metric_definition": "Mean reviewed score of approved audits; unassessed criteria are excluded from each audit denominator."}


@router.get("/trends")
def audit_trends(start_date: date | None = None, end_date: date | None = None, team_id: str | None = None,
                 representative_id: str | None = None, scorecard_id: str | None = None,
                 db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = _approved_rows(db, user, start_date, end_date, team_id, representative_id, scorecard_id)
    grouped: dict[date, list[float]] = defaultdict(list)
    for audit in rows:
        if audit.reviewed_overall_score is None or audit.created_at is None:
            continue
        created = audit.created_at
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        week_start = (created.astimezone(timezone.utc).date() - timedelta(days=created.weekday()))
        grouped[week_start].append(float(audit.reviewed_overall_score))
    return {"date_range": {"start": start_date, "end": end_date},
            "filters": {"team_id": _scoped_team(user, team_id), "representative_id": representative_id,
                        "scorecard_id": scorecard_id},
            "period": "week", "metric": "mean reviewed score of approved audits",
            "rows": [{"period_start": period, "approved_audits": len(scores),
                      "average_approved_score": round(sum(scores) / len(scores), 2)}
                     for period, scores in sorted(grouped.items())]}


@router.get("/representatives")
def representative_metrics(start_date: date | None = None, end_date: date | None = None,
                           team_id: str | None = None, representative_id: str | None = None,
                           scorecard_id: str | None = None, db: Session = Depends(get_db),
                           user: User = Depends(current_user)):
    start, end = _range(start_date, end_date)
    scoped_team_id = _scoped_team(user, team_id)
    query = select(Representative).order_by(Representative.name)
    if scoped_team_id:
        query = query.where(Representative.team_id == scoped_team_id)
    if representative_id:
        query = query.where(Representative.id == representative_id)
    representatives = db.scalars(query).all()
    audits = _approved_rows(db, user, start_date, end_date, team_id, representative_id, scorecard_id)
    call_query = select(Call)
    if start:
        call_query = call_query.where(Call.created_at >= start)
    if end:
        call_query = call_query.where(Call.created_at <= end)
    if representatives:
        call_query = call_query.where(Call.representative_id.in_([row.id for row in representatives]))
    else:
        call_query = call_query.where(False)
    calls = db.scalars(call_query).all()
    call_representatives = {call.id: call.representative_id for call in calls}
    result = []
    for rep in representatives:
        rep_audits = [audit for audit in audits if call_representatives.get(audit.call_id) == rep.id]
        scores = [a.reviewed_overall_score for a in rep_audits if a.reviewed_overall_score is not None]
        rep_calls = [c for c in calls if c.representative_id == rep.id]
        result.append({"representative_id": rep.id, "name": rep.name, "team_id": rep.team_id,
                       "calls_received": len(rep_calls), "calls_processed": sum(c.transcript_json is not None for c in rep_calls),
                       "approved_audits": len(rep_audits),
                       "average_approved_score": round(sum(scores) / len(scores), 2) if scores else None})
    return {"date_range": {"start": start_date, "end": end_date},
            "filters": {"team_id": scoped_team_id, "representative_id": representative_id, "scorecard_id": scorecard_id},
            "rows": result}


@router.get("/criteria")
def criterion_metrics(start_date: date | None = None, end_date: date | None = None, team_id: str | None = None,
                      representative_id: str | None = None, scorecard_id: str | None = None,
                      db: Session = Depends(get_db), user: User = Depends(current_user)):
    grouped: dict[tuple[str, int, str, str, float], list[float]] = defaultdict(list)
    for audit in _approved_rows(db, user, start_date, end_date, team_id, representative_id, scorecard_id):
        try:
            result = json.loads(audit.reviewed_result_json or audit.result_json)
        except (TypeError, json.JSONDecodeError):
            continue
        for criterion in result.get("criteria", []):
            if criterion.get("status") != "assessed" or criterion.get("score") is None:
                continue
            key = (audit.scorecard_id, audit.scorecard_version, criterion.get("criterion_id", ""),
                   criterion.get("name", ""), float(criterion.get("maximum", 0)))
            if key[-1] > 0:
                grouped[key].append(float(criterion["score"]) / key[-1] * 100)
    return {"filters": {"team_id": _scoped_team(user, team_id), "representative_id": representative_id,
                        "scorecard_id": scorecard_id},
            "metric": "mean reviewed criterion score as percent of criterion maximum",
            "rows": [{"scorecard_id": key[0], "scorecard_version": key[1], "criterion_id": key[2],
                      "name": key[3], "maximum": key[4], "assessed_count": len(values),
                      "average_percent": round(sum(values) / len(values), 2)}
                     for key, values in sorted(grouped.items())]}


@router.get("/compliance")
def compliance_metrics(start_date: date | None = None, end_date: date | None = None, team_id: str | None = None,
                       representative_id: str | None = None, db: Session = Depends(get_db),
                       user: User = Depends(current_user)):
    start, end = _range(start_date, end_date)
    scoped_team_id = _scoped_team(user, team_id)
    query = select(ComplianceFlag).join(Audit, ComplianceFlag.audit_id == Audit.id).join(
        Call, Audit.call_id == Call.id).outerjoin(Representative, Call.representative_id == Representative.id)
    if scoped_team_id:
        query = query.where(Representative.team_id == scoped_team_id)
    if representative_id:
        query = query.where(Call.representative_id == representative_id)
    if start:
        query = query.where(Audit.created_at >= start)
    if end:
        query = query.where(Audit.created_at <= end)
    flags = db.scalars(query).all()
    by_status: dict[str, int] = defaultdict(int)
    by_severity: dict[str, int] = defaultdict(int)
    for flag in flags:
        by_status[flag.status] += 1
        by_severity[flag.severity] += 1
    return {"date_range": {"start": start_date, "end": end_date},
            "filters": {"team_id": scoped_team_id, "representative_id": representative_id},
            "total_flags": len(flags), "by_status": dict(sorted(by_status.items())),
            "by_severity": dict(sorted(by_severity.items()))}


@router.get("/reports/audits.xlsx")
def export_audits_xlsx(start_date: date | None = None, end_date: date | None = None, scorecard_id: str | None = None,
                       team_id: str | None = None, representative_id: str | None = None,
                       db: Session = Depends(get_db), user: User = Depends(current_user)):
    audits = _report_rows(db, user, start_date, end_date, team_id, representative_id, scorecard_id)
    from openpyxl import Workbook
    book = Workbook()
    sheet = book.active
    sheet.title = "Approved audits"
    sheet.append(["Generated UTC", datetime.now(timezone.utc).isoformat()])
    sheet.append(["Date range", f"{start_date or 'all'} to {end_date or 'all'}"])
    sheet.append(["Status filter", "approved"])
    sheet.append(["Team filter", _scoped_team(user, team_id) or "all permitted teams"])
    sheet.append(["Representative filter", representative_id or "all permitted representatives"])
    sheet.append(["Scorecard filter", scorecard_id or "all versions"])
    sheet.append([])
    sheet.append(["Audit ID", "Call ID", "Status", "Scorecard ID", "Scorecard version", "Score", "Denominator", "Created UTC"])
    for row in audits:
        sheet.append([row.id, row.call_id, row.status, row.scorecard_id, row.scorecard_version, row.reviewed_overall_score, row.denominator, row.created_at.isoformat() if row.created_at else ""])
    output = BytesIO()
    book.save(output)
    output.seek(0)
    return StreamingResponse(output, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=salesqa-approved-audits.xlsx"})


@router.get("/reports/audits.pdf")
def export_audits_pdf(start_date: date | None = None, end_date: date | None = None, scorecard_id: str | None = None,
                      team_id: str | None = None, representative_id: str | None = None,
                      db: Session = Depends(get_db), user: User = Depends(current_user)):
    audits = _report_rows(db, user, start_date, end_date, team_id, representative_id, scorecard_id)
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas
    output = BytesIO()
    page = canvas.Canvas(output, pagesize=letter)
    page.drawString(48, 752, "SalesQA AI — Approved audit report")
    page.drawString(48, 734, f"Generated UTC: {datetime.now(timezone.utc).isoformat()}")
    page.drawString(48, 716, f"Date range: {start_date or 'all'} to {end_date or 'all'}")
    page.drawString(48, 698, f"Team: {_scoped_team(user, team_id) or 'all permitted teams'} | Representative: {representative_id or 'all permitted'}")
    page.drawString(48, 680, f"Scorecard: {scorecard_id or 'all versions'} | Status: approved")
    y = 646
    for row in audits:
        page.drawString(48, y, f"{row.id[:8]} | Call {row.call_id[:8]} | Score {row.reviewed_overall_score} | Card {row.scorecard_id[:8]} v{row.scorecard_version}")
        y -= 18
        if y < 50:
            page.showPage()
            y = 750
    page.save()
    output.seek(0)
    return StreamingResponse(output, media_type="application/pdf", headers={"Content-Disposition": "attachment; filename=salesqa-approved-audits.pdf"})
