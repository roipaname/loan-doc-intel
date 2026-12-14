"""Fixtures: build documents and 'perfect' extractions from the generator, in a temp folder."""

import pytest
from src.generator.generate import payslip_truth, statement_truth
from src.generator.profiles import make_applicants
from src.generator.render import bank_statement, payslip_layout_a, payslip_layout_b


@pytest.fixture(scope="session")
def applicants():
    # 10 applicants, 2 doctored (same seed as the real data)
    return make_applicants(10, seed=42, tamper_rate=0.2)


@pytest.fixture(scope="session")
def honest(applicants):
    return next(a for a in applicants if not a.tampered)


@pytest.fixture(scope="session")
def doctored(applicants):
    return next(a for a in applicants if a.tampered)


@pytest.fixture
def pdfs(tmp_path, honest):
    """Render the honest applicant's documents (both payslip layouts) to PDFs."""
    paths = {
        "payslip_a": tmp_path / "a.pdf",
        "payslip_b": tmp_path / "b.pdf",
        "statement": tmp_path / "s.pdf",
    }
    payslip_layout_a(honest, paths["payslip_a"])
    payslip_layout_b(honest, paths["payslip_b"])
    bank_statement(honest, paths["statement"])
    return paths


@pytest.fixture
def truth(honest):
    return {"payslip": payslip_truth(honest), "statement": statement_truth(honest)}
