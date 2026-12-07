"""구간(start_idx, end_idx, error_text) 검증과 괄호 구간 계산. 모든 인덱스는 코드 포인트 기준."""

from __future__ import annotations

from app.errors import ApiError, ErrorCode, ErrorDetail
from app.schemas.common import Span

Range = tuple[int, int]


def overlaps(a: Range, b: Range) -> bool:
    """반개구간 [start, end) 두 개가 한 글자라도 공유하면 True."""
    return a[0] < b[1] and b[0] < a[1]


def validate_protected_spans(text: str, spans: list[Span]) -> None:
    """호출 시스템이 보낸 보호 구간을 끝까지 검사하고 잘못된 항목을 모두 모아 400 으로 거부한다(D20, 2026-12-07).

    항목별 검사: 범위 오류(INVALID_ERROR_RANGE) → 원문 불일치(ERROR_TEXT_MISMATCH, 범위 오류 항목은 건너뜀)
    → 범위·문구가 맞는 항목끼리 겹침·중복(INVALID_ERROR_RANGE, Q9). 맞닿음(end == 다음 start)은 겹침이 아니다.
    서버가 병합하는 괄호 구간은 검사 대상이 아니다.

    응답 `details` 에는 항목마다 index(배열 위치), start_idx, end_idx, error_text, error(오류 구분), reason 을 넣고
    겹침·중복은 두 항목 모두 기록하면서 with_index 로 상대 항목을 가리킨다. 최상위 오류 구분은 index 가 가장
    앞선 항목의 것이다.
    """
    n = len(text)
    details: list[ErrorDetail] = []
    valid: list[tuple[int, Span]] = []
    for i, s in enumerate(spans):
        if not (0 <= s.start_idx < s.end_idx <= n):
            details.append(_detail(i, s, ErrorCode.INVALID_ERROR_RANGE, "out_of_range"))
        elif text[s.start_idx : s.end_idx] != s.error_text:
            details.append(_detail(i, s, ErrorCode.ERROR_TEXT_MISMATCH, "text_mismatch"))
        else:
            valid.append((i, s))

    ordered = sorted(valid, key=lambda item: (item[1].start_idx, item[1].end_idx, item[0]))
    for k, (i, a) in enumerate(ordered):
        for j, b in ordered[k + 1 :]:
            if b.start_idx >= a.end_idx:
                break
            reason = "duplicate" if (a.start_idx, a.end_idx) == (b.start_idx, b.end_idx) else "overlapping"
            details.append(_detail(i, a, ErrorCode.INVALID_ERROR_RANGE, reason, with_index=j))
            details.append(_detail(j, b, ErrorCode.INVALID_ERROR_RANGE, reason, with_index=i))

    if not details:
        return
    details.sort(key=lambda d: (d["index"], d.get("with_index", -1)))
    summary = "; ".join(
        f"#{d['index']} {d['reason']} [{d['start_idx']}:{d['end_idx']}]"
        + (f" with #{d['with_index']}" if "with_index" in d else "")
        for d in details
    )
    raise ApiError(ErrorCode(details[0]["error"]), detail=f"len={n} {summary}", details=details)


def _detail(index: int, s: Span, code: ErrorCode, reason: str, with_index: int | None = None) -> ErrorDetail:
    d: ErrorDetail = {
        "index": index,
        "start_idx": s.start_idx,
        "end_idx": s.end_idx,
        "error_text": s.error_text,
        "error": code.value,
        "reason": reason,
    }
    if with_index is not None:
        d["with_index"] = with_index
    return d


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
