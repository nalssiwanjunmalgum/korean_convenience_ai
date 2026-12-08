# 오류 코드 통합표

6개 API의 오류 표([표 6], [표 9], [표 12], [표 15], [표 18], [표 21])를 한 표로 합친 것이다.
오류 응답 본문은 공통으로 `{"code": <HTTP 상태 코드>, "message": "<문구>"}`이며, API 4의 확정 실패에만 `"success": false`가 추가된다.
"오류 구분" 문자열은 원본 문서의 표에만 등장하고 응답 본문 필드로는 정의되어 있지 않았다. 구현은 D4 확정(2026-12-02)에 따라 본문 `error` 필드로 노출한다: `{"code": 400, "error": "INVALID_REQUEST", "message": "..."}`. 용이성 API에 먼저 적용하며, 다른 API 구현 시 같은 형식을 쓴다.

> 2026-12-07 변경(D19): API 2 의 `PARENTHESIS_SPAN_DETECTED`(원본 [표 9] 행) / `PROTECTED_SPAN_DETECTED`(D8 추가) 502 를 다시 발생시킨다. 2026-12-03~12-06 의 `overlapping_errors` 분리 반환(D14)은 철회됐다. 침범은 형식 오류와 같이 재검토(최대 2회, 처음 호출 포함 최대 3회 호출)한 뒤 남으면 실패한다.
>
> 2026-12-07 변경(D20): API 2 의 400 `INVALID_ERROR_RANGE` / `ERROR_TEXT_MISMATCH` 응답에는 항목별 `details` 배열이 덧붙는다(`index`, `start_idx`, `end_idx`, `error_text`, `error`, `reason`, 겹침·중복은 `with_index`). 예시는 `examples/api2-ease-reviews.invalid-spans.error.json`.
>
> 2026-12-07 변경(D22, D6 보충): API 2 의 502 `RESPONSE_TEXT_MISMATCH` 는 서버가 `error_text` 를 원문에서 채우므로 발생하지 않는다. HWP [표 9]와 이 표에서 API 2 항목을 제거했다(API 1 은 유지).

## 오류 구분 × API 매트릭스

| 오류 구분 | HTTP | API 1 정확성 | API 2 용이성 | API 3 조회 | API 4 저장 | API 5 삭제 | API 6 사용량 |
|---|---|:-:|:-:|:-:|:-:|:-:|:-:|
| `INVALID_REQUEST` | 400 | O | O | O | O | O | O |
| `INVALID_ERROR_RANGE` | 400 | O | O | | O | | |
| `ERROR_TEXT_MISMATCH` | 400 | O | O | | O | | |
| `INVALID_DATETIME` | 400 | | | | | | O |
| `INVALID_DATE_RANGE` | 400 | | | | | | O |
| `UNAUTHORIZED` | 401 | O | O | O | O | O | O |
| `FORBIDDEN` | 403 | O | O | O | O | O | O |
| `CASE_NOT_FOUND` | 404 | | | O | | O | |
| `INPUT_LIMIT_EXCEEDED` | 413 | O | O | | O | | |
| `INTERNAL_ERROR` | 500 | O | O | O | O | O | O |
| `INVALID_AI_RESPONSE` | 502 | O | O | | | | |
| `RESPONSE_TEXT_MISMATCH` | 502 | O | | | | | |
| `PARENTHESIS_SPAN_DETECTED` | 502 | | O | | | | |
| `PROTECTED_SPAN_DETECTED` | 502 | | O (D8 추가) | | | | |
| `RAG_UNAVAILABLE` | 503 | O | | | | | |
| `EXTERNAL_SERVICE_ERROR` | 503 | O | O | | | | |
| `DB_READ_FAILED` | 503 | | | O | | | |
| `DB_WRITE_FAILED` | 503 | | | | O | | |
| `INDEX_WRITE_FAILED` | 503 | | | | O | | |
| `DB_DELETE_FAILED` | 503 | | | | | O | |
| `SEARCH_DELETE_FAILED` | 503 | | | | | O | |
| `USAGE_STORE_UNAVAILABLE` | 503 | | | | | | O |
| `PROCESSING_TIMEOUT` | 504 | O | O | | O | O | |
| `QUERY_TIMEOUT` | 504 | | | O | | | O |

## 오류 구분별 message (API마다 문구가 다른 경우 모두 기재)

| 오류 구분 | HTTP | API | 오류 발생 상황 | message |
|---|---|---|---|---|
| `INVALID_REQUEST` | 400 | 1, 2 | JSON, 필수값, 유형 오류 | 입력 텍스트와 보호 구간의 필수값·유형을 확인해 주세요. |
| `INVALID_REQUEST` | 400 | 3 | JSON, rag_id 형식 오류 | 조회할 rag_id를 입력해 주세요. |
| `INVALID_REQUEST` | 400 | 4 | JSON, 필수값, 수정안 형식 오류 | 원문·단일 오류 구간·원문 문구·유형·대체 문구를 확인해 주세요. |
| `INVALID_REQUEST` | 400 | 5 | JSON, rag_id 누락 | 삭제할 rag_id를 입력해 주세요. |
| `INVALID_REQUEST` | 400 | 6 | JSON 오류 또는 start_at, end_at 누락 | 조회 시작 시각과 종료 시각을 모두 입력해 주세요. |
| `INVALID_ERROR_RANGE` | 400 | 1, 2 | 보호 구간 범위 오류 | 보호 구간의 시작·끝 위치를 확인해 주세요. |
| `INVALID_ERROR_RANGE` | 400 | 4 | 오류 구간 범위 오류 | 오류 시작·끝 위치를 확인해 주세요. |
| `ERROR_TEXT_MISMATCH` | 400 | 1, 2 | 보호 구간 원문 불일치 | 보호 구간의 error_text가 원문과 일치하지 않습니다. |
| `ERROR_TEXT_MISMATCH` | 400 | 4 | 오류 구간 원문 불일치 | error_text가 원문의 해당 구간과 일치하지 않습니다. |
| `INVALID_DATETIME` | 400 | 6 | 시각 형식, 날짜 오류 또는 시차 누락 | 조회 시각을 시간대가 포함된 ISO 8601 형식으로 입력해 주세요. |
| `INVALID_DATE_RANGE` | 400 | 6 | 조회 시작 시각이 종료 시각 이상 | 조회 시작 시각은 종료 시각보다 빨라야 합니다. |
| `UNAUTHORIZED` | 401 | 전체 | API 키 누락, 만료, 불일치 | API 인증 정보가 없거나 유효하지 않습니다. |
| `FORBIDDEN` | 403 | 1~5 | 해당 API 호출 권한 없음 | 해당 API를 호출할 권한이 없습니다. |
| `FORBIDDEN` | 403 | 6 | 해당 API 호출 권한 없음 | 사용량과 비용을 조회할 권한이 없습니다. |
| `CASE_NOT_FOUND` | 404 | 3 | 존재하지 않거나 삭제된 사례 | 해당 영역의 사례를 찾을 수 없습니다. |
| `CASE_NOT_FOUND` | 404 | 5 | 처음부터 존재하지 않은 사례 | 해당 영역의 사례를 찾을 수 없습니다. |
| `INPUT_LIMIT_EXCEEDED` | 413 | 1, 2 | 입력 크기 제한 초과 | 입력 텍스트가 허용 길이를 초과했습니다. |
| `INPUT_LIMIT_EXCEEDED` | 413 | 4 | 입력 크기 제한 초과 | 저장 입력이 허용 크기를 초과했습니다. |
| `INTERNAL_ERROR` | 500 | 전체 | 예상하지 못한 내부 처리 오류 | 서버 내부 오류로 요청을 처리하지 못했습니다. |
| `INVALID_AI_RESPONSE` | 502 | 1 | AI 응답 형식, 구간, 수정안, 참조 사례 오류 | AI 응답이 검토 결과 규격을 충족하지 않습니다. |
| `INVALID_AI_RESPONSE` | 502 | 2 | AI 응답 형식, 구간 오류 | AI 응답이 검토 결과 규격을 충족하지 않습니다. |
| `RESPONSE_TEXT_MISMATCH` | 502 | 1 | 응답 오류 구간 원문 불일치(참조 사례 포함) | AI 응답 또는 참조 사례의 error_text가 원문과 일치하지 않습니다. |
| `PARENTHESIS_SPAN_DETECTED` | 502 | 2 | AI 응답에 괄호 구간 포함 (재검토 후에도 남음) | AI 응답에 괄호 안 구간이 탐지 결과로 포함되었습니다. |
| `PROTECTED_SPAN_DETECTED` | 502 | 2 | AI 응답에 보호 구간 포함 (재검토 후에도 남음, D8 추가 코드) | AI 응답에 보호 구간이 탐지 결과로 포함되었습니다. |
| `RAG_UNAVAILABLE` | 503 | 1 | RAG 연결, 참조 조회 실패 | 참조 사례를 조회하지 못했습니다. |
| `EXTERNAL_SERVICE_ERROR` | 503 | 1, 2 | 외부 AI 서비스 호출 실패 | 외부 AI 서비스를 이용하지 못했습니다. |
| `DB_READ_FAILED` | 503 | 3 | 사례 저장소 조회 실패 | RAG 사례를 조회하지 못했습니다. |
| `DB_WRITE_FAILED` | 503 | 4 | 본문 DB 저장 실패 | 사례 본문을 저장하지 못했습니다. |
| `INDEX_WRITE_FAILED` | 503 | 4 | 검색 인덱스 반영 실패 | 사례의 검색 인덱스 반영에 실패했습니다. |
| `DB_DELETE_FAILED` | 503 | 5 | 본문 삭제 실패 | 사례 본문을 삭제하지 못했습니다. |
| `SEARCH_DELETE_FAILED` | 503 | 5 | 검색 인덱스, 캐시 삭제 실패 | 사례의 검색 인덱스 또는 캐시 삭제에 실패했습니다. |
| `USAGE_STORE_UNAVAILABLE` | 503 | 6 | 사용량, 비용 기록 저장소 조회 실패 | 사용량과 비용 기록을 조회하지 못했습니다. |
| `PROCESSING_TIMEOUT` | 504 | 1, 2 | 외부 응답, 내부 처리 시간 초과 | AI 검토 처리 시간이 초과되었습니다. |
| `PROCESSING_TIMEOUT` | 504 | 4 | 저장 처리 시간 초과 | 저장 처리 시간이 초과되었습니다. 동일한 입력 내용으로 다시 요청해 주세요. |
| `PROCESSING_TIMEOUT` | 504 | 5 | 삭제 처리 시간 초과 | 삭제 처리 시간이 초과되었습니다. 같은 rag_id로 다시 요청해 주세요. |
| `QUERY_TIMEOUT` | 504 | 3 | 조회 처리 시간 초과 | RAG 사례 조회 시간이 초과되었습니다. |
| `QUERY_TIMEOUT` | 504 | 6 | 사용량 조회 처리시간 한도 초과 | 사용량과 비용 조회 시간이 초과되었습니다. |

## 오류 응답 예시 (원본)

| API | 예시 |
|---|---|
| 1, 2 | `{"code": 400, "message": "입력 텍스트와 보호 구간의 필수값·유형을 확인해 주세요."}` |
| 3 | `{"code": 400, "message": "조회할 rag_id를 입력해 주세요."}` |
| 4 | `{"success": false, "code": 400, "message": "원문·단일 오류 구간·원문 문구·유형·대체 문구를 확인해 주세요."}` |
| 5 | `{"code": 400, "message": "삭제할 rag_id를 입력해 주세요."}` |
| 6 | `{"code": 400, "message": "조회 시작 시각은 종료 시각보다 빨라야 합니다."}` |
