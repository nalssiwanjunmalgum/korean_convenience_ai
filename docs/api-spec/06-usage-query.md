# API 6. 기간별 토큰과 비용 조회 API

`POST /api/v1/usage/query`

사용량과 비용을 조회할 시작, 종료 시각을 입력합니다.

- 예시 파일: [examples/api6-usage-query.request.json](examples/api6-usage-query.request.json), [examples/api6-usage-query.response.json](examples/api6-usage-query.response.json)
- 원본 문서 제목: 7. 기간별 토큰과 비용 조회 API (API 6)
- 원본 문서 7장 (7.1 입력값, 7.2 출력값, 7.3 오류 상황 및 반환)

## 7.1 입력값

### 입력 JSON

```json
{"start_at": "2026-11-02T00:00:00+09:00", "end_at": "2026-11-03T00:00:00+09:00"}
```

시각은 시간대가 포함된 형식으로 입력합니다. +09:00은 한국 시간의 시차입니다.

각 요청이 종료된 시각을 기준으로 집계하며, 비용이 발생한 실패 요청도 포함합니다.

API 1, 2 검토와 RAG 저장에 사용된 토큰과 비용을 모두 이 조회 결과에 포함합니다. 검토 API 응답에는 사용량을 넣지 않습니다.

### [표 19] 입력 JSON 항목 설명

| JSON key | 의미와 값 설명 |
|---|---|
| `start_at` | 조회 시작 시각입니다. 이 시각에 종료된 요청부터 포함합니다. |
| `end_at` | 조회 종료 시각입니다. 이 시각에 종료된 요청은 포함하지 않습니다. |

## 7.2 출력값

기간 합계와 요청별 사용량을 AI LLM 모델, RAG의 토큰 및 비용으로 구분하여 반환합니다.

### 출력 JSON

```json
{
  "summary": {
    "request_count": 4,
    "usage": {
      "ai_model": {"tokens": 1550, "cost": "3.900000"}, "rag": {"tokens": 80, "cost": "0.080000"},
      "total_tokens": 1630, "total_cost": "3.980000", "currency": "KRW"
    }
  },
  "records": [
    {
      "api": "accuracy/reviews", "completed_at": "2026-11-02T10:00:10+09:00",
      "usage": {
        "ai_model": {"tokens": 1440, "cost": "3.600000"}, "rag": {"tokens": 60, "cost": "0.060000"},
        "total_tokens": 1500, "total_cost": "3.660000", "currency": "KRW"
      }
    },
    {
      "api": "ease/reviews", "completed_at": "2026-11-02T10:03:10+09:00",
      "usage": {
        "ai_model": {"tokens": 110, "cost": "0.300000"}, "rag": {"tokens": 0, "cost": "0.000000"},
        "total_tokens": 110, "total_cost": "0.300000", "currency": "KRW"
      }
    },
    {
      "api": "accuracy/rag-examples", "completed_at": "2026-11-02T10:05:10+09:00",
      "usage": {
        "ai_model": {"tokens": 0, "cost": "0.000000"}, "rag": {"tokens": 20, "cost": "0.020000"},
        "total_tokens": 20, "total_cost": "0.020000", "currency": "KRW"
      }
    },
    {
      "api": "accuracy/rag-examples/query", "completed_at": "2026-11-02T10:06:10+09:00",
      "usage": {
        "ai_model": {"tokens": 0, "cost": "0.000000"}, "rag": {"tokens": 0, "cost": "0.000000"},
        "total_tokens": 0, "total_cost": "0.000000", "currency": "KRW"
      }
    }
  ]
}
```

API 1, 2, 4, 3을 차례로 한 번씩 처리한 예시입니다.

### [표 20] 출력 JSON 항목 설명

| JSON key | 의미와 값 설명 |
|---|---|
| `summary` | 조회 기간의 요청 건수와 사용량 합계입니다. |
| `summary.request_count` | 조회 기간에 집계된 요청 수입니다. 예시는 API 1, 2, 4, 3을 각각 한 번 호출한 4건입니다. |
| `summary.usage` | 조회 기간의 AI LLM 모델, RAG별 토큰 및 비용과 전체 합계입니다. |
| `records` | 요청별 사용량 기록입니다. 비용이 발생한 실패도 포함합니다. |
| `api` | 호출한 API의 경로입니다. /api/v1/ 뒤의 경로로 표시합니다. 예: accuracy/reviews |
| `completed_at` | 요청 종료 시각입니다. |
| `records[].usage` | 해당 요청의 AI LLM 모델, RAG별 토큰 및 비용과 합계입니다. summary.usage와 구조가 같습니다. |
| `usage.ai_model` | AI LLM 모델의 입력, 출력 사용량입니다. tokens는 토큰 합계, cost는 비용입니다. |
| `usage.rag` | RAG 검색, 저장 임베딩의 사용량입니다. tokens는 토큰 수, cost는 비용입니다. |
| `usage.total_tokens` | ai_model.tokens와 rag.tokens의 합계입니다. |
| `usage.total_cost` | ai_model.cost와 rag.cost의 합계입니다. 모든 cost 값은 소수점 6자리 문자열입니다. |
| `usage.currency` | 비용 통화입니다. KRW는 원화입니다. |

## 7.3 오류 상황 및 반환

code는 HTTP 상태 코드와 같은 정수이며, 오류 응답은 code와 message를 반환합니다.

### [표 21] 오류 상황 및 반환 코드

| 오류 발생 상황 | code (HTTP) | 오류 구분 | message |
|---|---|---|---|
| JSON 오류 또는 start_at, end_at 누락 | 400 | `INVALID_REQUEST` | 조회 시작 시각과 종료 시각을 모두 입력해 주세요. |
| 시각 형식, 날짜 오류 또는 시차 누락 | 400 | `INVALID_DATETIME` | 조회 시각을 시간대가 포함된 ISO 8601 형식으로 입력해 주세요. |
| 조회 시작 시각이 종료 시각 이상 | 400 | `INVALID_DATE_RANGE` | 조회 시작 시각은 종료 시각보다 빨라야 합니다. |
| API 키 누락, 만료, 불일치 | 401 | `UNAUTHORIZED` | API 인증 정보가 없거나 유효하지 않습니다. |
| 해당 API 호출 권한 없음 | 403 | `FORBIDDEN` | 사용량과 비용을 조회할 권한이 없습니다. |
| 사용량, 비용 기록 저장소 조회 실패 | 503 | `USAGE_STORE_UNAVAILABLE` | 사용량과 비용 기록을 조회하지 못했습니다. |
| 사용량 조회 처리시간 한도 초과 | 504 | `QUERY_TIMEOUT` | 사용량과 비용 조회 시간이 초과되었습니다. |
| 예상하지 못한 내부 처리 오류 | 500 | `INTERNAL_ERROR` | 서버 내부 오류로 요청을 처리하지 못했습니다. |

### 오류 반환 JSON 예시

```json
{"code": 400, "message": "조회 시작 시각은 종료 시각보다 빨라야 합니다."}
```

조회 기간에 기록이 없으면 HTTP 200, request_count: 0, records: [], 토큰, 비용 합계 0을 반환합니다.

## 구현 체크리스트 (원본 서술에서 도출)

1. `start_at`, `end_at` 둘 다 필수 → 400 `INVALID_REQUEST`; ISO 8601 + 시간대 오프셋 필수(naive datetime 거부) → 400 `INVALID_DATETIME`; `start_at < end_at` → 400 `INVALID_DATE_RANGE`
2. 집계 기준은 요청 **종료 시각** `completed_at`, 반개구간 `[start_at, end_at)`
3. 기록 대상: API 1, 2(AI 모델 + RAG 검색), API 4(RAG 저장 임베딩), 비용이 발생한 실패 요청. 예시에는 API 3 조회도 사용량 0으로 기록되어 있다
4. `api` 값은 `/api/v1/` 이후 경로 (`accuracy/reviews`, `ease/reviews`, `accuracy/rag-examples`, `accuracy/rag-examples/query`, …)
5. `cost`, `total_cost`는 소수점 6자리 **문자열**, `currency`는 `KRW`. 부동소수점 대신 Decimal로 합산
6. 기록 없음 → 200, `request_count: 0`, `records: []`, 합계 0 (`"0.000000"`)
