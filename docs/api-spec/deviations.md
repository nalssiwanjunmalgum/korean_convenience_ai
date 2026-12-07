# 명세와 구현의 차이 추적 (Deviations)

원본 명세(PLD-DS-02-13, HWP)와 현재 구현이 어긋나는 지점을 **이 파일 한 곳에만** 기록한다.
명세를 고칠 때는 이 표가 수정 대상 목록이고, 구현을 고칠 때는 이 표의 "현재 구현" 열을 갱신한다.

> **2026-12-07 최신 변경(D19, D20, D21):** D14(침범 결과를 `overlapping_errors`로 분리해 HTTP 200, 2026-12-03)는 철회됐다. 현재는 명세 [표 9]대로 침범이 남으면 502로 실패시키되, 형식 오류와 같이 최대 3회 재검토한다(D19). 보호 구간 입력 오류 400에는 항목별 `details`가 추가됐다(D20). 요청 필드 `reasoning_effort`(D15)는 제거하고 서버 설정으로 옮겼다(D21). 아래 D8, D14 행은 이력이다.

상태 값: `임시` = 구현 측이 임의로 정함(협의 예정, `docs/decisions/open-questions.md` Q5~Q7), `확정` = 사용자/발주처 결정, `명세 반영` = HWP 개정판에 반영됨

## 1. 명세가 값을 비워 둔 항목 ("별도 협의")

2026-12-02: D1~D4 모두 확정. HWP 반영 대기(Q11).

| # | 항목 | 명세 원문 위치 | 명세 내용 | 현재 구현 | 구현 위치 | 상태 |
|---|---|---|---|---|---|---|
| D1 | 인증 방식 | 3.3 [표 9] 401 `UNAUTHORIZED`, 403 `FORBIDDEN` 행 | "API 키 누락, 만료, 불일치", "호출 권한 없음"만 정의. 헤더 이름, 키 발급 방식 없음 | 요청 헤더 `Authorization: Bearer <키>` (scheme 대소문자 무시). 키 목록은 설정 `API_KEYS`("키" 또는 "키:scope1\|scope2"). scope 지정 키는 해당 API 만 허용, 아니면 403. scope 없는 키는 전체 허용. 용이성 API scope 는 `ease`. 만료 = 운영자가 설정에서 키 제거(이후 401). 만료일, 자동 회전은 범위 밖 | `app/auth.py`, `app/config.py` | 확정 (2026-12-02, HWP 3.1, [표 9] 보충 필요) |
| D2 | 입력 길이 한도 | 3.1 본문 "최대 입력 길이와 처리 시간은 실제 적용 환경에 맞춰 별도 협의", [표 9] 413 행 | 한도 값 없음 | `text` 길이 20,000 코드 포인트(바이트, UTF-16 단위 아님). 초과 시 413 `INPUT_LIMIT_EXCEEDED`, AI 미호출. 정확히 20,000 은 허용 | 설정 `EASE_MAX_INPUT_CHARS` | 확정 (2026-12-02, HWP 3.1, [표 9] 보충 필요) |
| D3 | 처리 시간 한도 | 3.1 본문 같은 문장, [표 9] 504 행 "외부 응답, 내부 처리 시간 초과" | 시간 값 없음 | LLM 호출 1회당 60초, 전송 재시도 0회. **2026-12-04 변경**: 형식 오류 시 최대 3회 재호출(D16)하므로 최악 처리 시간 = 3 × 60초 = 180초 + 전, 후처리. 초과 시 504 `PROCESSING_TIMEOUT`(호출 단위). 재요청은 호출 시스템이 한다 | 설정 `LLM_TIMEOUT_SECONDS`, `LLM_MAX_RETRIES`, `LLM_VALIDATION_ATTEMPTS` | 확정값 변경 (HWP 3.1, [표 9]에 "호출당 60초, 최대 3회" 또는 "전체 180초" 중 택일 명시 필요) |
| D4 | 오류 구분 노출 | 3.3 본문 "오류 응답은 code와 message를 반환", [표 9] "오류 구분" 열 | 본문 필드는 `code`, `message`만. 오류 구분 문자열의 전달 방식 없음 | 본문에 `error` 필드 추가: `{"code": 400, "error": "INVALID_REQUEST", "message": "..."}`. 헤더로는 보내지 않음(이전 임시 `X-Error-Code` 제거) | `app/errors.py` `error_response` | 확정 (2026-12-02, HWP 3.3 본문, 오류 반환 JSON 예시 보충 필요) |

## 2. 명세가 애매해서 구현이 보충한 규칙

2026-12-02: D5, D6 확정(아래 표). HWP 3.1, 3.2 본문에 보충 문장 반영 필요.

| # | 항목 | 명세 원문 위치 | 명세 내용 | 현재 구현 | 구현 위치 | 상태 |
|---|---|---|---|---|---|---|
| D5 | 괄호 구간 정의 | 3.1 본문 "괄호 구간은 소괄호 "("부터 ")"까지이며 괄호 문자를 포함합니다" | 반각 소괄호만 언급. 중첩, 짝 불일치 처리 없음 | (1) 전각 `（ ）`도 괄호로 인식 (2) 중첩은 괄호 깊이를 세서 가장 바깥 쌍 전체를 한 구간으로 (3) 짝이 맞지 않는 괄호(닫히지 않음, 짝 없는 닫힘, 반각/전각 혼용)는 잘못된 입력으로 400 `INVALID_REQUEST`, AI 미호출 | `app/services/spans.py` `validate_parentheses`, `parenthesis_spans` | 확정 (2026-12-02, HWP 3.1 보충 필요) |
| D6 | AI 응답 인덱스 후처리 | 3.2 [표 8] `errors[].error_text` "서버는 반환 전에 원문과 같은지 검증" | AI 가 `error_text` 를 준다고 전제. 인덱스 전용 응답의 처리 없음 | AI → 서버 응답은 `start_idx`, `end_idx` 두 정수만 읽고 그 외 필드는 무시. 서버가 범위 검증 후 양끝 공백, 줄바꿈을 잘라내고 `error_text = text[start:end]` 로 채움. 범위 밖, 빈 구간, 정수 아님은 502 `INVALID_AI_RESPONSE`. 서버가 채운 값이므로 [표 8]의 원문 대조는 항상 참이고 502 `RESPONSE_TEXT_MISMATCH` 는 발생하지 않음 | `app/services/ease_review.py` `parse_detections`, `resolve_span` | 확정 (2026-12-02, HWP 3.2 보충 필요) |

| D9 | 빈 원문 | [표 7] `text` "공문 전체 문자열" | 빈 값 허용 여부 없음 | 비어 있거나 공백, 줄바꿈만이면 400 `INVALID_REQUEST`, AI 미호출 | `app/services/ease_review.py` | 확정 (2026-12-02, HWP [표 7], [표 9] 보충 필요) |
| D10 | 보호 구간 간 겹침, 중복 | [표 7] `protected_spans` | 구간 간 제약 없음 | 호출 시스템이 보낸 구간끼리 겹치거나 같으면 400 `INVALID_ERROR_RANGE`. 맞닿음(end==start)은 허용. 서버가 병합한 괄호 구간은 검사 대상 아님 | `app/services/spans.py` `validate_no_span_overlap` | 확정 (2026-12-02, HWP [표 7], [표 9] 보충 필요) |
| D18 | AI 결과끼리 겹침 | 3.2 [표 8] `errors[]` | 결과 간 겹침 처리 없음 | AI 결과 사이에 겹침이 있으면 프롬프트 규칙 위반으로 보고 겹친 쌍(최대 10쌍)을 `validation_feedback` 에 적어 재검토(D16 횟수, 같은 추론 강도 공유). 재검토를 다 써도 겹치면 502 대신 겹친 구간들을 하나의 연속 구간으로 합치고(합집합, `error_text` 원문 재채움) 경고 로그. 맞닿음, 동일 좌표 중복은 겹침이 아님(중복은 하나로). 침범(D19)과 함께 있으면 한 피드백에 둘 다 적고, 소진 후에는 침범 502 가 우선(2026-12-07 갱신) | `app/services/ease_review.py` `review`, 테스트 `test_p4_*` | 확정 (2026-12-04 Q12-4, HWP 3.2 본문 보충 필요) |
| D11 | 모르는 필드, 유니코드 정규화 | [표 7], 1장 "코드 포인트 기준" | 명시 없음 | 모르는 JSON 필드는 무시(확장성). 유니코드는 정규화 없이 코드 포인트 엄격 비교 | `app/schemas/*`, `validate_input_spans` | 확정 (2026-12-02, 명세와 일치, HWP 수정 불필요) |

## 3. 명세 범위 밖 내부 동작 (LLM 입력 구성)

| # | 항목 | 현재 구현 | 구현 위치 | 상태 |
|---|---|---|---|---|
| D7 | 괄호 구간의 LLM 전달 | 서버가 계산한 괄호 구간을 `protected_spans` 에 병합해 LLM 사용자 메시지로 보낸다. 명세는 AI 가 괄호를 판정하고 서버가 감사하는 구조라 위반이 아니며, HWP 수정 불필요 | `app/services/ease_review.py` `review` | 확정 (2026-12-02) |

| D8 → D14 → D19 | 보호·괄호 구간 침범 처리 | [표 8], [표 9] | [표 9]에 괄호 침범 502 `PARENTHESIS_SPAN_DETECTED` 행만 있음 | D8(2026-12-02): 사용자 보호 구간 침범도 502 `PROTECTED_SPAN_DETECTED` 신설. D14(2026-12-03): 둘 다 HTTP 200 `overlapping_errors` 분리 반환. **D19(2026-12-07): D14 철회, 명세대로 502 복귀.** 침범 구간을 `validation_feedback` 에 적어 D16 횟수 안에서 재검토하고, 소진 후 남으면 위치순 첫 침범 항목의 코드로 502(괄호와 보호 둘 다 침범한 구간은 괄호 코드). 응답은 [표 8] 원형(`text`, `errors`) | `app/schemas/ease.py`, `app/services/ease_review.py` `find_invasions`, `app/errors.py` | D19 확정. HWP [표 9]에 `PROTECTED_SPAN_DETECTED` 행 추가, 3.2 본문에 재검토 후 502 보충 필요 |

| D12 | 운영 LLM 모델 | 명세는 "외부 AI 서비스"로만 표기, 모델 미지정 | — | **Solar Mini 4.5 (Upstage) 전용, 확정 2026-12-04.** 모델 ID 는 날짜 스냅샷 `solar-mini-4-5-261203` 고정(별칭 사용 안 함). OpenAI 는 운영에서 사용하지 않음 | `.env` `LLM_BASE_URL`, `LLM_MODEL`, `app/config.py` 기본값 | 확정 (HWP 는 모델 언급 위치가 있을 때만 반영) |

| D13 | 탐지 구간의 조사 포함 | [표 8] 예시 `리플릿` 95~98 (조사 없음) | 조사 제외가 암묵적 | 마지막 검증 프롬프트 규칙 "바로 뒤에 붙은 조사까지 포함" 을 따라 모델이 `리플릿을` 95~99 로 반환. 서버는 구간을 그대로 반환 | 프롬프트(`app/llm/prompts/ease.py`) | 확정 (2026-12-04 Q13 포함. HWP [표 8] 예시 `리플릿을` 95~99, 3.2 본문 보충 필요) |

| D16 | AI 출력 검증 실패 재시도 | 3.2 [표 8], 3.3 [표 9] 502 행 | 502 반환만 정의, 재시도 없음 | 502 INVALID_AI_RESPONSE 조건(파싱, 범위, 공백만, 출력 잘림)이면 사유를 `validation_feedback` 으로 사용자 메시지에 넣어 최대 3회 재호출. 3회 모두 실패 시 502. 결과 간 겹침(D18)과 보호·괄호 침범(D19, 2026-12-07)도 같은 횟수를 공유. 503/504 는 재시도 없음 | `app/services/ease_review.py` `review`, 설정 `LLM_VALIDATION_ATTEMPTS` | 확정 (2026-12-04, HWP 3.2 본문 보충 필요: "형식 위반, 침범, 결과 간 겹침은 최대 3회 재검토 후 502") |
| D17 | LLM 호출 파라미터, 입력 보조 | 명세 범위 밖 | — | 시스템 프롬프트 73줄(작업자 V0), `offset_guide` 청크 형식 `[[시작, 1~8자]]` 전송, temperature 0, max_tokens 32768. `reasoning_effort` 는 설정 `LLM_REASONING_EFFORT`(D21) | `app/llm/`, `app/config.py` | 내부 동작, HWP 수정 불필요 |
| D15 → D21 | 추론 강도 | [표 7] 요청 구조 | 요청 필드 없음 | D15(2026-12-04): 요청 선택 필드 `reasoning_effort`(low/medium/high, 생략 = medium) 추가. **D21(2026-12-07): 필드 제거, [표 7] 원형 복귀.** 추론 강도는 서버 설정 `LLM_REASONING_EFFORT`(기본 medium)로 고정하고 재검토에도 같은 값. 요청에 오면 모르는 필드로 무시(D11). 평가 도구의 `--reasoning-effort`, `--efforts` 는 설정값을 바꿔 돈다 | `app/config.py`, `app/schemas/ease.py`, `app/services/ease_review.py` | D21 확정. HWP 는 D15 를 반영한 적이 없으므로 수정 불필요 |

## 4. 명세대로 확정한 항목 (차이 아님, 참고)

| 항목 | 결정 | 날짜 |
|---|---|---|
| 괄호 구간 겹침 | [표 9]대로 502 전체 실패(2026-12-01 결정). 2026-12-03~12-06 은 D14 로 200 분리 반환했다가 2026-12-07 D19 로 명세대로 복귀. 재검토 3회는 구현 보충(D16) | 2026-12-01 → 12-03 → 12-07 |
| LLM 출력 규격 | 검증 프롬프트 원문 유지(인덱스만). `error_text` 요구 추가하지 않음 | 2026-12-02 |

## 5. 보호 구간 침범 응답 이력과 2026-12-07 변경 (D14 철회, D19, D20)

| 항목 | 현재 구현 | 반영 필요 |
|---|---|---|
| D14 침범 결과 분리 반환 (2026-12-03, **2026-12-07 철회**) | 당시: 보호, 괄호 침범으로 요청 전체를 실패시키지 않고 HTTP 200 에 `errors`(비침범), `overlapping_errors`(침범, `overlap_types`)를 반환. 현재는 적용되지 않음 | 없음. HWP 는 D14 를 반영한 적이 없으므로 수정 불필요 |
| D19 침범 502 복귀 (2026-12-07) | 명세 [표 9]대로 침범이 하나라도 남으면 502. 다만 형식 오류와 같이 침범 구간을 `validation_feedback` 에 적어 최대 3회(D16) 재검토하고 소진 후 실패. 위치순 첫 침범 항목이 괄호면 `PARENTHESIS_SPAN_DETECTED`, 사용자 보호면 `PROTECTED_SPAN_DETECTED`(둘 다면 괄호). 응답은 [표 8] 원형(`text`, `errors`). 결과 간 겹침(D18)과 함께 있으면 한 피드백에 둘 다 적고 소진 후에는 침범 502 가 우선 | HWP [표 9]에 `PROTECTED_SPAN_DETECTED` 502 행 추가(괄호 행은 원문 유지), 3.2 본문에 "침범은 최대 3회 재검토 후 502" 보충 |
| D20 보호 구간 오류 `details` (2026-12-07) | 400 `INVALID_ERROR_RANGE` / `ERROR_TEXT_MISMATCH` 응답에 `details` 배열 추가. 서버는 `protected_spans` 전체를 끝까지 검사하고 잘못된 항목만 `index`(배열 위치), `start_idx`, `end_idx`, `error_text`(요청 값), `error`(항목의 오류 구분), `reason`(`out_of_range` / `text_mismatch` / `overlapping` / `duplicate`)으로 기록. 겹침·중복은 두 항목 모두 기록하며 `with_index` 로 상대를 가리킴. 범위 밖 항목은 원문 대조·겹침 검사 제외. 최상위 `error` 는 `index` 가 가장 앞선 항목의 것. 그 외 오류 응답에는 `details` 키 없음. 유형 오류(`INVALID_REQUEST`)는 범위 밖 | `app/services/spans.py` `validate_protected_spans`, `app/errors.py` `ApiError.details`. HWP 3.3 본문과 오류 JSON 예시 보충(`examples/api2-ease-reviews.invalid-spans.error.json`) |

## 명세 개정 이력 (구현 측 기록)

| 날짜 | 명세 버전 | 변경 요지 | 반영 항목 |
|---|---|---|---|
| 2026-11-30 | 1.00 (이력 0.1 초안, 2026-11-23) | 초판 추출. `docs/api-spec/` 기준선 생성 | — |
