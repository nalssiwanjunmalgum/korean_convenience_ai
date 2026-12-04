"""LLM 클라이언트 추상화. 제공자(OpenAI → Solar Mini 4)가 바뀌어도 서비스 계층은 이 인터페이스만 본다."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol

ReasoningEffort = Literal["low", "medium", "high"]


@dataclass(frozen=True)
class LLMUsage:
    input_tokens: int
    output_tokens: int
    # 제공자가 보고하면 채운다(비용 산출용). None 이면 "청구 불명"(캐시 내역 없음)으로 집계한다.
    cached_input_tokens: int | None = None  # prompt_tokens_details.cached_tokens
    reasoning_tokens: int | None = None  # completion_tokens_details.reasoning_tokens (출력 토큰에 포함)

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens

    @property
    def uncached_input_tokens(self) -> int | None:
        return None if self.cached_input_tokens is None else self.input_tokens - self.cached_input_tokens


@dataclass(frozen=True)
class LLMResult:
    content: str
    usage: LLMUsage
    model: str
    finish_reason: str | None = None  # "stop" | "length"(출력 잘림) | 제공자별 값. 로그용


class LLMTimeoutError(Exception):
    """외부 응답 시간 초과 → 504 PROCESSING_TIMEOUT."""


class LLMUnavailableError(Exception):
    """연결 실패·4xx/5xx 등 외부 서비스 이용 불가 → 503 EXTERNAL_SERVICE_ERROR."""


class LLMClient(Protocol):
    async def complete_json(
        self, system_prompt: str, user_prompt: str, *, reasoning_effort: ReasoningEffort = "medium"
    ) -> LLMResult:
        """JSON 객체 하나를 본문으로 돌려주는 채팅 완성 호출."""
        ...
