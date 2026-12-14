"""A second, independent read of the critical fields, WITH CITATIONS.

Citations can't be combined with structured outputs (the API returns a 400), so this is
a separate request that follows Anthropic's documented pattern: ask for one line per
field ("field: value"), enable citations on the document, then parse the lines in code.
Every value comes back with the exact text it was read from and its page number.

We then compare this second read with the Phase 1 extraction:
  corroborated - same value, backed by a citation
  disagrees    - the two reads differ → a human should look
  uncited      - a value with no supporting citation → not trusted
"""

import re
from datetime import date
from pathlib import Path

from loguru import logger

from src.config import AMOUNT_TOLERANCE, CLAUDE_MODEL
from src.extraction.extractor import get_client
from src.files_api import document_block
from src.schemas import DocumentExtraction
from src.verification.checks import salary_deposits

FIELDS = {
    "payslip": {
        "employee_name": "the employee's full name",
        "employer_name": "the employer's name",
        "pay_date": "the payment date, as YYYY-MM-DD",
        "gross_pay": "total earnings / gross pay, as a plain number",
        "net_pay": "net pay, as a plain number",
    },
    "bank_statement": {
        "account_holder": "the account holder's full name",
        "salary_deposit_amount": "the amount of the salary credit, as a plain number",
        "salary_deposit_date": "the date of the salary credit, as YYYY-MM-DD",
        "closing_balance": "the closing balance, as a plain number",
    },
}


def build_prompt(doc_type: str) -> str:
    lines = "\n".join(f"- {name}: {desc}" for name, desc in FIELDS[doc_type].items())
    return (
        f"Extract these fields from the document:\n{lines}\n\n"
        'Answer with one line per field in the form "field: value", and cite the document for each line. '
        "After the colon, write only the value, with no explanation or quotation. "
        'If a field is not in the document, write "field: not found".'
    )


def parse_cited_lines(content: list) -> dict[str, dict]:
    """Follow the documented parsing steps: rebuild lines from text blocks, attach citations."""
    lines: list[dict] = [{"text": "", "citations": []}]
    for block in content:
        if getattr(block, "type", None) != "text":
            continue
        cites = [
            {
                "cited_text": c.cited_text.strip(),
                "page": getattr(c, "start_page_number", None),
            }
            for c in (block.citations or [])
        ]
        parts = block.text.split("\n")
        for i, part in enumerate(parts):
            if i > 0:
                lines.append({"text": "", "citations": []})
            lines[-1]["text"] += part
            if part.strip() and cites:
                lines[-1]["citations"].extend(cites)

    out = {}
    for line in lines:
        m = re.match(r"\s*[-*]?\s*([a-z_]+)\s*:\s*(.*)", line["text"])
        if m:
            out[m.group(1)] = {
                "value": m.group(2).strip(),
                "citations": line["citations"],
            }
    return out


def _as_number(s: str) -> float | None:
    cleaned = re.sub(r"[^\d.\-]", "", s.replace(",", ""))
    try:
        return float(cleaned)
    except ValueError:
        return None


def _same(field: str, cited: str, extracted) -> bool:
    if extracted is None or cited.lower() == "not found":
        return extracted is None and cited.lower() == "not found"
    if isinstance(extracted, (int, float)):
        n = _as_number(cited)
        return n is not None and abs(n - float(extracted)) <= AMOUNT_TOLERANCE
    if isinstance(extracted, date):
        return cited[:10] == extracted.isoformat()
    return (
        re.sub(r"\s+", " ", cited).strip().lower()
        == re.sub(r"\s+", " ", str(extracted)).strip().lower()
    )


def extracted_values(x: DocumentExtraction) -> dict:
    if x.payslip:
        p = x.payslip
        return {
            "employee_name": p.employee_name,
            "employer_name": p.employer_name,
            "pay_date": p.pay_date,
            "gross_pay": p.gross_pay,
            "net_pay": p.net_pay,
        }
    s = x.bank_statement
    dep = salary_deposits(s)
    return {
        "account_holder": s.account_holder,
        "salary_deposit_amount": dep[0].amount if dep else None,
        "salary_deposit_date": dep[0].date if dep else None,
        "closing_balance": s.closing_balance,
    }


def compare(cited: dict[str, dict], extracted: dict) -> dict[str, dict]:
    result = {}
    for field, value in extracted.items():
        c = cited.get(field)
        if c is None:
            status = "missing"
        elif not _same(field, c["value"], value):
            status = "disagrees"
        elif value is not None and not c["citations"]:
            status = "uncited"
        else:
            status = "corroborated"
        result[field] = {
            "status": status,
            "extracted": str(value),
            "cited_value": c["value"] if c else None,
            "evidence": c["citations"][:2] if c else [],
        }
    return result


def verify_with_citations(pdf: Path, extraction: DocumentExtraction) -> dict:
    doc_type = extraction.document_type
    if doc_type not in FIELDS:
        return {}
    response = get_client().messages.create(
        model=CLAUDE_MODEL,
        max_tokens=1024,
        messages=[
            {
                "role": "user",
                "content": [
                    document_block(pdf, citations=True),
                    {"type": "text", "text": build_prompt(doc_type)},
                ],
            }
        ],
    )
    cited = parse_cited_lines(response.content)
    result = compare(cited, extracted_values(extraction))
    logger.debug(
        f"{pdf.name}: citation check {[(f, r['status']) for f, r in result.items()]}"
    )
    return {
        "fields": result,
        "input_tokens": response.usage.input_tokens,
        "output_tokens": response.usage.output_tokens,
    }
