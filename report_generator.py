import csv
from pathlib import Path

import pandas as pd
import re
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

from database import get_db_connection
from branch_utils import normalize_branch


REPORT_DIR = Path(__file__).resolve().parent / "reports"
REPORT_DIR.mkdir(parents=True, exist_ok=True)


def format_event_date(value):
    """Display stored ISO dates as DD/MM/YYYY."""
    if not value:
        return ""
    text = str(value)
    try:
        return pd.to_datetime(text).strftime("%d/%m/%Y")
    except Exception:
        return text


def format_check_in(value):
    """Display attendance timestamp with DD/MM/YYYY date format."""
    if not value:
        return ""
    text = str(value)
    try:
        return pd.to_datetime(text).strftime("%d/%m/%Y %H:%M:%S")
    except Exception:
        return text


def get_event_data(event_id, branch=None, year=None, owner_id=None, allow_all=False):
    """Fetch event details and only the students matching the selected filters."""
    conn = get_db_connection()

    try:
        if allow_all:
            event = conn.execute(
                "SELECT * FROM events WHERE id = ?",
                (event_id,)
            ).fetchone()
        else:
            event = conn.execute(
                "SELECT * FROM events WHERE id = ? AND owner_id = ?",
                (event_id, owner_id)
            ).fetchone()

        if event is None:
            raise ValueError("Event not found.")

        # Fetch the event's attendance first, then normalize branch values.
        # This also makes reports work with older records stored as values
        # such as "B.TECH: AIML" before branch normalization was added.
        rows = conn.execute(
            """
            SELECT
                s.register_number,
                s.student_name,
                s.branch,
                s.year,
                a.check_in_time
            FROM attendance a
            JOIN students s ON a.student_id = s.id
            WHERE a.event_id = ?
            ORDER BY s.branch, s.year, s.register_number
            """,
            (event_id,)
        ).fetchall()
    finally:
        conn.close()

    data = pd.DataFrame(
        [dict(row) for row in rows],
        columns=[
            "register_number",
            "student_name",
            "branch",
            "year",
            "check_in_time",
        ],
    )

    if not data.empty:
        data["branch"] = data["branch"].map(normalize_branch)

    if branch:
        normalized_filter = normalize_branch(branch)
        data = data[data["branch"] == normalized_filter]

    if year is not None:
        data = data[data["year"] == int(year)]

    if not data.empty:
        data = data.sort_values(["branch", "year", "register_number"])

    return dict(event), data


def generate_csv(event_id, branch=None, year=None, owner_id=None, allow_all=False):
    """Generate a filtered CSV containing event details and the student list only."""
    event, data = get_event_data(event_id, branch, year, owner_id, allow_all)
    filename = REPORT_DIR / f"event_{event_id}_attendance.csv"

    with open(filename, "w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.writer(handle)
        writer.writerow(["College Event Attendance Report"])
        writer.writerow(["Event", event["event_name"]])
        writer.writerow(["Date", format_event_date(event["event_date"])])
        writer.writerow(["Venue", event["venue"]])
        writer.writerow(["Total Attendees", len(data)])
        writer.writerow([])
        writer.writerow([
            "Register Number",
            "Student Name",
            "Branch",
            "Year",
            "Check-in Time",
        ])

        for _, row in data.iterrows():
            writer.writerow([
                str(row["register_number"]),
                str(row["student_name"]),
                str(row["branch"]),
                f'{row["year"]} Year',
                format_check_in(row["check_in_time"]),
            ])

    return filename


def generate_excel(event_id, branch=None, year=None, owner_id=None, allow_all=False):
    """Generate a filtered Excel report with event details and student list only."""
    event, data = get_event_data(event_id, branch, year, owner_id, allow_all)
    filename = REPORT_DIR / f"event_{event_id}_attendance.xlsx"

    report_rows = [
        ["College Event Attendance Report", "", "", "", ""],
        ["Event", event["event_name"], "", "", ""],
        ["Date", format_event_date(event["event_date"]), "", "", ""],
        ["Venue", event["venue"], "", "", ""],
        ["Total Attendees", len(data), "", "", ""],
        ["", "", "", "", ""],
        ["Register Number", "Student Name", "Branch", "Year", "Check-in Time"],
    ]

    for _, row in data.iterrows():
        report_rows.append([
            str(row["register_number"]),
            str(row["student_name"]),
            str(row["branch"]),
            f'{row["year"]} Year',
            format_check_in(row["check_in_time"]),
        ])

    pd.DataFrame(report_rows).to_excel(
        filename, index=False, header=False, sheet_name="Attendance"
    )

    return filename


def _safe_report_name(value):
    """Keep event names readable while making them safe as downloaded filenames."""
    text = str(value or "").strip()
    text = re.sub(r"[\\/:*?\"<>|]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip(" .")
    return text or "Attendance Report"


def generate_pdf(event_id, branch=None, year=None, owner_id=None, allow_all=False):
    """Generate the requested PDF: event details followed by only the filtered student list."""
    event, data = get_event_data(event_id, branch, year, owner_id, allow_all)

    # Use the actual event name in the downloaded filename. For example:
    # "AI WORKSHOP AIML 3year.pdf"
    filename_parts = [_safe_report_name(event["event_name"])]
    if branch:
        filename_parts.append(normalize_branch(branch))
    if year is not None:
        filename_parts.append(f"{int(year)}year")
    filename = REPORT_DIR / (" ".join(filename_parts) + ".pdf")

    doc = SimpleDocTemplate(
        str(filename),
        pagesize=landscape(A4),
        rightMargin=30,
        leftMargin=30,
        topMargin=30,
        bottomMargin=30,
        title="College Event Attendance Report",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Title"],
        alignment=TA_CENTER,
        fontSize=18,
        leading=22,
        spaceAfter=14,
    )
    section_style = ParagraphStyle(
        "SectionTitle",
        parent=styles["Heading2"],
        fontSize=12,
        leading=15,
        spaceBefore=10,
        spaceAfter=8,
    )

    elements = [
        Paragraph("College Event Attendance Report", title_style),
        Paragraph(f"<b>Event:</b> {event['event_name']}", styles["Normal"]),
        Paragraph(f"<b>Date:</b> {format_event_date(event['event_date'])}", styles["Normal"]),
        Paragraph(f"<b>Venue:</b> {event['venue']}", styles["Normal"]),
        Paragraph(f"<b>Total Attendees:</b> {len(data)}", styles["Normal"]),
        Spacer(1, 16),
        Paragraph("Student Attendance Details", section_style),
    ]

    table_data = [[
        "Register Number",
        "Student Name",
        "Branch",
        "Year",
        "Check-in Time",
    ]]

    for _, row in data.iterrows():
        table_data.append([
            str(row["register_number"]),
            str(row["student_name"]),
            str(row["branch"]),
            f'{row["year"]} Year',
            format_check_in(row["check_in_time"]),
        ])

    if len(table_data) == 1:
        table_data.append(["No students found", "", "", "", ""])

    table = Table(
        table_data,
        repeatRows=1,
        colWidths=[105, 180, 135, 65, 130],
    )
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#245C45")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("PADDING", (0, 0), (-1, -1), 5),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (0, 0), (-1, -1), "LEFT"),
    ]))

    elements.append(table)
    doc.build(elements)

    return filename


def generate_filtered_report(event_id, report_type, branch=None, year=None, owner_id=None, allow_all=False):
    """Generate a filtered report using the same event-details + student-list layout."""
    functions = {
        "csv": generate_csv,
        "excel": generate_excel,
        "pdf": generate_pdf,
    }

    if report_type not in functions:
        raise ValueError("Unsupported report format.")

    return functions[report_type](event_id, branch, year, owner_id, allow_all)


if __name__ == "__main__":
    print("Report generator loaded successfully.")
    print(f"Reports folder: {REPORT_DIR}")
