"""What we extract from each document type.

These Pydantic models do three jobs:
1. They are sent to Claude as the JSON schema it MUST follow (structured outputs).
2. They validate what comes back.
3. They are the format of the ground-truth files, so evaluation compares like with like.

Every field is required but nullable: Claude must give a value or an explicit null
("not on the document / unreadable"). It can never silently skip a field.
"""

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

# ---------- payslip ----------


class PayLine(BaseModel):
    name: str = Field(
        description="Line item exactly as printed, e.g. 'PAYE', 'UIF', 'Overtime'"
    )
    amount: float = Field(description="Amount in rand as a plain number, e.g. 1250.50")


class Payslip(BaseModel):
    employer_name: str | None
    employee_name: str | None
    employee_number: str | None
    pay_date: date | None = Field(description="Date the salary is paid, YYYY-MM-DD")
    period_start: date | None
    period_end: date | None
    earnings: list[PayLine] = Field(
        description="Every earnings line: basic salary, allowances, overtime"
    )
    deductions: list[PayLine] = Field(
        description="Every deduction line: PAYE, UIF, pension, medical aid"
    )
    gross_pay: float | None = Field(description="Total earnings as printed")
    total_deductions: float | None = Field(description="Total deductions as printed")
    net_pay: float | None = Field(description="Net pay as printed")


# ---------- bank statement ----------


class Transaction(BaseModel):
    date: date
    description: str
    amount: float = Field(
        description="Positive for money in (credit), negative for money out (debit)"
    )
    balance: float | None = Field(
        description="Running balance after this transaction, if printed"
    )


class BankStatement(BaseModel):
    bank_name: str | None
    account_holder: str | None
    account_number_last4: str | None = Field(
        description="Last 4 digits of the account number only"
    )
    statement_start: date | None
    statement_end: date | None
    opening_balance: float | None
    closing_balance: float | None
    transactions: list[Transaction] = Field(
        description="Every transaction, in the order printed"
    )


# ---------- what Claude returns for any document ----------


class DocumentExtraction(BaseModel):
    document_type: Literal["payslip", "bank_statement", "other"]
    payslip: Payslip | None = Field(
        description="Filled only when document_type is 'payslip'"
    )
    bank_statement: BankStatement | None = Field(
        description="Filled only when document_type is 'bank_statement'"
    )
    issues: list[str] = Field(
        description="Anything unreadable, ambiguous or suspicious. Empty list if none."
    )
