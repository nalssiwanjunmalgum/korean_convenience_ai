# API 2. 용이성 검토 AI 모델 API

`POST /api/v1/ease/reviews`

현재 공문 전체와 사람이 이미 수정한 보호 구간(protected_spans)을 입력합니다. 본문에는 괄호로 묶인 구간이 포함될 수 있으며, 괄호 구간은 탐지하지 않습니다.

- 예시 파일: [examples/api2-ease-reviews.request.json](examples/api2-ease-reviews.request.json), [examples/api2-ease-reviews.response.json](examples/api2-ease-reviews.response.json)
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

protected_spans에는 보호 구간의 위치와 원문 문구만 전달합니다. 서버는 text[start_idx:end_idx]가 error_text와 같은지 먼저 확인하며, 다르면 AI 모델을 호출하지 않고 HTTP 400 ERROR_TEXT_MISMATCH를 반환합니다. AI에는 보호 구간을 지적하지 않도록 지시합니다. 실제 침범 결과가 나오면 서버가 `overlapping_errors`로 분리해 반환합니다(2026-12-03 변경).

괄호 구간은 소괄호 "("부터 ")"까지이며 괄호 문자를 포함합니다. 예시의 "(QR 코드)"처럼 괄호 안의 표현은 탐지하지 않습니다.

예시 문단의 길이는 입력 제한을 뜻하지 않습니다. 최대 입력 길이와 처리 시간은 실제 적용 환경에 맞춰 별도 협의합니다.

### [표 7] 입력 JSON 항목 설명

| JSON key | 의미와 값 설명 |
|---|---|
| `text` | 검토 시점의 공문 전체 문자열입니다. 길이는 문서마다 다르며 공백과 줄바꿈을 유지합니다. 괄호로 묶인 구간을 포함할 수 있습니다. |
| `protected_spans` | 사람이 이미 수정을 마쳐 AI가 다시 검토, 수정하지 않아야 하는 구간 배열입니다. 작업 이력이 아닌 현재 본문 기준 목록이며, 없으면 생략하거나 `[]`로 전달합니다. |
| `reasoning_effort` | 선택 항목. `low`, `medium`, `high` 중 하나이며 생략하면 `medium`입니다. 서버가 LLM 요청의 동일 이름 매개변수로 전달합니다. null, 허용하지 않은 값은400이며 LLM을 호출하지 않습니다. |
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
  ],
  "overlapping_errors": []
}
```

### [표 8] 출력 JSON 항목 설명

| JSON key | 의미와 값 설명 |
|---|---|
| `text` | 입력 text를 공백과 줄바꿈까지 그대로 반환합니다. |
| `errors` | 보호 구간, 괄호 구간과 겹치지 않는 탐지 결과 배열입니다. 결과가 없으면 `[]`입니다. |
| `errors[].start_idx` / `end_idx` | 응답 text 기준 탐지 구간입니다. 0부터 세고 시작은 포함, 끝은 제외합니다. |
| `errors[].error_text` | 서버가 좌표 양끝 공백을 제거한 뒤 text[start_idx:end_idx]에서 채운 문구입니다. |
| `overlapping_errors` | 괄호 또는 사용자 보호 구간을 침범한 AI 탐지 결과입니다. 없으면 `[]`이며, 침범만으로 요청을 실패시키지 않습니다. |
| `overlapping_errors[].start_idx` / `end_idx` / `error_text` | 비침범 결과와 동일한 좌표, 문구 규칙을 사용합니다. 침범한 구간 전체를 보존하며 잘라내지 않습니다. |
| `overlapping_errors[].overlap_types` | `parenthesis`(괄호), `protected_span`(사용자 보호) 중 해당하는 종류의 배열입니다. 둘 다 침범하면 둘 다 표시합니다. |

이 API는 AI가 이해하기 어렵다고 판단한 외국어, 외래어 등의 표현만 탐지합니다.

2026-12-03 사용자 변경: 반환 전에 각 결과가 괄호, 사용자 보호 구간과 겹치는지 검사하고, 비침범 결과는 `errors`, 침범 결과는 `overlapping_errors`에 나누어 HTTP200으로 반환합니다. 전부 침범한 경우에도 `errors: []`와 침범 배열을 반환합니다. 각 배열은 동일 좌표 중복 제거 후 위치순으로 정렬합니다. 서로 일부 겹치는 서로 다른 AI 좌표는 합치지 않습니다.

침범이 섞인 응답 예시는 [별도 JSON](examples/api2-ease-reviews.overlap.response.json)을 참고합니다. 이 예시에서 입력의 사용자 보호 구간은 `[0,3)`의 `전담반`입니다.

AI 탐지가 전혀 없으면 `errors: []`, `overlapping_errors: []`를 함께 반환합니다. `errors`가 비어 있어도 침범 배열에 결과가 있을 수 있으므로 호출 측은 두 배열을 구분합니다. 결과는 입력 당시 본문이 유지된 경우에 적용합니다.

## 3.3 오류 상황 및 반환

code는 HTTP 상태 코드와 같은 정수이며, 오류 응답은 code와 message를 반환합니다.

> 구현 확정(D4, 2026-12-02): 오류 응답 본문에 오류 구분 문자열을 담는 `error` 필드를 추가한다. 본문은 `{"code", "error", "message"}` 세 필드다. 같은 HTTP 코드 안의 상황(예: 400의 INVALID_REQUEST / INVALID_ERROR_RANGE / ERROR_TEXT_MISMATCH)을 호출 시스템이 구분하기 위함이며, HWP 3.3 본문과 예시 JSON 보충이 필요하다.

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
| 응답 오류 구간 원문 불일치 | 502 | `RESPONSE_TEXT_MISMATCH` | AI 응답의 error_text가 원문과 일치하지 않습니다. |
| 외부 응답, 내부 처리 시간 초과 | 504 | `PROCESSING_TIMEOUT` | AI 검토 처리 시간이 초과되었습니다. |
| 예상하지 못한 내부 처리 오류 | 500 | `INTERNAL_ERROR` | 서버 내부 오류로 요청을 처리하지 못했습니다. |

### 오류 반환 JSON 예시

```json
{"code": 400, "message": "입력 텍스트와 보호 구간의 필수값·유형을 확인해 주세요."}
```

구현 응답 (D4 확정):

```json
{"code": 400, "error": "INVALID_REQUEST", "message": "입력 텍스트와 보호 구간의 필수값·유형을 확인해 주세요."}
```

## 구현 체크리스트 (원본 서술에서 도출)

1. 요청 파싱, 필수값, 타입 검증 → 400 `INVALID_REQUEST`
2. 보호 구간 범위 검증 → 400 `INVALID_ERROR_RANGE`; `error_text` 대조 → 400 `ERROR_TEXT_MISMATCH` (AI 미호출)
3. 입력 길이 한도 → 413 `INPUT_LIMIT_EXCEEDED`
4. 괄호 구간 계산: 반각, 전각 소괄호 포함, 중첩은 가장 바깥 쌍, 짝 불일치는400
5. 외부 AI 호출 (실패 503, 시간 초과 504). RAG는 사용하지 않음
6. AI 응답 검증: 잘못된 JSON, 좌표는502 `INVALID_AI_RESPONSE`; 보호, 괄호 침범은 오류 대신 별도 배열로 분류
7. 응답은 `text`(입력 그대로), 비침범 `errors[]`, 침범 `overlapping_errors[]`. 후자에는 `overlap_types`도 포함


### 추론 강도 예시 (2026-12-04)

```json
{"text":"리플릿을 배포합니다.","protected_spans":[],"reasoning_effort":"high"}
```

reasoning_effort를 생략하면 medium을 명시적으로 LLM에 전달합니다. 이 값은 text나 사용자 메시지에 섞지 않고 LLM Chat Completions 요청 최상위 필드로 전달합니다. 응답의text/errors/overlapping_errors 구조는 같습니다. 기존 추론 강도 미지정 호출과 기본동작이 달라집니다.
