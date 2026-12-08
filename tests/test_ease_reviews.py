"""POST /api/v1/ease/reviews 명세([표 7]~[표 9]) 검증. 예시 JSON 은 docs/api-spec/examples 를 그대로 쓴다."""

from __future__ import annotations

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.llm.base import LLMTimeoutError, LLMUnavailableError
from tests.conftest import HEADERS, FakeLLM, load_example

URL = "/api/v1/ease/reviews"


PAREN_502 = ("PARENTHESIS_SPAN_DETECTED", "AI 응답에 괄호 안 구간이 탐지 결과로 포함되었습니다.")
PROTECTED_502 = ("PROTECTED_SPAN_DETECTED", "AI 응답에 보호 구간이 탐지 결과로 포함되었습니다.")


def _assert_error(resp: Any, status: int, code: str, message: str, details: list[dict[str, Any]] | None = None) -> None:
    """D4 확정: 오류 본문은 code·error·message 세 필드. 헤더로는 구분을 보내지 않는다.

    보호 구간 입력 오류(D20, 2026-12-07)에만 항목별 `details` 가 덧붙고, 그 외 오류에는 키 자체가 없다.
    """
    assert resp.status_code == status
    expected: dict[str, Any] = {"code": status, "error": code, "message": message}
    if details is not None:
        expected["details"] = details
    assert resp.json() == expected
    assert "X-Error-Code" not in resp.headers


def _detail(index: int, span: dict[str, Any], error: str, reason: str, with_index: int | None = None) -> dict[str, Any]:
    d: dict[str, Any] = {
        "index": index,
        "start_idx": span["start_idx"],
        "end_idx": span["end_idx"],
        "error_text": span["error_text"],
        "error": error,
        "reason": reason,
    }
    if with_index is not None:
        d["with_index"] = with_index
    return d


# --- 정상 흐름 ---------------------------------------------------------------


def test_spec_example_round_trip(client: TestClient, fake_llm: FakeLLM) -> None:
    request = load_example("api2-ease-reviews.request.json")
    expected = load_example("api2-ease-reviews.response.json")
    fake_llm.respond_with([{"start_idx": 95, "end_idx": 98}])  # 프롬프트 규격: 인덱스만

    resp = client.post(URL, json=request, headers=HEADERS)

    assert resp.status_code == 200
    assert resp.json() == expected
    # LLM 사용자 메시지에 원문·보호 구간·offset_guide(chunks) 가 들어간다 (2026-12-04 작업자 조건)
    system_prompt, user_prompt = fake_llm.calls[0]
    assert system_prompt.startswith("공공문서를 읽는 일반 시민을 기준으로")
    assert "그 표현 바로 뒤에 붙은 조사까지 포함한다" in system_prompt
    payload = json.loads(user_prompt)
    text = str(request["text"])
    assert payload["text"] == text
    sent = payload["protected_spans"]
    # 사용자 보호 구간 4개가 그대로 앞에, 서버가 계산한 괄호 구간이 뒤에 병합되어 전달된다
    assert sent[:4] == request["protected_spans"]
    assert sent[4:] == [{"start_idx": 183, "end_idx": 190, "error_text": "(QR 코드)"}]
    assert all(text[p["start_idx"] : p["end_idx"]] == p["error_text"] for p in sent)
    assert "첫 음절과 끝 공백 확인" in system_prompt  # 73줄 확장판 고유 절
    assert set(payload) == {"text", "protected_spans", "offset_guide"}
    guide = payload["offset_guide"]  # 작업자 형식: [[시작, 1~8자 청크], …]
    assert all(
        isinstance(g, list) and len(g) == 2 and text[g[0] : g[0] + len(g[1])] == g[1] and 1 <= len(g[1]) <= 8
        for g in guide
    )
    assert "".join(g[1] for g in guide) == "".join(text.split())


def test_no_errors_returns_empty_list(client: TestClient) -> None:
    resp = client.post(URL, json={"text": "쉬운 문장입니다."}, headers=HEADERS)
    assert resp.status_code == 200
    assert resp.json() == {"text": "쉬운 문장입니다.", "errors": []}  # [표 8] 원형, 침범 배열 없음(D19)


def test_reasoning_effort_comes_from_settings_default_high(client: TestClient, fake_llm: FakeLLM) -> None:
    """D21(2026-12-07): 추론 강도는 요청 필드가 아니라 서버 설정. 기본값(D23 high)을 LLM 에 명시적으로 보낸다."""
    resp = client.post(URL, json={"text": "쉬운 문장입니다."}, headers=HEADERS)
    assert resp.status_code == 200
    assert fake_llm.reasoning_efforts == ["high"]
    assert set(json.loads(fake_llm.calls[0][1])) == {"text", "protected_spans", "offset_guide"}


@pytest.mark.parametrize("effort", ["low", "medium", "high"])
def test_reasoning_effort_setting_reaches_llm(fake_llm: FakeLLM, effort: str) -> None:
    from app.config import get_settings
    from app.dependencies import get_llm_client
    from app.main import create_app

    custom = Settings(_env_file=None, api_keys="test-key", llm_api_key="dummy", llm_reasoning_effort=effort)
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: custom
    app.dependency_overrides[get_llm_client] = lambda: fake_llm
    with TestClient(app, raise_server_exceptions=False) as c:
        resp = c.post(URL, json={"text": "쉬운 문장입니다."}, headers=HEADERS)
    assert resp.status_code == 200
    assert fake_llm.reasoning_efforts == [effort]


@pytest.mark.parametrize("effort", ["high", None, "invalid", 1])
def test_request_reasoning_effort_field_is_ignored(client: TestClient, fake_llm: FakeLLM, effort: Any) -> None:
    """D21 로 제거된 요청 필드는 D11(모르는 필드 무시)에 따라 값이 무엇이든 무시되고 설정값(기본 high)이 쓰인다."""
    resp = client.post(URL, json={"text": "쉬운 문장입니다.", "reasoning_effort": effort}, headers=HEADERS)
    assert resp.status_code == 200
    assert fake_llm.reasoning_efforts == ["high"]


def test_invalid_spans_error_example_round_trip(client: TestClient, fake_llm: FakeLLM) -> None:
    """D20 예시 JSON: 정상 1, 문구 틀림 1, 겹침 2, 범위 밖 1 → 400 ERROR_TEXT_MISMATCH + details 4건, LLM 미호출."""
    request = load_example("api2-ease-reviews.invalid-spans.request.json")
    expected = load_example("api2-ease-reviews.invalid-spans.error.json")
    resp = client.post(URL, json=request, headers=HEADERS)
    assert resp.status_code == 400
    assert resp.json() == expected
    assert [d["index"] for d in resp.json()["details"]] == [1, 2, 3, 4]
    assert fake_llm.calls == []


def test_protected_spans_optional_and_text_preserved(client: TestClient) -> None:
    text = "줄바꿈\n과  공백 유지"
    resp = client.post(URL, json={"text": text, "protected_spans": []}, headers=HEADERS)
    assert resp.json()["text"] == text


@pytest.mark.parametrize(
    "ai_span",
    [
        {"start_idx": 0, "end_idx": 3},  # 보호 구간과 정확히 일치
        {"start_idx": 0, "end_idx": 2},  # 보호 구간 안쪽 일부
        {"start_idx": 2, "end_idx": 5},  # 보호 구간 끝과 한 글자 겹침
        {"start_idx": 0, "end_idx": 8},  # 보호 구간을 완전히 포함
    ],
)
def test_result_overlapping_protected_span_is_502_after_retries(
    client: TestClient, fake_llm: FakeLLM, ai_span: dict[str, int]
) -> None:
    """D19(2026-12-07, 명세 [표 9] 복귀): 침범이 하나라도 남으면 정상 탐지(리플릿)가 있어도 요청 전체가 502 다."""
    text = "전담반과 리플릿"
    fake_llm.respond_with([ai_span, {"start_idx": 5, "end_idx": 8}])  # 매 시도 같은 침범
    body = {"text": text, "protected_spans": [{"start_idx": 0, "end_idx": 3, "error_text": "전담반"}]}
    resp = client.post(URL, json=body, headers=HEADERS)
    _assert_error(resp, 502, *PROTECTED_502)
    assert len(fake_llm.calls) == 3


def test_result_adjacent_to_protected_span_is_allowed(client: TestClient, fake_llm: FakeLLM) -> None:
    """반개구간: 보호 구간 끝 위치에서 시작하는 결과는 겹침이 아니다."""
    text = "전담반리플릿"
    fake_llm.respond_with([{"start_idx": 3, "end_idx": 6}])
    body = {"text": text, "protected_spans": [{"start_idx": 0, "end_idx": 3, "error_text": "전담반"}]}
    resp = client.post(URL, json=body, headers=HEADERS)
    assert resp.status_code == 200
    assert resp.json()["errors"] == [{"start_idx": 3, "end_idx": 6, "error_text": "리플릿"}]


def test_invasion_code_follows_position_order_not_model_order(client: TestClient, fake_llm: FakeLLM) -> None:
    """두 종류 침범이 섞이면 위치순 첫 침범 항목(전담반, 사용자 보호)의 코드다. 모델 반환 순서는 무관(D8 규칙)."""
    text = "전담반과 (QR) 안내"
    body = {"text": text, "protected_spans": [{"start_idx": 0, "end_idx": 3, "error_text": "전담반"}]}
    fake_llm.respond_with([{"start_idx": 0, "end_idx": 3}, {"start_idx": 6, "end_idx": 8}])
    _assert_error(client.post(URL, json=body, headers=HEADERS), 502, *PROTECTED_502)
    fake_llm.respond_with([{"start_idx": 6, "end_idx": 8}, {"start_idx": 0, "end_idx": 3}])
    _assert_error(client.post(URL, json=body, headers=HEADERS), 502, *PROTECTED_502)


def test_no_protected_spans_means_no_protected_overlap(client: TestClient, fake_llm: FakeLLM) -> None:
    fake_llm.respond_with([{"start_idx": 0, "end_idx": 3}])
    resp = client.post(URL, json={"text": "전담반과 리플릿"}, headers=HEADERS)
    assert resp.status_code == 200
    assert resp.json()["errors"] == [{"start_idx": 0, "end_idx": 3, "error_text": "전담반"}]


def test_extra_fields_in_ai_response_are_ignored(client: TestClient, fake_llm: FakeLLM) -> None:
    """Q7: AI 응답은 start_idx·end_idx 만 읽는다. 덤으로 온 error_text 가 틀려도 보정·거부하지 않고 무시한다."""
    text = "주민에게 리플릿을 배포"
    fake_llm.respond_with([{"start_idx": 5, "end_idx": 8, "error_text": "엉뚱한값", "confidence": 0.9}])
    resp = client.post(URL, json={"text": text}, headers=HEADERS)
    assert resp.status_code == 200
    assert resp.json()["errors"] == [{"start_idx": 5, "end_idx": 8, "error_text": "리플릿"}]


def test_duplicates_removed_and_sorted(client: TestClient, fake_llm: FakeLLM) -> None:
    text = "리플릿과 바우처"
    fake_llm.respond_with(
        [
            {"start_idx": 5, "end_idx": 8, "error_text": "바우처"},
            {"start_idx": 0, "end_idx": 3, "error_text": "리플릿"},
            {"start_idx": 0, "end_idx": 3, "error_text": "리플릿"},
        ]
    )
    resp = client.post(URL, json={"text": text}, headers=HEADERS)
    assert [e["error_text"] for e in resp.json()["errors"]] == ["리플릿", "바우처"]


def test_index_only_response_trims_edge_whitespace(client: TestClient, fake_llm: FakeLLM) -> None:
    text = "주민에게 리플릿을 배포"
    fake_llm.respond_with([{"start_idx": 4, "end_idx": 9}])  # " 리플릿을" → 앞 공백 제거
    resp = client.post(URL, json={"text": text}, headers=HEADERS)
    assert resp.json()["errors"] == [{"start_idx": 5, "end_idx": 9, "error_text": "리플릿을"}]


@pytest.mark.parametrize(
    "item",
    [
        {"start_idx": 0, "end_idx": 99},
        {"start_idx": 3, "end_idx": 3},
        {"start_idx": -1, "end_idx": 2},
        {"start_idx": 1, "end_idx": 2},
    ],
)
def test_index_only_out_of_range_or_blank_is_invalid_ai_response(
    client: TestClient, fake_llm: FakeLLM, item: dict[str, int]
) -> None:
    fake_llm.respond_with([item])
    resp = client.post(URL, json={"text": "가 나"}, headers=HEADERS)  # [1:2] 는 공백만
    _assert_error(resp, 502, "INVALID_AI_RESPONSE", "AI 응답이 검토 결과 규격을 충족하지 않습니다.")


def test_fullwidth_parenthesis_span_detected(client: TestClient, fake_llm: FakeLLM) -> None:
    text = "정보무늬（QR 코드）로 접속"
    fake_llm.respond_with([{"start_idx": 5, "end_idx": 7}])
    resp = client.post(URL, json={"text": text}, headers=HEADERS)
    _assert_error(resp, 502, *PAREN_502)


def test_llm_code_fence_tolerated(client: TestClient, fake_llm: FakeLLM) -> None:
    fake_llm.content = '```json\n{"errors": []}\n```'
    resp = client.post(URL, json={"text": "문장"}, headers=HEADERS)
    assert resp.status_code == 200


# --- 400 ----------------------------------------------------------------------


@pytest.mark.parametrize(
    "body",
    [
        {},  # text 누락
        {"text": 123},  # 유형 오류
        {"text": "a", "protected_spans": [{"start_idx": "0", "end_idx": 1, "error_text": "a"}]},
        {"text": "a", "protected_spans": [{"start_idx": 0, "end_idx": 1}]},  # error_text 누락
        {"text": "a", "protected_spans": {}},
    ],
)
def test_invalid_request(client: TestClient, body: dict[str, Any], fake_llm: FakeLLM) -> None:
    resp = client.post(URL, json=body, headers=HEADERS)
    _assert_error(resp, 400, "INVALID_REQUEST", "입력 텍스트와 보호 구간의 필수값·유형을 확인해 주세요.")
    assert fake_llm.calls == []


def test_non_utf8_body_is_invalid_request(client: TestClient, fake_llm: FakeLLM) -> None:
    """S3 실제 호출에서 발견: cp949 로 인코딩된 본문은 FastAPI 가 자체 400 을 던진다. 명세 형식으로 감싼다."""
    body = '{"text": "리플릿 배포"}'.encode("cp949")
    resp = client.post(URL, content=body, headers={**HEADERS, "Content-Type": "application/json"})
    _assert_error(resp, 400, "INVALID_REQUEST", "입력 텍스트와 보호 구간의 필수값·유형을 확인해 주세요.")
    assert fake_llm.calls == []


def test_unknown_path_and_method_use_error_format(client: TestClient) -> None:
    r = client.post("/api/v1/nope", json={}, headers=HEADERS)
    assert r.status_code == 404 and set(r.json()) == {"code", "error", "message"}
    r = client.get(URL, headers=HEADERS)
    assert r.status_code == 405 and set(r.json()) == {"code", "error", "message"}


def test_malformed_json(client: TestClient) -> None:
    resp = client.post(URL, content=b"{not json", headers={**HEADERS, "Content-Type": "application/json"})
    _assert_error(resp, 400, "INVALID_REQUEST", "입력 텍스트와 보호 구간의 필수값·유형을 확인해 주세요.")


@pytest.mark.parametrize("text", ["행사(12월 ~ 참여", "안내) 자료", "정보무늬(QR 코드） 접속"])
def test_unbalanced_parentheses_rejected_before_llm(client: TestClient, fake_llm: FakeLLM, text: str) -> None:
    resp = client.post(URL, json={"text": text}, headers=HEADERS)
    _assert_error(resp, 400, "INVALID_REQUEST", "입력 텍스트와 보호 구간의 필수값·유형을 확인해 주세요.")
    assert fake_llm.calls == []


def test_parenthesis_spans_merged_into_protected_for_llm(client: TestClient, fake_llm: FakeLLM) -> None:
    text = "가(나)다（라）마"
    client.post(URL, json={"text": text}, headers=HEADERS)
    sent = json.loads(fake_llm.calls[0][1])["protected_spans"]
    assert sent == [
        {"start_idx": 1, "end_idx": 4, "error_text": "(나)"},
        {"start_idx": 5, "end_idx": 8, "error_text": "（라）"},
    ]


def test_unbalanced_parenthesis_reported_before_protected_span_mismatch(client: TestClient, fake_llm: FakeLLM) -> None:
    """오류 우선순위(2026-12-02): 괄호 짝 검사가 보호 구간 검증보다 먼저다."""
    body = {"text": "행사(12월 전담반", "protected_spans": [{"start_idx": 0, "end_idx": 2, "error_text": "틀림"}]}
    resp = client.post(URL, json=body, headers=HEADERS)
    _assert_error(resp, 400, "INVALID_REQUEST", "입력 텍스트와 보호 구간의 필수값·유형을 확인해 주세요.")
    assert fake_llm.calls == []


RANGE_MSG = "보호 구간의 시작·끝 위치를 확인해 주세요."
MISMATCH_MSG = "보호 구간의 error_text가 원문과 일치하지 않습니다."
TEXT_WITH_PARENS = "주민에게 리플릿을 배포하고 정보무늬(QR 코드)로 안내합니다. 전담반이 운영합니다."
N = len(TEXT_WITH_PARENS)  # 46
JEON = TEXT_WITH_PARENS.find("전담반")  # 35
QR = TEXT_WITH_PARENS.find("QR")  # 21
LEAFLET = TEXT_WITH_PARENS.find("리플릿")  # 5


@pytest.mark.parametrize(
    "span",
    [
        {"start_idx": JEON, "end_idx": N + 1, "error_text": "전담반"},  # end > len
        {"start_idx": N, "end_idx": N + 1, "error_text": "x"},  # start == len
        {"start_idx": JEON + 3, "end_idx": JEON, "error_text": "전담반"},  # start > end
        {"start_idx": JEON, "end_idx": JEON, "error_text": ""},  # start == end (빈 구간)
        {"start_idx": N + 50, "end_idx": N + 100, "error_text": "전담반"},  # 완전히 밖
    ],
)
def test_protected_span_out_of_range(client: TestClient, fake_llm: FakeLLM, span: dict[str, Any]) -> None:
    """괄호는 정상인 원문에서 범위 오류만 단독 발생 → 400 INVALID_ERROR_RANGE + details, LLM 미호출."""
    resp = client.post(URL, json={"text": TEXT_WITH_PARENS, "protected_spans": [span]}, headers=HEADERS)
    _assert_error(
        resp, 400, "INVALID_ERROR_RANGE", RANGE_MSG, [_detail(0, span, "INVALID_ERROR_RANGE", "out_of_range")]
    )
    assert fake_llm.calls == []


def test_protected_span_end_at_text_length_is_valid(client: TestClient) -> None:
    """경계값: end_idx == len(text) 는 허용."""
    text = "끝까지 보호"
    body = {"text": text, "protected_spans": [{"start_idx": 4, "end_idx": 6, "error_text": "보호"}]}
    assert client.post(URL, json=body, headers=HEADERS).status_code == 200


@pytest.mark.parametrize(
    "span",
    [
        {"start_idx": JEON, "end_idx": JEON + 3, "error_text": "전담팀"},  # 글자 다름
        {"start_idx": JEON, "end_idx": JEON + 3, "error_text": " 전담반"},  # 앞 공백
        {"start_idx": JEON, "end_idx": JEON + 3, "error_text": "전담반이"},  # 길이 다름
        {"start_idx": JEON - 1, "end_idx": JEON + 2, "error_text": "전담반"},  # 인덱스 한 칸 밀림
        {"start_idx": QR, "end_idx": QR + 2, "error_text": "qr"},  # 대소문자
    ],
)
def test_protected_span_text_mismatch(client: TestClient, fake_llm: FakeLLM, span: dict[str, Any]) -> None:
    """범위는 유효하지만 문구가 다름 → 400 ERROR_TEXT_MISMATCH + details, LLM 미호출."""
    resp = client.post(URL, json={"text": TEXT_WITH_PARENS, "protected_spans": [span]}, headers=HEADERS)
    _assert_error(
        resp, 400, "ERROR_TEXT_MISMATCH", MISMATCH_MSG, [_detail(0, span, "ERROR_TEXT_MISMATCH", "text_mismatch")]
    )
    assert fake_llm.calls == []


def test_protected_span_text_mismatch_on_spec_example(client: TestClient, fake_llm: FakeLLM) -> None:
    request = load_example("api2-ease-reviews.request.json")
    bad = {"start_idx": 53, "end_idx": 56, "error_text": "전담팀"}
    request["protected_spans"] = [bad]
    resp = client.post(URL, json=request, headers=HEADERS)
    _assert_error(
        resp, 400, "ERROR_TEXT_MISMATCH", MISMATCH_MSG, [_detail(0, bad, "ERROR_TEXT_MISMATCH", "text_mismatch")]
    )
    assert fake_llm.calls == []


def test_only_one_bad_span_among_many_fails_whole_request_and_is_named(client: TestClient, fake_llm: FakeLLM) -> None:
    """D20: 정상 항목은 details 에 나오지 않고, 틀린 항목만 배열 위치(index)와 사유로 돌려준다."""
    bad = {"start_idx": JEON, "end_idx": JEON + 3, "error_text": "전담팀"}
    body = {
        "text": TEXT_WITH_PARENS,
        "protected_spans": [{"start_idx": LEAFLET, "end_idx": LEAFLET + 3, "error_text": "리플릿"}, bad],  # 정상, 틀림
    }
    resp = client.post(URL, json=body, headers=HEADERS)
    _assert_error(
        resp, 400, "ERROR_TEXT_MISMATCH", MISMATCH_MSG, [_detail(1, bad, "ERROR_TEXT_MISMATCH", "text_mismatch")]
    )
    assert fake_llm.calls == []


def test_range_error_reported_before_mismatch_within_span(client: TestClient) -> None:
    """같은 구간이 범위도 밖이고 문구도 다르면 범위 오류가 먼저다."""
    bad = {"start_idx": 2, "end_idx": 10, "error_text": "다른말"}
    resp = client.post(URL, json={"text": "짧은 글", "protected_spans": [bad]}, headers=HEADERS)
    _assert_error(resp, 400, "INVALID_ERROR_RANGE", RANGE_MSG, [_detail(0, bad, "INVALID_ERROR_RANGE", "out_of_range")])


def test_all_bad_spans_are_listed_and_first_in_list_order_decides_error(client: TestClient) -> None:
    """여러 구간이 각각 다른 오류면 최상위 error 는 목록 순서상 먼저인 구간의 것이고, details 에는 모두 나온다."""
    mismatch = {"start_idx": JEON, "end_idx": JEON + 3, "error_text": "전담팀"}  # 문구 틀림 (먼저)
    out = {"start_idx": JEON, "end_idx": N + 50, "error_text": "전담반"}  # 범위 밖
    resp = client.post(URL, json={"text": TEXT_WITH_PARENS, "protected_spans": [mismatch, out]}, headers=HEADERS)
    _assert_error(
        resp,
        400,
        "ERROR_TEXT_MISMATCH",
        MISMATCH_MSG,
        [
            _detail(0, mismatch, "ERROR_TEXT_MISMATCH", "text_mismatch"),
            _detail(1, out, "INVALID_ERROR_RANGE", "out_of_range"),
        ],
    )
    resp = client.post(URL, json={"text": TEXT_WITH_PARENS, "protected_spans": [out, mismatch]}, headers=HEADERS)
    _assert_error(
        resp,
        400,
        "INVALID_ERROR_RANGE",
        RANGE_MSG,
        [
            _detail(0, out, "INVALID_ERROR_RANGE", "out_of_range"),
            _detail(1, mismatch, "ERROR_TEXT_MISMATCH", "text_mismatch"),
        ],
    )


def test_mixed_valid_mismatch_and_overlapping_spans_are_all_reported(client: TestClient, fake_llm: FakeLLM) -> None:
    """정상 1 + 문구 틀림 1 + 서로 겹치는 2. 겹침은 두 항목 모두 with_index 로 서로를 가리킨다."""
    ok = {"start_idx": LEAFLET, "end_idx": LEAFLET + 3, "error_text": "리플릿"}
    mismatch = {"start_idx": QR, "end_idx": QR + 2, "error_text": "qr"}
    a = {"start_idx": JEON, "end_idx": JEON + 3, "error_text": "전담반"}
    b = {"start_idx": JEON + 1, "end_idx": JEON + 4, "error_text": "담반이"}
    resp = client.post(URL, json={"text": TEXT_WITH_PARENS, "protected_spans": [ok, mismatch, a, b]}, headers=HEADERS)
    _assert_error(
        resp,
        400,
        "ERROR_TEXT_MISMATCH",
        MISMATCH_MSG,
        [
            _detail(1, mismatch, "ERROR_TEXT_MISMATCH", "text_mismatch"),
            _detail(2, a, "INVALID_ERROR_RANGE", "overlapping", with_index=3),
            _detail(3, b, "INVALID_ERROR_RANGE", "overlapping", with_index=2),
        ],
    )
    assert fake_llm.calls == []


def test_out_of_range_span_is_excluded_from_overlap_check(client: TestClient) -> None:
    out = {"start_idx": 0, "end_idx": 999, "error_text": "가"}
    ok = {"start_idx": JEON, "end_idx": JEON + 3, "error_text": "전담반"}
    resp = client.post(URL, json={"text": TEXT_WITH_PARENS, "protected_spans": [out, ok]}, headers=HEADERS)
    _assert_error(resp, 400, "INVALID_ERROR_RANGE", RANGE_MSG, [_detail(0, out, "INVALID_ERROR_RANGE", "out_of_range")])


@pytest.mark.parametrize(
    "span,code,msg,reason",
    [
        ({"start_idx": 0, "end_idx": 5000, "error_text": "가"}, "INVALID_ERROR_RANGE", RANGE_MSG, "out_of_range"),
        ({"start_idx": 0, "end_idx": 1, "error_text": "나"}, "ERROR_TEXT_MISMATCH", MISMATCH_MSG, "text_mismatch"),
    ],
)
def test_protected_span_errors_take_priority_over_input_limit(
    client: TestClient, fake_llm: FakeLLM, span: dict[str, Any], code: str, msg: str, reason: str
) -> None:
    """길이 초과(413)와 보호 구간 오류(400)가 동시에 있으면 보호 구간 400 이 먼저다."""
    body = {"text": "가" * 2001, "protected_spans": [span]}  # 한도 2000 초과
    resp = client.post(URL, json=body, headers=HEADERS)
    _assert_error(resp, 400, code, msg, [_detail(0, span, code, reason)])
    assert fake_llm.calls == []


# --- Q9 (2026-12-02): 빈 원문 400, 모르는 필드 무시, 구간 간 겹침·중복 400, 유니코드 엄격 비교 ---


@pytest.mark.parametrize("text", ["", " ", "\n\t  \n", "\u3000"])
def test_empty_or_whitespace_text_is_invalid_request(client: TestClient, fake_llm: FakeLLM, text: str) -> None:
    resp = client.post(URL, json={"text": text}, headers=HEADERS)
    _assert_error(resp, 400, "INVALID_REQUEST", "입력 텍스트와 보호 구간의 필수값·유형을 확인해 주세요.")
    assert fake_llm.calls == []


def test_unknown_fields_are_ignored(client: TestClient, fake_llm: FakeLLM) -> None:
    body = {
        "text": "리플릿 배포",
        "protected_spans": [{"start_idx": 0, "end_idx": 3, "error_text": "리플릿", "note": "x"}],
        "future_option": True,
    }
    resp = client.post(URL, json=body, headers=HEADERS)
    assert resp.status_code == 200
    assert len(fake_llm.calls) == 1


@pytest.mark.parametrize(
    "spans,reason",
    [
        (
            [
                {"start_idx": 35, "end_idx": 38, "error_text": "전담반"},
                {"start_idx": 35, "end_idx": 38, "error_text": "전담반"},
            ],
            "duplicate",
        ),
        (
            [
                {"start_idx": 35, "end_idx": 38, "error_text": "전담반"},
                {"start_idx": 36, "end_idx": 39, "error_text": "담반이"},
            ],
            "overlapping",
        ),
        (
            [
                {"start_idx": 36, "end_idx": 39, "error_text": "담반이"},
                {"start_idx": 35, "end_idx": 38, "error_text": "전담반"},
            ],
            "overlapping",
        ),
        (
            [
                {"start_idx": 35, "end_idx": 39, "error_text": "전담반이"},
                {"start_idx": 36, "end_idx": 38, "error_text": "담반"},
            ],
            "overlapping",
        ),
    ],
)
def test_overlapping_or_duplicate_protected_spans_rejected(
    client: TestClient, fake_llm: FakeLLM, spans: list[dict[str, Any]], reason: str
) -> None:
    """D20: 겹침·중복은 두 항목을 모두 details 에 넣고 with_index 로 상대를 가리킨다. 목록 순서(index)대로 정렬."""
    resp = client.post(URL, json={"text": TEXT_WITH_PARENS, "protected_spans": spans}, headers=HEADERS)
    _assert_error(
        resp,
        400,
        "INVALID_ERROR_RANGE",
        RANGE_MSG,
        [
            _detail(0, spans[0], "INVALID_ERROR_RANGE", reason, with_index=1),
            _detail(1, spans[1], "INVALID_ERROR_RANGE", reason, with_index=0),
        ],
    )
    assert fake_llm.calls == []


def test_adjacent_protected_spans_are_allowed(client: TestClient) -> None:
    """반개구간: 한 구간의 end 가 다음 구간의 start 와 같으면 겹침이 아니다."""
    spans = [
        {"start_idx": 35, "end_idx": 38, "error_text": "전담반"},
        {"start_idx": 38, "end_idx": 40, "error_text": "이 "},
    ]
    resp = client.post(URL, json={"text": TEXT_WITH_PARENS, "protected_spans": spans}, headers=HEADERS)
    assert resp.status_code == 200


def test_user_span_overlapping_server_parenthesis_span_is_allowed(client: TestClient) -> None:
    """겹침 검사는 사용자 구간끼리만. 서버가 병합한 괄호 구간과 겹치는 사용자 구간은 허용."""
    spans = [{"start_idx": QR, "end_idx": QR + 2, "error_text": "QR"}]  # (QR 코드) 안쪽
    resp = client.post(URL, json={"text": TEXT_WITH_PARENS, "protected_spans": spans}, headers=HEADERS)
    assert resp.status_code == 200


def test_unicode_normalization_is_strict(client: TestClient, fake_llm: FakeLLM) -> None:
    """원문은 NFC, error_text 는 NFD(자모 분해). 보기엔 같지만 코드 포인트가 달라 400."""
    import unicodedata

    nfd = unicodedata.normalize("NFD", "전담반")
    assert nfd != "전담반" and len(nfd) == 9
    bad = {"start_idx": JEON, "end_idx": JEON + 3, "error_text": nfd}
    resp = client.post(URL, json={"text": TEXT_WITH_PARENS, "protected_spans": [bad]}, headers=HEADERS)
    _assert_error(
        resp, 400, "ERROR_TEXT_MISMATCH", MISMATCH_MSG, [_detail(0, bad, "ERROR_TEXT_MISMATCH", "text_mismatch")]
    )
    assert fake_llm.calls == []


def test_nfd_text_counts_decomposed_code_points(client: TestClient, fake_llm: FakeLLM) -> None:
    """원문 자체가 NFD 면 인덱스도 분해된 코드 포인트 기준. 서버는 정규화하지 않는다."""
    import unicodedata

    text = unicodedata.normalize("NFD", "전담반 운영")  # 전담반 = 9 코드 포인트
    spans = [{"start_idx": 0, "end_idx": 9, "error_text": text[:9]}]
    resp = client.post(URL, json={"text": text, "protected_spans": spans}, headers=HEADERS)
    assert resp.status_code == 200
    assert resp.json()["text"] == text


# --- 401 / 403 / 413 ------------------------------------------------------------


UNAUTH_MSG = "API 인증 정보가 없거나 유효하지 않습니다."
FORBIDDEN_MSG = "해당 API를 호출할 권한이 없습니다."


def test_missing_authorization_header(client: TestClient, fake_llm: FakeLLM) -> None:
    resp = client.post(URL, json={"text": "문장"})
    _assert_error(resp, 401, "UNAUTHORIZED", UNAUTH_MSG)
    assert fake_llm.calls == []


@pytest.mark.parametrize(
    "header",
    [
        "test-key",  # scheme 없음
        "Basic test-key",  # 다른 scheme
        "Bearer",  # 토큰 없음
        "Bearer ",  # 토큰 공백
        "Bearer nope",  # 불일치
        "Bearer test-key extra",  # 토큰에 공백 포함 → 전체가 토큰으로 간주되어 불일치
        "",  # 빈 헤더
    ],
)
def test_invalid_or_wrong_bearer_token(client: TestClient, fake_llm: FakeLLM, header: str) -> None:
    resp = client.post(URL, json={"text": "문장"}, headers={"Authorization": header})
    _assert_error(resp, 401, "UNAUTHORIZED", UNAUTH_MSG)
    assert fake_llm.calls == []


def test_legacy_x_api_key_header_is_not_accepted(client: TestClient) -> None:
    """D1 확정: X-API-Key 는 더 이상 인증 수단이 아니다."""
    resp = client.post(URL, json={"text": "문장"}, headers={"X-API-Key": "test-key"})
    _assert_error(resp, 401, "UNAUTHORIZED", UNAUTH_MSG)


@pytest.mark.parametrize("scheme", ["Bearer", "bearer", "BEARER"])
def test_bearer_scheme_is_case_insensitive(client: TestClient, scheme: str) -> None:
    resp = client.post(URL, json={"text": "문장"}, headers={"Authorization": f"{scheme} test-key"})
    assert resp.status_code == 200


def test_key_without_scope_is_forbidden(client: TestClient, fake_llm: FakeLLM) -> None:
    """usage-only 키는 scope 가 usage 뿐이라 ease API 는 403."""
    resp = client.post(URL, json={"text": "문장"}, headers={"Authorization": "Bearer usage-only"})
    _assert_error(resp, 403, "FORBIDDEN", FORBIDDEN_MSG)
    assert fake_llm.calls == []


def test_key_without_scope_restriction_allows_all(client: TestClient) -> None:
    """scope 를 지정하지 않은 키(test-key)는 모든 API 허용."""
    assert client.post(URL, json={"text": "문장"}, headers=HEADERS).status_code == 200


def test_auth_checked_before_body_validation(client: TestClient) -> None:
    """인증이 본문 검증보다 먼저다. 잘못된 본문이라도 키가 없으면 401."""
    resp = client.post(URL, json={}, headers={"Authorization": "Bearer nope"})
    _assert_error(resp, 401, "UNAUTHORIZED", UNAUTH_MSG)


def test_revoked_key_is_unauthorized(settings: Settings, fake_llm: FakeLLM) -> None:
    """만료 = 설정에서 키 제거. 제거 후 같은 키는 401."""
    from app.config import get_settings
    from app.dependencies import get_llm_client
    from app.main import create_app

    app = create_app()
    revoked = Settings(_env_file=None, api_keys="", ease_max_input_chars=2000, llm_api_key="dummy")
    app.dependency_overrides[get_settings] = lambda: revoked
    app.dependency_overrides[get_llm_client] = lambda: fake_llm
    with TestClient(app, raise_server_exceptions=False) as c:
        resp = c.post(URL, json={"text": "문장"}, headers=HEADERS)
    _assert_error(resp, 401, "UNAUTHORIZED", UNAUTH_MSG)


LIMIT_MSG = "입력 텍스트가 허용 길이를 초과했습니다."


def test_input_limit_exceeded(client: TestClient, fake_llm: FakeLLM) -> None:
    """테스트 설정 한도 2000. 한도+1 은 413, LLM 미호출."""
    resp = client.post(URL, json={"text": "가" * 2001}, headers=HEADERS)
    _assert_error(resp, 413, "INPUT_LIMIT_EXCEEDED", LIMIT_MSG)
    assert fake_llm.calls == []


def test_input_exactly_at_limit_is_accepted(client: TestClient, fake_llm: FakeLLM) -> None:
    resp = client.post(URL, json={"text": "가" * 2000}, headers=HEADERS)
    assert resp.status_code == 200
    assert len(fake_llm.calls) == 1


def test_input_limit_counts_code_points_not_bytes(client: TestClient, fake_llm: FakeLLM) -> None:
    """한글 1자 = 코드 포인트 1 (UTF-8 3바이트). 2000자 한글은 6000바이트지만 통과해야 한다."""
    text = "한" * 2000
    assert len(text.encode("utf-8")) == 6000
    assert client.post(URL, json={"text": text}, headers=HEADERS).status_code == 200


def test_input_limit_counts_supplementary_plane_as_one(client: TestClient) -> None:
    """보충 평면 문자(이모지)는 UTF-16 으로 2단위지만 코드 포인트 1. 2000개는 통과, 2001개는 413."""
    emoji = "😀"
    assert client.post(URL, json={"text": emoji * 2000}, headers=HEADERS).status_code == 200
    resp = client.post(URL, json={"text": emoji * 2001}, headers=HEADERS)
    _assert_error(resp, 413, "INPUT_LIMIT_EXCEEDED", LIMIT_MSG)


def test_production_default_limit_is_30000() -> None:
    """D2 확정값(2026-12-08 D23 로 20,000 → 30,000). 설정 기본값이 바뀌면 이 테스트와 deviations.md 를 함께 고친다."""
    assert Settings(_env_file=None).ease_max_input_chars == 30000


# --- 출력 검증 실패 재시도 (2026-12-04 확정: 처음 호출 포함 최대 3회, validation_feedback.
# 2026-12-07 D19: 침범도 재검토 대상. 전송 실패는 재시도 없음) ---


def test_format_failure_retries_with_feedback_then_succeeds(client: TestClient, fake_llm: FakeLLM) -> None:
    text = "주민에게 리플릿을 배포"
    fake_llm.queue = ["not json", '{"errors":[{"start_idx":5,"end_idx":9}]}']
    resp = client.post(URL, json={"text": text}, headers=HEADERS)
    assert resp.status_code == 200
    assert resp.json()["errors"] == [{"start_idx": 5, "end_idx": 9, "error_text": "리플릿을"}]
    assert len(fake_llm.calls) == 2
    first, second = (json.loads(u) for _, u in fake_llm.calls)
    assert "validation_feedback" not in first
    assert "유효한 JSON 객체" in second["validation_feedback"]
    assert fake_llm.reasoning_efforts == ["high", "high"]  # 재시도에도 같은 강도


def test_format_failure_three_times_is_502(client: TestClient, fake_llm: FakeLLM) -> None:
    fake_llm.content = '{"errors":[{"start_idx":0,"end_idx":999}]}'
    resp = client.post(URL, json={"text": "문장"}, headers=HEADERS)
    _assert_error(resp, 502, "INVALID_AI_RESPONSE", "AI 응답이 검토 결과 규격을 충족하지 않습니다.")
    assert len(fake_llm.calls) == 3


def test_truncated_output_is_retried_then_502(client: TestClient, fake_llm: FakeLLM) -> None:
    from app.llm.base import LLMResult, LLMUsage

    async def truncated(system_prompt: str, user_prompt: str, *, reasoning_effort: str = "medium") -> LLMResult:
        fake_llm.calls.append((system_prompt, user_prompt))
        return LLMResult(
            content='{"errors":[{"start_idx":0,', usage=LLMUsage(1, 1), model="fake", finish_reason="length"
        )

    fake_llm.complete_json = truncated  # type: ignore[method-assign]
    resp = client.post(URL, json={"text": "문장"}, headers=HEADERS)
    _assert_error(resp, 502, "INVALID_AI_RESPONSE", "AI 응답이 검토 결과 규격을 충족하지 않습니다.")
    assert len(fake_llm.calls) == 3


def test_invasion_is_retried_with_feedback_then_502(client: TestClient, fake_llm: FakeLLM) -> None:
    """침범(D19)은 형식 오류와 같이 피드백을 넣어 재검토하고, 3회 모두 남으면 502 PROTECTED_SPAN_DETECTED."""
    text = "전담반과 리플릿"
    body = {"text": text, "protected_spans": [{"start_idx": 0, "end_idx": 3, "error_text": "전담반"}]}
    fake_llm.respond_with([{"start_idx": 0, "end_idx": 3}, {"start_idx": 5, "end_idx": 8}])
    resp = client.post(URL, json=body, headers=HEADERS)
    _assert_error(resp, 502, *PROTECTED_502)
    assert len(fake_llm.calls) == 3
    first, second, third = (json.loads(u) for _, u in fake_llm.calls)
    assert "validation_feedback" not in first
    assert "침범한 구간: [0,3)" in second["validation_feedback"]
    assert "protected_spans 에 지정된 구간" in third["validation_feedback"]
    assert fake_llm.reasoning_efforts == ["high", "high", "high"]


def test_invasion_retry_succeeds_when_model_corrects(client: TestClient, fake_llm: FakeLLM) -> None:
    text = "전담반과 리플릿"
    body = {"text": text, "protected_spans": [{"start_idx": 0, "end_idx": 3, "error_text": "전담반"}]}
    fake_llm.queue = [
        json.dumps({"errors": [{"start_idx": 0, "end_idx": 3}, {"start_idx": 5, "end_idx": 8}]}),
        json.dumps({"errors": [{"start_idx": 5, "end_idx": 8}]}),
    ]
    resp = client.post(URL, json=body, headers=HEADERS)
    assert resp.status_code == 200 and len(fake_llm.calls) == 2
    assert resp.json() == {"text": text, "errors": [{"start_idx": 5, "end_idx": 8, "error_text": "리플릿"}]}


def test_transport_errors_are_not_retried(client: TestClient, fake_llm: FakeLLM) -> None:
    fake_llm.error = LLMUnavailableError("down")
    client.post(URL, json={"text": "문장"}, headers=HEADERS)
    assert len(fake_llm.calls) == 1


def test_validation_attempts_setting(fake_llm: FakeLLM) -> None:
    from app.config import get_settings
    from app.dependencies import get_llm_client
    from app.main import create_app

    one = Settings(_env_file=None, api_keys="test-key", llm_api_key="dummy", llm_validation_attempts=1)
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: one
    app.dependency_overrides[get_llm_client] = lambda: fake_llm
    fake_llm.content = "not json"
    with TestClient(app, raise_server_exceptions=False) as c:
        resp = c.post(URL, json={"text": "문장"}, headers=HEADERS)
    assert resp.status_code == 502 and len(fake_llm.calls) == 1


# --- 502 / 503 / 504 / 500 -----------------------------------------------------


@pytest.mark.parametrize(
    "content",
    [
        "",
        "not json",
        "[]",
        '{"errors": "x"}',
        '{"errors": [{"error_text": ""}]}',
        '{"errors": [{"start_idx": "1", "end_idx": 2, "error_text": "문"}]}',
        '{"errors": [1]}',
    ],
)
def test_invalid_ai_response(client: TestClient, fake_llm: FakeLLM, content: str) -> None:
    fake_llm.content = content
    resp = client.post(URL, json={"text": "문장"}, headers=HEADERS)
    _assert_error(resp, 502, "INVALID_AI_RESPONSE", "AI 응답이 검토 결과 규격을 충족하지 않습니다.")


def test_parenthesis_span_detected(client: TestClient, fake_llm: FakeLLM) -> None:
    """명세 [표 9] 원문: 괄호 안 구간이 탐지 결과에 포함되면 502 PARENTHESIS_SPAN_DETECTED (3회 호출 후)."""
    text = "정보무늬(QR 코드)로 접속"
    fake_llm.respond_with([{"start_idx": 5, "end_idx": 7, "error_text": "QR"}])
    resp = client.post(URL, json={"text": text}, headers=HEADERS)
    _assert_error(resp, 502, *PAREN_502)
    assert len(fake_llm.calls) == 3


def test_external_service_error(client: TestClient, fake_llm: FakeLLM) -> None:
    fake_llm.error = LLMUnavailableError("connection refused")
    resp = client.post(URL, json={"text": "문장"}, headers=HEADERS)
    _assert_error(resp, 503, "EXTERNAL_SERVICE_ERROR", "외부 AI 서비스를 이용하지 못했습니다.")
    assert len(fake_llm.calls) == 1


def test_processing_timeout(client: TestClient, fake_llm: FakeLLM) -> None:
    """D3: 시간 초과는 504 로 즉시 반환. 서비스 계층은 재시도하지 않는다(LLM 1회 호출)."""
    fake_llm.error = LLMTimeoutError("timed out")
    resp = client.post(URL, json={"text": "문장"}, headers=HEADERS)
    _assert_error(resp, 504, "PROCESSING_TIMEOUT", "AI 검토 처리 시간이 초과되었습니다.")
    assert len(fake_llm.calls) == 1


def test_unexpected_error_is_500(client: TestClient, fake_llm: FakeLLM) -> None:
    fake_llm.error = RuntimeError("boom")
    resp = client.post(URL, json={"text": "문장"}, headers=HEADERS)
    _assert_error(resp, 500, "INTERNAL_ERROR", "서버 내부 오류로 요청을 처리하지 못했습니다.")


def test_health(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}
