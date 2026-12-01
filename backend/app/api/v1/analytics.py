from datetime import date, datetime, time, timezone
from io import BytesIO

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.dependencies import current_user
from app.database.session import get_db
from app.models import Audit, Call, ProcessingJob, Representative, User, UserRole

router = APIRouter(prefix="/analytics", tags=["analytics"])


def _range(start: date | None, end: date | None):
    if start and end and start > end:
        raise HTTPException(422, "start_date must be on or before end_date")
    return (datetime.combine(start, time.min, timezone.utc) if start else None,
            datetime.combine(end, time.max, timezone.utc) if end else None)


@router.get("/team")
def team_metrics(start_date: date | None = None, end_date: date | None = None,
                 team_id: str | None = None, representative_id: str | None = None,
                 scorecard_id: str | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    start, end = _range(start_date, end_date)
    scoped_team_id = user.team_id if user.role == UserRole.sales_manager else team_id
    if user.role == UserRole.sales_manager and not scoped_team_id:
        scoped_team_id = "__no_team__"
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
    job_query = select(ProcessingJob.status, func.count(ProcessingJob.id)).join(Call, ProcessingJob.call_id == Call.id).outerjoin(Representative, Call.representative_id == Representative.id)
    if scoped_team_id:
        job_query = job_query.where(Representative.team_id == scoped_team_id)
    if representative_id:
        job_query = job_query.where(Call.representative_id == representative_id)
    if start:
        job_query = job_query.where(ProcessingJob.created_at >= start)
    if end:
        job_query = job_query.where(ProcessingJob.created_at <= end)
    job_query = job_query.group_by(ProcessingJob.status)
    counts = db.execute(job_query).all()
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
            "calls_processed": sum(value for status, value in counts if status == "completed"),
            "audits_awaiting_review": db.scalar(pending_query) or 0,
            "approved_audits": len(audits), "average_approved_score": avg_score,
            "filters": {"team_id": scoped_team_id, "representative_id": representative_id, "scorecard_id": scorecard_id},
            "metric_definition": "Mean reviewed score of approved audits; unassessed criteria are excluded from each audit denominator."}


@router.get("/reports/audits.xlsx")
def export_audits_xlsx(start_date: date | None = None, end_date: date | None = None, scorecard_id: str | None = None,
                       db: Session = Depends(get_db), user: User = Depends(current_user)):
    start, end = _range(start_date, end_date)
    query = select(Audit).where(Audit.status == "approved")
    if user.role == UserRole.sales_manager:
        query = query.join(Call, Audit.call_id == Call.id).join(Representative, Call.representative_id == Representative.id).where(Representative.team_id == (user.team_id or "__no_team__"))
    if scorecard_id:
        query = query.where(Audit.scorecard_id == scorecard_id)
    if start:
        query = query.where(Audit.created_at >= start)
    if end:
        query = query.where(Audit.created_at <= end)
    audits = db.scalars(query.order_by(Audit.created_at)).all()
    from openpyxl import Workbook
    book = Workbook()
    sheet = book.active
    sheet.title = "Approved audits"
    sheet.append(["Generated UTC", datetime.now(timezone.utc).isoformat()])
    sheet.append(["Date range", f"{start_date or 'all'} to {end_date or 'all'}"])
    sheet.append(["Status filter", "approved"])
    sheet.append([])
    sheet.append(["Audit ID", "Call ID", "Status", "Scorecard version", "Score", "Denominator", "Created UTC"])
    for row in audits:
        sheet.append([row.id, row.call_id, row.status, row.scorecard_version, row.reviewed_overall_score, row.denominator, row.created_at.isoformat() if row.created_at else ""])
    output = BytesIO()
    book.save(output)
    output.seek(0)
    return StreamingResponse(output, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=salesqa-approved-audits.xlsx"})


@router.get("/reports/audits.pdf")
def export_audits_pdf(start_date: date | None = None, end_date: date | None = None, scorecard_id: str | None = None,
                      db: Session = Depends(get_db), user: User = Depends(current_user)):
    start, end = _range(start_date, end_date)
    query = select(Audit).where(Audit.status == "approved")
    if user.role == UserRole.sales_manager:
        query = query.join(Call, Audit.call_id == Call.id).join(Representative, Call.representative_id == Representative.id).where(Representative.team_id == (user.team_id or "__no_team__"))
    if scorecard_id:
        query = query.where(Audit.scorecard_id == scorecard_id)
    if start:
        query = query.where(Audit.created_at >= start)
    if end:
        query = query.where(Audit.created_at <= end)
    audits = db.scalars(query.order_by(Audit.created_at)).all()
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas
    output = BytesIO()
    page = canvas.Canvas(output, pagesize=letter)
    page.drawString(48, 752, "SalesQA AI — Approved audit report")
    page.drawString(48, 734, f"Generated UTC: {datetime.now(timezone.utc).isoformat()}")
    page.drawString(48, 716, f"Date range: {start_date or 'all'} to {end_date or 'all'}")
    y = 682
    for row in audits:
        page.drawString(48, y, f"{row.id} | Call {row.call_id} | Score {row.reviewed_overall_score} | Card v{row.scorecard_version}")
        y -= 18
        if y < 50:
            page.showPage()
            y = 750
    page.save()
    output.seek(0)
    return StreamingResponse(output, media_type="application/pdf", headers={"Content-Disposition": "attachment; filename=salesqa-approved-audits.pdf"})
