# API 1. 정확성 검토 AI 모델 API

`POST /api/v1/accuracy/reviews`

현재 공문 전체와 사람이 이미 수정한 보호 구간(protected_spans)을 입력합니다. 오류 추출과 수정안 생성을 한 요청에서 처리합니다.

- 예시 파일: [examples/api1-accuracy-reviews.request.json](examples/api1-accuracy-reviews.request.json), [examples/api1-accuracy-reviews.response.json](examples/api1-accuracy-reviews.response.json)
- 원본 문서 제목: 2. 정확성 검토 AI 모델 API (API 1)
- 원본 문서 2장 (2.1 입력값, 2.2 출력값, 2.3 오류 상황 및 반환)

## 2.1 입력값

### 입력 JSON

```json
{
  "text": "우리 시는 주민의 독서 활동을 장려하기 위해 올해 독서문화 확산 사업의 참여 기관을 선정하였읍니다. 선정된 기관에는 행사 운영비와 홍보 자료를 지원하며, 우수 활동 기관에는 상금 20만 원을 지급합니다. 참여 기관은 오는 11월 30일까지 운영 계획서와 담당자 연락처를 시청 문화정책과에 제출해 주시기 바람니다. 자세한 신청 절차는 시 누리집의 공지 사항에서 확인할 수 있으며, 관련 자료는 각 주민자치센터에도 배포할 예정입니다. 담당 부서는 신청서의 누락 항목을 확인한 뒤 접수 결과를 개별적으로 않내하고, 사업 종료 후에는 참여 기관의 의견을 모아 다음 연도 운영 계획에 반영하겠습니다.",
  "protected_spans": [
    {
      "start_idx": 221, "end_idx": 227, "error_text": "주민자치센터"
    }
  ]
}
```

protected_spans에는 보호 구간의 위치와 원문 문구만 전달합니다. 서버는 text[start_idx:end_idx]가 error_text와 같은지 먼저 확인하며, 다르면 검토하지 않고 HTTP 400 ERROR_TEXT_MISMATCH를 반환합니다. AI는 보호 구간과 겹치는 오류를 반환하지 않습니다.

예시 문단의 길이는 입력 제한을 뜻하지 않습니다. 최대 입력 길이와 처리 시간은 실제 적용 환경에 맞춰 별도 협의합니다.

### [표 4] 입력 JSON 항목 설명

| JSON key | 의미와 값 설명 |
|---|---|
| `text` | 검토 시점의 공문 전체 문자열입니다. 길이는 문서마다 다르며 공백과 줄바꿈을 유지합니다. |
| `protected_spans` | 사람이 이미 수정을 마쳐 AI가 다시 검토, 수정하지 않아야 하는 구간 배열입니다. 작업 이력이 아닌 현재 본문 기준 목록이며, 없으면 생략하거나 `[]`로 전달합니다. |
| `protected_spans[].start_idx` / `end_idx` | 현재 text의 Unicode 코드 포인트 위치입니다. 각 보호 구간의 필수값이며, 0부터 세고 시작은 포함, 끝은 제외합니다. |
| `protected_spans[].error_text` | text[start_idx:end_idx]에 해당하는 원문 문구이며 필수입니다. 원문과 다르면 HTTP 400 ERROR_TEXT_MISMATCH를 반환합니다. |

## 2.2 출력값

보호 구간 1개를 제외하고 신규 오류 3개를 반환하는 예시입니다. 각 오류 안에 위치, 원문 문구, 수정안, 설명, 참조 사례를 함께 제공합니다.

### 출력 JSON

```json
{
  "text": "우리 시는 주민의 독서 활동을 장려하기 위해 올해 독서문화 확산 사업의 참여 기관을 선정하였읍니다. 선정된 기관에는 행사 운영비와 홍보 자료를 지원하며, 우수 활동 기관에는 상금 20만 원을 지급합니다. 참여 기관은 오는 11월 30일까지 운영 계획서와 담당자 연락처를 시청 문화정책과에 제출해 주시기 바람니다. 자세한 신청 절차는 시 누리집의 공지 사항에서 확인할 수 있으며, 관련 자료는 각 주민자치센터에도 배포할 예정입니다. 담당 부서는 신청서의 누락 항목을 확인한 뒤 접수 결과를 개별적으로 않내하고, 사업 종료 후에는 참여 기관의 의견을 모아 다음 연도 운영 계획에 반영하겠습니다.",
  "errors": [
    {
      "start_idx": 47, "end_idx": 54, "error_text": "선정하였읍니다",
      "error_type": "어문 규범(한글 맞춤법 그 외)", "replacement_text": "선정하였습니다",
      "explanation": "종결 어미를 표준 표기인 습니다로 수정합니다.",
      "references": [
        {
          "text": "우리 구는 주민 참여 프로그램을 운영할 기관을 선정하였읍니다. 선정 결과와 향후 일정은 구청 홈페이지에서 확인하실 수 있습니다.",
          "start_idx": 26, "end_idx": 33, "error_text": "선정하였읍니다",
          "error_type": "어문 규범(한글 맞춤법 그 외)", "replacement_text": "선정하였습니다" } ] },
    {
      "start_idx": 169, "end_idx": 173, "error_text": "바람니다",
      "error_type": "어문 규범(오탈자)", "replacement_text": "바랍니다",
      "explanation": "요청을 나타내는 바랍니다로 오기를 수정합니다.",
      "references": [
        {
          "text": "문화센터 강좌에 참여하려는 주민께서는 신청서와 증빙 자료를 다음 주까지 제출해 주시기 바람니다. 접수 결과는 문자로 알려드립니다.",
          "start_idx": 48, "end_idx": 52, "error_text": "바람니다",
          "error_type": "어문 규범(오탈자)", "replacement_text": "바랍니다" } ] },
    {
      "start_idx": 279, "end_idx": 281, "error_text": "않내",
      "error_type": "어문 규범(오탈자)", "replacement_text": "안내",
      "explanation": "절차나 결과를 알려 주는 의미의 안내로 오기를 수정합니다.",
      "references": [
        {
          "text": "신청자는 행사 시작 10분 전까지 입구에 도착해 주시기 바랍니다. 현장 직원의 않내에 따라 접수한 뒤 지정된 좌석에 앉아 주십시오.",
          "start_idx": 44, "end_idx": 46, "error_text": "않내",
          "error_type": "어문 규범(오탈자)", "replacement_text": "안내" } ] }
  ]
}
```

### [표 5] 출력 JSON 항목 설명

| JSON key | 의미와 값 설명 |
|---|---|
| `text` | 입력 text를 공백과 줄바꿈까지 그대로 반환합니다. |
| `errors` | 기존 보호 구간과 겹치지 않는 신규 오류 후보 배열입니다. 후보가 없으면 `[]`입니다. |
| `errors[].start_idx` / `end_idx` | 응답 text 기준 오류 구간입니다. 0부터 세고 시작은 포함, 끝은 제외합니다. |
| `errors[].error_text` | text[start_idx:end_idx]에 해당하는 원문 문구입니다. 서버는 반환 전에 원문과 같은지 검증하며, 다르면 HTTP 502 RESPONSE_TEXT_MISMATCH를 반환합니다. |
| `errors[].error_type` | 해당 오류의 유형입니다. |
| `errors[].replacement_text` | 오류 구간을 대체할 단어, 문구입니다. 원문 전체 수정본을 넣지 않습니다. start_idx부터 end_idx 직전까지를 이 문자열로 바꾸며, 구간 삭제는 빈 문자열입니다. |
| `errors[].explanation` | 해당 오류를 어떻게 수정하는지와 그 이유입니다. AI 검토 응답에서는 비어 있지 않은 문자열입니다. |
| `errors[].references` | 이 오류의 참조 사례를 직접 담는 배열입니다. 참조 사례가 없으면 `[]`이며, 별도 ID 목록이나 최상위 참조 목록을 사용하지 않습니다. |
| `references[].text` | 참조 사례의 원문 전체입니다. 각 참조 사례는 바로 위 오류의 근거로 연결됩니다. |
| `references[].start_idx` / `end_idx` | 해당 참조 사례 text 기준 오류 시작, 끝 위치입니다. 검토 요청 본문의 인덱스와 구분합니다. |
| `references[].error_text` | 참조 사례 text[start_idx:end_idx]에 해당하는 원문 문구입니다. 사례 원문과 다르면 HTTP 502 RESPONSE_TEXT_MISMATCH를 반환합니다. |
| `references[].error_type` | 참조 사례의 단일 오류 유형입니다. |
| `references[].replacement_text` | 참조 사례의 해당 오류 구간을 대체할 단어, 문구입니다. 사례 원문 전체 수정본을 넣지 않습니다. |

references[]. 항목 설명은 errors[].references[]의 내부 필드에 해당합니다. 참조 사례에는 식별자를 넣지 않으며, 참조 사례 안에 다시 references를 중첩하지 않습니다.

유형은 어문 규범, 어법, 어법(그룹)의 프로토타입 세부 유형을 사용합니다. 저장값은 유형(세부 유형) 형식입니다.

오류가 없으면 errors: []를 반환합니다. 결과는 입력 당시 본문이 유지된 경우에 적용합니다. 예시의 참조 사례는 형식 설명용이며 운영 시 실제 조회 사례만 반환합니다. 사용량은 응답에 넣지 않고 API 6으로 조회합니다.

## 2.3 오류 상황 및 반환

code는 HTTP 상태 코드와 같은 정수이며, 오류 응답은 code와 message를 반환합니다.

### [표 6] 오류 상황 및 반환 코드

| 오류 발생 상황 | code (HTTP) | 오류 구분 | message |
|---|---|---|---|
| JSON, 필수값, 유형 오류 | 400 | `INVALID_REQUEST` | 입력 텍스트와 보호 구간의 필수값·유형을 확인해 주세요. |
| 보호 구간 범위 오류 | 400 | `INVALID_ERROR_RANGE` | 보호 구간의 시작·끝 위치를 확인해 주세요. |
| 보호 구간 원문 불일치 | 400 | `ERROR_TEXT_MISMATCH` | 보호 구간의 error_text가 원문과 일치하지 않습니다. |
| 입력 크기 제한 초과 | 413 | `INPUT_LIMIT_EXCEEDED` | 입력 텍스트가 허용 길이를 초과했습니다. |
| API 키 누락, 만료, 불일치 | 401 | `UNAUTHORIZED` | API 인증 정보가 없거나 유효하지 않습니다. |
| 해당 API 호출 권한 없음 | 403 | `FORBIDDEN` | 해당 API를 호출할 권한이 없습니다. |
| RAG 연결, 참조 조회 실패 | 503 | `RAG_UNAVAILABLE` | 참조 사례를 조회하지 못했습니다. |
| 외부 AI 서비스 호출 실패 | 503 | `EXTERNAL_SERVICE_ERROR` | 외부 AI 서비스를 이용하지 못했습니다. |
| AI 응답 형식, 구간, 수정안, 참조 사례 오류 | 502 | `INVALID_AI_RESPONSE` | AI 응답이 검토 결과 규격을 충족하지 않습니다. |
| 응답 오류 구간 원문 불일치(참조 사례 포함) | 502 | `RESPONSE_TEXT_MISMATCH` | AI 응답 또는 참조 사례의 error_text가 원문과 일치하지 않습니다. |
| 외부 응답, 내부 처리 시간 초과 | 504 | `PROCESSING_TIMEOUT` | AI 검토 처리 시간이 초과되었습니다. |
| 예상하지 못한 내부 처리 오류 | 500 | `INTERNAL_ERROR` | 서버 내부 오류로 요청을 처리하지 못했습니다. |

### 오류 반환 JSON 예시

```json
{"code": 400, "message": "입력 텍스트와 보호 구간의 필수값·유형을 확인해 주세요."}
```

## 구현 체크리스트 (원본 서술에서 도출)

1. 요청 파싱, 필수값, 타입 검증 → 400 `INVALID_REQUEST`
2. 각 보호 구간 `0 <= start_idx < end_idx <= len(text)` 검증 → 400 `INVALID_ERROR_RANGE`
3. 각 보호 구간 `text[start_idx:end_idx] == error_text` 검증 → 400 `ERROR_TEXT_MISMATCH` (이 단계 실패 시 AI 호출 없음)
4. 입력 길이 한도 → 413 `INPUT_LIMIT_EXCEEDED`
5. RAG 참조 조회 (실패 503 `RAG_UNAVAILABLE`) → 외부 AI 호출 (실패 503 `EXTERNAL_SERVICE_ERROR`, 시간 초과 504 `PROCESSING_TIMEOUT`)
6. AI 응답 검증: 규격 위반 → 502 `INVALID_AI_RESPONSE`; `errors[]`와 `references[]` 모두 `error_text` 대조 → 502 `RESPONSE_TEXT_MISMATCH`; 보호 구간과 겹치는 오류는 반환하지 않음
7. 응답 `text`는 입력을 그대로 반환, `explanation`은 비어 있지 않아야 하며 `references`는 없으면 `[]`
8. 토큰, 비용은 응답에 넣지 않고 API 6 기록에 적재 (실패 요청도 비용이 발생했다면 기록)
