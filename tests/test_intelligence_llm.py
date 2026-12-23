from types import SimpleNamespace

import pytest

from smart_trader.intelligence.llm import (
    BRIEF_SYSTEM_PROMPT,
    FALLBACK_BETA,
    AnthropicLLM,
    LLMError,
    LLMRefusal,
    build_brief_prompt,
    build_review_prompt,
    llm_available,
)


class FakeMessages:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.kwargs = None

    def create(self, **kwargs):
        self.kwargs = kwargs
        if self.error is not None:
            raise self.error
        return self.response


class FakeBeta:
    def __init__(self, messages):
        self.messages = messages


class FakeClient:
    def __init__(self, response=None, error=None):
        self.messages = FakeMessages(response, error)
        self.beta = FakeBeta(self.messages)


def _response(content=None, stop_reason="end_turn", usage=None, model="claude-opus-5-6"):
    return SimpleNamespace(
        stop_reason=stop_reason,
        content=content if content is not None else [SimpleNamespace(type="text", text="OK")],
        usage=usage,
        model=model,
    )


def test_complete_uses_anthropic_beta_fallbacks_and_no_tools():
    response = _response(
        content=[
            {"type": "thinking", "thinking": "internal"},
            SimpleNamespace(type="text", text="First line"),
            {"type": "text", "text": "Second line"},
        ],
        usage=SimpleNamespace(input_tokens=12, output_tokens=7),
    )
    client = FakeClient(response)
    llm = AnthropicLLM(
        model="claude-opus-5-6", max_tokens=2048, effort="high",
        api_key="super-secret", client=client,
    )
    result = llm.complete(system=BRIEF_SYSTEM_PROMPT, prompt="hello prompt")
    kwargs = client.messages.kwargs
    assert kwargs["model"] == "claude-opus-5-6"
    assert kwargs["max_tokens"] == 2048
    assert kwargs["system"] == BRIEF_SYSTEM_PROMPT
    assert kwargs["messages"] == [{"role": "user", "content": "hello prompt"}]
    assert kwargs["betas"] == [FALLBACK_BETA]
    assert kwargs["fallbacks"] == "default"
    assert kwargs["output_config"] == {"effort": "high"}
    assert "tools" not in kwargs
    assert result["text"] == "First line\nSecond line"
    assert result["model"] == "claude-opus-5-6"
    assert result["usage"] == {"input_tokens": 12, "output_tokens": 7}
    assert "super-secret" not in repr(llm)


def test_complete_handles_refusal_empty_and_errors():
    client = FakeClient(_response(stop_reason="refusal", content=[SimpleNamespace(type="text", text="no")]))
    with pytest.raises(LLMRefusal):
        AnthropicLLM(client=client).complete(system="s", prompt="p")

    client = FakeClient(_response(content=[]))
    with pytest.raises(LLMError, match="no text"):
        AnthropicLLM(client=client).complete(system="s", prompt="p")

    client = FakeClient(error=RuntimeError("network down"))
    with pytest.raises(LLMError, match="LLM request failed"):
        AnthropicLLM(client=client).complete(system="s", prompt="p")

    client = FakeClient(error=RuntimeError("request failed with key super-secret"))
    with pytest.raises(LLMError) as excinfo:
        AnthropicLLM(api_key="super-secret", client=client).complete(system="s", prompt="p")
    assert "super-secret" not in str(excinfo.value)
    assert "[redacted]" in str(excinfo.value)


def test_complete_requires_sdk_when_no_client(monkeypatch):
    monkeypatch.setitem(__import__("sys").modules, "anthropic", None)
    with pytest.raises(LLMError, match="Anthropic SDK is not installed"):
        AnthropicLLM(api_key="x").complete(system="s", prompt="p")


def test_prompt_builders_and_availability_flag():
    brief = build_brief_prompt({"day": "2026-12-23", "value": 1})
    review = build_review_prompt({"kind": "trade_review"})
    assert "2026-12-23" in brief and "daily desk brief" in brief
    assert "trade_review" in review and "trade review" in review
    assert isinstance(llm_available(), bool)
