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
TEXT = "주민에게 리플릿을 배포하고 정보무늬(QR 코드)로 안내합니다. 전담반이 운영합니다."  # len 46
PAREN_START, PAREN_END = TEXT.find("("), TEXT.find(")") + 1  # 19, 26


def post(client: TestClient, text: str = TEXT, **body: Any) -> Any:
    return client.post(URL, json={"text": text, **body}, headers=HEADERS)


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
        ("앞\u3000리플릿\u3000뒤", (1, 6), (2, 5)),  # 전각 공백 양끝 (Q10-2: 다듬음)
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


# ---------------- P3 괄호 겹침 ----------------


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
def test_p3_overlapping_parenthesis_variants(client: TestClient, fake_llm: FakeLLM, span: tuple[int, int]) -> None:
    fake_llm.respond_with([{"start_idx": span[0], "end_idx": span[1]}])
    resp = post(client)
    assert resp.status_code == 200
    assert resp.json()["errors"] == []
    assert resp.json()["overlapping_errors"] == [
        {
            "start_idx": span[0],
            "end_idx": span[1],
            "error_text": TEXT[span[0] : span[1]],
            "overlap_types": ["parenthesis"],
        }
    ]


def test_p3_second_parenthesis_group_also_checked(client: TestClient, fake_llm: FakeLLM) -> None:
    text = "가(나) 다 (라) 마"
    second = text.rfind("(")
    fake_llm.respond_with([{"start_idx": second + 1, "end_idx": second + 2}])  # 라
    resp = post(client, text=text)
    assert resp.status_code == 200
    assert resp.json()["errors"] == []
    assert resp.json()["overlapping_errors"][0]["error_text"] == "라"
    assert resp.json()["overlapping_errors"][0]["overlap_types"] == ["parenthesis"]


def test_p3_violation_in_later_item_preserves_valid_item(client: TestClient, fake_llm: FakeLLM) -> None:
    fake_llm.respond_with([{"start_idx": 5, "end_idx": 8}, {"start_idx": PAREN_START + 1, "end_idx": PAREN_START + 3}])
    resp = post(client)
    assert resp.status_code == 200
    assert resp.json()["errors"] == [{"start_idx": 5, "end_idx": 8, "error_text": "리플릿"}]
    assert resp.json()["overlapping_errors"] == [
        {
            "start_idx": PAREN_START + 1,
            "end_idx": PAREN_START + 3,
            "error_text": "QR",
            "overlap_types": ["parenthesis"],
        }
    ]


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
    first, second = (json.loads(u) for _, u in fake_llm.calls)
    assert "validation_feedback" not in first
    assert "겹치면 안 됩니다" in second["validation_feedback"]
    assert "[0,7)·[4,10)" in second["validation_feedback"]


def test_p4_unresolved_overlap_is_merged_instead_of_502(client: TestClient, fake_llm: FakeLLM) -> None:
    fake_llm.respond_with(OVERLAPPING)  # 매 시도 같은 겹침
    resp = post(client, text=OVERLAP_TEXT)
    assert resp.status_code == 200 and len(fake_llm.calls) == 3
    assert resp.json()["errors"] == [{"start_idx": 0, "end_idx": 10, "error_text": "라이브 커머스 방송"}]
    assert resp.json()["overlapping_errors"] == []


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


def test_p4_overlap_with_invading_result_is_not_retried(client: TestClient, fake_llm: FakeLLM) -> None:
    """침범 결과 [0,8) 이 정상 결과 [5,8) 을 포함해도 D14 대로 분리만 하고 재검토·삭제하지 않는다."""
    text = "전담반과 리플릿"
    fake_llm.respond_with([{"start_idx": 0, "end_idx": 8}, {"start_idx": 5, "end_idx": 8}])
    resp = post(client, text=text, protected_spans=[{"start_idx": 0, "end_idx": 3, "error_text": "전담반"}])
    assert len(fake_llm.calls) == 1
    assert [e["error_text"] for e in resp.json()["errors"]] == ["리플릿"]
    assert [e["error_text"] for e in resp.json()["overlapping_errors"]] == ["전담반과 리플릿"]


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
    feedbacks = [json.loads(u).get("validation_feedback", "") for _, u in fake_llm.calls]
    assert "유효한 JSON 객체" in feedbacks[1] and "겹치면 안 됩니다" in feedbacks[2]
    assert [e["error_text"] for e in resp.json()["errors"]] == ["라이브 커머스"]


def test_p4_unresolved_overlap_merge_keeps_overlapping_errors_intact(client: TestClient, fake_llm: FakeLLM) -> None:
    text = "전담반과 라이브 커머스 방송"  # 전담반 [0,3) 보호, 라이브 커머스 [5,12), 커머스 방송 [9,15)
    fake_llm.respond_with(
        [{"start_idx": 0, "end_idx": 3}, {"start_idx": 5, "end_idx": 12}, {"start_idx": 9, "end_idx": 15}]
    )
    resp = post(client, text=text, protected_spans=[{"start_idx": 0, "end_idx": 3, "error_text": "전담반"}])
    assert len(fake_llm.calls) == 3
    assert [e["error_text"] for e in resp.json()["errors"]] == ["라이브 커머스 방송"]
    assert [e["error_text"] for e in resp.json()["overlapping_errors"]] == ["전담반"]


def test_p4_overlap_feedback_lists_at_most_ten_pairs(client: TestClient, fake_llm: FakeLLM) -> None:
    text = "가" * 30
    many = [{"start_idx": 0, "end_idx": 30}] + [{"start_idx": i, "end_idx": i + 1} for i in range(12)]  # 12쌍
    fake_llm.queue = [json.dumps({"errors": many}), '{"errors": []}']
    post(client, text=text)
    fb = json.loads(fake_llm.calls[1][1])["validation_feedback"]
    assert fb.count("[") == 20 and "외 2쌍" in fb


def test_p4_overlap_feedback_uses_same_reasoning_effort(client: TestClient, fake_llm: FakeLLM) -> None:
    fake_llm.queue = [json.dumps({"errors": OVERLAPPING}), '{"errors": []}']
    post(client, text=OVERLAP_TEXT, reasoning_effort="high")
    assert fake_llm.reasoning_efforts == ["high", "high"]


def test_p4_response_text_is_byte_identical(client: TestClient) -> None:
    text = "첫 줄\n둘째\u3000줄  끝 "
    assert post(client, text=text).json()["text"] == text


def test_p4_error_items_have_exactly_three_fields(client: TestClient, fake_llm: FakeLLM) -> None:
    fake_llm.respond_with([{"start_idx": 5, "end_idx": 8, "extra": 1}])
    body = post(client).json()
    assert set(body) == {"text", "errors", "overlapping_errors"}
    assert all(set(e) == {"start_idx", "end_idx", "error_text"} for e in body["errors"])
    assert all(TEXT[e["start_idx"] : e["end_idx"]] == e["error_text"] for e in body["errors"])
    assert body["overlapping_errors"] == []


def test_same_span_overlapping_both_protection_types_has_both_reasons(client: TestClient, fake_llm: FakeLLM) -> None:
    text = "리플릿 (QR) 바우처"
    start = text.index("QR")
    fake_llm.respond_with([{"start_idx": start, "end_idx": start + 2}, {"start_idx": 0, "end_idx": 3}])
    resp = post(
        client,
        text=text,
        protected_spans=[{"start_idx": start, "end_idx": start + 2, "error_text": "QR"}],
    )
    assert resp.status_code == 200
    assert resp.json() == {
        "text": text,
        "errors": [{"start_idx": 0, "end_idx": 3, "error_text": "리플릿"}],
        "overlapping_errors": [
            {
                "start_idx": start,
                "end_idx": start + 2,
                "error_text": "QR",
                "overlap_types": ["parenthesis", "protected_span"],
            }
        ],
    }
    assert len(fake_llm.calls) == 1


def test_both_arrays_are_deduplicated_after_trimming_and_sorted(client: TestClient, fake_llm: FakeLLM) -> None:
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
    assert resp.status_code == 200
    assert resp.json() == {
        "text": text,
        "errors": [{"start_idx": 4, "end_idx": 7, "error_text": "리플릿"}],
        "overlapping_errors": [
            {"start_idx": 0, "end_idx": 3, "error_text": "전담반", "overlap_types": ["protected_span"]},
            {"start_idx": 9, "end_idx": 11, "error_text": "QR", "overlap_types": ["parenthesis"]},
        ],
    }


@pytest.mark.parametrize("invalid", [{"start_idx": -1, "end_idx": 2}, {"start_idx": 0, "end_idx": 999}])
def test_invalid_coordinates_still_fail_even_with_valid_or_protected_results(
    client: TestClient, fake_llm: FakeLLM, invalid: dict[str, int]
) -> None:
    fake_llm.respond_with(
        [{"start_idx": 5, "end_idx": 8}, {"start_idx": PAREN_START + 1, "end_idx": PAREN_START + 3}, invalid]
    )
    assert_error(post(client), 502, *INVALID)


def test_outer_whitespace_is_trimmed_before_overlap_classification(client: TestClient, fake_llm: FakeLLM) -> None:
    text = "리플릿 전담반"
    fake_llm.respond_with([{"start_idx": 0, "end_idx": 4}])
    resp = post(client, text=text, protected_spans=[{"start_idx": 3, "end_idx": 7, "error_text": " 전담반"}])
    assert resp.status_code == 200
    assert resp.json() == {
        "text": text,
        "errors": [{"start_idx": 0, "end_idx": 3, "error_text": "리플릿"}],
        "overlapping_errors": [],
    }
