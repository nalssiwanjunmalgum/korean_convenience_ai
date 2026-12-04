# eval

프롬프트, 모델 평가 기록. 케이스 파일과 실행 도구는 `tools/eval_cases/`, `tools/eval_ease_prompt.py`에 있다.

| 문서 | 내용 |
|---|---|
| [2026-12-04-eval500-low-results.md](2026-12-04-eval500-low-results.md) | 500건 low 실행 결과: F1 28.91% / 재현율 81.82% / 오탐 634, 작업자 표와 ±1%p 재현. 토큰, 비용, 건수별 추정 |
| [2026-12-04-worker-vs-api-comparison.md](2026-12-04-worker-vs-api-comparison.md) | 프롬프트 튜닝 작업자의 Solar 호출 코드, 프롬프트, 채점과 용이성 API 구현의 차이 14항목, 500건 실험 전 맞출 항목 |
| [2026-12-03-solar-mini-4-5-results.md](2026-12-03-solar-mini-4-5-results.md) | 동작 검증 결과: S1~S5 통과, S6 미실행(OpenAI 키 폐기), cp949 본문 처리 결함 수정, 탐지 대부분 빈 배열 관찰 |
| [2026-12-03-solar-mini-4-5-plan.md](2026-12-03-solar-mini-4-5-plan.md) | Solar Mini 4.5 실제 호출 실험 계획: 전제(모델 ID, 별칭 라우팅, JSON 고정), 새 프롬프트와의 차이, E0~E6 설계, Q12 집계 |
| [2026-11-30-ease-prompt-eval.md](2026-11-30-ease-prompt-eval.md) | 용이성 프롬프트 1차 평가: gpt-4o-mini / gpt-4o / gpt-4.1-mini / solar-mini-4, offset_guide 형식 A/B, error_text 요구 변형 |
