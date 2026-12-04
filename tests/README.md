# tests

`uv run pytest` 로 실행. 실제 LLM 을 호출하지 않고 `FakeLLM` 을 주입한다.

| 파일 | 내용 |
|---|---|
| [SCENARIOS.md](SCENARIOS.md) | **시나리오 인덱스.** 인증, 전처리, LLM 호출, 후처리 시나리오와 테스트 함수의 대응표 |
| `conftest.py` | `Settings` 고정값, `FakeLLM`, `TestClient` 픽스처, `docs/api-spec/examples` 로더 |
| `test_spans.py` | 괄호 구간 계산, 겹침 판정, 보호 구간 검증(400) 단위 테스트 |
| `test_llm_client.py` | LLM 호출 구간. `httpx2.MockTransport` 로 SDK 를 실제 통과시켜 요청 구성, 503/504 매핑, 응답 형태 검증 |
| `test_postprocess.py` | 후처리 추가 시나리오 (파싱 변형, 공백 다듬기, 괄호 겹침 변형, 정렬, 조립) |
| `test_ease_reviews.py` | API 2 엔드포인트. 명세 예시 왕복, 200/400/401/403/413/502/503/504/500 전 경로 |
