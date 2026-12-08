# app

FastAPI 애플리케이션 패키지. 실행은 `uv run uvicorn app.main:app --reload`.

| 경로 | 역할 |
|---|---|
| `main.py` | `create_app()`: 로깅, 오류 핸들러, 라우터 등록, `/health` |
| `config.py` | `Settings` (pydantic-settings). `.env` 의 LLM 키, base_url, 모델, 입력 한도, API 키 목록 |
| `errors.py` | 오류 구분 `ErrorCode`, HTTP 상태 매핑, API 2 message 문구, `ApiError` → `{"code","error","message"}` 응답 (D4 확정) |
| `auth.py` | `Authorization: Bearer <키>` 인증(D1 확정). 헤더 누락, 형식 오류, 불일치 401, scope 없음 403. 키 목록은 설정 `API_KEYS` |
| `dependencies.py` | LLM 클라이언트, 서비스 조립. 테스트에서 override |
| `schemas/common.py` | `Span` (start_idx, end_idx, error_text, strict) |
| `schemas/ease.py` | API 2 요청, 응답 모델 |
| `services/spans.py` | 보호 구간 전체 검증(400 + 항목별 `details`, D20), 괄호 구간 계산, 겹침 판정 |
| `services/ease_review.py` | API 2 흐름: 빈 원문 → 괄호 짝 검사 → 사용자 보호 구간 전체 검사(범위, 원문, 구간 간 겹침) → 길이 한도 → 괄호 구간을 보호 구간에 병합 → LLM → 응답 파싱, 인덱스 검증, `error_text` 채움 → 괄호, 사용자 보호 구간 침범·결과 간 겹침 검사(피드백 재검토) → errors 반환(200) 또는 침범 502 |
| `llm/base.py` | `LLMClient` Protocol, `LLMResult`, 시간 초과, 이용 불가 예외 |
| `llm/openai_client.py` | Upstage Solar 호출(OpenAI Chat Completions 규격, openai 라이브러리 사용). Solar 전용(2026-12-04). `LLM_TEMPERATURE` 가 비어 있으면 전송하지 않음(gpt-6 계열은 거부). 60초, 재시도 0회(D3 확정) |
| `llm/prompts/ease.py` | 용이성 검토 시스템 프롬프트(프로토타입 검증본 그대로)와 사용자 메시지(text, protected_spans, offset_guide) |
| `routers/ease.py` | `POST /api/v1/ease/reviews` |

## 프롬프트 계약

- 시스템 프롬프트는 사용자가 2026-12-03 제시한 검증 프롬프트 원문 그대로다(튜닝 자리). 조사 포함 규칙은 Q13 미결.
- 사용자 메시지는 JSON 하나: `text`, `protected_spans`. `offset_guide` 는 현재 프롬프트, 명세에 없어 기본 미전송(`EASE_OFFSET_GUIDE=none`). `tokens`/`ruler` 는 실험용.
- 응답 형식은 `LLM_JSON_MODE=schema`(기본)로 strict JSON Schema 고정. `object`, `off` 선택 가능.
- `EASE_PROMPT_SUFFIX` 가 설정되면 시스템 프롬프트 뒤에 덧붙인다. 평가 실험용이며 운영에서는 비워 둔다.
- LLM 출력은 `{"errors":[{"start_idx","end_idx"}]}` 만 읽는다(2026-12-02 확정). 그 외 필드는 무시한다. 서버가 범위를 검증하고 양끝 공백을 잘라낸 뒤 `error_text = text[start:end]` 로 채운다.

## 명세와 다르게 결정한 점

- AI 출력 검증 실패(형식·좌표 오류 502 INVALID_AI_RESPONSE, 보호·괄호 구간 침범, 결과 간 겹침)는 사유를 `validation_feedback` 으로 넣어 처음 호출 포함 최대 3회(`LLM_VALIDATION_ATTEMPTS`, 재검토 2회) 호출. 소진 후 형식 오류는 502 INVALID_AI_RESPONSE, 침범은 502 PARENTHESIS_SPAN_DETECTED / PROTECTED_SPAN_DETECTED, 겹침만 남으면 합치기. 전송 실패(503/504)는 재시도하지 않는다. 최악 처리 시간 3×60초(2026-12-04 D16, 2026-12-07 D19).
- 시스템 프롬프트는 작업자 V0 73줄, `offset_guide` 는 작업자 청크 형식, temperature 0, max_tokens 32768 전송(2026-12-04, D17).

- 2026-12-07 D19: 2026-12-03 의 침범 분리 반환(`overlapping_errors`, D14)은 철회했다. 명세 [표 9]대로 침범이 남으면 502 로 요청 전체를 실패시키되, 위 재검토를 거친다. 위치순 첫 침범 항목이 괄호면 PARENTHESIS_SPAN_DETECTED, 사용자 보호면 PROTECTED_SPAN_DETECTED(둘 다면 괄호). 응답은 `text`, `errors` 두 필드다.
- 2026-12-07 D20: 보호 구간 입력 오류 400(INVALID_ERROR_RANGE / ERROR_TEXT_MISMATCH)에는 `details` 배열을 덧붙인다. 전체를 끝까지 검사하고 잘못된 항목만 `index`, 좌표, `error_text`, `error`, `reason`(`out_of_range` / `text_mismatch` / `overlapping` / `duplicate`), 겹침·중복은 `with_index` 로 기록한다. 최상위 `error` 는 index 가 앞선 항목의 것. 다른 오류 응답에는 `details` 키가 없다.

- 오류 구분 문자열은 본문 `error` 필드로 전달한다(D4 확정 2026-12-02). 명세 원문 예시(`code`, `message`)에 필드 하나를 더한 형태.
- 괄호 구간은 반각 `( )` 과 전각 `（ ）` 를 모두 인식하고, 중첩은 깊이를 세서 가장 바깥 쌍 전체를 한 구간으로 잡는다. 짝이 맞지 않는 괄호는 잘못된 입력으로 400 `INVALID_REQUEST`(2026-12-02 확정).

## 추론 강도 (2026-12-04 D15 → 2026-12-07 D21)

추론 강도는 서버 설정 `LLM_REASONING_EFFORT`(low/medium/high, 기본 high. 2026-12-08 D23, 그전 medium)로 정한다. 서비스가 `LLMClient.complete_json` 의 keyword 인자로 넘기고 OpenAI 호환 클라이언트가 요청 최상위 필드로 전송한다. 재검토 호출에도 같은 값을 쓴다. 2026-12-04 에 추가했던 요청 필드 `reasoning_effort`(D15)는 2026-12-07 에 제거했으며, 요청에 들어 있어도 모르는 필드로 무시한다(D11). 시스템, 사용자 프롬프트는 변경하지 않는다.
