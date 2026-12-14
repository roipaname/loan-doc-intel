"""Grounding: extracted values must be printed on the page."""

from src.verification.grounding import PageText, ground


def test_correct_extraction_is_fully_grounded_on_both_layouts(pdfs, truth):
    for layout in ("payslip_a", "payslip_b"):
        result = ground(truth["payslip"], pdfs[layout])
        assert result["status"] == "pass", (layout, result["missing"])
    assert ground(truth["statement"], pdfs["statement"])["status"] == "pass"


def test_hallucinated_value_is_caught(pdfs, truth):
    p = truth["payslip"].payslip.model_copy(
        update={"net_pay": 123456.78, "employer_name": "Acme Corp"}
    )
    result = ground(
        truth["payslip"].model_copy(update={"payslip": p}), pdfs["payslip_a"]
    )
    assert result["status"] == "fail"
    assert {"net_pay", "employer_name"} <= set(result["missing"])


def test_reads_south_african_number_and_date_formats(pdfs, honest):
    page = PageText(pdfs["payslip_b"])
    assert page.has_amount(honest.net_pay)  # printed as "R 31 293.13"
    assert page.has_date(honest.pay_date)  # printed as "25 August 2026"
    assert page.has_text_value(honest.employer)  # printed in UPPER CASE on layout B
