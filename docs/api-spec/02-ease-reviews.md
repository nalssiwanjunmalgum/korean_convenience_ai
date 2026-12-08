# API 2. 용이성 검토 AI 모델 API

`POST /api/v1/ease/reviews`

현재 공문 전체와 사람이 이미 수정한 보호 구간(protected_spans)을 입력합니다. 본문에는 괄호로 묶인 구간이 포함될 수 있으며, 괄호 구간은 탐지하지 않습니다.

- 예시 파일: [examples/api2-ease-reviews.request.json](examples/api2-ease-reviews.request.json), [examples/api2-ease-reviews.response.json](examples/api2-ease-reviews.response.json), 보호 구간 오류 예시 [examples/api2-ease-reviews.invalid-spans.request.json](examples/api2-ease-reviews.invalid-spans.request.json) → [examples/api2-ease-reviews.invalid-spans.error.json](examples/api2-ease-reviews.invalid-spans.error.json)
- 원본 문서 제목: 3. 용이성 검토 AI 모델 API (API 2)
- 원본 문서 3장 (3.1 입력값, 3.2 출력값, 3.3 오류 상황 및 반환)

## 3.1 입력값

### 입력 JSON

```json
{  "text": "우리 시는 주민의 생활 불편을 줄이기 위해 행정서비스 개선 사업을 추진합니다. 사업을 담당하는 전담반은 각 부서의 의견을 모아 세부 추진 일정을 정하고, 주민에게 제공할 리플릿을 다음 달부터 읍면동 행정복지센터에 배포할 예정입니다. 주민께서는 자료를 읽은 뒤 이해하기 어려운 내용이나 추가로 필요한 정보를 자료에 인쇄된 정보무늬(QR 코드)로 접속하여 알려 주시기 바랍니다. 담당 부서는 접수된 의견을 검토하여 안내 자료를 보완하고, 모든 부서가 같은 기준으로 민원을 처리할 수 있도록 지침을 마련하겠습니다. 최종 자료와 처리 節次는 시 누리집과 SNS에 공개하며, 도움이 필요한 주민에게는 전화 상담도 제공합니다.",
  "protected_spans": [
    {
      "start_idx": 53,"end_idx": 56,"error_text": "전담반"
    },
    {
      "start_idx": 184,"end_idx": 186,"error_text": "QR"
    },
    {
      "start_idx": 295,"end_idx": 297,"error_text": "節次"
    },
    {
      "start_idx": 306,"end_idx": 309,"error_text": "SNS"
    }
  ]
}
```

protected_spans에는 보호 구간의 위치와 원문 문구만 전달합니다. 서버는 text[start_idx:end_idx]가 error_text와 같은지 먼저 확인하며, 다르면 AI 모델을 호출하지 않고 HTTP 400 ERROR_TEXT_MISMATCH를 반환합니다. AI에는 보호 구간을 지적하지 않도록 지시합니다. 그래도 침범한 결과가 나오면 서버가 침범 구간을 알려 재검토를 요청하고, 재검토 후에도 남으면 HTTP 502(사용자 보호 구간 `PROTECTED_SPAN_DETECTED`, 괄호 구간 `PARENTHESIS_SPAN_DETECTED`)로 요청 전체를 실패시킵니다(D19, 2026-12-07. 2026-12-03~12-06의 `overlapping_errors` 분리 반환은 철회).

> 구현 확정(D20, 2026-12-07): 보호 구간이 여러 개일 때 서버는 목록 전체를 끝까지 검사하고, 400 응답의 `details` 배열에 잘못된 항목만 배열 위치(`index`)와 사유(`reason`)를 담아 돌려준다. 형식은 3.3 참고.

괄호 구간은 소괄호 "("부터 ")"까지이며 괄호 문자를 포함합니다. 예시의 "(QR 코드)"처럼 괄호 안의 표현은 탐지하지 않습니다.

예시 문단의 길이는 입력 제한을 뜻하지 않습니다. 최대 입력 길이와 처리 시간은 실제 적용 환경에 맞춰 별도 협의합니다.

### [표 7] 입력 JSON 항목 설명

| JSON key | 의미와 값 설명 |
|---|---|
| `text` | 검토 시점의 공문 전체 문자열입니다. 길이는 문서마다 다르며 공백과 줄바꿈을 유지합니다. 괄호로 묶인 구간을 포함할 수 있습니다. |
| `protected_spans` | 사람이 이미 수정을 마쳐 AI가 다시 검토, 수정하지 않아야 하는 구간 배열입니다. 작업 이력이 아닌 현재 본문 기준 목록이며, 없으면 생략하거나 `[]`로 전달합니다. |
| `protected_spans[].start_idx` / `end_idx` | 현재 text의 Unicode 코드 포인트 위치입니다. 각 보호 구간의 필수값이며, 0부터 세고 시작은 포함, 끝은 제외합니다. |
| `protected_spans[].error_text` | text[start_idx:end_idx]에 해당하는 원문 문구이며 필수입니다. 원문과 다르면 HTTP 400 ERROR_TEXT_MISMATCH를 반환합니다. |

## 3.2 출력값

보호 구간 1개와 괄호 구간을 제외하고 탐지 결과 1개를 반환하는 예시입니다. 용이성 검토는 RAG를 사용하지 않으므로 참조 사례를 반환하지 않습니다.

> 참고: 원본 설명은 "보호 구간 1개"라고 적었지만 예시 입력에는 보호 구간이 4개(전담반, QR, 節次, SNS) 있다. 어느 쪽이든 결과는 `리플릿` 1건이다.

### 출력 JSON

```json
{
  "text": "우리 시는 주민의 생활 불편을 줄이기 위해 행정서비스 개선 사업을 추진합니다. 사업을 담당하는 전담반은 각 부서의 의견을 모아 세부 추진 일정을 정하고, 주민에게 제공할 리플릿을 다음 달부터 읍면동 행정복지센터에 배포할 예정입니다. 주민께서는 자료를 읽은 뒤 이해하기 어려운 내용이나 추가로 필요한 정보를 자료에 인쇄된 정보무늬(QR 코드)로 접속하여 알려 주시기 바랍니다. 담당 부서는 접수된 의견을 검토하여 안내 자료를 보완하고, 모든 부서가 같은 기준으로 민원을 처리할 수 있도록 지침을 마련하겠습니다. 최종 자료와 처리 節次는 시 누리집과 SNS에 공개하며, 도움이 필요한 주민에게는 전화 상담도 제공합니다.",
  "errors": [
    {
      "start_idx": 95, "end_idx": 98, "error_text": "리플릿"
    }
  ]
}
```

### [표 8] 출력 JSON 항목 설명

| JSON key | 의미와 값 설명 |
|---|---|
| `text` | 입력 text를 공백과 줄바꿈까지 그대로 반환합니다. |
| `errors` | 탐지 결과 배열입니다. 결과가 없으면 `[]`입니다. 보호 구간, 괄호 구간과 겹치는 결과는 반환하지 않고 502로 실패시킵니다(D19). |
| `errors[].start_idx` / `end_idx` | 응답 text 기준 탐지 구간입니다. 0부터 세고 시작은 포함, 끝은 제외합니다. |
| `errors[].error_text` | 서버가 좌표 양끝 공백을 제거한 뒤 text[start_idx:end_idx]에서 채운 문구입니다. |

이 API는 AI가 이해하기 어렵다고 판단한 외국어, 외래어 등의 표현만 탐지합니다.

반환 전에 각 결과가 괄호, 사용자 보호 구간과 겹치는지 검사합니다(D19, 2026-12-07). 겹치는 결과가 하나라도 있으면 침범한 구간을 `validation_feedback`에 적어 AI에 재검토를 요청하고(형식 오류, 결과 간 겹침과 같은 재검토 횟수를 공유, 재검토 최대 2회로 처음 호출 포함 최대 3회 호출), 재검토 후에도 남으면 HTTP 502로 요청 전체를 실패시킵니다. 위치순 첫 침범 항목이 괄호 구간이면 `PARENTHESIS_SPAN_DETECTED`, 사용자 보호 구간이면 `PROTECTED_SPAN_DETECTED`이며, 한 구간이 둘 다 침범하면 괄호 침범으로 봅니다. 침범한 구간을 잘라 정상 결과로 바꾸지 않습니다. 2026-12-03 도입한 `overlapping_errors` 분리 반환(D14)은 철회했습니다.

`errors`는 동일 좌표 중복을 제거한 뒤 위치순으로 정렬합니다. AI 결과끼리 겹치면 재검토를 요청하고, 재검토 후에도 겹치면 겹친 구간들을 하나의 연속 구간으로 합칩니다(D18).

AI 탐지가 전혀 없으면 `errors: []`를 반환합니다. 결과는 입력 당시 본문이 유지된 경우에 적용합니다.

## 3.3 오류 상황 및 반환

code는 HTTP 상태 코드와 같은 정수이며, 오류 응답은 code와 message를 반환합니다.

> 구현 확정(D4, 2026-12-02): 오류 응답 본문에 오류 구분 문자열을 담는 `error` 필드를 추가한다. 본문은 `{"code", "error", "message"}` 세 필드다. 같은 HTTP 코드 안의 상황(예: 400의 INVALID_REQUEST / INVALID_ERROR_RANGE / ERROR_TEXT_MISMATCH)을 호출 시스템이 구분하기 위함이며, HWP 3.3 본문과 예시 JSON 보충이 필요하다.

> 구현 확정(D20, 2026-12-07): 보호 구간 입력 오류(400 `INVALID_ERROR_RANGE`, `ERROR_TEXT_MISMATCH`)에는 `details` 배열을 덧붙인다. 서버는 `protected_spans` 전체를 끝까지 검사하므로 호출 시스템이 한 번에 모두 고칠 수 있다. 항목마다 `index`(protected_spans 배열 위치), `start_idx`, `end_idx`, `error_text`(요청 값 그대로), `error`(그 항목의 오류 구분), `reason`(`out_of_range` 범위 밖, `text_mismatch` 원문 불일치, `overlapping` 다른 보호 구간과 겹침, `duplicate` 같은 좌표 중복)이 있다. 겹침, 중복은 두 항목을 모두 넣고 `with_index`로 상대 항목을 가리킨다. 범위 밖 항목은 원문 대조, 겹침 검사를 건너뛴다. 최상위 `error`는 `index`가 가장 앞선 항목의 것이다. 정상 항목은 `details`에 나오지 않고, 그 외 오류(400 `INVALID_REQUEST`, 413, 5xx)에는 `details` 키가 없다. 유형 오류(예: `start_idx`가 문자열)는 JSON 해석 단계의 `INVALID_REQUEST`라 범위에 들지 않는다. HWP 3.3 본문과 예시 JSON 보충이 필요하다.

### [표 9] 오류 상황 및 반환 코드

| 오류 발생 상황 | code (HTTP) | 오류 구분 | message |
|---|---|---|---|
| JSON, 필수값, 유형 오류 | 400 | `INVALID_REQUEST` | 입력 텍스트와 보호 구간의 필수값·유형을 확인해 주세요. |
| 보호 구간 범위 오류 | 400 | `INVALID_ERROR_RANGE` | 보호 구간의 시작·끝 위치를 확인해 주세요. |
| 보호 구간 원문 불일치 | 400 | `ERROR_TEXT_MISMATCH` | 보호 구간의 error_text가 원문과 일치하지 않습니다. |
| 입력 크기 제한 초과 | 413 | `INPUT_LIMIT_EXCEEDED` | 입력 텍스트가 허용 길이를 초과했습니다. |
| API 키 누락, 만료, 불일치 | 401 | `UNAUTHORIZED` | API 인증 정보가 없거나 유효하지 않습니다. |
| 해당 API 호출 권한 없음 | 403 | `FORBIDDEN` | 해당 API를 호출할 권한이 없습니다. |
| 외부 AI 서비스 호출 실패 | 503 | `EXTERNAL_SERVICE_ERROR` | 외부 AI 서비스를 이용하지 못했습니다. |
| AI 응답 형식, 구간 오류 | 502 | `INVALID_AI_RESPONSE` | AI 응답이 검토 결과 규격을 충족하지 않습니다. |
| AI 응답에 괄호 구간 포함 (재검토 후에도 남음) | 502 | `PARENTHESIS_SPAN_DETECTED` | AI 응답에 괄호 안 구간이 탐지 결과로 포함되었습니다. |
| AI 응답에 보호 구간 포함 (재검토 후에도 남음) | 502 | `PROTECTED_SPAN_DETECTED` | AI 응답에 보호 구간이 탐지 결과로 포함되었습니다. |
| 외부 응답, 내부 처리 시간 초과 | 504 | `PROCESSING_TIMEOUT` | AI 검토 처리 시간이 초과되었습니다. |
| 예상하지 못한 내부 처리 오류 | 500 | `INTERNAL_ERROR` | 서버 내부 오류로 요청을 처리하지 못했습니다. |

### 오류 반환 JSON 예시

```json
{"code": 400, "message": "입력 텍스트와 보호 구간의 필수값·유형을 확인해 주세요."}
```

> `PARENTHESIS_SPAN_DETECTED` 행은 원본 명세 행이고(2026-12-03~12-06 사이 D14로 잠시 제거), `PROTECTED_SPAN_DETECTED` 행은 D8(2026-12-02)에서 추가해 D19(2026-12-07)로 복귀한 행이다. HWP [표 9] 보충이 필요하다.

구현 응답 (D4 확정):

```json
{"code": 400, "error": "INVALID_REQUEST", "message": "입력 텍스트와 보호 구간의 필수값·유형을 확인해 주세요."}
```

보호 구간 오류 응답 (D20 확정, 요청 [예시](examples/api2-ease-reviews.invalid-spans.request.json)의 5개 구간 중 정상 1개를 제외한 4개가 `details`에 나온다. 전체는 [examples/api2-ease-reviews.invalid-spans.error.json](examples/api2-ease-reviews.invalid-spans.error.json)):

```json
{
  "code": 400,
  "error": "ERROR_TEXT_MISMATCH",
  "message": "보호 구간의 error_text가 원문과 일치하지 않습니다.",
  "details": [
    {"index": 1, "start_idx": 184, "end_idx": 186, "error_text": "qr", "error": "ERROR_TEXT_MISMATCH", "reason": "text_mismatch"},
    {"index": 2, "start_idx": 295, "end_idx": 297, "error_text": "節次", "error": "INVALID_ERROR_RANGE", "reason": "overlapping", "with_index": 3},
    {"index": 3, "start_idx": 296, "end_idx": 298, "error_text": "次는", "error": "INVALID_ERROR_RANGE", "reason": "overlapping", "with_index": 2},
    {"index": 4, "start_idx": 306, "end_idx": 400, "error_text": "SNS", "error": "INVALID_ERROR_RANGE", "reason": "out_of_range"}
  ]
}
```

## 구현 체크리스트 (원본 서술에서 도출)

1. 요청 파싱, 필수값, 타입 검증 → 400 `INVALID_REQUEST`
2. 보호 구간 전체 검증(AI 미호출): 범위 → 400 `INVALID_ERROR_RANGE`; `error_text` 대조 → 400 `ERROR_TEXT_MISMATCH`; 구간 간 겹침, 중복 → 400 `INVALID_ERROR_RANGE`. 잘못된 항목은 모두 `details`에(D20)
3. 입력 길이 한도(30,000 코드 포인트, D2, D23) → 413 `INPUT_LIMIT_EXCEEDED`
4. 괄호 구간 계산: 반각, 전각 소괄호 포함, 중첩은 가장 바깥 쌍, 짝 불일치는400
5. 외부 AI 호출 (실패 503, 시간 초과 504). RAG는 사용하지 않음
6. AI 응답 검증: 잘못된 JSON, 좌표는 502 `INVALID_AI_RESPONSE`; 괄호 침범 502 `PARENTHESIS_SPAN_DETECTED`; 보호 구간 침범 502 `PROTECTED_SPAN_DETECTED`. 세 가지와 결과 간 겹침은 사유를 피드백에 넣어 재검토(최대 2회, 처음 호출 포함 최대 3회 호출)한 뒤 실패(D16, D18, D19)
7. 응답은 `text`(입력 그대로), `errors[]`


### 2026-12-07 2차 보정 (D22)

HWP·발표 자료 정합성 검토에서 HWP 3장 안의 불일치 2건을 고치고 이 문서를 같은 내용으로 맞췄다. (1) 3.2 본문의 "재검토 최대 3회"는 3.1의 "재검토 포함 최대 3회 호출, 최악 180초"와 충돌하므로 "재검토 최대 2회(처음 호출을 포함해 한 요청에서 최대 3회 호출)"로 정정했다. 코드 `LLM_VALIDATION_ATTEMPTS=3`(처음 1회 + 재검토 2회)과 같다. (2) [표 9]의 502 `RESPONSE_TEXT_MISMATCH` 행은 3.2 본문대로 서버가 `error_text`를 원문에서 채우므로 발생할 수 없어 삭제했다(D6). API 1(정확성)의 같은 코드는 유지한다. [표 9] 504 행 설명은 "호출당 60초, 처음 호출 포함 최대 3회"다.

### 2026-12-08 3차 보정 (D23)

HWP 1208 판에서 3.1 본문과 [표 7]의 text 최대 길이를 20,000 → 30,000 코드 포인트로, 추론 강도 기본값을 medium → high 로 바꿨다([표 9] 413 행도 30,000 으로 맞춤). 코드 기본값 `EASE_MAX_INPUT_CHARS=30000`, `LLM_REASONING_EFFORT=high` 와 이 문서, deviations.md D2, D21 을 같은 값으로 고쳤다. 같은 보정에서 3장 서술문과 설명 셀의 가운뎃점을 쉼표로 바꿨고, [표 9] message 열의 API 메시지 문자열은 코드 `EASE_MESSAGES` 와 같아야 하므로 그대로 두었다.

### 추론 강도 (2026-12-04 D15 → 2026-12-07 D21)

2026-12-04 에 요청 선택 필드 `reasoning_effort`(low / medium / high, 생략 = medium)를 추가했으나(D15), 2026-12-07 에 요청 구조를 [표 7] 원형으로 되돌리고 필드를 제거했다(D21). 추론 강도는 서버 설정 `LLM_REASONING_EFFORT`(기본 high. 2026-12-08 D23, 그전 medium)로 정하며 재검토 호출에도 같은 값을 쓴다. 요청에 `reasoning_effort`가 들어 있어도 모르는 필드로 무시한다(D11). 이 값은 사용자 메시지에 섞지 않고 LLM Chat Completions 요청 최상위 필드로 전달한다. HWP 는 D15 를 반영한 적이 없으므로 수정 불필요.
