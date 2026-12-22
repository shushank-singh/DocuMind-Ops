import json
from unittest.mock import MagicMock
from urllib.error import HTTPError

import pytest
from app import llm_service as llm


@pytest.fixture(autouse=True)
def configured(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_test")
    monkeypatch.setattr(llm, "CLOUD_API_URL", "https://api.groq.com/openai/v1/chat/completions")
    monkeypatch.setattr(llm, "CLOUD_MODEL", llm.QWEN)


@pytest.mark.parametrize("question,mode,expected", [
    ("What is Java?", "learning", llm.QWEN),
    ("Write a welcome email", "creative", llm.QWEN),
    ("Debug this Java program", "coding", llm.GROQ_FALLBACK),
    ("Prove this identity", "math", llm.GROQ_FALLBACK),
    ("Compare both reports", "rag", llm.GROQ_FALLBACK),
    ("Summarize this PDF", "rag", llm.QWEN),
])
def test_selection(question, mode, expected):
    assert llm.route_model(question, mode) == expected
    for model in llm.MODEL_LABELS:
        assert llm.route_model(question, mode, model) == model


def test_other_provider(monkeypatch):
    monkeypatch.setattr(llm, "CLOUD_API_URL", "https://example.org/")
    assert llm.route_model("Debug", "coding") == ""


def test_rate_limit_label(monkeypatch):
    response = MagicMock()
    response.__enter__.return_value.read.return_value = b'{"choices":[{"message":{"content":"ok"}}]}'
    send = MagicMock(side_effect=[HTTPError("url", 429, "limited", {}, None), response])
    monkeypatch.setattr(llm.urllib.request, "urlopen", send)
    result = llm.LLMService().generate_reply([{"role": "user", "content": "Hello"}], allow_math=False)
    assert [json.loads(call.args[0].data)["model"] for call in send.call_args_list] == [
        llm.QWEN, llm.GROQ_FALLBACK]
    assert result["model_label"] == "GPT-OSS 120B"
