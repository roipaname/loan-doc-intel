"""Deterministic checks: arithmetic, plausibility and the cross-document fraud checks."""

from src.generator.generate import payslip_truth, statement_truth
from src.verification.checks import cross_checks, payslip_checks, statement_checks


def _status(checks, name):
    return next(c.status for c in checks if c.name == name)


def test_honest_documents_pass_every_arithmetic_check(truth):
    for c in payslip_checks(truth["payslip"].payslip) + statement_checks(
        truth["statement"].bank_statement
    ):
        assert c.status == "pass", c


def test_misread_net_pay_breaks_the_arithmetic(truth):
    p = truth["payslip"].payslip.model_copy(update={"net_pay": 1.0})
    assert _status(payslip_checks(p), "gross - deductions = net") == "fail"


def test_missing_deduction_line_is_caught(truth):
    p = truth["payslip"].payslip
    p = p.model_copy(update={"deductions": p.deductions[:-1]})
    assert _status(payslip_checks(p), "deductions add up to total") == "fail"


def test_misread_transaction_breaks_the_running_balance(truth):
    s = truth["statement"].bank_statement
    txs = [t.model_copy() for t in s.transactions]
    txs[2] = txs[2].model_copy(update={"amount": txs[2].amount + 100})
    checks = statement_checks(s.model_copy(update={"transactions": txs}))
    assert _status(checks, "running balance is continuous") == "fail"
    assert _status(checks, "opening + transactions = closing") == "fail"


def test_honest_applicant_passes_the_fraud_checks(honest):
    checks = cross_checks(
        payslip_truth(honest).payslip, statement_truth(honest).bank_statement
    )
    assert all(c.status == "pass" for c in checks if c.severity == "fraud")


def test_doctored_payslip_is_caught(doctored):
    # The payslip is internally perfect...
    slip = payslip_truth(doctored).payslip
    assert all(
        c.status == "pass"
        for c in payslip_checks(slip)
        if "add up" in c.name or "net" in c.name
    )
    # ...but the bank shows the real salary
    checks = cross_checks(slip, statement_truth(doctored).bank_statement)
    assert _status(checks, "net pay matches salary deposit") == "fail"


def test_someone_elses_statement_is_caught(applicants):
    a, b = applicants[2], applicants[3]
    checks = cross_checks(payslip_truth(a).payslip, statement_truth(b).bank_statement)
    assert _status(checks, "payslip name matches account holder") == "fail"
