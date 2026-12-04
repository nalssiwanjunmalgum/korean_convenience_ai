"""OpenAI 호환 Chat Completions 클라이언트. OpenAI 와 Solar(Upstage) 모두 base_url·model 설정만 다르다."""

from __future__ import annotations

import logging
from typing import Any

import openai
from openai import AsyncOpenAI
from openai.types.chat import ChatCompletionMessageParam

from app.config import Settings
from app.llm.base import LLMResult, LLMTimeoutError, LLMUnavailableError, LLMUsage, ReasoningEffort

logger = logging.getLogger(__name__)

# 검증 프롬프트 출력 규격을 strict JSON Schema 로 고정. 루트 object, 모든 속성 required, additionalProperties false.
EASE_RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "json_schema",
    "json_schema": {
        "name": "ease_review_errors",
        "strict": True,
        "schema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["errors"],
            "properties": {
                "errors": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "additionalProperties": False,
                        "required": ["start_idx", "end_idx"],
                        "properties": {"start_idx": {"type": "integer"}, "end_idx": {"type": "integer"}},
                    },
                }
            },
        },
    },
}


def _detail(usage: Any, group: str, field: str) -> int | None:
    """usage.<group>.<field> 가 음이 아닌 정수로 보고된 경우만 돌려준다. 없으면 None(청구 불명)."""
    block = getattr(usage, group, None) if usage is not None else None
    value = getattr(block, field, None) if block is not None else None
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


class OpenAICompatibleClient:
    def __init__(self, settings: Settings, http_client: Any = None) -> None:
        """http_client 는 테스트에서 httpx2.AsyncClient(transport=MockTransport) 를 주입하기 위한 것."""
        self._model = settings.llm_model
        self._temperature = settings.llm_temperature
        self._max_tokens = settings.llm_max_tokens
        self._json_mode = settings.llm_json_mode
        self._client = AsyncOpenAI(
            api_key=settings.llm_api_key or "missing",
            base_url=settings.llm_base_url,
            timeout=settings.llm_timeout_seconds,
            max_retries=settings.llm_max_retries,
            http_client=http_client,
        )

    async def complete_json(
        self, system_prompt: str, user_prompt: str, *, reasoning_effort: ReasoningEffort = "medium"
    ) -> LLMResult:
        messages: list[ChatCompletionMessageParam] = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        extra: dict[str, Any] = {"reasoning_effort": reasoning_effort}
        if self._temperature is not None:
            extra["temperature"] = self._temperature
        if self._max_tokens is not None:
            extra["max_tokens"] = self._max_tokens
        if self._json_mode == "object":
            extra["response_format"] = {"type": "json_object"}
        elif self._json_mode == "schema":
            extra["response_format"] = EASE_RESPONSE_SCHEMA
        try:
            completion = await self._client.chat.completions.create(model=self._model, messages=messages, **extra)
        except openai.APITimeoutError as exc:
            raise LLMTimeoutError(str(exc)) from exc
        except openai.APIStatusError as exc:
            # 제공자 오류 본문(message)은 API 키 등을 되돌려 줄 수 있어 남기지 않는다. 코드·파라미터명만 기록.
            raise LLMUnavailableError(
                f"{type(exc).__name__} status={exc.status_code} code={exc.code} param={exc.param}"
            ) from exc
        except openai.APIConnectionError as exc:
            raise LLMUnavailableError(type(exc).__name__) from exc

        choice = completion.choices[0] if completion.choices else None
        content = choice.message.content if choice else None
        usage = completion.usage
        return LLMResult(
            content=content or "",
            usage=LLMUsage(
                input_tokens=usage.prompt_tokens if usage else 0,
                output_tokens=usage.completion_tokens if usage else 0,
                cached_input_tokens=_detail(usage, "prompt_tokens_details", "cached_tokens"),
                reasoning_tokens=_detail(usage, "completion_tokens_details", "reasoning_tokens"),
            ),
            model=completion.model or self._model,
            finish_reason=choice.finish_reason if choice else None,
        )
