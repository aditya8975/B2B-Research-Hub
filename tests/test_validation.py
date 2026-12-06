from rhub.validation import (detect_pattern, infer_company_pattern, suggest_email, validate_email,
                             validate_linkedin, validate_phone)


def test_valid_business_email():
    r = validate_email("jane.doe@acme.com", "https://www.acme.com")
    assert r.status == "valid" and not r.flags


def test_bad_syntax():
    for bad in ["jane@@acme.com", "jane.acme.com", "jane..doe@acme.com", "@acme.com", "jane@acme"]:
        assert validate_email(bad).status == "invalid", bad


def test_role_free_and_mismatch_are_risky():
    assert validate_email("info@acme.com").status == "risky"
    assert validate_email("jane@gmail.com", "acme.com").status == "risky"
    r = validate_email("jane@other.com", "acme.com")
    assert r.status == "risky" and "differs" in r.flags_text


def test_subdomain_is_not_a_mismatch():
    assert validate_email("jane@mail.acme.com", "acme.com").status == "valid"


def test_typo_and_disposable():
    r = validate_email("jane@gmial.com")
    assert r.status == "invalid" and r.suggestion == "jane@gmail.com"
    assert validate_email("x@mailinator.com").status == "invalid"


def test_empty():
    assert validate_email("").status == "empty"


def test_urls_phone():
    assert validate_linkedin("https://www.linkedin.com/in/jane-doe-123")
    assert not validate_linkedin("https://example.com/in/jane")
    assert validate_phone("+1 (555) 123-4567") and not validate_phone("12")


def test_pattern_inference():
    assert detect_pattern("Jane", "Doe", "jane.doe@acme.com") == "first.last"
    assert detect_pattern("Jane", "Doe", "jdoe@acme.com") == "flast"
    pat, conf = infer_company_pattern([("Jane", "Doe", "jane.doe@a.com"), ("Sam", "Lee", "sam.lee@a.com"),
                                       ("Al", "Roe", "aroe@a.com")])
    assert pat == "first.last" and round(conf, 2) == 0.67
    assert suggest_email("Priya", "Rao", "a.com", "first.last") == "priya.rao@a.com"
