from app.services.normalization import DocumentIndex, normalize
from app.services.quote_verifier import verify_quote

TEXTS = [
    "The Supplier\u2019s total liability shall not exceed",
    "AED 1,100,000 in any   contract year.",
    "Either party may termi-",
    "nate on thirty (30) days\u2019 notice.",
    "The fee is AED 1,100,000 in any contract year.",
]


def test_normalizes_quotes_whitespace_ligatures_and_soft_hyphens():
    assert normalize("  \ufb01nal\u00a0 \u201cnotice\u201d\n per\u00adiod ") == 'final "notice" period'


def test_quote_wrapping_lines_returns_the_original_characters():
    result = verify_quote("The Supplier's total liability shall not exceed AED 1,100,000", TEXTS)
    assert result.verified
    [occurrence] = result.occurrences
    assert [s.block for s in occurrence.segments] == [0, 1]
    assert occurrence.text == TEXTS[0] + "\nAED 1,100,000"


def test_duplicates_are_all_returned_in_document_order():
    result = verify_quote("AED 1,100,000 in any contract year.", TEXTS)
    assert [o.segments[0].block for o in result.occurrences] == [1, 4]


def test_invented_paraphrased_and_altered_quotes_are_rejected():
    for quote in [
        "The Supplier shall have unlimited liability.",
        "Total liability of the Supplier shall not exceed",
        "shall not exceed AED 1,200,000",
        "the supplier's total liability",  # case differs
    ]:
        assert verify_quote(quote, TEXTS).reason == "not_found", quote


def test_a_match_cannot_start_or_end_inside_a_number_or_word():
    assert not verify_quote("100,000 in any contract year", TEXTS).verified
    assert not verify_quote("AED 1,100,0", TEXTS).verified
    assert not verify_quote("ither party may", TEXTS).verified


def test_line_end_hyphen_joins_without_dropping_it():
    assert verify_quote("party may termi-nate on thirty", TEXTS).verified
    assert verify_quote("party may terminate on thirty", TEXTS).verified


def test_spacing_added_or_removed_by_extraction_is_ignored():
    texts = ["The total liabil ity of the Supplier shall not exceed AED100,000."]
    for quote in ["total liability of the Supplier", "shall not exceed AED 100,000", "Thetotal liability"]:
        assert verify_quote(quote, texts).verified, quote
    [occurrence] = verify_quote("shall not exceed AED 100,000", texts).occurrences
    assert occurrence.text == "shall not exceed AED100,000"


def test_hyphen_at_a_line_end_is_optional_but_other_hyphens_are_not():
    texts = ["a non-exclusive licence which either may termi-", "nate at any time"]
    assert verify_quote("non-exclusive licence which either may terminate", texts).verified
    assert not verify_quote("a nonexclusive licence", texts).verified


def test_spacing_never_changes_a_number():
    assert not verify_quote("pay AED 1100 per day", ["pay AED 1 100 per day"]).verified
    assert not verify_quote("within 30 days", ["within 3 0 days"]).verified
    assert not verify_quote("Sections 1,100 apply", ["Sections 1, 100 apply"]).verified
    assert not verify_quote("pay AED 100 per day", ["pay AED 1,100 per day"]).verified


def test_very_short_quotes_are_not_evidence():
    assert verify_quote("fee", TEXTS).reason == "quote_too_short"


def test_skipped_blocks_do_not_interrupt_a_sentence():
    index = DocumentIndex(["shall remain", "CONFIDENTIAL HEADER", "in force"], skip={1})
    assert index.text == "shall remain in force"


def test_accented_text_keeps_offsets():
    texts = ["Cafe\u0301 Holdings shall pay"]
    [occurrence] = verify_quote("Caf\u00e9 Holdings", texts).occurrences
    assert occurrence.text == "Cafe\u0301 Holdings"
