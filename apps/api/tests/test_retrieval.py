from app.services.retrieval import tokens


def test_word_forms_share_a_search_term():
    for group in [
        "terminate terminates terminated termination",
        "pay pays payment payments payable",
        "liable liability liabilities",
        "indemnify indemnity indemnification",
        "confidential confidentiality",
        "notice notices",
        "fee fees",
    ]:
        assert len(set(tokens(group))) == 1, group
