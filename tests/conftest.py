"""공통 픽스처. 실제 LLM 대신 FakeLLM 을 주입하고, 설정은 환경변수 없이 코드로 고정한다."""

from __future__ import annotations

import json
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.dependencies import get_llm_client
from app.llm.base import LLMResult, LLMUsage, ReasoningEffort
from app.main import create_app

EXAMPLES = Path(__file__).resolve().parents[1] / "docs" / "api-spec" / "examples"
API_KEY = "test-key"
HEADERS = {"Authorization": f"Bearer {API_KEY}"}


def assert_error(resp: Any, status: int, code: str, message: str, details: list[dict[str, Any]] | None = None) -> None:
    """D4 확정: 오류 본문은 code·error·message 세 필드. 보호 구간 입력 오류(D20)에만 details 가 덧붙는다."""
    assert resp.status_code == status
    expected: dict[str, Any] = {"code": status, "error": code, "message": message}
    if details is not None:
        expected["details"] = details
    assert resp.json() == expected


def load_example(name: str) -> dict[str, object]:
    data: dict[str, object] = json.loads((EXAMPLES / name).read_text(encoding="utf-8"))
    return data


class FakeLLM:
    """complete_json 이 돌려줄 본문 또는 던질 예외를 테스트마다 지정한다."""

    def __init__(self) -> None:
        self.content: str = '{"errors": []}'
        self.error: Exception | None = None
        self.calls: list[tuple[str, str]] = []
        self.reasoning_efforts: list[ReasoningEffort] = []
        self.queue: list[str] = []  # 비어 있지 않으면 호출마다 앞에서 하나씩 꺼내 응답(재시도 테스트용)

    def respond_with(self, errors: Sequence[Mapping[str, object]]) -> None:
        self.content = json.dumps({"errors": list(errors)}, ensure_ascii=False)

    async def complete_json(
        self, system_prompt: str, user_prompt: str, *, reasoning_effort: ReasoningEffort = "medium"
    ) -> LLMResult:
        self.calls.append((system_prompt, user_prompt))
        self.reasoning_efforts.append(reasoning_effort)
        if self.error is not None:
            raise self.error
        content = self.queue.pop(0) if self.queue else self.content
        return LLMResult(content=content, usage=LLMUsage(100, 10), model="fake")


@pytest.fixture
def settings() -> Settings:
    return Settings(
        _env_file=None,
        api_keys=f"{API_KEY},usage-only:usage",
        ease_max_input_chars=2000,
        llm_api_key="dummy",
    )


@pytest.fixture
def fake_llm() -> FakeLLM:
    return FakeLLM()


@pytest.fixture
def client(settings: Settings, fake_llm: FakeLLM) -> Iterator[TestClient]:
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_llm_client] = lambda: fake_llm
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c
