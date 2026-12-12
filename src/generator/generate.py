"""Generate synthetic loan documents plus the correct answer for each one.

    uv run python -m src.generator.generate            # 10 applicants → 20 PDFs
    uv run python -m src.generator.generate --n 25

Output:
    data/documents/APP001_payslip.pdf, APP001_bank_statement.pdf, ...
    data/ground_truth/APP001_payslip.json, ...   (same schema Claude must return)
    data/manifest.json                            (applicants, incl. which payslips were doctored)
"""

import argparse
import json
import random

from loguru import logger

from src.config import DOCS_DIR, MANIFEST, SEED, TAMPER_RATE, TRUTH_DIR
from src.generator.profiles import Applicant, make_applicants
from src.generator.render import bank_statement, payslip_layout_a, payslip_layout_b
from src.schemas import BankStatement, DocumentExtraction, PayLine, Payslip, Transaction


def payslip_truth(a: Applicant) -> DocumentExtraction:
    return DocumentExtraction(
        document_type="payslip",
        payslip=Payslip(
            employer_name=a.employer,
            employee_name=a.name,
            employee_number=a.employee_number,
            pay_date=a.pay_date,
            period_start=a.month_start,
            period_end=a.month_end,
            earnings=[PayLine(name=n, amount=v) for n, v in a.earnings],
            deductions=[PayLine(name=n, amount=v) for n, v in a.deductions],
            gross_pay=a.gross_pay,
            total_deductions=a.total_deductions,
            net_pay=a.net_pay,
        ),
        bank_statement=None,
        issues=[],
    )


def statement_truth(a: Applicant) -> DocumentExtraction:
    return DocumentExtraction(
        document_type="bank_statement",
        payslip=None,
        bank_statement=BankStatement(
            bank_name=a.bank,
            account_holder=a.name,
            account_number_last4=a.account_number[-4:],
            statement_start=a.month_start,
            statement_end=a.month_end,
            opening_balance=a.opening_balance,
            closing_balance=a.transactions[-1]["balance"],
            transactions=[Transaction(**t) for t in a.transactions],
        ),
        issues=[],
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate synthetic loan documents")
    parser.add_argument("--n", type=int, default=10, help="number of applicants")
    args = parser.parse_args()

    applicants = make_applicants(args.n, SEED, TAMPER_RATE)
    layout_rng = random.Random(SEED + 1)
    manifest = []

    for a in applicants:
        layout = layout_rng.choice(["A", "B"])
        payslip_file = f"{a.applicant_id}_payslip.pdf"
        statement_file = f"{a.applicant_id}_bank_statement.pdf"

        (payslip_layout_a if layout == "A" else payslip_layout_b)(
            a, DOCS_DIR / payslip_file
        )
        bank_statement(a, DOCS_DIR / statement_file)

        for file, truth in [
            (payslip_file, payslip_truth(a)),
            (statement_file, statement_truth(a)),
        ]:
            (TRUTH_DIR / file.replace(".pdf", ".json")).write_text(
                truth.model_dump_json(indent=2)
            )

        manifest.append(
            {
                "applicant_id": a.applicant_id,
                "name": a.name,
                "employer": a.employer,
                "payslip": payslip_file,
                "payslip_layout": layout,
                "bank_statement": statement_file,
                "payslip_net_pay": a.net_pay,
                "deposited_net_pay": a.true_net_pay,
                "tampered": a.tampered,
            }
        )

    MANIFEST.write_text(json.dumps(manifest, indent=2))
    n_tampered = sum(m["tampered"] for m in manifest)
    logger.success(
        f"Generated {len(applicants)} applicants → {2 * len(applicants)} PDFs "
        f"({n_tampered} with a doctored payslip) in {DOCS_DIR}"
    )


if __name__ == "__main__":
    main()
