"""API 2 용이성 검토 흐름.

검증(400/413) → LLM 호출(503/504) → 응답 검증(502) → 비침범·침범 결과 분류 → 응답.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from typing import Any, TypeGuard

from app.config import Settings
from app.errors import ApiError, ErrorCode
from app.llm.base import LLMClient, LLMTimeoutError, LLMUnavailableError
from app.llm.prompts.ease import SYSTEM_PROMPT, build_user_prompt
from app.schemas.common import Span
from app.schemas.ease import EaseReviewRequest, EaseReviewResponse, OverlappingSpan, OverlapType
from app.services.spans import (
    Range,
    overlaps,
    parenthesis_spans,
    validate_input_spans,
    validate_no_span_overlap,
    validate_parentheses,
)

logger = logging.getLogger(__name__)

_CODE_FENCE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$", re.IGNORECASE)


@dataclass(frozen=True)
class RawDetection:
    """LLM 이 보고한 탐지 1건.

    검증 프롬프트 규격은 start_idx·end_idx 두 정수만이며 그 외 필드는 읽지 않는다(Q7, 2026-12-02).
    """

    start_idx: int
    end_idx: int


class EaseReviewService:
    def __init__(self, llm: LLMClient, settings: Settings) -> None:
        self._llm = llm
        self._settings = settings

    async def review(self, request: EaseReviewRequest) -> EaseReviewResponse:
        text = request.text
        # 전처리 순서(2026-12-02 확정): 빈 원문 → 괄호 짝 → 괄호 구간을 보호 구간에 병합
        #   → 합친 목록 전체 범위·원문 대조 → 사용자 구간 간 겹침·중복 → 길이 한도
        if not text.strip():
            raise ApiError(ErrorCode.INVALID_REQUEST, detail="text is empty or whitespace only")
        validate_parentheses(text)
        parens = parenthesis_spans(text)
        protected_spans = request.protected_spans + [
            Span(start_idx=s, end_idx=e, error_text=text[s:e]) for s, e in parens
        ]
        validate_input_spans(text, protected_spans)  # 서버가 만든 괄호 구간은 항상 통과한다
        validate_no_span_overlap(request.protected_spans)  # 사용자 구간끼리만 검사
        if len(text) > self._settings.ease_max_input_chars:
            raise ApiError(
                ErrorCode.INPUT_LIMIT_EXCEEDED,
                detail=f"len={len(text)} > {self._settings.ease_max_input_chars}",
            )

        # 후처리에서 침범 종류를 모두 표시하기 위해 사용자 보호 구간과 괄호 구간을 구분한다.
        protected: list[Range] = [(s.start_idx, s.end_idx) for s in request.protected_spans]

        system_prompt = SYSTEM_PROMPT
        if self._settings.ease_prompt_suffix:
            system_prompt = SYSTEM_PROMPT + "\n\n" + self._settings.ease_prompt_suffix

        # AI 출력 형식 오류(502 INVALID_AI_RESPONSE)는 사유를 validation_feedback 으로 넣어 최대 N회 재호출한다
        # (2026-12-04 확정). 침범은 overlapping_errors 로 분리 반환하므로 재시도 대상이 아니고(D14),
        # 전송 실패·시간 초과(503/504)도 재시도하지 않는다(D3).
        feedback: str | None = None
        attempts = self._settings.llm_validation_attempts
        spans: list[Span] = []
        for attempt in range(1, attempts + 1):
            user_prompt = build_user_prompt(text, protected_spans, self._settings.ease_offset_guide, feedback)
            try:
                result = await self._llm.complete_json(
                    system_prompt, user_prompt, reasoning_effort=request.reasoning_effort
                )
            except LLMTimeoutError as exc:
                raise ApiError(ErrorCode.PROCESSING_TIMEOUT, detail=str(exc)) from exc
            except LLMUnavailableError as exc:
                raise ApiError(ErrorCode.EXTERNAL_SERVICE_ERROR, detail=str(exc)) from exc

            # 사용량은 응답에 넣지 않는다(명세). API 6 집계용으로 로그에만 남긴다.
            logger.info(
                "llm_usage api=ease/reviews model=%s input_tokens=%d output_tokens=%d finish_reason=%s attempt=%d",
                result.model,
                result.usage.input_tokens,
                result.usage.output_tokens,
                result.finish_reason,
                attempt,
            )
            try:
                if result.finish_reason == "length":
                    logger.warning(
                        "llm_output_truncated model=%s output_tokens=%d", result.model, result.usage.output_tokens
                    )
                    raise ApiError(ErrorCode.INVALID_AI_RESPONSE, detail="output truncated (finish_reason=length)")
                detections = parse_detections(result.content)
                spans = [resolve_span(text, d) for d in detections]
                break
            except ApiError as exc:
                if exc.code != ErrorCode.INVALID_AI_RESPONSE or attempt >= attempts:
                    raise
                feedback = FORMAT_FEEDBACK + " " + exc.detail
                logger.info("llm_validation_retry attempt=%d code=%s detail=%s", attempt, exc.code, exc.detail)

        # 2026-12-03 사용자 변경: 보호 구간 침범은 502 대신 별도 배열로 반환한다.
        # 양끝 공백 정리 후 동일 좌표를 제거하고 두 배열 모두 위치순으로 정렬한다.
        kept = {(s.start_idx, s.end_idx): s for s in spans}
        errors: list[Span] = []
        overlapping_errors: list[OverlappingSpan] = []
        for key in sorted(kept):
            span = kept[key]
            rng = (span.start_idx, span.end_idx)
            overlap_types: list[OverlapType] = []
            if any(overlaps(rng, p) for p in parens):
                overlap_types.append("parenthesis")
            if any(overlaps(rng, p) for p in protected):
                overlap_types.append("protected_span")
            if overlap_types:
                overlapping_errors.append(OverlappingSpan(**span.model_dump(), overlap_types=overlap_types))
            else:
                errors.append(span)

        return EaseReviewResponse(text=text, errors=errors, overlapping_errors=overlapping_errors)


FORMAT_FEEDBACK = (
    "errors 배열을 담은 유효한 JSON 객체를 끝까지 출력하세요. "
    "각 항목은 정수 start_idx·end_idx 만 포함하고 0 ≤ start_idx < end_idx ≤ len(text) 이며 "
    "공백만인 구간은 안 됩니다."
)


def parse_detections(content: str) -> list[RawDetection]:
    """LLM 본문을 {"errors": [...]} 로 해석한다. 규격 위반은 502 INVALID_AI_RESPONSE."""
    stripped = _CODE_FENCE.sub("", content).strip()
    if not stripped:
        raise ApiError(ErrorCode.INVALID_AI_RESPONSE, detail="empty content")
    try:
        data: Any = json.loads(stripped)
    except json.JSONDecodeError as exc:
        raise ApiError(ErrorCode.INVALID_AI_RESPONSE, detail=f"not json: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("errors"), list):
        raise ApiError(ErrorCode.INVALID_AI_RESPONSE, detail="missing errors list")

    detections: list[RawDetection] = []
    for item in data["errors"]:
        if not isinstance(item, dict):
            raise ApiError(ErrorCode.INVALID_AI_RESPONSE, detail=f"item not object: {item!r}")
        start, end = item.get("start_idx"), item.get("end_idx")
        if not _is_int(start) or not _is_int(end):
            raise ApiError(ErrorCode.INVALID_AI_RESPONSE, detail=f"bad index: {item!r}")
        detections.append(RawDetection(start, end))
    return detections


def _is_int(value: object) -> TypeGuard[int]:
    return isinstance(value, int) and not isinstance(value, bool)


def resolve_span(text: str, det: RawDetection) -> Span:
    """LLM 인덕스를 응답 Span 으로 확정한다(Q7, 2026-12-02).

    범위를 검증하고 양끝 공백·줄바꿈을 잘라낸 뒤 error_text 를 원문에서 채운다.
    범위 밖·빈 구간은 502 INVALID_AI_RESPONSE. 서버가 채운 값이므로 [표 8]의 원문 대조는 항상 참이다.
    """
    s, e = det.start_idx, det.end_idx
    if not (0 <= s < e <= len(text)):
        raise ApiError(ErrorCode.INVALID_AI_RESPONSE, detail=f"index [{s}:{e}] out of range len={len(text)}")
    s, e = _trim_edges(text, s, e)
    if s >= e:
        raise ApiError(ErrorCode.INVALID_AI_RESPONSE, detail=f"index [{det.start_idx}:{det.end_idx}] is blank")
    return Span(start_idx=s, end_idx=e, error_text=text[s:e])


def _trim_edges(text: str, start: int, end: int) -> tuple[int, int]:
    """구간 양끝의 공백·줄바꿈을 제외한다(프롬프트 규칙 3: 바깥 기호·공백 제외)."""
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    return start, end
