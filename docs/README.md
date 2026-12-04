# docs

프로젝트 문서 디렉터리. 원본 명세(HWP)는 git에 올리지 않고 가공한 마크다운만 둔다.

| 경로 | 내용 |
|---|---|
| [api-spec/](api-spec/README.md) | AI 기능별 API 명세서(PLD-DS-02-13)를 옮긴 것. 개요, 공통 규칙, 구현 메모와 API별 명세 6개 |
| [api-spec/error-codes.md](api-spec/error-codes.md) | 6개 API 오류 코드 통합표 |
| [api-spec/deviations.md](api-spec/deviations.md) | 명세 vs 구현 차이 추적, HWP 개정 대조 절차 |
| [api-spec/examples/](api-spec/examples/README.md) | 요청, 응답, 오류 JSON 예시(테스트 픽스처) |
| [eval/](eval/README.md) | 프롬프트, 모델 평가 기록 |
| [decisions/](decisions/README.md) | 열린 결정 사항과 결정 기록. 논의 전에 먼저 볼 문서 |

## 구현 범위

1차 구현 범위는 **API 2 용이성 검토** (`POST /api/v1/ease/reviews`) 하나다. API 1, 3~6(정확성 검토, RAG 저장소, 사용량 조회)은 명세만 보관하고 구현은 보류한다.
