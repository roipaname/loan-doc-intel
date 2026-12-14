"""Deterministic checks on extracted data. No LLM: fast, free, explainable.

Three kinds:
  * arithmetic   - do the document's own numbers add up?
  * plausibility - do they follow known rules (e.g. UIF is 1% of pay, capped)?
  * cross-document - do the payslip and the bank statement tell the same story?
                     This is what catches a doctored payslip: it can be internally
                     perfect, but the bank deposit shows the real salary.
"""

import re
from dataclasses import asdict, dataclass

from src.config import AMOUNT_TOLERANCE, APPLICATION_DATE, MAX_DOC_AGE_DAYS
from src.schemas import BankStatement, Payslip

UIF_CAP = (
    177.12  # monthly UIF ceiling used by the generator (1% of the earnings ceiling)
)


@dataclass
class Check:
    name: str
    status: str  # "pass" | "fail" | "warn" | "skip"
    detail: str
    severity: str = (
        "review"  # "fraud" (likely tampering) | "review" (needs a human look)
    )

    def to_dict(self) -> dict:
        return asdict(self)


def _close(a: float | None, b: float | None, tol: float = AMOUNT_TOLERANCE) -> bool:
    return a is not None and b is not None and abs(a - b) <= tol


def _norm_name(s: str | None) -> str:
    return re.sub(r"[^a-z ]", "", (s or "").lower()).strip()


# ---------- payslip ----------


def payslip_checks(p: Payslip) -> list[Check]:
    out = []
    earn = round(sum(x.amount for x in p.earnings), 2)
    ded = round(sum(x.amount for x in p.deductions), 2)

    out.append(
        Check(
            "earnings add up to gross",
            "pass" if _close(earn, p.gross_pay, 0.02) else "fail",
            f"lines sum to {earn}, gross printed as {p.gross_pay}",
        )
    )
    out.append(
        Check(
            "deductions add up to total",
            "pass" if _close(ded, p.total_deductions, 0.02) else "fail",
            f"lines sum to {ded}, total printed as {p.total_deductions}",
        )
    )
    if p.gross_pay is not None and p.total_deductions is not None:
        expected_net = round(p.gross_pay - p.total_deductions, 2)
        out.append(
            Check(
                "gross - deductions = net",
                "pass" if _close(expected_net, p.net_pay, 0.02) else "fail",
                f"expected {expected_net}, printed {p.net_pay}",
            )
        )

    uif = next(
        (x.amount for x in p.deductions if x.name.strip().upper() == "UIF"), None
    )
    if uif is None or p.gross_pay is None:
        out.append(Check("UIF is 1% of gross (capped)", "skip", "no UIF line or gross"))
    else:
        expected = round(min(p.gross_pay * 0.01, UIF_CAP), 2)
        out.append(
            Check(
                "UIF is 1% of gross (capped)",
                "pass" if _close(uif, expected, 0.05) else "warn",
                f"UIF {uif}, expected {expected} for gross {p.gross_pay}",
            )
        )
    return out


# ---------- bank statement ----------


def statement_checks(s: BankStatement) -> list[Check]:
    out = []
    if s.opening_balance is not None and s.closing_balance is not None:
        expected = round(s.opening_balance + sum(t.amount for t in s.transactions), 2)
        out.append(
            Check(
                "opening + transactions = closing",
                "pass" if _close(expected, s.closing_balance, 0.02) else "fail",
                f"computed {expected}, printed {s.closing_balance}",
            )
        )

    running, breaks = s.opening_balance, []
    for i, t in enumerate(s.transactions, start=1):
        if running is not None and t.balance is not None:
            running = round(running + t.amount, 2)
            if not _close(running, t.balance, 0.02):
                breaks.append(i)
                running = t.balance  # resync so one error doesn't cascade
    out.append(
        Check(
            "running balance is continuous",
            "fail" if breaks else "pass",
            f"breaks at transaction(s) {breaks}"
            if breaks
            else "every row follows from the previous one",
        )
    )
    return out


# ---------- cross-document: the fraud checks ----------


def salary_deposits(s: BankStatement) -> list:
    return [
        t for t in s.transactions if t.amount > 0 and "salary" in t.description.lower()
    ]


def cross_checks(p: Payslip, s: BankStatement) -> list[Check]:
    out = []

    same_person = _norm_name(p.employee_name) == _norm_name(s.account_holder)
    out.append(
        Check(
            "payslip name matches account holder",
            "pass" if same_person else "fail",
            f"'{p.employee_name}' vs '{s.account_holder}'",
            severity="fraud",
        )
    )

    deposits = salary_deposits(s)
    if not deposits:
        out.append(
            Check(
                "salary deposit found",
                "fail",
                "no SALARY credit on the statement",
                severity="fraud",
            )
        )
        return out

    match = next((d for d in deposits if _close(d.amount, p.net_pay)), None)
    if match:
        out.append(
            Check(
                "net pay matches salary deposit",
                "pass",
                f"payslip R{p.net_pay:,.2f} = deposit R{match.amount:,.2f} on {match.date}",
                severity="fraud",
            )
        )
    else:
        gap = max(deposits, key=lambda d: d.amount)
        out.append(
            Check(
                "net pay matches salary deposit",
                "fail",
                f"payslip says R{p.net_pay:,.2f} but bank received R{gap.amount:,.2f} "
                f"(difference R{(p.net_pay or 0) - gap.amount:,.2f})",
                severity="fraud",
            )
        )

    employer_word = _norm_name(p.employer_name).split(" ")[0] if p.employer_name else ""
    named = any(
        employer_word and employer_word in d.description.lower() for d in deposits
    )
    out.append(
        Check(
            "deposit names the employer",
            "pass" if named else "warn",
            f"looked for '{employer_word}' in {[d.description for d in deposits]}",
        )
    )

    if p.pay_date:
        on_time = any(abs((d.date - p.pay_date).days) <= 3 for d in deposits)
        out.append(
            Check(
                "deposit date matches pay date",
                "pass" if on_time else "warn",
                f"pay date {p.pay_date}, deposits on {[str(d.date) for d in deposits]}",
            )
        )

        age = (APPLICATION_DATE - p.pay_date).days
        out.append(
            Check(
                f"payslip under {MAX_DOC_AGE_DAYS} days old",
                "pass" if age <= MAX_DOC_AGE_DAYS else "warn",
                f"{age} days old on {APPLICATION_DATE} (Fynbos KYC: max {MAX_DOC_AGE_DAYS})",
            )
        )
    return out
