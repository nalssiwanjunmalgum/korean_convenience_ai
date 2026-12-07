from __future__ import annotations

from typing import Any

import pytest

from app.errors import ApiError, ErrorCode
from app.schemas.common import Span
from app.services.spans import overlaps, parenthesis_spans, validate_parentheses, validate_protected_spans


def test_parenthesis_spans_basic() -> None:
    text = "정보무늬(QR 코드)로 접속"
    assert parenthesis_spans(text) == [(4, 11)]
    assert text[4:11] == "(QR 코드)"


def test_parenthesis_spans_nested_outermost_pair() -> None:
    assert parenthesis_spans("a(b(c)d)e") == [(1, 8)]
    assert parenthesis_spans("사업(가칭 (안)) 추진") == [(2, 10)]
    assert parenthesis_spans("no parens") == []


@pytest.mark.parametrize("text", ["괄호 (짝 맞음) 과 （전각） 모두", "중첩(가(나)다)", "없음"])
def test_validate_parentheses_ok(text: str) -> None:
    validate_parentheses(text)


@pytest.mark.parametrize("text", ["행사(12월 ~ 참여", "a)b(c)", "반각(전각）섞임", "（열림", "닫힘）"])
def test_validate_parentheses_mismatch_is_invalid_request(text: str) -> None:
    with pytest.raises(ApiError) as exc:
        validate_parentheses(text)
    assert exc.value.code == ErrorCode.INVALID_REQUEST
    assert exc.value.details is None


def test_parenthesis_spans_fullwidth_and_mixed() -> None:
    text = "가（나）다(라)마"
    assert parenthesis_spans(text) == [(1, 4), (5, 8)]


def test_overlaps_half_open() -> None:
    assert overlaps((0, 3), (2, 5))
    assert not overlaps((0, 3), (3, 5))
    assert overlaps((2, 3), (0, 10))


# --- validate_protected_spans (D20, 2026-12-07): 전체 검사 후 항목별 details ---


def _d(index: int, s: Span, error: str, reason: str, with_index: int | None = None) -> dict[str, Any]:
    d: dict[str, Any] = {
        "index": index,
        "start_idx": s.start_idx,
        "end_idx": s.end_idx,
        "error_text": s.error_text,
        "error": error,
        "reason": reason,
    }
    if with_index is not None:
        d["with_index"] = with_index
    return d


def test_validate_protected_spans_ok() -> None:
    validate_protected_spans("가나다라", [Span(start_idx=1, end_idx=3, error_text="나다")])
    validate_protected_spans("가나다라", [])


@pytest.mark.parametrize("start,end", [(3, 3), (2, 1), (0, 5), (4, 5)])
def test_validate_protected_spans_range(start: int, end: int) -> None:
    s = Span(start_idx=start, end_idx=end, error_text="x")
    with pytest.raises(ApiError) as exc:
        validate_protected_spans("가나다라", [s])
    assert exc.value.code == ErrorCode.INVALID_ERROR_RANGE
    assert exc.value.details == [_d(0, s, "INVALID_ERROR_RANGE", "out_of_range")]


def test_validate_protected_spans_mismatch() -> None:
    s = Span(start_idx=1, end_idx=3, error_text="다라")
    with pytest.raises(ApiError) as exc:
        validate_protected_spans("가나다라", [s])
    assert exc.value.code == ErrorCode.ERROR_TEXT_MISMATCH
    assert exc.value.details == [_d(0, s, "ERROR_TEXT_MISMATCH", "text_mismatch")]


def test_validate_protected_spans_collects_every_bad_item_and_first_decides_code() -> None:
    ok = Span(start_idx=0, end_idx=1, error_text="가")
    bad_text = Span(start_idx=1, end_idx=2, error_text="x")
    bad_range = Span(start_idx=2, end_idx=9, error_text="다")
    with pytest.raises(ApiError) as exc:
        validate_protected_spans("가나다라", [ok, bad_text, bad_range])
    assert exc.value.code == ErrorCode.ERROR_TEXT_MISMATCH  # index 1 이 가장 앞선 잘못된 항목
    assert exc.value.details == [
        _d(1, bad_text, "ERROR_TEXT_MISMATCH", "text_mismatch"),
        _d(2, bad_range, "INVALID_ERROR_RANGE", "out_of_range"),
    ]


def test_validate_protected_spans_overlap_and_duplicate_report_both_sides() -> None:
    a = Span(start_idx=1, end_idx=3, error_text="나다")
    b = Span(start_idx=2, end_idx=4, error_text="다라")
    with pytest.raises(ApiError) as exc:
        validate_protected_spans("가나다라", [b, a])  # 목록 순서와 위치 순서가 다름
    assert exc.value.code == ErrorCode.INVALID_ERROR_RANGE
    assert exc.value.details == [
        _d(0, b, "INVALID_ERROR_RANGE", "overlapping", with_index=1),
        _d(1, a, "INVALID_ERROR_RANGE", "overlapping", with_index=0),
    ]
    with pytest.raises(ApiError) as exc:
        validate_protected_spans("가나다라", [a, a])
    assert exc.value.details == [
        _d(0, a, "INVALID_ERROR_RANGE", "duplicate", with_index=1),
        _d(1, a, "INVALID_ERROR_RANGE", "duplicate", with_index=0),
    ]


def test_validate_protected_spans_chain_overlap_reports_every_pair() -> None:
    """[0,4) 는 [1,2), [2,3) 둘 다와 겹친다. 인접 쌍만 보면 [2,3) 을 놓치므로 모든 쌍을 본다."""
    wide = Span(start_idx=0, end_idx=4, error_text="가나다라")
    p1 = Span(start_idx=1, end_idx=2, error_text="나")
    p2 = Span(start_idx=2, end_idx=3, error_text="다")
    with pytest.raises(ApiError) as exc:
        validate_protected_spans("가나다라", [wide, p1, p2])
    assert [(d["index"], d["with_index"]) for d in exc.value.details or []] == [(0, 1), (0, 2), (1, 0), (2, 0)]


def test_validate_protected_spans_touching_is_not_overlap_and_bad_items_skip_overlap_check() -> None:
    validate_protected_spans(
        "가나다라", [Span(start_idx=0, end_idx=2, error_text="가나"), Span(start_idx=2, end_idx=4, error_text="다라")]
    )
    out = Span(start_idx=0, end_idx=99, error_text="가")
    ok = Span(start_idx=1, end_idx=3, error_text="나다")
    with pytest.raises(ApiError) as exc:
        validate_protected_spans("가나다라", [out, ok])
    assert exc.value.details == [_d(0, out, "INVALID_ERROR_RANGE", "out_of_range")]  # [0,99) 는 겹침 검사에서 제외


def test_offset_guide_modes() -> None:
    from app.llm.prompts.ease import build_offset_guide

    text = "가나다 라마바사아자차카타"
    assert build_offset_guide(text, "none") is None
    assert build_offset_guide(text) == [[0, "가나다"], [4, "라마바사아자차카"], [12, "타"]]  # 기본 chunks, 8자 단위
    assert build_offset_guide("x" * 20, "chunks") == [[0, "x" * 8], [8, "x" * 8], [16, "xxxx"]]
    assert build_offset_guide(text, "tokens") == [
        {"start_idx": 0, "end_idx": 3, "token": "가나다"},
        {"start_idx": 4, "end_idx": 13, "token": "라마바사아자차카타"},
    ]
    assert build_offset_guide(text, "ruler") == ["0:가나다 라마바사아자", "10:차카타"]
