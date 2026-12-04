# 예시 JSON

원본 명세서의 입력, 출력, 오류 JSON 예시를 그대로 옮긴 파일이다. 각 API 문서의 코드블록과 같은 내용이며, 테스트 픽스처로 사용한다.

| 파일 | 내용 |
|---|---|
| `api1-accuracy-reviews.{request,response,error}.json` | API 1 정확성 검토. 보호 구간 1개, 오류 3개(참조 사례 각 1개) |
| `api2-ease-reviews.{request,response,error}.json` | API2용이성. 보호4개, 괄호1개, 비침범탐지1개, 침범배열빈목록 |
| `api2-ease-reviews.overlap.response.json` | 비침범1개, 사용자보호침범1개, 괄호침범1개를HTTP200으로분리반환 |
| `api3-rag-examples-query.{request,response,error}.json` | API 3 RAG 사례 조회 (`RAG-A-001`) |
| `api4-rag-examples-create.{request,response,error}.json` | API 4 RAG 사례 저장. 같은 원문의 오류 3건 → `RAG-A-001~003`. 오류 예시에 `success: false` 포함 |
| `api5-rag-examples-delete.{request,response,error}.json` | API 5 RAG 사례 삭제 |
| `api6-usage-query.{request,response,error}.json` | API 6 사용량 조회. API 1, 2, 4, 3 각 1회 호출한 4건 |

예시의 모든 `start_idx`, `end_idx`는 `text[start_idx:end_idx] == error_text`를 만족함을 확인했다(Unicode 코드 포인트 기준). API 6 예시의 `summary` 합계도 `records` 합과 일치한다.
