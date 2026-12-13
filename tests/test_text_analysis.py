from enterprisemind.retrieval.text_analysis import analyze, stem


def test_stop_words_removed_and_lowercased():
    assert analyze("How many Days of annual LEAVE do I get?") == ["many", "day", "annual", "leave"]


def test_identifiers_keep_compound_and_parts():
    toks = analyze("VPN-809 error and Form HR-12")
    assert "vpn-809" in toks and "vpn" in toks and "809" in toks
    assert "hr-12" in toks and "form" in toks


def test_short_words_and_codes_are_not_stemmed():
    assert stem("p1") == "p1" and stem("bus") == "bus" and stem("this") == "this"
    assert stem("days") == "day" and stem("pass") == "pass"
    assert analyze("P1 incidents") == ["p1", "incident"]


def test_stemmer_conflates_simple_variants():
    assert stem("approvals") == stem("approval") == "approval"
    assert stem("reimbursements") == "reimbursement"
    assert stem("policies") == "policy"
    assert stem("process") == "process"  # -ss is kept
