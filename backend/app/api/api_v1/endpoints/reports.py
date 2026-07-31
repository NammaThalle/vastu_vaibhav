"""Reports for the owner and the accountant, on screen, as a PDF or as a CSV."""
import csv
import io
from datetime import date
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response

from app.api.api_v1.endpoints.documents import pdf_response
from app.api.deps import DB
from app.documents.render import month_label, render_pdf
from app.schemas.reports import ReportOut
from app.services.ledger import today
from app.services.reports import REPORTS, Report, default_period

router = APIRouter()


def _csv(report: Report) -> str:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow([c.label for c in report.columns])
    for row in report.rows:
        writer.writerow(["" if row.get(c.key) is None else month_label(row[c.key]) if c.kind == "month" else row[c.key]
                         for c in report.columns])
    if report.totals:
        writer.writerow(["Total" if i == 0 else report.totals.get(c.key, "") for i, c in enumerate(report.columns)])
    return out.getvalue()


@router.get("/{name}", response_model=ReportOut, responses={200: {"content": {"application/pdf": {}, "text/csv": {}}}})
async def get_report(
    name: str, db: DB, start: date | None = Query(None, alias="from"), end: date | None = Query(None, alias="to"),
    format: Literal["json", "pdf", "csv"] = "json",
):
    """One report for a period (default: the financial year so far). pdf and csv download the same table."""
    build = REPORTS.get(name)
    if build is None:
        raise HTTPException(status_code=404, detail=f"No report called {name}")
    default_start, default_end = default_period(today())
    start, end = start or default_start, end or default_end
    if end < start:
        raise HTTPException(status_code=400, detail="The end date is before the start date")
    report = await build(db, start, end)
    if format == "csv":
        filename = f"{report.title} {start} to {end}.csv"
        return Response("\ufeff" + _csv(report), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="{filename}"'})
    if format == "pdf":
        pdf = await run_in_threadpool(render_pdf, "report_table.html", report=report, today=today())
        return pdf_response(pdf, f"{report.title} {start} to {end}")
    return ReportOut(name=report.name, title=report.title, start=report.start, end=report.end,
                     columns=[c.__dict__ for c in report.columns], rows=report.rows, totals=report.totals,
                     notes=report.notes)
