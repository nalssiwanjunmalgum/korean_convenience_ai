# 예시 JSON

원본 명세서의 입력, 출력, 오류 JSON 예시를 그대로 옮긴 파일이다. 각 API 문서의 코드블록과 같은 내용이며, 테스트 픽스처로 사용한다.

| 파일 | 내용 |
|---|---|
| `api1-accuracy-reviews.{request,response,error}.json` | API 1 정확성 검토. 보호 구간 1개, 오류 3개(참조 사례 각 1개) |
| `api2-ease-reviews.{request,response,error}.json` | API 2 용이성. 보호 구간 4개, 괄호 1개, 탐지 1개 |
| `api2-ease-reviews.invalid-spans.{request,error}.json` | D20(2026-12-07) 보호 구간 오류 응답. 정상 1, 문구 틀림 1, 서로 겹침 2, 범위 밖 1 → 400 `ERROR_TEXT_MISMATCH` + `details` 4건. 구현 응답을 그대로 저장했으며 원본 명세에는 없는 예시 |
| `api3-rag-examples-query.{request,response,error}.json` | API 3 RAG 사례 조회 (`RAG-A-001`) |
| `api4-rag-examples-create.{request,response,error}.json` | API 4 RAG 사례 저장. 같은 원문의 오류 3건 → `RAG-A-001~003`. 오류 예시에 `success: false` 포함 |
| `api5-rag-examples-delete.{request,response,error}.json` | API 5 RAG 사례 삭제 |
| `api6-usage-query.{request,response,error}.json` | API 6 사용량 조회. API 1, 2, 4, 3 각 1회 호출한 4건 |

예시의 모든 `start_idx`, `end_idx`는 `text[start_idx:end_idx] == error_text`를 만족함을 확인했다(Unicode 코드 포인트 기준). API 6 예시의 `summary` 합계도 `records` 합과 일치한다.
