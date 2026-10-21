from wingq.lingq import build_request, fetch_all, known_words_from, lingqs_from


def test_request_authenticates_with_token():
    assert build_request("https://x", "abc").get_header("Authorization") == "Token abc"


def test_request_does_not_use_pythons_default_user_agent():
    # LingQ answers 403 to the Python-urllib default
    ua = build_request("https://x", "abc").get_header("User-agent")
    assert ua and "Python-urllib" not in ua


def test_fetch_all_follows_next_links():
    pages = {
        "p1": {"results": [1, 2], "next": "p2"},
        "p2": {"results": [3], "next": None},
    }
    assert fetch_all("p1", pages.__getitem__) == [1, 2, 3]


def test_known_words_are_unique_and_sorted():
    results = [{"pk": 1, "word": "猫"}, {"pk": 2, "word": "犬"}, {"pk": 3, "word": "猫"}]
    assert known_words_from(results) == ["犬", "猫"]


def test_lingqs_keep_term_status_first_hint_and_fragment():
    card = {
        "pk": 1,
        "term": "風",
        "status": 3,
        "hints": [{"text": "wind"}, {"text": "style"}],
        "fragment": "…風が強い",
    }
    assert lingqs_from([card]) == [{"term": "風", "status": 3, "hint": "wind", "fragment": "…風が強い"}]


def test_lingq_without_hints_has_no_hint():
    assert lingqs_from([{"term": "風", "status": 0, "hints": []}])[0]["hint"] is None
