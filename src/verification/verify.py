"""Verify every applicant: grounding + arithmetic + cross-document checks, optionally citations.

    uv run python -m src.verification.verify                 # free: no API calls
    uv run python -m src.verification.verify --cite          # + citation pass (2 calls per applicant)
    uv run python -m src.verification.verify --only APP001 APP002

Needs Phase 1's output in data/extracted/. Verdict per applicant:
    FAIL   - a fraud-severity check failed (e.g. payslip net pay ≠ bank deposit)
    REVIEW - something needs a human look (arithmetic, grounding, citations, old documents)
    PASS   - everything checks out
"""

import argparse
import json

from loguru import logger

from src.config import DOCS_DIR, EXTRACTED_DIR, MANIFEST, VERIFIED_DIR
from src.schemas import DocumentExtraction
from src.verification.checks import (
    Check,
    cross_checks,
    payslip_checks,
    statement_checks,
)
from src.verification.grounding import ground


def load_extraction(pdf_name: str) -> DocumentExtraction | None:
    path = EXTRACTED_DIR / pdf_name.replace(".pdf", ".json")
    if not path.exists():
        return None
    data = json.loads(path.read_text())
    return (
        DocumentExtraction.model_validate(data["extraction"])
        if data.get("extraction")
        else None
    )


def verdict(checks: list[Check], grounding: list[dict], citations: list[dict]) -> str:
    if any(c.status == "fail" and c.severity == "fraud" for c in checks):
        return "FAIL"
    needs_review = (
        any(c.status in ("fail", "warn") for c in checks)
        or any(g["status"] == "fail" for g in grounding)
        or any(
            f["status"] != "corroborated"
            for c in citations
            for f in c.get("fields", {}).values()
        )
    )
    return "REVIEW" if needs_review else "PASS"


def verify_applicant(entry: dict, cite: bool) -> dict:
    slip_x, stmt_x = (
        load_extraction(entry["payslip"]),
        load_extraction(entry["bank_statement"]),
    )
    if not slip_x or not stmt_x or not slip_x.payslip or not stmt_x.bank_statement:
        return {
            "applicant_id": entry["applicant_id"],
            "verdict": "REVIEW",
            "error": "missing or wrong-type extraction; run Phase 1 extraction first",
        }

    checks = (
        payslip_checks(slip_x.payslip)
        + statement_checks(stmt_x.bank_statement)
        + cross_checks(slip_x.payslip, stmt_x.bank_statement)
    )
    grounding = [
        ground(slip_x, DOCS_DIR / entry["payslip"]) | {"document": entry["payslip"]},
        ground(stmt_x, DOCS_DIR / entry["bank_statement"])
        | {"document": entry["bank_statement"]},
    ]

    citations = []
    if cite:
        from src.verification.cited import (
            verify_with_citations,  # only import when used
        )

        for name, x in [(entry["payslip"], slip_x), (entry["bank_statement"], stmt_x)]:
            citations.append(
                verify_with_citations(DOCS_DIR / name, x) | {"document": name}
            )

    return {
        "applicant_id": entry["applicant_id"],
        "name": entry["name"],
        "verdict": verdict(checks, grounding, citations),
        "checks": [c.to_dict() for c in checks],
        "grounding": grounding,
        "citations": citations,
    }


def print_report(r: dict, truth_tampered: bool) -> None:
    icon = {"PASS": "✅", "REVIEW": "🟡", "FAIL": "❌"}[r["verdict"]]
    label = " (doctored in test data)" if truth_tampered else ""
    print(f"\n{icon} {r['applicant_id']} {r.get('name', '')}: {r['verdict']}{label}")
    if r.get("error"):
        print(f"   {r['error']}")
        return
    for c in r["checks"]:
        if c["status"] in ("fail", "warn"):
            print(
                f"   {'✗' if c['status'] == 'fail' else '!'} {c['name']}: {c['detail']}"
            )
    for g in r["grounding"]:
        if g["status"] == "fail":
            print(f"   ✗ not on the page ({g['document']}): {g['missing']}")
    for c in r["citations"]:
        for field, f in c.get("fields", {}).items():
            if f["status"] != "corroborated":
                print(
                    f"   ? {field} ({c['document']}): {f['status']}; extracted {f['extracted']}, "
                    f"cited read {f['cited_value']}"
                )


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify extracted loan documents")
    parser.add_argument(
        "--cite",
        action="store_true",
        help="add the citation-based second read (uses the API)",
    )
    parser.add_argument("--only", nargs="*", help="applicant ids, e.g. APP001 APP002")
    args = parser.parse_args()

    manifest = [
        m
        for m in json.loads(MANIFEST.read_text())
        if not args.only or m["applicant_id"] in args.only
    ]
    results = []
    for entry in manifest:
        logger.info(f"Verifying {entry['applicant_id']}")
        r = verify_applicant(entry, args.cite)
        (VERIFIED_DIR / f"{entry['applicant_id']}.json").write_text(
            json.dumps(r, indent=2, default=str)
        )
        print_report(r, entry["tampered"])
        results.append((r, entry["tampered"]))

    # How well did we catch the doctored payslips? (we know the truth because we generated them)
    caught = sum(1 for r, t in results if t and r["verdict"] == "FAIL")
    false_alarms = sum(1 for r, t in results if not t and r["verdict"] == "FAIL")
    n_tampered = sum(t for _, t in results)
    counts = {
        v: sum(r["verdict"] == v for r, _ in results)
        for v in ("PASS", "REVIEW", "FAIL")
    }
    print("\n" + "=" * 60)
    print(f" Verdicts: {counts}")
    print(
        f" Doctored payslips caught: {caught}/{n_tampered}   False fraud alarms: {false_alarms}"
    )
    print("=" * 60)


if __name__ == "__main__":
    main()
