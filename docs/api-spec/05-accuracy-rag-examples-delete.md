# API 5. 정확성 RAG 사례 삭제 API

`POST /api/v1/accuracy/rag-examples/delete`

해당 영역에서 삭제할 사례의 식별값을 JSON으로 입력합니다.

- 예시 파일: [examples/api5-rag-examples-delete.request.json](examples/api5-rag-examples-delete.request.json), [examples/api5-rag-examples-delete.response.json](examples/api5-rag-examples-delete.response.json)
- 원본 문서 제목: 6. 정확성 RAG 사례 삭제 API (API 5)
- 원본 문서 6장 (6.1 입력값, 6.2 출력값, 6.3 오류 상황 및 반환)

## 6.1 입력값

### 입력 JSON

```json
{"rag_id": "RAG-A-001"}
```

### [표 16] 입력 JSON 항목 설명

| JSON key | 의미와 값 설명 |
|---|---|
| `rag_id` | 저장 API가 반환한 사례 ID입니다. 해당 영역의 사례를 지정할 때 사용합니다. |

## 6.2 출력값

사례 본문과 연결된 벡터 인덱스, 캐시를 모두 삭제한 뒤 결과를 반환합니다.

### 출력 JSON

```json
{"rag_id": "RAG-A-001", "status": "deleted"}
```

### [표 17] 출력 JSON 항목 설명

| JSON key | 의미와 값 설명 |
|---|---|
| `rag_id` | 저장 API가 반환한 사례 ID입니다. 해당 영역의 사례를 지정할 때 사용합니다. |
| `status` | 삭제 완료 시 deleted입니다. |

삭제 시작 시 검색에서 제외하며 후속 삭제가 실패해도 검색 제외 상태를 유지합니다. 이미 삭제한 사례의 재요청은 같은 결과를 반환하고, 처음부터 존재하지 않은 사례는 HTTP 404입니다.

## 6.3 오류 상황 및 반환

code는 HTTP 상태 코드와 같은 정수이며, 오류 응답은 code와 message를 반환합니다.

### [표 18] 오류 상황 및 반환 코드

| 오류 발생 상황 | code (HTTP) | 오류 구분 | message |
|---|---|---|---|
| JSON, rag_id 누락 | 400 | `INVALID_REQUEST` | 삭제할 rag_id를 입력해 주세요. |
| API 키 누락, 만료, 불일치 | 401 | `UNAUTHORIZED` | API 인증 정보가 없거나 유효하지 않습니다. |
| 해당 API 호출 권한 없음 | 403 | `FORBIDDEN` | 해당 API를 호출할 권한이 없습니다. |
| 처음부터 존재하지 않은 사례 | 404 | `CASE_NOT_FOUND` | 해당 영역의 사례를 찾을 수 없습니다. |
| 본문 삭제 실패 | 503 | `DB_DELETE_FAILED` | 사례 본문을 삭제하지 못했습니다. |
| 검색 인덱스, 캐시 삭제 실패 | 503 | `SEARCH_DELETE_FAILED` | 사례의 검색 인덱스 또는 캐시 삭제에 실패했습니다. |
| 삭제 처리 시간 초과 | 504 | `PROCESSING_TIMEOUT` | 삭제 처리 시간이 초과되었습니다. 같은 rag_id로 다시 요청해 주세요. |
| 예상하지 못한 내부 처리 오류 | 500 | `INTERNAL_ERROR` | 서버 내부 오류로 요청을 처리하지 못했습니다. |

### 오류 반환 JSON 예시

```json
{"code": 400, "message": "삭제할 rag_id를 입력해 주세요."}
```

이 API는 저장 사례를 완전히 삭제합니다. 검토 화면의 주석 판단 상태는 호출 시스템에서 별도로 관리합니다.

## 구현 체크리스트 (원본 서술에서 도출)

1. `rag_id` 누락 → 400 `INVALID_REQUEST`
2. 존재 여부 판정: 처음부터 없던 ID만 404 `CASE_NOT_FOUND`. 이미 삭제된 ID는 200 `deleted` (멱등). 따라서 삭제 상태(soft-delete 표시 또는 삭제 이력)를 보관해야 한다
3. 순서: 검색 제외(플래그) → 본문 삭제(실패 503 `DB_DELETE_FAILED`) → 벡터 인덱스, 캐시 삭제(실패 503 `SEARCH_DELETE_FAILED`). 중간 실패 시에도 검색 제외 상태는 유지
4. 삭제된 사례는 API 3 조회 404, API 4 중복 판정 대상 제외, API 1 참조 사례에서 제외
