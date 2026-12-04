# Solar Mini 4.5 실제 호출 동작 검증 계획 (2026-12-03)

목적: **성능 비교가 아니라 동작 확인.** 운영 설정(모델, 프롬프트, JSON 고정, 조사 포함)으로 실제 LLM 을 호출했을 때
전처리 → 호출 → 후처리가 테스트 시나리오(`tests/SCENARIOS.md`)대로 끝까지 정상 동작하는지만 본다.
반복 호출, 모델 간 비교, 지연 측정은 하지 않는다.

## 확정된 운영 설정 (이 설정으로만 호출)

| 항목 | 값 | 근거 |
|---|---|---|
| 모델 | `solar-mini-4-5-261203` (날짜 스냅샷 고정) | 결정 기록 2026-12-03. `/v1/models` 목록엔 없지만 호출 확인됨 |
| base_url | `https://api.upstage.ai/v1` | — |
| 키 | `.env` `SOLAR_API_KEY`(key_3), 예비 `SOLAR_API_KEY_BACKUP` | 유효성 확인 완료 |
| 시스템 프롬프트 | 사용자가 2026-12-03 제시한 새 프롬프트 | 프롬프트 > 명세 원칙 |
| 출력 규격 | `{"errors":[{"start_idx","end_idx"}]}` 두 정수만 | Q2, Q7 |
| 조사 | 프롬프트대로 표현 바로 뒤 조사까지 포함된 구간이 나옴 | **Q13 미결**. 실험은 프롬프트 출력 그대로 확인 |
| JSON 고정 | `response_format` = `json_schema` + `strict: true` (`errors[].start_idx/end_idx` 정수, additionalProperties false) | 사용자 요청. Solar 에서 동작 확인됨 |
| offset_guide | 새 프롬프트에 언급이 없으므로 **보내지 않음**(`EASE_OFFSET_GUIDE=none`) | 프롬프트 기준 |
| temperature | 미전송(기본) | — |
| 시간, 재시도 | 60초, 0회 | D3 |

## 실행 전 준비 (구현 측, 순서대로)

| # | 작업 | 산출물 |
|---|---|---|
| R1 | 시스템 프롬프트를 새 프롬프트로 교체 | `app/llm/prompts/ease.py` `SYSTEM_PROMPT` (튜닝 자리) |
| R2 | JSON 모드 설정 확장 `LLM_JSON_MODE = off \| object \| schema`, 기본 `schema` | `app/config.py`, `app/llm/openai_client.py`, 스키마 상수 |
| R3 | `EASE_OFFSET_GUIDE` 기본값 `none` 으로 | `app/config.py` |
| R4 | 평가 시드의 기대값을 조사 포함 형태로 갱신(`리플릿`→`리플릿을` 등). 기존 파일은 유지하고 `ease_seed_josa.jsonl` 신규 | `tools/eval_cases/` |
| R5 | 평가 도구에 `--save-raw`(원시 응답, finish_reason 저장) 추가 | `tools/eval_ease_prompt.py` |
| R6 | 단위 테스트 갱신, 통과 (프롬프트 문구 단언, JSON 모드, guide 기본값) | `tests/` |

## 실행 순서 (실제 호출, 각 1회)

| 단계 | 호출 | 확인하는 것 | 통과 기준 |
|---|---|---|---|
| S1 스모크 | 명세 예시 1건을 서비스 계층으로 직접 호출 | 요청이 나가고 `json_schema` 응답이 파싱되는지, `finish_reason=stop` | 200, `리플릿을` 95~99 (조사 포함) |
| S2 시드 정상 경로 | `ease_seed_josa.jsonl` 11건 1회 | 각 케이스가 의도한 표현을 조사 포함 구간으로 돌려주는지, 보호 구간, 괄호 안은 제외되는지 | 전 케이스 200, 기대 표현 적중. 미적중은 "모델 판단"으로 기록만(성능 영역) |
| S3 전처리 거부 경로 | 실제 서버(uvicorn)에 curl 로 400/401/403/413 입력 7종 | 인증, 형식, 괄호 짝, 보호 구간, 겹침, 길이 초과가 LLM 호출 전에 거부되는지 | 각 기대 코드, `error` 필드, LLM 사용량 로그 없음 |
| S4 후처리 경로 | 실제 서버에 명세 예시, 괄호 케이스, 보호 구간 케이스 전송 | 응답 형식이 [표 8](3필드, text 동일)인지, `error_text == text[s:e]` 인지, 괄호, 보호 구간 겹침 시 502 코드 | 형식 전 항목 통과. 502 발생 여부는 모델 판단이라 기록만 |
| S5 LLM 장애 경로 | 잘못된 키 / 존재하지 않는 모델 ID / 타임아웃 1초 로 실제 호출 | 503, 504 매핑, 제공자 본문이 응답, 로그에 안 남는지 | `EXTERNAL_SERVICE_ERROR`, `PROCESSING_TIMEOUT`, 로그에 키, 본문 없음 |
| S6 OpenAI 회귀 | `LLM_*` 를 gpt-6-luna 로 두고 S1 만 재실행 | 새 프롬프트, schema 모드로 바꿔도 기존 운영 경로가 깨지지 않는지 | 200, 조사 포함 구간 |

S1~S6 결과는 `docs/eval/2026-12-03-solar-mini-4-5-results.md` 에 단계별 통과/실패와 원시 응답 요약으로 기록한다.

## Q12 참고 자료 (별도 실험 없이 S2, S4 결과에서 집계)

| Q12 | 집계 |
|---|---|
| 1 설명 문장 섞임 | schema 모드에서 0 회인지 |
| 3 끝 문장 부호 | 구간이 `.`, `,`, `)` 로 끝나는 건수 |
| 4 결과끼리 겹침 | 새 프롬프트 "겹치지 않는 구간" 규칙이 지켜지는지 |

## 하지 않는 것

- 모델 간 성능 비교(mini-4 vs 4.5 vs gpt-6-luna), 반복 호출, 지연, 토큰 통계, 추론 모드 비교, 긴 입력 스트레스.
  필요해지면 이전 판 계획(git 이력)을 되살린다.
