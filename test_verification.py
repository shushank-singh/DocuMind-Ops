from unittest.mock import Mock, patch

import pytest

from app.verification import verify_claims
from app.web_search import answer_web


@pytest.mark.parametrize("answer", [
    "Pickup is Friday [1].", "Pickup is Monday [2].",
    "Pickup is Monday [1]. Delivery is free.", "Pickup is Monday [1].\nFree parking.",
    "Pickup is Monday [1]. It costs 50 [1].", "Pickup is Monday [1](https://example.com)",
    "Pickup is Monday.", "[1]", "",
])
def test_invalid_claims_are_blocked_locally(answer):
    model = Mock()
    assert not verify_claims(model, {}, answer, {"1": "Pickup is Monday."})
    model.generate_reply.assert_not_called()


@pytest.mark.parametrize("verdict", ["[false]", "[1]", "true", "[]", "[true,true]", "bad JSON"])
def test_misleading_quote_requires_strict_review(verdict):
    model = Mock()
    model.generate_reply.return_value = {"reply": verdict, "input_tokens": 5, "output_tokens": 2}
    totals = {"input_tokens": 1, "output_tokens": 4}
    assert not verify_claims(model, totals, "Parking is free [1].", {"1": "Parking is free"},
                             contexts={"1": "Parking is free only on Sundays."})
    assert totals == {"input_tokens": 6, "output_tokens": 6}
    assert "only on Sundays" in model.generate_reply.call_args.kwargs["history"][0]["content"]


def test_single_batched_review_and_outage():
    model = Mock()
    model.generate_reply.side_effect = [{"reply": "[true, true]"}, RuntimeError("offline")]
    answer = "Cats sleep [1]. Dogs run [2]."
    evidence = {"1": "Cats often sleep.", "2": "Dogs like to run."}
    assert verify_claims(model, {}, answer, evidence)
    model.generate_reply.assert_called_once()
    assert not verify_claims(model, {}, answer, evidence)


@patch.dict("os.environ", {"TAVILY_API_KEY": "fake"})
@patch("app.web_search.search")
def test_web_keeps_only_checked_points(search):
    search.return_value = [dict(id=1, title="Hours", url="https://example.org", content="Open for 5 hours")]
    model = Mock()
    model.generate_reply.return_value = {"reply": "Open for 5 hours [1].\nParking is free."}
    result = answer_web(model, "Opening hours?")
    assert "Open for 5 hours" in result["reply"]
    assert "Parking" not in result["reply"]
    assert "only verify" in result["reply"]


@patch.dict("os.environ", {"TAVILY_API_KEY": "fake"})
@patch("app.web_search.search")
def test_web_rejects_invented_number_but_keeps_links(search):
    search.return_value = [dict(id=1, title="Hours", url="https://example.org", content="Open for 5 hours")]
    model = Mock()
    model.generate_reply.return_value = {"reply": "Open for 12 hours [1]."}
    result = answer_web(model, "Opening hours?")
    assert "12 hours" not in result["reply"]
    assert "example.org" in result["reply"]
