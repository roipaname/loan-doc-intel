"""Draw payslips and bank statements as PDFs.

Two payslip layouts on purpose: an extractor that only works on one layout has
memorised a template, not learned to read payslips.
"""

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from src.generator.profiles import Applicant

STYLES = getSampleStyleSheet()


def rand(x: float) -> str:
    """South African display format: R 12 345.67"""
    return f"R {x:,.2f}".replace(",", " ")


def _doc(path: Path) -> SimpleDocTemplate:
    return SimpleDocTemplate(
        str(path),
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
    )


GRID = TableStyle(
    [
        ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8EEF4")),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ALIGN", (-1, 1), (-1, -1), "RIGHT"),
    ]
)


# ---------- payslip layout A: stacked tables ----------


def payslip_layout_a(a: Applicant, path: Path) -> None:
    story = [
        Paragraph(f"<b>{a.employer}</b>", STYLES["Title"]),
        Paragraph("PAYSLIP", STYLES["Heading2"]),
        Table(
            [
                ["Employee", a.name, "Employee No.", a.employee_number],
                [
                    "Pay period",
                    f"{a.month_start:%d %b %Y} - {a.month_end:%d %b %Y}",
                    "Pay date",
                    f"{a.pay_date:%d/%m/%Y}",
                ],
            ],
            colWidths=[28 * mm, 62 * mm, 28 * mm, 40 * mm],
            style=[("FONTSIZE", (0, 0), (-1, -1), 9)],
        ),
        Spacer(1, 8),
        Table(
            [["Earnings", "Amount"]]
            + [[n, rand(v)] for n, v in a.earnings]
            + [["Gross Pay", rand(a.gross_pay)]],
            colWidths=[110 * mm, 48 * mm],
            style=GRID,
        ),
        Spacer(1, 8),
        Table(
            [["Deductions", "Amount"]]
            + [[n, rand(v)] for n, v in a.deductions]
            + [["Total Deductions", rand(a.total_deductions)]],
            colWidths=[110 * mm, 48 * mm],
            style=GRID,
        ),
        Spacer(1, 10),
        Table(
            [["NET PAY", rand(a.net_pay)]],
            colWidths=[110 * mm, 48 * mm],
            style=TableStyle(
                [
                    ("BOX", (0, 0), (-1, -1), 1, colors.black),
                    ("FONTNAME", (0, 0), (-1, -1), "Helvetica-Bold"),
                    ("ALIGN", (-1, 0), (-1, 0), "RIGHT"),
                ]
            ),
        ),
        Spacer(1, 14),
        Paragraph(
            "This payslip is computer generated and requires no signature.",
            STYLES["Italic"],
        ),
    ]
    _doc(path).build(story)


# ---------- payslip layout B: earnings and deductions side by side ----------


def payslip_layout_b(a: Applicant, path: Path) -> None:
    rows = max(len(a.earnings), len(a.deductions))
    body = [["Description", "Earnings", "Description", "Deductions"]]
    for i in range(rows):
        e = a.earnings[i] if i < len(a.earnings) else ("", None)
        d = a.deductions[i] if i < len(a.deductions) else ("", None)
        body.append(
            [
                e[0],
                rand(e[1]) if e[1] is not None else "",
                d[0],
                rand(d[1]) if d[1] is not None else "",
            ]
        )
    body.append(
        [
            "TOTAL EARNINGS",
            rand(a.gross_pay),
            "TOTAL DEDUCTIONS",
            rand(a.total_deductions),
        ]
    )

    story = [
        Table(
            [
                [
                    Paragraph(f"<b>{a.employer.upper()}</b>", STYLES["Heading3"]),
                    "SALARY ADVICE",
                ]
            ],
            colWidths=[120 * mm, 40 * mm],
        ),
        Spacer(1, 6),
        Paragraph(
            f"Name: {a.name} &nbsp;&nbsp; Staff no: {a.employee_number}",
            STYLES["Normal"],
        ),
        Paragraph(
            f"Period: {a.month_start:%Y-%m-%d} to {a.month_end:%Y-%m-%d} &nbsp;&nbsp; "
            f"Payment date: {a.pay_date:%d %B %Y}",
            STYLES["Normal"],
        ),
        Spacer(1, 8),
        Table(
            body,
            colWidths=[45 * mm, 33 * mm, 45 * mm, 33 * mm],
            style=TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                    ("FONTSIZE", (0, 0), (-1, -1), 9),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
                    ("ALIGN", (1, 1), (1, -1), "RIGHT"),
                    ("ALIGN", (3, 1), (3, -1), "RIGHT"),
                ]
            ),
        ),
        Spacer(1, 10),
        Paragraph(f"<b>Nett salary paid: {rand(a.net_pay)}</b>", STYLES["Heading3"]),
    ]
    _doc(path).build(story)


# ---------- bank statement ----------


def bank_statement(a: Applicant, path: Path) -> None:
    rows = [["Date", "Description", "Amount", "Balance"]]
    for t in a.transactions:
        rows.append(
            [
                f"{t['date']:%d %b %Y}",
                t["description"],
                rand(t["amount"]),
                rand(t["balance"]),
            ]
        )

    story = [
        Paragraph(f"<b>{a.bank}</b>", STYLES["Title"]),
        Paragraph("Transaction History Statement", STYLES["Heading2"]),
        Paragraph(f"Account holder: {a.name}", STYLES["Normal"]),
        Paragraph(
            f"Account number: ******{a.account_number[-4:]} &nbsp;&nbsp; Cheque account",
            STYLES["Normal"],
        ),
        Paragraph(
            f"Statement period: {a.month_start:%d %B %Y} to {a.month_end:%d %B %Y}",
            STYLES["Normal"],
        ),
        Spacer(1, 6),
        Paragraph(f"Opening balance: {rand(a.opening_balance)}", STYLES["Normal"]),
        Spacer(1, 6),
        Table(
            rows,
            colWidths=[26 * mm, 80 * mm, 26 * mm, 28 * mm],
            repeatRows=1,
            style=TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 0.3, colors.grey),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EFEFEF")),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("ALIGN", (2, 1), (-1, -1), "RIGHT"),
                ]
            ),
        ),
        Spacer(1, 6),
        Paragraph(
            f"<b>Closing balance: {rand(a.transactions[-1]['balance'])}</b>",
            STYLES["Normal"],
        ),
    ]
    _doc(path).build(story)
