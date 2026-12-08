"""환경 설정. .env → 환경변수 → Settings 순으로 읽는다. 실제 키는 .env 에만 두고 git에 올리지 않는다."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.llm.base import ReasoningEffort


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "local"
    log_level: str = "INFO"

    # LLM: Solar (Upstage) 전용. OpenAI Chat Completions 규격이라 openai 라이브러리로 호출한다(2026-12-04 확정)
    llm_api_key: str = ""
    llm_base_url: str = "https://api.upstage.ai/v1"
    llm_model: str = "solar-mini-4-5-261203"
    # D3 확정(2026-12-02): 호출 60초, 재시도 0회. 최악 응답 시간 = 60초 + 전·후처리(ms) 로 고정된다.
    llm_timeout_seconds: float = 60.0
    llm_max_retries: int = 0
    # 2026-12-04 작업자 조건에 맞춤: temperature 0, max_tokens 32768. None 이면 전송하지 않는다.
    llm_temperature: float | None = 0.0
    llm_max_tokens: int | None = 32768
    # LLM 추론 강도(low/medium/high). 요청 필드였던 D15 를 2026-12-07 D21 로 제거하고 서버 설정으로 고정한다.
    # 재시도에도 같은 값을 쓴다. 기본값은 2026-12-08 D23 으로 medium → high (HWP 3.1 본문 "기본 high").
    llm_reasoning_effort: ReasoningEffort = "high"
    # AI 출력 검증 실패(형식·좌표 오류, 보호·괄호 구간 침범, AI 결과 간 겹침) 시 validation_feedback 을 넣어
    # 다시 호출하는 최대 시도 수 (2026-12-04 확정, 침범 포함은 2026-12-07 D19). 전송 실패(503/504)는 재시도하지 않는다.
    # 최악 처리 시간 = 시도 수 × LLM_TIMEOUT_SECONDS.
    llm_validation_attempts: int = Field(default=3, ge=1, le=5)
    # response_format=json_object 사용 여부. 미지원 제공자면 False 로 두고 프롬프트로만 JSON 강제
    # off=미지정, object=json_object, schema=json_schema(strict). 2026-12-03 기본 schema (Solar·OpenAI 모두 지원 확인)
    llm_json_mode: Literal["off", "object", "schema"] = "schema"

    # LLM 에 주는 위치 대조표 형식. tokens=공백 단위 토큰 경계(조사 포함), ruler=10글자 눈금, none=미제공
    # 2026-12-04: 작업자 형식 chunks([[시작, 1~8자 청크]]) 기본. tokens/ruler 는 실험용, none 은 미전송.
    ease_offset_guide: Literal["tokens", "ruler", "chunks", "none"] = "chunks"

    # 실험용: 비어 있지 않으면 시스템 프롬프트 뒤에 덧붙인다(tools/eval_ease_prompt.py --prompt-suffix)
    ease_prompt_suffix: str = ""

    # 명세가 "별도 협의"로 남긴 값. 입력 text 최대 길이(코드 포인트). D2(2026-12-02) 20,000 → D23(2026-12-08) 30,000
    ease_max_input_chars: int = Field(default=30000, gt=0)

    # "key" 또는 "key:scope1|scope2" 를 쉼표로 나열. scope 생략 시 모든 API 허용
    api_keys: str = ""

    def parsed_api_keys(self) -> dict[str, frozenset[str] | None]:
        result: dict[str, frozenset[str] | None] = {}
        for item in self.api_keys.split(","):
            item = item.strip()
            if not item:
                continue
            key, _, scopes = item.partition(":")
            result[key.strip()] = frozenset(s.strip() for s in scopes.split("|") if s.strip()) if scopes else None
        return result


@lru_cache
def get_settings() -> Settings:
    return Settings()
