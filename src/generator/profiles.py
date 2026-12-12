"""Fake applicants with internally consistent finances.

Everything is invented: people, employers and banks. A fixed random seed means the same
command always produces the same documents, so evaluation results are reproducible.
"""

import random
from dataclasses import dataclass, field
from datetime import date, timedelta

FIRST_NAMES = [
    "Thandiwe",
    "Pieter",
    "Ayesha",
    "Sipho",
    "Lerato",
    "Johan",
    "Naledi",
    "Ravi",
    "Zanele",
    "Michael",
    "Busisiwe",
    "Francois",
    "Precious",
    "Kagiso",
    "Megan",
    "Tumelo",
]
LAST_NAMES = [
    "Dlamini",
    "van der Merwe",
    "Naidoo",
    "Mokoena",
    "Botha",
    "Khumalo",
    "Pillay",
    "Nkosi",
    "Smith",
    "Mahlangu",
    "Pretorius",
    "Govender",
    "Molefe",
    "Jacobs",
]
EMPLOYERS = [
    "Kloof Logistics (Pty) Ltd",
    "Protea Software Solutions",
    "Umhlanga Medical Group",
    "Highveld Engineering Works",
    "Cape Coastal Retail",
    "Limpopo Agri Co-op",
    "Drakensberg Hospitality Group",
    "Gqeberha Auto Components",
]
BANKS = ["Karoo Bank", "Baobab Bank", "Fynbos Mutual Bank"]

DEBIT_ITEMS = [
    ("Groceries - FreshMart", 450, 1800),
    ("Fuel - Petro Express", 400, 1200),
    ("Debit order - Cellphone contract", 300, 900),
    ("Debit order - Car insurance", 600, 1500),
    ("Card purchase - Pharmacy", 80, 600),
    ("Restaurant - Spur Grill", 150, 700),
    ("Electricity prepaid", 300, 1100),
    ("Debit order - Gym", 250, 650),
    ("Online purchase - TakeAlot Store", 200, 2500),
    ("ATM withdrawal", 200, 1500),
]


def _money(x: float) -> float:
    return round(x, 2)


@dataclass
class Applicant:
    applicant_id: str
    name: str
    employee_number: str
    employer: str
    bank: str
    account_number: str
    month_start: date
    month_end: date
    pay_date: date
    earnings: list[tuple[str, float]]
    deductions: list[tuple[str, float]]
    transactions: list[dict] = field(default_factory=list)
    opening_balance: float = 0.0
    tampered: bool = False  # payslip net pay was inflated after the fact
    true_net_pay: float = 0.0  # what actually arrived in the bank account

    @property
    def gross_pay(self) -> float:
        return _money(sum(a for _, a in self.earnings))

    @property
    def total_deductions(self) -> float:
        return _money(sum(a for _, a in self.deductions))

    @property
    def net_pay(self) -> float:
        return _money(self.gross_pay - self.total_deductions)


def make_applicant(i: int, rng: random.Random, tamper: bool) -> Applicant:
    month = rng.randint(7, 11)  # a recent month in 2026
    start = date(2026, month, 1)
    end = date(2026, month + 1, 1) - timedelta(days=1)
    pay_date = date(2026, month, 25)

    basic = _money(rng.choice(range(9_000, 60_000, 250)))
    earnings = [("Basic Salary", basic)]
    if rng.random() < 0.5:
        earnings.append(
            ("Travel Allowance", _money(rng.choice([1500, 2000, 2500, 3500])))
        )
    if rng.random() < 0.35:
        earnings.append(("Overtime", _money(rng.uniform(400, 4000))))
    gross = sum(a for _, a in earnings)

    deductions = [
        ("PAYE", _money(max(0, (gross - 7_500) * rng.uniform(0.17, 0.26)))),
        ("UIF", _money(min(gross * 0.01, 177.12))),
    ]
    if rng.random() < 0.7:
        deductions.append(("Pension Fund", _money(gross * 0.075)))
    if rng.random() < 0.5:
        deductions.append(("Medical Aid", _money(rng.choice([1450, 2100, 2890, 3650]))))

    a = Applicant(
        applicant_id=f"APP{i:03d}",
        name=f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}",
        employee_number=f"EMP{rng.randint(10000, 99999)}",
        employer=rng.choice(EMPLOYERS),
        bank=rng.choice(BANKS),
        account_number=f"{rng.randint(10**9, 10**10 - 1)}",
        month_start=start,
        month_end=end,
        pay_date=pay_date,
        earnings=earnings,
        deductions=deductions,
        opening_balance=_money(rng.uniform(200, 15_000)),
    )
    a.true_net_pay = a.net_pay

    if tamper:
        # Fraud pattern: basic salary edited upward on the payslip; the bank shows the real amount.
        a.tampered = True
        bump = _money(rng.choice([3_000, 5_000, 8_000, 12_000]))
        a.earnings[0] = ("Basic Salary", _money(basic + bump))

    a.transactions = _make_transactions(a, rng)
    return a


def _make_transactions(a: Applicant, rng: random.Random) -> list[dict]:
    """One month of activity, always including the salary deposit on pay day."""
    rows = []
    day = a.month_start
    while day <= a.month_end:
        if rng.random() < 0.55:
            desc, lo, hi = rng.choice(DEBIT_ITEMS)
            rows.append(
                {
                    "date": day,
                    "description": desc,
                    "amount": -_money(rng.uniform(lo, hi)),
                }
            )
        day += timedelta(days=1)

    employer_short = a.employer.split(" (")[0].upper()
    rows.append(
        {
            "date": a.pay_date,
            "description": f"SALARY {employer_short}",
            "amount": a.true_net_pay,
        }
    )
    if rng.random() < 0.3:
        rows.append(
            {
                "date": a.month_start + timedelta(days=rng.randint(2, 20)),
                "description": "Cash deposit - branch",
                "amount": _money(rng.uniform(500, 6_000)),
            }
        )
    rows.append(
        {
            "date": a.month_end,
            "description": "Monthly account fee",
            "amount": -_money(rng.choice([95, 115, 135])),
        }
    )

    rows.sort(key=lambda r: (r["date"], -r["amount"]))
    balance = a.opening_balance
    for r in rows:
        balance = _money(balance + r["amount"])
        r["balance"] = balance
    return rows


def make_applicants(n: int, seed: int, tamper_rate: float) -> list[Applicant]:
    rng = random.Random(seed)
    n_tampered = round(n * tamper_rate)
    tampered_ids = set(rng.sample(range(n), n_tampered))
    return [make_applicant(i + 1, rng, tamper=i in tampered_ids) for i in range(n)]
