"""Citation pass: parsing the one-line-per-field answer and comparing it with the extraction."""

from types import SimpleNamespace as NS

from src.verification.cited import compare, extracted_values, parse_cited_lines


def _text(text, cited=None, page=1):
    citations = [NS(cited_text=cited, start_page_number=page)] if cited else None
    return NS(type="text", text=text, citations=citations)


def test_parses_values_and_attaches_citations():
    content = [  # the shape the API returns: values split into their own cited blocks
        _text("employee_name: "),
        _text("Ravi van der Merwe", "Employee Ravi van der Merwe"),
        _text("\nnet_pay: "),
        _text("17976.88", "NET PAY R 17 976.88"),
        _text("\nemployer_name: not found"),
    ]
    parsed = parse_cited_lines(content)
    assert parsed["employee_name"]["value"] == "Ravi van der Merwe"
    assert parsed["net_pay"]["citations"][0]["cited_text"] == "NET PAY R 17 976.88"
    assert parsed["employer_name"] == {"value": "not found", "citations": []}


def test_compare_statuses(truth):
    extracted = extracted_values(truth["payslip"])
    cited = {
        "employee_name": {
            "value": extracted["employee_name"],
            "citations": [{"cited_text": "x", "page": 1}],
        },
        "net_pay": {"value": "999.00", "citations": [{"cited_text": "y", "page": 1}]},
        "gross_pay": {"value": str(extracted["gross_pay"]), "citations": []},
    }
    result = compare(cited, extracted)
    assert result["employee_name"]["status"] == "corroborated"
    assert result["net_pay"]["status"] == "disagrees"
    assert result["gross_pay"]["status"] == "uncited"
    assert result["pay_date"]["status"] == "missing"
