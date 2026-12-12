"""Command line: extract one document or all of them, save JSON, show a quick check.

uv run python -m src.extraction.extract data/documents/APP001_payslip.pdf
uv run python -m src.extraction.extract --all
uv run python -m src.extraction.extract --all --limit 4
"""

import argparse
import json
from pathlib import Path

from loguru import logger

from src.config import CLAUDE_MODEL, DOCS_DIR, EXTRACTED_DIR, TRUTH_DIR
from src.extraction.extractor import ExtractionResult, extract_document
from src.schemas import DocumentExtraction


def save(result: ExtractionResult) -> Path:
    out = EXTRACTED_DIR / result.file.replace(".pdf", ".json")
    out.write_text(
        json.dumps(
            {
                "file": result.file,
                "model": CLAUDE_MODEL,
                "extraction": result.extraction.model_dump(mode="json")
                if result.extraction
                else None,
                "meta": {
                    "stop_reason": result.stop_reason,
                    "input_tokens": result.input_tokens,
                    "output_tokens": result.output_tokens,
                    "latency_s": round(result.latency_s, 2),
                    "error": result.error,
                },
            },
            indent=2,
        )
    )
    return out


def headline(x: DocumentExtraction | None) -> dict:
    """The handful of fields a credit analyst looks at first."""
    if x is None:
        return {}
    if x.payslip:
        p = x.payslip
        return {
            "type": "payslip",
            "employer": p.employer_name,
            "pay_date": str(p.pay_date),
            "gross": p.gross_pay,
            "deductions": p.total_deductions,
            "net": p.net_pay,
            "earning_lines": len(p.earnings),
            "deduction_lines": len(p.deductions),
        }
    if x.bank_statement:
        s = x.bank_statement
        salary = [t.amount for t in s.transactions if "salary" in t.description.lower()]
        return {
            "type": "bank_statement",
            "bank": s.bank_name,
            "opening": s.opening_balance,
            "closing": s.closing_balance,
            "transactions": len(s.transactions),
            "salary_deposits": salary,
        }
    return {"type": x.document_type}


def quick_check(result: ExtractionResult) -> None:
    truth_file = TRUTH_DIR / result.file.replace(".pdf", ".json")
    got = headline(result.extraction)
    want = (
        headline(DocumentExtraction.model_validate_json(truth_file.read_text()))
        if truth_file.exists()
        else {}
    )

    print(
        f"\n{result.file}  [{result.input_tokens} in / {result.output_tokens} out tokens, {result.latency_s:.1f}s]"
    )
    if result.error:
        print(f"  ✗ {result.error}")
    for key in dict.fromkeys([*want, *got]):  # truth order first, stable output
        g, w = got.get(key), want.get(key)
        mark = "✓" if g == w else "✗"
        print(f"  {mark} {key:<16} {str(g):<28} {'' if g == w else f'(expected {w})'}")
    if result.extraction and result.extraction.issues:
        print(f"  issues: {result.extraction.issues}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Extract structured data from loan documents"
    )
    parser.add_argument("files", nargs="*", type=Path)
    parser.add_argument(
        "--all", action="store_true", help=f"extract every PDF in {DOCS_DIR}"
    )
    parser.add_argument("--limit", type=int, help="with --all: only the first N files")
    args = parser.parse_args()

    files = sorted(DOCS_DIR.glob("*.pdf")) if args.all else args.files
    if args.limit:
        files = files[: args.limit]
    if not files:
        parser.error("give one or more PDF paths, or --all")

    totals = {"ok": 0, "in": 0, "out": 0}
    for path in files:
        logger.info(f"Extracting {path.name}")
        result = extract_document(path)
        save(result)
        quick_check(result)
        totals["ok"] += result.ok
        totals["in"] += result.input_tokens
        totals["out"] += result.output_tokens

    print(
        f"\n{totals['ok']}/{len(files)} extracted | {totals['in']} input / {totals['out']} output tokens "
        f"| saved to {EXTRACTED_DIR}"
    )


if __name__ == "__main__":
    main()
