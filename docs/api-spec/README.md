# AI 기능별 API 명세서

| 항목 | 내용 |
|---|---|
| 사업명 | 공공언어 진단, 관리 통합 지원 시스템 개발 |
| 문서명 | AI 기능별 API 명세서 |
| 문서번호 | PLD-DS-02-13 |
| 문서버전 | 1.00 |
| 작성자 / 작성일자 | 이상호 / 2026년 11월 23일 |

이 디렉터리는 원본 HWP 명세서의 내용을 FastAPI 구현에 쓰기 좋은 형태로 옮긴 것이다.
원본 문서의 서술은 가능한 한 그대로 유지했고, 구현 관점의 메모는 `구현 메모` 절에 따로 적었다.

### 제, 개정 이력

| 버전/릴리스 | 작성일자 | 작성자 | 개요 | 승인자 |
|---|---|---|---|---|
| 0.1 | 2026-11-23 | 이상호 | 초안 작성 | |

## 문서 구성

| 파일 | 내용 |
|---|---|
| [README.md](README.md) | 개요, 공통 규칙, API 목록, 구현 메모 (원본 1장) |
| [01-accuracy-reviews.md](01-accuracy-reviews.md) | API 1 정확성 검토 AI 모델 API (원본 2장) |
| [02-ease-reviews.md](02-ease-reviews.md) | API 2 용이성 검토 AI 모델 API (원본 3장) |
| [03-accuracy-rag-examples-query.md](03-accuracy-rag-examples-query.md) | API 3 정확성 RAG DB 조회 API (원본 4장) |
| [04-accuracy-rag-examples-create.md](04-accuracy-rag-examples-create.md) | API 4 정확성 RAG DB 저장 API (원본 5장) |
| [05-accuracy-rag-examples-delete.md](05-accuracy-rag-examples-delete.md) | API 5 정확성 RAG 사례 삭제 API (원본 6장) |
| [06-usage-query.md](06-usage-query.md) | API 6 기간별 토큰과 비용 조회 API (원본 7장) |
| [error-codes.md](error-codes.md) | 6개 API의 오류 코드를 한 표로 통합 |
| [deviations.md](deviations.md) | 명세와 현재 구현이 어긋나는 지점의 단일 기록. 개정 이력 포함 |
| [examples/](examples/) | 원본의 입력, 출력 JSON 예시를 그대로 옮긴 파일. 테스트 픽스처로 사용 가능 |

## 1. 개요 (원본 1장)

텍스트 문자열 1개는 검토 대상 공문 1개 전체 내용입니다. 정확성, 용이성 검토에는 사람이 수정한 현재 본문과 보호 구간(protected_spans)을 함께 입력하며, 보호 구간이 없으면 생략하거나 빈 배열로 전달합니다. 보호 구간은 사람이 이미 수정을 마쳐 AI가 다시 수정하지 않아야 하는 부분입니다.

정확성 검토는 오류 구간, 유형, 수정안, 수정 이유를 오류별로 연결하여 한 번에 반환하고, 용이성 검토는 탐지 구간만 반환합니다. 위치는 start_idx, end_idx로, 해당 위치의 원문 문구는 error_text로 나타냅니다. 위치는 입력 원문의 Unicode 코드 포인트 기준이며, 0부터 세고 시작은 포함, 끝은 제외합니다. 서버는 입력과 출력 모두에서 error_text가 text[start_idx:end_idx]와 같은지 검증하고, 다르면 오류를 반환합니다.

RAG는 정확성 검토에만 사용합니다. RAG 사례 1건은 원문 1개와 확정 오류 1개로 구성합니다. 서버가 저장 시 rag_id를 발급하며, 저장과 검색 인덱스 반영을 마친 뒤 성공 여부와 입력 순서에 대응하는 rag_id 목록을 반환합니다.

### 공통 규칙 요약

- 모든 API는 `POST`이며 요청, 응답 본문은 JSON이다.
- 구간 표현은 `start_idx`(포함), `end_idx`(제외), `error_text` 세 값을 항상 함께 쓴다. 인덱스는 **Unicode 코드 포인트** 기준 0-base다. (Python `str` 슬라이스와 같음. UTF-16 코드 유닛이나 바이트 기준이 아님.)
- 서버는 입력 구간은 HTTP 400 `ERROR_TEXT_MISMATCH`로 `error_text == text[start_idx:end_idx]`를 검증한다. AI 응답 구간은 API 1에서 HTTP 502 `RESPONSE_TEXT_MISMATCH`로 검증하고, API 2는 서버가 `error_text`를 원문에서 채우므로 이 오류가 없다(D6, D22).
- 오류 응답은 명세 원문 기준 `{"code": <HTTP 상태 코드와 같은 정수>, "message": "<문구>"}`다. API 4(저장)의 확정 실패에는 `"success": false`가 추가된다. 구현은 D4 확정에 따라 오류 구분을 담는 `error` 필드를 더해 `{"code", "error", "message"}` 로 반환한다.
- 사용량(토큰, 비용)은 검토, 저장 응답에 넣지 않고 API 6으로만 조회한다.
- 예시 문단의 길이는 입력 제한을 뜻하지 않는다. 최대 입력 길이, 처리 시간은 실제 적용 환경에 맞춰 별도 협의한다.

## 1.1 API 목록

### [표 3] API 목록

| # | API | 엔드포인트 | 입력 | 출력 |
|---|---|---|---|---|
| 1 | 정확성 검토 AI 모델 API | `POST /api/v1/accuracy/reviews` | 현재 원문, 보호 구간 | 오류 구간, 원문 문구, 유형, 수정안, 이유, 참조 사례 |
| 2 | 용이성 검토 AI 모델 API | `POST /api/v1/ease/reviews` | 현재 원문(괄호 포함 가능), 보호 구간 | 오류 구간, 원문 문구 |
| 3 | 정확성 RAG DB 조회 API | `POST /api/v1/accuracy/rag-examples/query` | 사례 ID rag_id | 정확성 저장 사례 |
| 4 | 정확성 RAG DB 저장 API | `POST /api/v1/accuracy/rag-examples` | 원문, 단일 오류 사례 여러 건 | 성공 여부, 저장 사례 rag_id 목록 |
| 5 | 정확성 RAG 사례 삭제 API | `POST /api/v1/accuracy/rag-examples/delete` | 사례 ID rag_id | 삭제한 ID와 deleted 상태 |
| 6 | 기간별 토큰과 비용 조회 API | `POST /api/v1/usage/query` | 조회 시작, 종료 시각 | 기간 합계와 요청별 토큰, 비용 |

## 데이터 모델 요약 (구현용)

원본 문서 전체에서 반복되는 구조를 정리한 것이다. 각 API 문서의 표가 정본이다.

```text
Span                       # 구간 공통
  start_idx: int           # 0-base, 포함
  end_idx: int             # 제외
  error_text: str          # text[start_idx:end_idx]와 같아야 함

ProtectedSpan = Span       # API 1, 2 입력 protected_spans[]

AccuracyReference          # API 1 출력 errors[].references[]
  text: str                # 참조 사례 원문 전체
  + Span                   # 참조 사례 text 기준
  error_type: str
  replacement_text: str    # 식별자(rag_id) 없음, references 중첩 없음

AccuracyError              # API 1 출력 errors[]
  + Span                   # 응답 text 기준
  error_type: str
  replacement_text: str    # 구간 삭제는 ""
  explanation: str         # 비어 있지 않음
  references: AccuracyReference[]   # 없으면 []

EaseError = Span           # API 2 출력 errors[] (보호·괄호 구간을 침범한 결과는 반환하지 않고 502, D19)

ProtectedSpanDetail        # API 2 400 보호 구간 오류의 details[] (D20, 2026-12-07)
  index: int               # protected_spans 배열 위치
  start_idx, end_idx, error_text   # 요청 값 그대로
  error: "INVALID_ERROR_RANGE" | "ERROR_TEXT_MISMATCH"
  reason: "out_of_range" | "text_mismatch" | "overlapping" | "duplicate"
  with_index?: int         # overlapping / duplicate 일 때 상대 항목 위치

RagExampleInput            # API 4 입력 items[]
  text: str
  + Span
  error_type: str
  replacement_text: str

RagExample                 # API 3 출력
  text: str
  rag_id: str
  + Span
  error_type: str
  replacement_text: str

Usage                      # API 6 summary.usage / records[].usage
  ai_model: {tokens: int, cost: str}
  rag:      {tokens: int, cost: str}
  total_tokens: int
  total_cost: str          # 소수점 6자리 문자열
  currency: "KRW"

ErrorResponse
  code: int                # HTTP 상태 코드와 동일
  message: str
  success?: false          # API 4 확정 실패에만
```

## 구현 메모 (원본에 없는 내용, 협의, 결정 필요)

원본 문서가 "별도 협의" 또는 미기재로 남긴 항목이다. FastAPI 구현 시 설정값이나 결정 사항으로 다뤄야 한다.

1. **인증 방식**: 오류 표에 "API 키 누락, 만료, 불일치 → 401 UNAUTHORIZED", "호출 권한 없음 → 403 FORBIDDEN"만 있고 헤더 이름, 키 발급 방식은 없다.
2. **입력 크기 제한**: 413 `INPUT_LIMIT_EXCEEDED`가 정의되어 있으나 한도 값은 "별도 협의". API 4는 원문 길이, 일괄 건수, 전체 요청 크기도 협의 대상.
3. **처리 시간 한도**: 504 `PROCESSING_TIMEOUT` / `QUERY_TIMEOUT`의 기준 시간 미정.
4. **오류 구분 코드의 응답 노출** (확정 2026-12-02, D4): 본문에 `error` 필드를 추가해 `{"code", "error", "message"}` 로 반환한다. 상세는 `deviations.md` D4.
5. **error_type 값 집합**: "어문 규범, 어법, 어법(그룹)의 프로토타입 세부 유형을 사용하며, 저장값은 `유형(세부 유형)` 형식"이라고만 되어 있다. 예시에 나온 값은 `어문 규범(한글 맞춤법 그 외)`, `어문 규범(오탈자)`. 전체 목록은 별도 자료가 필요하다.
6. **rag_id 형식**: 예시는 `RAG-A-001`. 발급 규칙(접두어 `A`의 의미, 자릿수, 순번 재사용 여부)은 미기재.
7. **API 4 중복 판정**: `text, start_idx, end_idx, error_type, replacement_text`가 모두 같으면(삭제된 사례 제외, text는 공백, 줄바꿈까지 비교) 신규 생성 없이 기존 rag_id를 반환해야 한다. 같은 요청 안에서 동일 사례가 반복되면 rag_ids에도 같은 ID가 반복된다.
8. **API 4 시간 초과 응답**: 저장 결과가 불명확한 504에는 `success: false`를 붙이지 않는다. 그 외 확정 실패에는 붙인다.
9. **API 5 멱등성**: 이미 삭제한 사례의 재요청은 같은 결과(`deleted`)를 반환하고, 처음부터 없던 사례만 404다. 삭제 시작 시 검색에서 먼저 제외하고, 후속 삭제가 실패해도 검색 제외 상태를 유지한다.
10. **API 2 보호 구간 침범** (2026-12-07 D19, 2026-12-03 D14 철회): 괄호, 사용자 보호 구간과 겹치는 AI 탐지가 하나라도 남으면 [표 9]대로 502(`PARENTHESIS_SPAN_DETECTED` / `PROTECTED_SPAN_DETECTED`, 위치순 첫 침범 항목 기준)로 요청 전체를 실패시킨다. 다만 침범 구간을 피드백으로 알려 재검토(최대 2회, 처음 호출 포함 최대 3회 호출)한 뒤 실패한다. 괄호 정의는 반각, 전각 소괄호, 중첩은 가장 바깥 쌍이며 짝 불일치는 입력 400이다. 보호 구간 입력 오류 400에는 항목별 `details`가 붙는다(D20).
11. **API 6 집계 기준**: 요청 **종료 시각**(`completed_at`) 기준, `start_at` 포함, `end_at` 제외. 비용이 발생한 실패 요청도 포함한다. 기록이 없으면 HTTP 200에 `request_count: 0`, `records: []`, 합계 0.
12. **비용 표현**: 모든 `cost` 값은 소수점 6자리 **문자열**(예: `"3.900000"`), 통화는 `KRW`.
13. **원본 문서의 사소한 불일치**: 표지 문서버전은 1.00인데 제, 개정 이력은 0.1 초안이다. API 2 예시의 보호 구간 `QR`(184~186)은 괄호 구간 `(QR 코드)` 안에 있어 어차피 탐지 대상이 아니다. 표 번호가 [표 3]부터 시작한다(표 1, 2는 표지의 문서정보, 이력표로 추정).