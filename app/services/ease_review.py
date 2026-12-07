"""API 2 용이성 검토 흐름.

검증(400/413) → LLM 호출(503/504) → 응답 검증(502: 형식·좌표 오류, 보호 구간 침범, AI 결과 간 겹침은 재검토) → 응답.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, TypeGuard

from app.config import Settings
from app.errors import ApiError, ErrorCode
from app.llm.base import LLMClient, LLMTimeoutError, LLMUnavailableError
from app.llm.prompts.ease import SYSTEM_PROMPT, build_user_prompt
from app.schemas.common import Span
from app.schemas.ease import EaseReviewRequest, EaseReviewResponse
from app.services.spans import (
    Range,
    overlaps,
    parenthesis_spans,
    validate_parentheses,
    validate_protected_spans,
)

logger = logging.getLogger(__name__)

_CODE_FENCE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$", re.IGNORECASE)
_MAX_FEEDBACK_PAIRS = 10  # 겹친 쌍·침범 구간은 수가 급격히 늘 수 있어 피드백·로그에는 앞 10건만 적는다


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
        # 전처리 순서(2026-12-02 확정, 2026-12-07 D20): 빈 원문 → 괄호 짝 → 사용자 보호 구간 전체 검사
        #   (범위·원문 대조·구간 간 겹침을 항목별로 모아 400) → 길이 한도 → 괄호 구간을 보호 구간에 병합.
        # 서버가 만든 괄호 구간은 원문에서 잘라 만든 것이라 검사가 필요 없다.
        if not text.strip():
            raise ApiError(ErrorCode.INVALID_REQUEST, detail="text is empty or whitespace only")
        validate_parentheses(text)
        validate_protected_spans(text, request.protected_spans)
        if len(text) > self._settings.ease_max_input_chars:
            raise ApiError(
                ErrorCode.INPUT_LIMIT_EXCEEDED,
                detail=f"len={len(text)} > {self._settings.ease_max_input_chars}",
            )
        parens = parenthesis_spans(text)
        protected_spans = request.protected_spans + [
            Span(start_idx=s, end_idx=e, error_text=text[s:e]) for s, e in parens
        ]
        # 후처리에서 침범 종류별 502 코드를 고르기 위해 사용자 보호 구간과 괄호 구간을 구분해 둔다.
        protected: list[Range] = [(s.start_idx, s.end_idx) for s in request.protected_spans]

        system_prompt = SYSTEM_PROMPT
        if self._settings.ease_prompt_suffix:
            system_prompt = SYSTEM_PROMPT + "\n\n" + self._settings.ease_prompt_suffix

        # AI 출력 검증 실패는 사유를 validation_feedback 으로 넣어 최대 N회 재호출한다(D16, 2026-12-04).
        # 대상: 형식·좌표 오류(502 INVALID_AI_RESPONSE), 보호·괄호 구간 침범(D19, 2026-12-07 복귀),
        # AI 결과끼리 겹침(Q12-4). 전송 실패·시간 초과(503/504)는 재시도하지 않는다(D3).
        feedback: str | None = None
        attempts = self._settings.llm_validation_attempts
        errors: list[Span] = []
        for attempt in range(1, attempts + 1):
            user_prompt = build_user_prompt(text, protected_spans, self._settings.ease_offset_guide, feedback)
            try:
                result = await self._llm.complete_json(
                    system_prompt, user_prompt, reasoning_effort=self._settings.llm_reasoning_effort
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
                spans = _unique_sorted(resolve_span(text, d) for d in detections)
            except ApiError as exc:
                if exc.code != ErrorCode.INVALID_AI_RESPONSE or attempt >= attempts:
                    raise
                feedback = FORMAT_FEEDBACK + " " + exc.detail
                logger.info("llm_validation_retry attempt=%d code=%s detail=%s", attempt, exc.code, exc.detail)
                continue

            # 보호 구간 침범(D19, 2026-12-07): 명세 [표 9]대로 하나라도 있으면 요청 전체가 502 다. 단 형식 오류와
            # 같이 피드백을 넣어 재검토할 기회를 주고, 재검토를 다 써도 남으면 위치순 첫 침범 항목의 코드로 실패한다.
            invasions = find_invasions(spans, parens, protected)
            # AI 결과끼리 겹침(Q12-4, 2026-12-04 확정): 프롬프트 규칙 위반이므로 형식 오류와 같이 재검토한다.
            # 재검토를 다 써도 겹치면 502 대신 겹친 구간들을 하나의 연속 구간으로 합친다(정보를 버리지 않고
            # 호출 시스템에 겹친 하이라이트가 나가지 않는다). 침범과 겹침이 함께 있으면 한 피드백에 둘 다 적는다.
            clashes = overlapping_pairs(spans)
            if not invasions and not clashes:
                errors = spans
                break

            parts: list[str] = []
            invasion_detail = ""
            if invasions:
                shown_inv = invasions[:_MAX_FEEDBACK_PAIRS]
                invasion_detail = ", ".join(f"[{s.start_idx},{s.end_idx})" for s, _ in shown_inv)
                if len(invasions) > len(shown_inv):
                    invasion_detail += f" 외 {len(invasions) - len(shown_inv)}건"
                parts.append(INVASION_FEEDBACK + " " + invasion_detail)
            clash_detail = ""
            if clashes:
                shown = clashes[:_MAX_FEEDBACK_PAIRS]
                clash_detail = ", ".join(f"[{a.start_idx},{a.end_idx})·[{b.start_idx},{b.end_idx})" for a, b in shown)
                if len(clashes) > len(shown):
                    clash_detail += f" 외 {len(clashes) - len(shown)}쌍"
                parts.append(OVERLAP_FEEDBACK + " " + clash_detail)
            codes = "+".join(([invasions[0][1].value] if invasions else []) + (["AI_SPAN_OVERLAP"] if clashes else []))
            if attempt < attempts:
                feedback = " ".join(parts)
                logger.info(
                    "llm_validation_retry attempt=%d code=%s detail=%s",
                    attempt,
                    codes,
                    " / ".join(filter(None, [invasion_detail, clash_detail])),
                )
                continue

            if invasions:
                first_span, code = invasions[0]
                logger.warning(
                    "llm_protection_invasion_unresolved attempts=%d code=%s detail=%s", attempt, code, invasion_detail
                )
                first = f"[{first_span.start_idx}:{first_span.end_idx}]"
                raise ApiError(code, detail=f"attempts={attempt} first={first} {invasion_detail}")
            before = len(spans)
            errors = merge_overlaps(spans, text)
            logger.warning(
                "llm_span_overlap_unresolved attempts=%d merged_away=%d detail=%s",
                attempt,
                before - len(errors),
                clash_detail,
            )

        return EaseReviewResponse(text=text, errors=errors)


FORMAT_FEEDBACK = (
    "errors 배열을 담은 유효한 JSON 객체를 끝까지 출력하세요. "
    "각 항목은 정수 start_idx·end_idx 만 포함하고 0 ≤ start_idx < end_idx ≤ len(text) 이며 "
    "공백만인 구간은 안 됩니다."
)
INVASION_FEEDBACK = (
    "errors 의 구간은 protected_spans 에 지정된 구간(괄호 구간 포함)과 한 글자라도 겹치면 안 됩니다. "
    "겹치는 표현은 전체를 제외하고 겹치지 않는 구간만 출력하세요. 침범한 구간:"
)
OVERLAP_FEEDBACK = (
    "errors 의 구간은 서로 겹치면 안 됩니다. 각 구간을 원문과 다시 대조해 겹치지 않는 구간만 출력하세요. 겹친 구간:"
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
    """LLM 인덱스를 응답 Span 으로 확정한다(Q7, 2026-12-02).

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


def find_invasions(spans: list[Span], parens: list[Range], protected: list[Range]) -> list[tuple[Span, ErrorCode]]:
    """괄호·사용자 보호 구간을 침범한 AI 결과를 위치순으로 돌려준다(D19).

    괄호 침범은 502 PARENTHESIS_SPAN_DETECTED(명세 [표 9] 원문), 사용자 보호 구간 침범은
    502 PROTECTED_SPAN_DETECTED(D8).
    한 구간이 둘 다 침범하면 명세 원문 코드인 괄호 침범으로 분류한다.
    """
    found: list[tuple[Span, ErrorCode]] = []
    for span in spans:
        rng = (span.start_idx, span.end_idx)
        if any(overlaps(rng, p) for p in parens):
            found.append((span, ErrorCode.PARENTHESIS_SPAN_DETECTED))
        elif any(overlaps(rng, p) for p in protected):
            found.append((span, ErrorCode.PROTECTED_SPAN_DETECTED))
    return found


def _unique_sorted(spans: Iterable[Span]) -> list[Span]:
    """동일 좌표를 제거하고 위치순(시작, 끝)으로 정렬한다."""
    return [s for _, s in sorted({(s.start_idx, s.end_idx): s for s in spans}.items())]


def overlapping_pairs(spans: list[Span]) -> list[tuple[Span, Span]]:
    """위치순 정렬된 AI 결과에서 서로 겹치는 쌍을 모두 돌려준다. 맞닿음(앞 end == 뒤 start)은 겹침이 아니다."""
    pairs: list[tuple[Span, Span]] = []
    for i, a in enumerate(spans):
        for b in spans[i + 1 :]:
            if b.start_idx >= a.end_idx:
                break
            pairs.append((a, b))
    return pairs


def merge_overlaps(spans: list[Span], text: str) -> list[Span]:
    """위치순 정렬된 목록에서 서로 겹치는 구간들을 하나의 연속 구간(합집합)으로 합친다.

    맞닿음은 합치지 않는다. 연쇄로 겹치면 한 구간이 된다. 합친 구간의 error_text 는 원문에서 다시 채운다.
    겹치는 구간들의 합집합은 구성 구간이 덮는 위치의 합과 정확히 같아 새 위치를 더하지 않으므로, 침범이 없는
    결과를 합쳐도 새 침범은 생기지 않는다(구성 구간이 침범했다면 이미 502 로 실패했다).
    """
    merged: list[Span] = []
    for span in spans:
        if merged and span.start_idx < merged[-1].end_idx:
            last = merged[-1]
            end = max(last.end_idx, span.end_idx)
            merged[-1] = Span(start_idx=last.start_idx, end_idx=end, error_text=text[last.start_idx : end])
        else:
            merged.append(span)
    return merged
