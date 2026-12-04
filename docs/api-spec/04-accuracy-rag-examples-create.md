# API 4. 정확성 RAG DB 저장 API

`POST /api/v1/accuracy/rag-examples`

AI 또는 사람이 작업한 최종 확정 오류를 1개씩 나누어 저장합니다. 아래는 API 1의 검토 예시에서 나온 오류 3개를 확정한 후 사례 3건으로 저장하는 입력입니다. rag_id는 서버가 저장 시 발급하고 출력으로 반환합니다.

- 예시 파일: [examples/api4-rag-examples-create.request.json](examples/api4-rag-examples-create.request.json), [examples/api4-rag-examples-create.response.json](examples/api4-rag-examples-create.response.json), [examples/api4-rag-examples-create.error.json](examples/api4-rag-examples-create.error.json)
- 원본 문서 제목: 5. 정확성 RAG DB 저장 API (API 4)
- 원본 문서 5장 (5.1 입력값, 5.2 출력값, 5.3 오류 상황 및 반환)

## 5.1 입력값

### 입력 JSON

```json
{
  "items": [
    {
      "text": "우리 시는 주민의 독서 활동을 장려하기 위해 올해 독서문화 확산 사업의 참여 기관을 선정하였읍니다. 선정된 기관에는 행사 운영비와 홍보 자료를 지원하며, 우수 활동 기관에는 상금 20만 원을 지급합니다. 참여 기관은 오는 11월 30일까지 운영 계획서와 담당자 연락처를 시청 문화정책과에 제출해 주시기 바람니다. 자세한 신청 절차는 시 누리집의 공지 사항에서 확인할 수 있으며, 관련 자료는 각 주민자치센터에도 배포할 예정입니다. 담당 부서는 신청서의 누락 항목을 확인한 뒤 접수 결과를 개별적으로 않내하고, 사업 종료 후에는 참여 기관의 의견을 모아 다음 연도 운영 계획에 반영하겠습니다.",
      "start_idx": 47, "end_idx": 54, "error_text": "선정하였읍니다",
      "error_type": "어문 규범(한글 맞춤법 그 외)", "replacement_text": "선정하였습니다"
    },
    {
      "text": "우리 시는 주민의 독서 활동을 장려하기 위해 올해 독서문화 확산 사업의 참여 기관을 선정하였읍니다. 선정된 기관에는 행사 운영비와 홍보 자료를 지원하며, 우수 활동 기관에는 상금 20만 원을 지급합니다. 참여 기관은 오는 11월 30일까지 운영 계획서와 담당자 연락처를 시청 문화정책과에 제출해 주시기 바람니다. 자세한 신청 절차는 시 누리집의 공지 사항에서 확인할 수 있으며, 관련 자료는 각 주민자치센터에도 배포할 예정입니다. 담당 부서는 신청서의 누락 항목을 확인한 뒤 접수 결과를 개별적으로 않내하고, 사업 종료 후에는 참여 기관의 의견을 모아 다음 연도 운영 계획에 반영하겠습니다.",
      "start_idx": 169, "end_idx": 173, "error_text": "바람니다",
      "error_type": "어문 규범(오탈자)", "replacement_text": "바랍니다"
    },
    {
      "text": "우리 시는 주민의 독서 활동을 장려하기 위해 올해 독서문화 확산 사업의 참여 기관을 선정하였읍니다. 선정된 기관에는 행사 운영비와 홍보 자료를 지원하며, 우수 활동 기관에는 상금 20만 원을 지급합니다. 참여 기관은 오는 11월 30일까지 운영 계획서와 담당자 연락처를 시청 문화정책과에 제출해 주시기 바람니다. 자세한 신청 절차는 시 누리집의 공지 사항에서 확인할 수 있으며, 관련 자료는 각 주민자치센터에도 배포할 예정입니다. 담당 부서는 신청서의 누락 항목을 확인한 뒤 접수 결과를 개별적으로 않내하고, 사업 종료 후에는 참여 기관의 의견을 모아 다음 연도 운영 계획에 반영하겠습니다.",
      "start_idx": 279, "end_idx": 281, "error_text": "않내",
      "error_type": "어문 규범(오탈자)", "replacement_text": "안내"
    }
  ]
}
```

### [표 13] 입력 JSON 항목 설명

| JSON key | 의미와 값 설명 |
|---|---|
| `items` | 저장할 사례 배열이며 한 건 이상입니다. 각 원소는 원문 1개와 오류 1개만 담습니다. |
| `items[].text` | 해당 단일 오류 위치의 기준 원문 전체입니다. 여러 오류가 같은 원문에 있으면 각 사례에 같은 text를 반복합니다. |
| `items[].start_idx` / `end_idx` | 같은 사례 text 기준 오류 위치이며 필수입니다. 0부터 세고 시작 포함, 끝 제외입니다. |
| `items[].error_text` | text[start_idx:end_idx]에 해당하는 원문 문구이며 필수입니다. 원문과 다르면 HTTP 400 ERROR_TEXT_MISMATCH를 반환하고 저장하지 않습니다. |
| `items[].error_type` | 해당 단일 오류의 확정 유형이며 필수입니다. |
| `items[].replacement_text` | 해당 오류 구간을 대체할 단어, 문구이며 필수입니다. 원문 전체 수정본을 넣지 않습니다. 구간 삭제는 빈 문자열입니다. |

검토 결과의 errors 중 최종 확정한 오류마다 사례 1건을 생성합니다. 입력에는 기준 원문, 오류 구간, 원문 문구(error_text), 오류 유형, replacement_text만 담으며, 저장 시 서버가 발급한 rag_id를 함께 보관합니다.

각 구간은 대체 전 기준 원문의 위치입니다. 같은 원문에 있는 오류를 나누어 저장할 때도 모든 사례의 인덱스는 그 원문 기준을 유지합니다. 확정, 기각 등 판단 상태 관리는 호출 시스템에서 수행합니다.

입력 원문 길이, 일괄 건수, 전체 요청 크기, 처리 시간은 협의하여 확정합니다.

## 5.2 출력값

요청한 모든 사례의 DB 저장과 검색 인덱스 반영이 완료되면 success: true와 rag_ids를 반환합니다. rag_ids는 입력 items와 같은 순서이며 같은 개수입니다. 반환된 ID는 이후 조회, 삭제에 사용합니다.

### 출력 JSON

```json
{"success": true, "rag_ids": ["RAG-A-001", "RAG-A-002", "RAG-A-003"]}
```

### [표 14] 출력 JSON 항목 설명

| JSON key | 의미와 값 설명 |
|---|---|
| `success` | 모든 사례의 저장, 검색 반영 완료 시 true입니다. 확정 실패 시 false와 오류 정보를 반환하며 rag_ids는 반환하지 않습니다. |
| `rag_ids` | 서버가 발급했거나 동일 사례에 대해 기존에 발급된 rag_id 배열입니다. 입력 items와 같은 순서, 같은 개수로 반환합니다. 예: rag_ids[0]은 items[0]에 해당합니다. 성공 응답에 포함됩니다. |

저장 중 실제 발생한 임베딩 토큰, 비용은 API 6 사용량 기록에 포함하며 저장 응답에는 넣지 않습니다. 전체 반영 전에는 신규 사례를 검색에 노출하지 않습니다.

## 5.3 오류 상황 및 반환

code는 HTTP 상태 코드와 같은 정수이며, 오류 응답은 code와 message를 반환합니다. 저장의 확정 실패에는 success: false를 함께 반환합니다.

### [표 15] 오류 상황 및 반환 코드

| 오류 발생 상황 | code (HTTP) | 오류 구분 | message |
|---|---|---|---|
| JSON, 필수값, 수정안 형식 오류 | 400 | `INVALID_REQUEST` | 원문·단일 오류 구간·원문 문구·유형·대체 문구를 확인해 주세요. |
| 오류 구간 범위 오류 | 400 | `INVALID_ERROR_RANGE` | 오류 시작·끝 위치를 확인해 주세요. |
| 오류 구간 원문 불일치 | 400 | `ERROR_TEXT_MISMATCH` | error_text가 원문의 해당 구간과 일치하지 않습니다. |
| 입력 크기 제한 초과 | 413 | `INPUT_LIMIT_EXCEEDED` | 저장 입력이 허용 크기를 초과했습니다. |
| API 키 누락, 만료, 불일치 | 401 | `UNAUTHORIZED` | API 인증 정보가 없거나 유효하지 않습니다. |
| 해당 API 호출 권한 없음 | 403 | `FORBIDDEN` | 해당 API를 호출할 권한이 없습니다. |
| 본문 DB 저장 실패 | 503 | `DB_WRITE_FAILED` | 사례 본문을 저장하지 못했습니다. |
| 검색 인덱스 반영 실패 | 503 | `INDEX_WRITE_FAILED` | 사례의 검색 인덱스 반영에 실패했습니다. |
| 저장 처리 시간 초과 | 504 | `PROCESSING_TIMEOUT` | 저장 처리 시간이 초과되었습니다. 동일한 입력 내용으로 다시 요청해 주세요. |
| 예상하지 못한 내부 처리 오류 | 500 | `INTERNAL_ERROR` | 서버 내부 오류로 요청을 처리하지 못했습니다. |

### 오류 반환 JSON 예시

```json
{"success": false, "code": 400, "message": "원문·단일 오류 구간·원문 문구·유형·대체 문구를 확인해 주세요."}
```

현재 저장된 text, start_idx, end_idx, error_type, replacement_text가 모두 같은 사례는 중복 생성하지 않고 기존 rag_id를 반환합니다. text는 공백, 줄바꿈까지 비교하며 삭제된 사례는 중복 대상으로 삼지 않습니다. 입력에 동일 사례가 반복되면 rag_ids에도 같은 ID가 해당 순서대로 반복될 수 있습니다. 응답 유실, 시간 초과 시 동일한 입력으로 다시 요청할 수 있으며, 저장 결과가 불명확한 시간 초과 응답에는 success: false를 붙이지 않습니다.

## 구현 체크리스트 (원본 서술에서 도출)

1. `items`는 1건 이상. 각 원소의 필수값(`text`, `start_idx`, `end_idx`, `error_text`, `error_type`, `replacement_text`) 검증 → 400 `INVALID_REQUEST`
2. 구간 범위 → 400 `INVALID_ERROR_RANGE`; `error_text` 대조 → 400 `ERROR_TEXT_MISMATCH`. 하나라도 실패하면 **전체를 저장하지 않음**
3. 중복 판정 키: `(text, start_idx, end_idx, error_type, replacement_text)`. 삭제된 사례는 제외. 중복이면 기존 `rag_id` 반환 (요청 안에서 반복되면 응답에도 반복)
4. 저장은 원자적: 모든 사례의 DB 저장 + 검색 인덱스 반영이 끝나야 `success: true`. 전체 반영 전에는 신규 사례를 검색에 노출하지 않음
5. 실패 응답: DB 저장 실패 503 `DB_WRITE_FAILED`, 인덱스 실패 503 `INDEX_WRITE_FAILED`에는 `success: false` 포함. 504 `PROCESSING_TIMEOUT`에는 `success` 필드 없음 (결과 불명확). 클라이언트는 동일 입력으로 재요청 가능하며 중복 판정으로 멱등 처리됨
6. 임베딩 토큰, 비용은 API 6 기록(`accuracy/rag-examples`)에 적재
