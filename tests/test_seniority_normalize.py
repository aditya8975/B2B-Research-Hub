import pytest

from rhub.normalize import extract_domain, normalize_company_name, normalize_industry, region_for_country
from rhub.seniority import classify


@pytest.mark.parametrize("title,level,fn,dm", [
    ("Chief Marketing Officer", "C-Level", "Marketing", True),
    ("VP of Sales", "VP", "Sales", True),
    ("Vice President, Engineering", "VP", "Engineering", True),
    ("Head of Data & Analytics", "Head", "Data & AI", True),
    ("Director of IT Infrastructure", "Director", "IT & Technology", True),
    ("Assistant Director Finance", "Manager", "Finance", False),
    ("Senior Marketing Manager", "Manager", "Marketing", False),
    ("Executive Assistant to the CEO", "Individual Contributor", "General Management", False),
    ("Global Head of Procurement", "Head", "Supply Chain & Procurement", True),
    ("", "Unknown", "Unknown", False),
])
def test_classify(title, level, fn, dm):
    d = classify(title)
    assert (d.seniority, d.function, d.is_decision_maker) == (level, fn, dm)


def test_company_normalisation():
    assert normalize_company_name("The Acme Corp., Inc.") == "acme"
    assert normalize_company_name("ACME Systems Ltd") == normalize_company_name("Acme Systems")
    assert normalize_company_name("Müller & Söhne GmbH") == "muller and sohne"


def test_domain_and_taxonomy():
    assert extract_domain("https://www.Acme.com/about?x=1") == "acme.com"
    assert extract_domain("jane@acme.com") == "acme.com"
    assert extract_domain("localhost") == ""
    assert normalize_industry("SaaS") == "Software & SaaS"
    assert region_for_country("India") == "APAC" and region_for_country("Narnia") == "Other"
