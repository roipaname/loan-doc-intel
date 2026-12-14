"""Grounding: is every extracted value actually printed on the page?

We read the PDF's own text layer (no LLM) and check that each extracted amount, date
and name appears in it. A value that isn't on the page was misread or invented.

Only works for PDFs with a text layer. Scanned images have none, so for those the
check reports "skip" rather than a false failure.
"""

import re
from datetime import date
from pathlib import Path

from pypdf import PdfReader

from src.schemas import DocumentExtraction

# "R 12 345.67", "R -718.88", "12345.67": thousands separated by spaces or commas, 2 decimals
AMOUNT_RE = re.compile(r"-?\d{1,3}(?:[ ,]\d{3})*\.\d{2}|-?\d+\.\d{2}")


class PageText:
    def __init__(self, path: Path):
        reader = PdfReader(path)
        self.raw = "\n".join(page.extract_text() or "" for page in reader.pages)
        self.has_text = len(self.raw.strip()) > 20
        self.norm = re.sub(r"\s+", " ", self.raw).lower()
        self.amounts = {
            abs(float(re.sub(r"[ ,]", "", m))) for m in AMOUNT_RE.findall(self.raw)
        }

    def has_amount(self, value: float) -> bool:
        return round(abs(value), 2) in self.amounts

    def has_date(self, d: date) -> bool:
        variants = {
            d.strftime(f)
            for f in ("%d/%m/%Y", "%d %b %Y", "%d %B %Y", "%Y-%m-%d", "%d-%m-%Y")
        }
        variants |= {f"{d.day} {d:%B %Y}", f"{d.day} {d:%b %Y}"}
        return any(v.lower() in self.norm for v in variants)

    def has_text_value(self, s: str) -> bool:
        return re.sub(r"\s+", " ", s).strip().lower() in self.norm


def ground(extraction: DocumentExtraction, pdf: Path) -> dict:
    """Return {"status": pass|fail|skip, "checked": n, "missing": [...]}."""
    page = PageText(pdf)
    if not page.has_text:
        return {
            "status": "skip",
            "checked": 0,
            "missing": [],
            "detail": "no text layer (scanned?)",
        }

    checks: list[tuple[str, bool]] = []
    if p := extraction.payslip:
        for label, s in [
            ("employer_name", p.employer_name),
            ("employee_name", p.employee_name),
            ("employee_number", p.employee_number),
        ]:
            if s:
                checks.append((label, page.has_text_value(s)))
        if p.pay_date:
            checks.append(("pay_date", page.has_date(p.pay_date)))
        for label, v in [
            ("gross_pay", p.gross_pay),
            ("total_deductions", p.total_deductions),
            ("net_pay", p.net_pay),
        ]:
            if v is not None:
                checks.append((label, page.has_amount(v)))
        for line in p.earnings + p.deductions:
            checks.append((f"line '{line.name}'", page.has_amount(line.amount)))

    if s := extraction.bank_statement:
        for label, v in [
            ("account_holder", s.account_holder),
            ("bank_name", s.bank_name),
        ]:
            if v:
                checks.append((label, page.has_text_value(v)))
        for label, v in [
            ("opening_balance", s.opening_balance),
            ("closing_balance", s.closing_balance),
        ]:
            if v is not None:
                checks.append((label, page.has_amount(v)))
        for i, t in enumerate(s.transactions):
            checks.append((f"transaction {i + 1} amount", page.has_amount(t.amount)))
            checks.append((f"transaction {i + 1} date", page.has_date(t.date)))

    missing = [label for label, ok in checks if not ok]
    return {
        "status": "fail" if missing else "pass",
        "checked": len(checks),
        "missing": missing,
    }
