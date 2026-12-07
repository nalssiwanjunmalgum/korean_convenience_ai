"""후처리 구간(P1~P4) 추가 시나리오. 기본 경로는 test_ease_reviews.py 에 있다.

시나리오 인덱스: tests/SCENARIOS.md
"""

from __future__ import annotations

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.conftest import HEADERS, FakeLLM, assert_error

URL = "/api/v1/ease/reviews"
INVALID = ("INVALID_AI_RESPONSE", "AI 응답이 검토 결과 규격을 충족하지 않습니다.")
PAREN_502 = ("PARENTHESIS_SPAN_DETECTED", "AI 응답에 괄호 안 구간이 탐지 결과로 포함되었습니다.")
PROTECTED_502 = ("PROTECTED_SPAN_DETECTED", "AI 응답에 보호 구간이 탐지 결과로 포함되었습니다.")
TEXT = "주민에게 리플릿을 배포하고 정보무늬(QR 코드)로 안내합니다. 전담반이 운영합니다."  # len 46
PAREN_START, PAREN_END = TEXT.find("("), TEXT.find(")") + 1  # 19, 26


def post(client: TestClient, text: str = TEXT, **body: Any) -> Any:
    return client.post(URL, json={"text": text, **body}, headers=HEADERS)


def feedback_of(fake_llm: FakeLLM, call: int) -> str:
    payload = json.loads(fake_llm.calls[call][1])
    return str(payload.get("validation_feedback", ""))


# ---------------- P1 파싱 ----------------


@pytest.mark.parametrize(
    "content",
    [
        '```\n{"errors": []}\n```',  # 언어 표기 없는 펜스
        '\n\n  {"errors": []}  \n',  # 앞뒤 공백·줄바꿈
        '{"errors": [], "note": "설명"}',  # 최상위 추가 키 무시
    ],
)
def test_p1_tolerated_wrappers(client: TestClient, fake_llm: FakeLLM, content: str) -> None:
    fake_llm.content = content
    resp = post(client)
    assert resp.status_code == 200 and resp.json()["errors"] == []


@pytest.mark.parametrize(
    "content",
    [
        '다음은 결과입니다.\n```json\n{"errors": []}\n```',  # 설명 문장 섞임 → 엄격 거부 (Q10-1)
        '{"errors": null}',
        '{"Errors": []}',
        '{"errors": [{"start_idx": 5.0, "end_idx": 8}]}',  # float
        '{"errors": [{"start_idx": 5, "end_idx": 1000000000000}]}',  # 범위 밖 큰 정수
    ],
)
def test_p1_rejected_shapes(client: TestClient, fake_llm: FakeLLM, content: str) -> None:
    fake_llm.content = content
    assert_error(post(client), 502, *INVALID)


def test_p1_many_items_are_handled(client: TestClient, fake_llm: FakeLLM) -> None:
    text = "가" * 1000
    fake_llm.respond_with([{"start_idx": i, "end_idx": i + 1} for i in range(500)])
    resp = post(client, text=text)
    assert resp.status_code == 200 and len(resp.json()["errors"]) == 500


# ---------------- P2 인덱스·공백 다듬기 ----------------


def test_p2_end_at_text_length(client: TestClient, fake_llm: FakeLLM) -> None:
    fake_llm.respond_with([{"start_idx": 40, "end_idx": 46}])
    assert post(client).json()["errors"] == [{"start_idx": 40, "end_idx": 46, "error_text": "운영합니다."}]


@pytest.mark.parametrize(
    "text,span,expected",
    [
        ("앞\n리플릿\n뒤", (1, 6), (2, 5)),  # 줄바꿈 양끝
        ("앞　리플릿　뒤", (1, 6), (2, 5)),  # 전각 공백 양끝 (Q10-2: 다듬음)
        ("앞 라이브 커머스 뒤", (1, 9), (2, 9)),  # 안쪽 공백은 유지
    ],
)
def test_p2_edge_whitespace_trimmed_inner_kept(
    client: TestClient, fake_llm: FakeLLM, text: str, span: tuple[int, int], expected: tuple[int, int]
) -> None:
    fake_llm.respond_with([{"start_idx": span[0], "end_idx": span[1]}])
    e = post(client, text=text).json()["errors"][0]
    assert (e["start_idx"], e["end_idx"]) == expected and e["error_text"] == text[expected[0] : expected[1]]


def test_p2_trailing_punctuation_is_not_touched(client: TestClient, fake_llm: FakeLLM) -> None:
    """Q10-3: 문장 부호·기호는 서버가 손대지 않는다(프롬프트 규칙). K-스타트업의 '-' 같은 기호 보호."""
    text = "리플릿. 그리고 K-스타트업"
    fake_llm.respond_with([{"start_idx": 0, "end_idx": 4}, {"start_idx": 9, "end_idx": 15}])
    assert [e["error_text"] for e in post(client, text=text).json()["errors"]] == ["리플릿.", "K-스타트업"]


# ---------------- P3 괄호·보호 구간 침범 (D19, 2026-12-07: 재검토 후 남으면 502) ----------------


def test_p3_word_adjacent_before_parenthesis_is_allowed(client: TestClient, fake_llm: FakeLLM) -> None:
    fake_llm.respond_with([{"start_idx": 15, "end_idx": PAREN_START}])  # 정보무늬
    assert post(client).json()["errors"][0]["error_text"] == "정보무늬"


@pytest.mark.parametrize(
    "span",
    [
        (15, PAREN_END + 1),  # 괄호를 완전히 포함: 정보무늬(QR 코드)로
        (PAREN_START, PAREN_START + 1),  # 괄호 문자 하나만
        (PAREN_END - 1, PAREN_END + 1),  # 닫는 괄호 걸침
    ],
)
def test_p3_overlapping_parenthesis_variants_are_502(
    client: TestClient, fake_llm: FakeLLM, span: tuple[int, int]
) -> None:
    fake_llm.respond_with([{"start_idx": span[0], "end_idx": span[1]}])  # 매 시도 같은 침범
    assert_error(post(client), 502, *PAREN_502)
    assert len(fake_llm.calls) == 3
    fb = feedback_of(fake_llm, 1)
    assert "침범한 구간:" in fb and f"[{span[0]},{span[1]})" in fb


def test_p3_second_parenthesis_group_also_checked(client: TestClient, fake_llm: FakeLLM) -> None:
    text = "가(나) 다 (라) 마"
    second = text.rfind("(")
    fake_llm.respond_with([{"start_idx": second + 1, "end_idx": second + 2}])  # 라
    assert_error(post(client, text=text), 502, *PAREN_502)


def test_p3_invasion_is_retried_and_corrected_result_is_returned(client: TestClient, fake_llm: FakeLLM) -> None:
    """1차 응답에 침범(QR)과 정상(리플릿)이 섞임 → 피드백 재검토 → 2차에 침범이 빠지면 200."""
    fake_llm.queue = [
        json.dumps(
            {"errors": [{"start_idx": 5, "end_idx": 8}, {"start_idx": PAREN_START + 1, "end_idx": PAREN_START + 3}]}
        ),
        json.dumps({"errors": [{"start_idx": 5, "end_idx": 8}]}),
    ]
    resp = post(client)
    assert resp.status_code == 200 and len(fake_llm.calls) == 2
    assert resp.json() == {"text": TEXT, "errors": [{"start_idx": 5, "end_idx": 8, "error_text": "리플릿"}]}
    assert "validation_feedback" not in json.loads(fake_llm.calls[0][1])
    assert f"[{PAREN_START + 1},{PAREN_START + 3})" in feedback_of(fake_llm, 1)


def test_p3_invasion_feedback_lists_at_most_ten_spans(client: TestClient, fake_llm: FakeLLM) -> None:
    text = "(" + "가" * 28 + ")"
    many = [{"start_idx": i, "end_idx": i + 1} for i in range(1, 13)]  # 괄호 안 12건 모두 침범
    fake_llm.queue = [json.dumps({"errors": many}), '{"errors": []}']
    resp = post(client, text=text)
    assert resp.status_code == 200 and resp.json()["errors"] == []
    fb = feedback_of(fake_llm, 1)
    assert fb.count("[") == 10 and "외 2건" in fb


def test_p3_invasion_retry_uses_same_reasoning_effort(client: TestClient, fake_llm: FakeLLM) -> None:
    fake_llm.queue = [
        json.dumps({"errors": [{"start_idx": PAREN_START + 1, "end_idx": PAREN_START + 3}]}),
        '{"errors": []}',
    ]
    post(client, reasoning_effort="high")
    assert fake_llm.reasoning_efforts == ["high", "high"]


def test_p3_span_invading_both_parenthesis_and_protected_reports_parenthesis_code(
    client: TestClient, fake_llm: FakeLLM
) -> None:
    """한 구간이 괄호와 사용자 보호 구간을 모두 침범하면 명세 원문 코드(괄호 침범)로 보고한다."""
    text = "리플릿 (QR) 바우처"
    start = text.index("QR")
    fake_llm.respond_with([{"start_idx": start, "end_idx": start + 2}, {"start_idx": 0, "end_idx": 3}])
    resp = post(client, text=text, protected_spans=[{"start_idx": start, "end_idx": start + 2, "error_text": "QR"}])
    assert_error(resp, 502, *PAREN_502)
    assert len(fake_llm.calls) == 3


def test_p3_first_invading_item_in_position_order_decides_the_code(client: TestClient, fake_llm: FakeLLM) -> None:
    """모델이 괄호 침범(QR)을 먼저 보고해도 위치순 첫 침범은 사용자 보호 구간(전담반)이므로 PROTECTED 코드다."""
    text = "전담반 리플릿 (QR)"
    fake_llm.respond_with(
        [
            {"start_idx": 9, "end_idx": 11},
            {"start_idx": 4, "end_idx": 7},
            {"start_idx": 0, "end_idx": 4},
            {"start_idx": 0, "end_idx": 3},
            {"start_idx": 9, "end_idx": 11},
            {"start_idx": 4, "end_idx": 7},
        ]
    )
    resp = post(client, text=text, protected_spans=[{"start_idx": 0, "end_idx": 3, "error_text": "전담반"}])
    assert_error(resp, 502, *PROTECTED_502)


@pytest.mark.parametrize("invalid", [{"start_idx": -1, "end_idx": 2}, {"start_idx": 0, "end_idx": 999}])
def test_p3_invalid_coordinates_fail_as_format_error_before_invasion_check(
    client: TestClient, fake_llm: FakeLLM, invalid: dict[str, int]
) -> None:
    fake_llm.respond_with(
        [{"start_idx": 5, "end_idx": 8}, {"start_idx": PAREN_START + 1, "end_idx": PAREN_START + 3}, invalid]
    )
    assert_error(post(client), 502, *INVALID)


def test_p3_outer_whitespace_is_trimmed_before_invasion_check(client: TestClient, fake_llm: FakeLLM) -> None:
    """[0,4)='리플릿 ' 는 다듬으면 [0,3) 이라 [3,7) 보호 구간과 맞닿기만 한다."""
    text = "리플릿 전담반"
    fake_llm.respond_with([{"start_idx": 0, "end_idx": 4}])
    resp = post(client, text=text, protected_spans=[{"start_idx": 3, "end_idx": 7, "error_text": " 전담반"}])
    assert resp.status_code == 200 and len(fake_llm.calls) == 1
    assert resp.json() == {"text": text, "errors": [{"start_idx": 0, "end_idx": 3, "error_text": "리플릿"}]}


# ---------------- P4 정렬·중복·응답 조립 ----------------


def test_p4_duplicates_after_trimming_collapse(client: TestClient, fake_llm: FakeLLM) -> None:
    text = "주민에게 리플릿을 배포"
    fake_llm.respond_with([{"start_idx": 4, "end_idx": 9}, {"start_idx": 5, "end_idx": 9}])  # " 리플릿을" / "리플릿을"
    assert post(client, text=text).json()["errors"] == [{"start_idx": 5, "end_idx": 9, "error_text": "리플릿을"}]


# Q10-4 / Q12-4 (2026-12-04 확정): AI 결과끼리 겹치면 프롬프트 규칙 위반으로 보고 D16 재검토를 탄다.
# 재검토를 다 써도 겹치면 502 대신 겹친 구간들을 하나의 연속 구간으로 합친다(합집합).
OVERLAP_TEXT = "라이브 커머스 방송"  # [0,7)=라이브 커머스, [4,10)=커머스 방송
OVERLAPPING = [{"start_idx": 0, "end_idx": 7}, {"start_idx": 4, "end_idx": 10}]


def test_p4_overlapping_ai_results_are_retried_with_feedback(client: TestClient, fake_llm: FakeLLM) -> None:
    fake_llm.queue = [json.dumps({"errors": OVERLAPPING}), json.dumps({"errors": [{"start_idx": 0, "end_idx": 7}]})]
    resp = post(client, text=OVERLAP_TEXT)
    assert resp.status_code == 200
    assert [e["error_text"] for e in resp.json()["errors"]] == ["라이브 커머스"]
    assert len(fake_llm.calls) == 2
    assert "validation_feedback" not in json.loads(fake_llm.calls[0][1])
    fb = feedback_of(fake_llm, 1)
    assert "겹친 구간:" in fb and "[0,7)·[4,10)" in fb and "침범한 구간:" not in fb


def test_p4_unresolved_overlap_is_merged_instead_of_502(client: TestClient, fake_llm: FakeLLM) -> None:
    fake_llm.respond_with(OVERLAPPING)  # 매 시도 같은 겹침
    resp = post(client, text=OVERLAP_TEXT)
    assert resp.status_code == 200 and len(fake_llm.calls) == 3
    assert resp.json() == {
        "text": OVERLAP_TEXT,
        "errors": [{"start_idx": 0, "end_idx": 10, "error_text": "라이브 커머스 방송"}],
    }


def test_p4_unresolved_overlap_chain_is_merged_into_one_span(client: TestClient, fake_llm: FakeLLM) -> None:
    """[0,7) [4,10) [8,13): 연쇄로 겹치므로 [0,13) 한 구간이 된다. error_text 는 원문에서 다시 채운다."""
    text = "라이브 커머스 방송 안내"
    fake_llm.respond_with(OVERLAPPING + [{"start_idx": 8, "end_idx": 13}])
    errors = post(client, text=text).json()["errors"]
    assert errors == [{"start_idx": 0, "end_idx": 13, "error_text": "라이브 커머스 방송 안내"}]


def test_p4_unresolved_overlap_merges_each_group_separately(client: TestClient, fake_llm: FakeLLM) -> None:
    """겹치는 무리가 둘이면 각각 합치고, 무리 사이의 간격은 유지한다."""
    text = "가나다라마바사"
    fake_llm.respond_with(
        [
            {"start_idx": 0, "end_idx": 2},
            {"start_idx": 1, "end_idx": 3},
            {"start_idx": 4, "end_idx": 6},
            {"start_idx": 5, "end_idx": 7},
        ]
    )
    errors = post(client, text=text).json()["errors"]
    assert [(e["start_idx"], e["end_idx"], e["error_text"]) for e in errors] == [(0, 3, "가나다"), (4, 7, "마바사")]


def test_p4_touching_ai_results_are_not_overlap(client: TestClient, fake_llm: FakeLLM) -> None:
    text = "리플릿바우처"
    fake_llm.respond_with([{"start_idx": 0, "end_idx": 3}, {"start_idx": 3, "end_idx": 6}])
    resp = post(client, text=text)
    assert len(fake_llm.calls) == 1
    assert [e["error_text"] for e in resp.json()["errors"]] == ["리플릿", "바우처"]


def test_p4_identical_duplicates_are_collapsed_without_retry(client: TestClient, fake_llm: FakeLLM) -> None:
    fake_llm.respond_with([{"start_idx": 0, "end_idx": 7}, {"start_idx": 0, "end_idx": 7}])
    resp = post(client, text=OVERLAP_TEXT)
    assert len(fake_llm.calls) == 1
    assert [e["error_text"] for e in resp.json()["errors"]] == ["라이브 커머스"]


def test_p4_overlap_check_runs_after_edge_trimming(client: TestClient, fake_llm: FakeLLM) -> None:
    """[0,4)='라이브 ' 는 [0,3) 으로, [3,7)=' 커머스' 는 [4,7) 로 다듬어지므로 겹치지 않는다."""
    fake_llm.respond_with([{"start_idx": 0, "end_idx": 4}, {"start_idx": 3, "end_idx": 7}])
    resp = post(client, text=OVERLAP_TEXT)
    assert len(fake_llm.calls) == 1
    assert [(e["start_idx"], e["end_idx"]) for e in resp.json()["errors"]] == [(0, 3), (4, 7)]


def test_p4_invading_result_is_502_even_when_it_contains_a_valid_result(client: TestClient, fake_llm: FakeLLM) -> None:
    """침범 결과 [0,8) 이 정상 결과 [5,8) 을 포함해도(겹침) 침범이 남으면 합치기 대상이 아니라 502 다."""
    text = "전담반과 리플릿"
    fake_llm.respond_with([{"start_idx": 0, "end_idx": 8}, {"start_idx": 5, "end_idx": 8}])
    resp = post(client, text=text, protected_spans=[{"start_idx": 0, "end_idx": 3, "error_text": "전담반"}])
    assert_error(resp, 502, *PROTECTED_502)
    assert len(fake_llm.calls) == 3


def test_p4_unresolved_overlap_nested_and_touching_mix(client: TestClient, fake_llm: FakeLLM) -> None:
    """[0,3) [3,6) [5,8) [6,7): 맞닿은 [0,3) 은 따로, [3,6)+[5,8) 과 그 안에 포함된 [6,7) 은 [3,8) 하나로."""
    text = "가나다라마바사아"
    fake_llm.respond_with(
        [
            {"start_idx": 0, "end_idx": 3},
            {"start_idx": 3, "end_idx": 6},
            {"start_idx": 5, "end_idx": 8},
            {"start_idx": 6, "end_idx": 7},
        ]
    )
    errors = post(client, text=text).json()["errors"]
    assert [(e["start_idx"], e["end_idx"], e["error_text"]) for e in errors] == [(0, 3, "가나다"), (3, 8, "라마바사아")]


def test_p4_same_start_overlap_merges_to_longer_span(client: TestClient, fake_llm: FakeLLM) -> None:
    """시작이 같으면 합집합은 긴 구간과 같다."""
    fake_llm.respond_with([{"start_idx": 0, "end_idx": 7}, {"start_idx": 0, "end_idx": 3}])
    resp = post(client, text=OVERLAP_TEXT)
    assert len(fake_llm.calls) == 3
    assert [(e["start_idx"], e["end_idx"]) for e in resp.json()["errors"]] == [(0, 7)]


def test_p4_format_error_and_overlap_share_retry_budget(client: TestClient, fake_llm: FakeLLM) -> None:
    """형식 오류 1회 + 겹침 1회 뒤 세 번째 응답이 정상이면 200. 두 종류가 같은 재검토 횟수를 쓴다."""
    fake_llm.queue = [
        "not json",
        json.dumps({"errors": OVERLAPPING}),
        json.dumps({"errors": [{"start_idx": 0, "end_idx": 7}]}),
    ]
    resp = post(client, text=OVERLAP_TEXT)
    assert resp.status_code == 200 and len(fake_llm.calls) == 3
    assert "유효한 JSON 객체" in feedback_of(fake_llm, 1) and "겹친 구간:" in feedback_of(fake_llm, 2)
    assert [e["error_text"] for e in resp.json()["errors"]] == ["라이브 커머스"]


def test_p4_invasion_and_overlap_share_one_feedback_then_502(client: TestClient, fake_llm: FakeLLM) -> None:
    """침범(전담반)과 겹침(라이브 커머스 / 커머스 방송)이 함께 있으면 한 피드백에 둘 다 적고, 소진 후엔 침범 502."""
    text = "전담반과 라이브 커머스 방송"  # 전담반 [0,3) 보호, 라이브 커머스 [5,12), 커머스 방송 [9,15)
    fake_llm.respond_with(
        [{"start_idx": 0, "end_idx": 3}, {"start_idx": 5, "end_idx": 12}, {"start_idx": 9, "end_idx": 15}]
    )
    resp = post(client, text=text, protected_spans=[{"start_idx": 0, "end_idx": 3, "error_text": "전담반"}])
    assert_error(resp, 502, *PROTECTED_502)
    assert len(fake_llm.calls) == 3
    fb = feedback_of(fake_llm, 1)
    assert "침범한 구간: [0,3)" in fb and "겹친 구간: [5,12)·[9,15)" in fb


def test_p4_format_error_then_invasion_share_retry_budget(client: TestClient, fake_llm: FakeLLM) -> None:
    """형식 오류 1회 + 침범 2회 → 3회 소진 후 침범 502 (형식 오류 502 가 아님)."""
    fake_llm.queue = ["not json"]
    fake_llm.respond_with([{"start_idx": PAREN_START + 1, "end_idx": PAREN_START + 3}])
    assert_error(post(client), 502, *PAREN_502)
    assert len(fake_llm.calls) == 3


def test_p4_overlap_feedback_lists_at_most_ten_pairs(client: TestClient, fake_llm: FakeLLM) -> None:
    text = "가" * 30
    many = [{"start_idx": 0, "end_idx": 30}] + [{"start_idx": i, "end_idx": i + 1} for i in range(12)]  # 12쌍
    fake_llm.queue = [json.dumps({"errors": many}), '{"errors": []}']
    post(client, text=text)
    fb = feedback_of(fake_llm, 1)
    assert fb.count("[") == 20 and "외 2쌍" in fb


def test_p4_overlap_feedback_uses_same_reasoning_effort(client: TestClient, fake_llm: FakeLLM) -> None:
    fake_llm.queue = [json.dumps({"errors": OVERLAPPING}), '{"errors": []}']
    post(client, text=OVERLAP_TEXT, reasoning_effort="high")
    assert fake_llm.reasoning_efforts == ["high", "high"]


def test_p4_response_text_is_byte_identical(client: TestClient) -> None:
    text = "첫 줄\n둘째　줄  끝 "
    assert post(client, text=text).json()["text"] == text


def test_p4_response_has_text_and_errors_only_and_items_have_three_fields(
    client: TestClient, fake_llm: FakeLLM
) -> None:
    fake_llm.respond_with([{"start_idx": 5, "end_idx": 8, "extra": 1}])
    body = post(client).json()
    assert set(body) == {"text", "errors"}  # [표 8] 원형. overlapping_errors 는 D19 로 제거
    assert all(set(e) == {"start_idx", "end_idx", "error_text"} for e in body["errors"])
    assert all(TEXT[e["start_idx"] : e["end_idx"]] == e["error_text"] for e in body["errors"])
