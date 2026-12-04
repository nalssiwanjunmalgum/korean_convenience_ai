# API 3. 정확성 RAG DB 조회 API

`POST /api/v1/accuracy/rag-examples/query`

조회할 RAG 사례 1건의 rag_id를 JSON으로 입력합니다.

- 예시 파일: [examples/api3-rag-examples-query.request.json](examples/api3-rag-examples-query.request.json), [examples/api3-rag-examples-query.response.json](examples/api3-rag-examples-query.response.json)
- 원본 문서 제목: 4. 정확성 RAG DB 조회 API (API 3)
- 원본 문서 4장 (4.1 입력값, 4.2 출력값, 4.3 오류 상황 및 반환)

## 4.1 입력값

### 입력 JSON

```json
{"rag_id": "RAG-A-001"}
```

### [표 10] 입력 JSON 항목 설명

| JSON key | 의미와 값 설명 |
|---|---|
| `rag_id` | 저장 API가 반환한 사례 ID입니다. 해당 영역의 사례를 지정할 때 사용합니다. |

## 4.2 출력값

API 1의 검토 예시에서 나온 첫 번째 오류를 저장한 사례 1건을 반환합니다. 저장한 원문과 단일 오류를 그대로 조회하며, 오류 구간의 원문 문구를 error_text로 함께 반환합니다.

### 출력 JSON

```json
{
  "text": "우리 시는 주민의 독서 활동을 장려하기 위해 올해 독서문화 확산 사업의 참여 기관을 선정하였읍니다. 선정된 기관에는 행사 운영비와 홍보 자료를 지원하며, 우수 활동 기관에는 상금 20만 원을 지급합니다. 참여 기관은 오는 11월 30일까지 운영 계획서와 담당자 연락처를 시청 문화정책과에 제출해 주시기 바람니다. 자세한 신청 절차는 시 누리집의 공지 사항에서 확인할 수 있으며, 관련 자료는 각 주민자치센터에도 배포할 예정입니다. 담당 부서는 신청서의 누락 항목을 확인한 뒤 접수 결과를 개별적으로 않내하고, 사업 종료 후에는 참여 기관의 의견을 모아 다음 연도 운영 계획에 반영하겠습니다.",
  "rag_id": "RAG-A-001", "start_idx": 47, "end_idx": 54, "error_text": "선정하였읍니다",
  "error_type": "어문 규범(한글 맞춤법 그 외)", "replacement_text": "선정하였습니다"
}
```

### [표 11] 출력 JSON 항목 설명

| JSON key | 의미와 값 설명 |
|---|---|
| `text` | 오류 위치의 기준 원문 전체입니다. |
| `rag_id` | 저장 API가 반환한 사례 ID입니다. 해당 영역의 사례를 지정할 때 사용합니다. |
| `start_idx` / `end_idx` | 같은 사례의 text 기준 오류 시작, 끝 위치입니다. 0부터 세고 시작은 포함, 끝은 제외합니다. |
| `error_text` | text[start_idx:end_idx]에 해당하는 원문 문구입니다. API 1 응답의 references[].error_text와 같은 형식입니다. |
| `error_type` | 해당 단일 오류의 유형입니다. |
| `replacement_text` | 해당 구간을 어떻게 고칠지 나타내는 대체 단어, 문구입니다. 원문 전체 수정본을 넣지 않으며, 구간 삭제는 빈 문자열입니다. |

## 4.3 오류 상황 및 반환

code는 HTTP 상태 코드와 같은 정수이며, 오류 응답은 code와 message를 반환합니다.

### [표 12] 오류 상황 및 반환 코드

| 오류 발생 상황 | code (HTTP) | 오류 구분 | message |
|---|---|---|---|
| JSON, rag_id 형식 오류 | 400 | `INVALID_REQUEST` | 조회할 rag_id를 입력해 주세요. |
| API 키 누락, 만료, 불일치 | 401 | `UNAUTHORIZED` | API 인증 정보가 없거나 유효하지 않습니다. |
| 해당 API 호출 권한 없음 | 403 | `FORBIDDEN` | 해당 API를 호출할 권한이 없습니다. |
| 존재하지 않거나 삭제된 사례 | 404 | `CASE_NOT_FOUND` | 해당 영역의 사례를 찾을 수 없습니다. |
| 사례 저장소 조회 실패 | 503 | `DB_READ_FAILED` | RAG 사례를 조회하지 못했습니다. |
| 조회 처리 시간 초과 | 504 | `QUERY_TIMEOUT` | RAG 사례 조회 시간이 초과되었습니다. |
| 예상하지 못한 내부 처리 오류 | 500 | `INTERNAL_ERROR` | 서버 내부 오류로 요청을 처리하지 못했습니다. |

### 오류 반환 JSON 예시

```json
{"code": 400, "message": "조회할 rag_id를 입력해 주세요."}
```

## 구현 체크리스트 (원본 서술에서 도출)

1. `rag_id` 누락, 형식 오류 → 400 `INVALID_REQUEST`
2. 삭제된 사례도 404 `CASE_NOT_FOUND` (API 5 삭제 후 조회 불가)
3. 응답은 저장 시 입력(`text`, 구간, `error_type`, `replacement_text`)에 `rag_id`를 더한 평면 객체
4. 조회 자체는 토큰, 비용이 발생하지 않지만 API 6 `records`에 `accuracy/rag-examples/query` 항목으로 기록된다(API 6 예시 참고, 사용량 0)
