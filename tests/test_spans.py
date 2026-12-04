from __future__ import annotations

import pytest

from app.errors import ApiError, ErrorCode
from app.schemas.common import Span
from app.services.spans import overlaps, parenthesis_spans, validate_input_spans, validate_parentheses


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


def test_parenthesis_spans_fullwidth_and_mixed() -> None:
    text = "가（나）다(라)마"
    assert parenthesis_spans(text) == [(1, 4), (5, 8)]


def test_overlaps_half_open() -> None:
    assert overlaps((0, 3), (2, 5))
    assert not overlaps((0, 3), (3, 5))
    assert overlaps((2, 3), (0, 10))


def test_validate_input_spans_ok() -> None:
    validate_input_spans("가나다라", [Span(start_idx=1, end_idx=3, error_text="나다")])


@pytest.mark.parametrize("start,end", [(3, 3), (2, 1), (0, 5), (4, 5)])
def test_validate_input_spans_range(start: int, end: int) -> None:
    with pytest.raises(ApiError) as exc:
        validate_input_spans("가나다라", [Span(start_idx=start, end_idx=end, error_text="x")])
    assert exc.value.code == ErrorCode.INVALID_ERROR_RANGE


def test_validate_input_spans_mismatch() -> None:
    with pytest.raises(ApiError) as exc:
        validate_input_spans("가나다라", [Span(start_idx=1, end_idx=3, error_text="다라")])
    assert exc.value.code == ErrorCode.ERROR_TEXT_MISMATCH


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
