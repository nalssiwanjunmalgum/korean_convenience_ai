"""LLM 호출 구간(L1~L4). OpenAI SDK 를 실제로 통과시키되 HTTP 계층만 httpx2.MockTransport 로 대체한다.

시나리오 인덱스: tests/SCENARIOS.md
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from typing import Any, cast

import httpx2
import pytest

from app.config import Settings
from app.llm.base import LLMTimeoutError, LLMUnavailableError, ReasoningEffort
from app.llm.openai_client import OpenAICompatibleClient
from app.llm.prompts.ease import SYSTEM_PROMPT

Handler = Callable[[httpx2.Request], httpx2.Response]


def completion_json(
    content: str | None, finish_reason: str = "stop", usage: bool = True, choices: bool = True
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "id": "x",
        "object": "chat.completion",
        "created": 0,
        "model": "solar-mini-4-5-261203",
        "choices": [],
    }
    if choices:
        body["choices"] = [
            {"index": 0, "message": {"role": "assistant", "content": content}, "finish_reason": finish_reason}
        ]
    if usage:
        body["usage"] = {"prompt_tokens": 120, "completion_tokens": 7, "total_tokens": 127}
    return body


class Recorder:
    def __init__(self, handler: Handler) -> None:
        self.requests: list[httpx2.Request] = []
        self._handler = handler

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        return self._handler(request)


def make_client(handler: Handler, **overrides: Any) -> tuple[OpenAICompatibleClient, Recorder]:
    rec = Recorder(handler)
    base = {"llm_api_key": "llm-secret-key", "llm_base_url": "http://llm.test/v1", "llm_model": "solar-mini-4-5-261203"}
    settings = Settings(_env_file=None, **{**base, **overrides})
    http = httpx2.AsyncClient(transport=httpx2.MockTransport(rec))
    return OpenAICompatibleClient(settings, http_client=http), rec


def ok(content: str) -> Handler:
    return lambda req: httpx2.Response(200, json=completion_json(content))


# ---------------- 설정 전달 ----------------


def test_production_defaults_are_60s_and_no_retry() -> None:
    s = Settings(_env_file=None)
    assert s.llm_timeout_seconds == 60.0
    assert s.llm_max_retries == 0


def test_production_default_model_is_dated_snapshot() -> None:
    """D12: 별칭(solar-mini-4-5)이 아니라 날짜 스냅샷을 기본값으로 둔다. 기본값이 바뀌면 deviations.md D12 도 고친다."""
    s = Settings(_env_file=None)
    assert s.llm_base_url == "https://api.upstage.ai/v1"
    assert s.llm_model == "solar-mini-4-5-261203"
    assert s.llm_model != "solar-mini-4-5" and s.llm_model[-6:].isdigit()


def test_client_passes_timeout_and_retries_to_sdk() -> None:
    client, _ = make_client(ok("{}"), llm_timeout_seconds=12.5, llm_max_retries=0)
    assert client._client.max_retries == 0  # noqa: SLF001
    assert client._client.timeout == 12.5  # noqa: SLF001


# ---------------- L1 요청 구성 ----------------


async def test_l1_request_body_has_system_and_user_messages() -> None:
    client, rec = make_client(ok('{"errors":[]}'))
    await client.complete_json(SYSTEM_PROMPT, '{"text":"가"}')
    body = json.loads(rec.requests[0].content)
    assert body["model"] == "solar-mini-4-5-261203"
    assert body["messages"][0] == {"role": "system", "content": SYSTEM_PROMPT}
    assert body["messages"][1] == {"role": "user", "content": '{"text":"가"}'}
    assert body["reasoning_effort"] == "medium"


@pytest.mark.parametrize("effort", ["low", "medium", "high"])
async def test_l1_explicit_reasoning_effort_is_sent(effort: str) -> None:
    client, rec = make_client(ok('{"errors":[]}'))
    await client.complete_json("system", "user", reasoning_effort=cast(ReasoningEffort, effort))
    body = json.loads(rec.requests[0].content)
    assert body["reasoning_effort"] == effort
    assert body["messages"] == [{"role": "system", "content": "system"}, {"role": "user", "content": "user"}]


async def test_l1_json_mode_default_is_strict_schema() -> None:
    client, rec = make_client(ok("{}"))
    await client.complete_json("s", "u")
    body = json.loads(rec.requests[0].content)
    rf = body["response_format"]
    assert rf["type"] == "json_schema" and rf["json_schema"]["strict"] is True
    schema = rf["json_schema"]["schema"]
    assert schema["required"] == ["errors"] and schema["additionalProperties"] is False
    item = schema["properties"]["errors"]["items"]
    assert item["required"] == ["start_idx", "end_idx"] and item["additionalProperties"] is False
    # 2026-12-04 작업자 조건: temperature 0, max_tokens 32768 기본 전송
    assert body["temperature"] == 0.0 and body["max_tokens"] == 32768


async def test_l1_unset_temperature_and_max_tokens_are_omitted() -> None:
    client, rec = make_client(ok("{}"), llm_temperature=None, llm_max_tokens=None)
    await client.complete_json("s", "u")
    body = json.loads(rec.requests[0].content)
    assert "temperature" not in body and "max_tokens" not in body


async def test_l1_json_mode_object_and_off_and_temperature() -> None:
    client, rec = make_client(ok("{}"), llm_json_mode="object")
    await client.complete_json("s", "u")
    assert json.loads(rec.requests[0].content)["response_format"] == {"type": "json_object"}

    client, rec = make_client(ok("{}"), llm_json_mode="off", llm_temperature=0.0)
    await client.complete_json("s", "u")
    body = json.loads(rec.requests[0].content)
    assert "response_format" not in body
    assert body["temperature"] == 0.0


async def test_l1_llm_key_goes_to_llm_only() -> None:
    client, rec = make_client(ok("{}"))
    await client.complete_json("s", "u")
    assert rec.requests[0].headers["authorization"] == "Bearer llm-secret-key"
    assert str(rec.requests[0].url) == "http://llm.test/v1/chat/completions"


async def test_l1_solar_base_url_swap_keeps_body_shape() -> None:
    client, rec = make_client(ok("{}"), llm_base_url="https://api.upstage.ai/v1", llm_model="solar-mini-4")
    await client.complete_json("s", "u")
    assert str(rec.requests[0].url) == "https://api.upstage.ai/v1/chat/completions"
    body = json.loads(rec.requests[0].content)
    assert body["model"] == "solar-mini-4" and [m["role"] for m in body["messages"]] == ["system", "user"]


# ---------------- L2 전송 실패 → LLMUnavailableError ----------------


def _raise(exc: Exception) -> Handler:
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise exc

    return handler


async def test_l2_connection_error() -> None:
    client, rec = make_client(_raise(httpx2.ConnectError("refused")))
    with pytest.raises(LLMUnavailableError):
        await client.complete_json("s", "u")
    assert len(rec.requests) == 1


@pytest.mark.parametrize("status", [400, 401, 403, 429, 500, 502, 503])
async def test_l2_http_status_errors_single_attempt(status: int) -> None:
    client, rec = make_client(lambda r: httpx2.Response(status, json={"error": {"message": "provider says sk-secret"}}))
    with pytest.raises(LLMUnavailableError) as exc:
        await client.complete_json("s", "u")
    assert len(rec.requests) == 1  # 재시도 0회
    assert "sk-secret" not in str(exc.value)  # 제공자 본문은 예외 메시지에 싣지 않는다
    assert f"status={status}" in str(exc.value)


async def test_l2_retries_follow_setting() -> None:
    client, rec = make_client(lambda r: httpx2.Response(503, json={}), llm_max_retries=2)
    with pytest.raises(LLMUnavailableError):
        await client.complete_json("s", "u")
    assert len(rec.requests) == 3  # 1 + 재시도 2


# ---------------- L3 시간 초과 → LLMTimeoutError ----------------


async def test_l3_timeout_maps_and_does_not_retry() -> None:
    client, rec = make_client(_raise(httpx2.ReadTimeout("slow")))
    with pytest.raises(LLMTimeoutError):
        await client.complete_json("s", "u")
    assert len(rec.requests) == 1


# ---------------- L4 응답 수신 형태 ----------------


async def test_l4_empty_choices_gives_empty_content() -> None:
    client, _ = make_client(lambda r: httpx2.Response(200, json=completion_json(None, choices=False)))
    result = await client.complete_json("s", "u")
    assert result.content == "" and result.finish_reason is None


async def test_l4_null_content_gives_empty_content() -> None:
    client, _ = make_client(lambda r: httpx2.Response(200, json=completion_json(None)))
    result = await client.complete_json("s", "u")
    assert result.content == ""


async def test_l4_cached_and_reasoning_tokens_are_captured() -> None:
    body = completion_json("{}")
    body["usage"] = {
        "prompt_tokens": 500,
        "completion_tokens": 40,
        "total_tokens": 540,
        "prompt_tokens_details": {"cached_tokens": 420},
        "completion_tokens_details": {"reasoning_tokens": 25},
    }
    client, _ = make_client(lambda r: httpx2.Response(200, json=body))
    result = await client.complete_json("s", "u")
    assert (result.usage.cached_input_tokens, result.usage.uncached_input_tokens, result.usage.reasoning_tokens) == (
        420,
        80,
        25,
    )


async def test_l4_usage_without_details_marks_cache_unknown() -> None:
    client, _ = make_client(ok("{}"))
    result = await client.complete_json("s", "u")
    assert result.usage.cached_input_tokens is None and result.usage.uncached_input_tokens is None


async def test_l4_missing_usage_counts_zero() -> None:
    client, _ = make_client(lambda r: httpx2.Response(200, json=completion_json("{}", usage=False)))
    result = await client.complete_json("s", "u")
    assert result.usage.input_tokens == 0 and result.usage.output_tokens == 0


async def test_l4_usage_and_finish_reason_are_captured() -> None:
    client, _ = make_client(lambda r: httpx2.Response(200, json=completion_json('{"errors":[', finish_reason="length")))
    result = await client.complete_json("s", "u")
    assert (result.usage.input_tokens, result.usage.output_tokens) == (120, 7)
    assert result.finish_reason == "length"
    assert result.model == "solar-mini-4-5-261203"


async def test_l4_truncated_output_is_logged_and_rejected(caplog: pytest.LogCaptureFixture) -> None:
    """finish_reason=length 인 잘린 JSON: 서비스는 경고를 남기고 502 로 거부한다."""
    from app.errors import ApiError, ErrorCode
    from app.schemas.ease import EaseReviewRequest
    from app.services.ease_review import EaseReviewService

    client, _ = make_client(
        lambda r: httpx2.Response(200, json=completion_json('{"errors":[{"start_idx":0,', finish_reason="length"))
    )
    service = EaseReviewService(client, Settings(_env_file=None, llm_api_key="x", llm_validation_attempts=1))
    with caplog.at_level(logging.WARNING), pytest.raises(ApiError) as exc:
        await service.review(EaseReviewRequest(text="리플릿 배포"))
    assert exc.value.code == ErrorCode.INVALID_AI_RESPONSE
    assert "llm_output_truncated" in caplog.text
