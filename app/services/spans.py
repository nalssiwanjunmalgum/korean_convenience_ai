"""구간(start_idx, end_idx, error_text) 검증과 괄호 구간 계산. 모든 인덱스는 코드 포인트 기준."""

from __future__ import annotations

from app.errors import ApiError, ErrorCode
from app.schemas.common import Span

Range = tuple[int, int]


def overlaps(a: Range, b: Range) -> bool:
    """반개구간 [start, end) 두 개가 한 글자라도 공유하면 True."""
    return a[0] < b[1] and b[0] < a[1]


def validate_input_spans(text: str, spans: list[Span]) -> None:
    """보호 구간 검증. 범위 오류 → 400 INVALID_ERROR_RANGE, 원문 불일치 → 400 ERROR_TEXT_MISMATCH."""
    n = len(text)
    for s in spans:
        if not (0 <= s.start_idx < s.end_idx <= n):
            raise ApiError(
                ErrorCode.INVALID_ERROR_RANGE,
                detail=f"span [{s.start_idx}:{s.end_idx}] out of range for len={n}",
            )
        if text[s.start_idx : s.end_idx] != s.error_text:
            raise ApiError(
                ErrorCode.ERROR_TEXT_MISMATCH,
                detail=f"span [{s.start_idx}:{s.end_idx}] text={text[s.start_idx : s.end_idx]!r}"
                f" error_text={s.error_text!r}",
            )


def validate_no_span_overlap(spans: list[Span]) -> None:
    """호출 시스템이 보낸 보호 구간끼리 겹치거나 중복이면 400 INVALID_ERROR_RANGE (Q9, 2026-12-02).

    서버가 병합한 괄호 구간은 대상이 아니다. 반개구간이라 끝과 시작이 맞닿는 것은 겹침이 아니다.
    """
    ordered = sorted(((s.start_idx, s.end_idx) for s in spans), key=lambda r: (r[0], r[1]))
    for prev, cur in zip(ordered, ordered[1:], strict=False):
        if cur[0] < prev[1]:
            kind = "duplicate" if cur == prev else "overlapping"
            raise ApiError(ErrorCode.INVALID_ERROR_RANGE, detail=f"{kind} protected spans {prev} and {cur}")


_PAREN_PAIRS: tuple[tuple[str, str], ...] = (("(", ")"), ("（", "）"))
_OPEN = {o: c for o, c in _PAREN_PAIRS}
_CLOSE = {c: o for o, c in _PAREN_PAIRS}


def validate_parentheses(text: str) -> None:
    """괄호 짝 검증(Q6 결정, 2026-12-02). 짝이 맞지 않으면 잘못된 입력으로 400 INVALID_REQUEST.

    - 닫히지 않은 여는 괄호, 짝 없는 닫는 괄호, 종류가 다른 짝(반각 "(" 와 전각 "）")을 모두 불일치로 본다.
    """
    stack: list[tuple[str, int]] = []
    for i, ch in enumerate(text):
        if ch in _OPEN:
            stack.append((ch, i))
        elif ch in _CLOSE:
            if not stack or stack[-1][0] != _CLOSE[ch]:
                raise ApiError(ErrorCode.INVALID_REQUEST, detail=f"unmatched closing parenthesis {ch!r} at {i}")
            stack.pop()
    if stack:
        ch, i = stack[-1]
        raise ApiError(ErrorCode.INVALID_REQUEST, detail=f"unclosed opening parenthesis {ch!r} at {i}")


def parenthesis_spans(text: str) -> list[Range]:
    """짝이 맞는 소괄호 구간(괄호 문자 포함) 목록. 반각 "( )"와 전각 "（ ）"를 모두 인식한다.

    Q6 결정(2026-12-02): 중첩은 괄호 깊이를 세서 가장 바깥 쌍 전체를 한 구간으로 잡는다.
    짝 불일치는 validate_parentheses 가 먼저 400 으로 거부하므로 여기서는 짝이 맞는다고 가정한다.
    """
    spans: list[Range] = []
    depth = 0
    start = -1
    for i, ch in enumerate(text):
        if ch in _OPEN:
            if depth == 0:
                start = i
            depth += 1
        elif ch in _CLOSE and depth > 0:
            depth -= 1
            if depth == 0:
                spans.append((start, i + 1))
    return spans
