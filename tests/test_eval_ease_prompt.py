"""The existing evaluation helper must retain both arrays without new model calls."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.config import Settings
from app.schemas.common import Span
from tests.conftest import FakeLLM
from tools import eval_ease_prompt


async def test_eval_records_errors_and_raw_with_default_effort(
    tmp_path: Path,
    settings: Settings,
    fake_llm: FakeLLM,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    fake_llm.respond_with([{"start_idx": 5, "end_idx": 8}])
    monkeypatch.setattr(eval_ease_prompt, "OpenAICompatibleClient", lambda _: fake_llm)
    path = tmp_path / "results.jsonl"
    case = eval_ease_prompt.Case(
        id="ok",
        text="전담반과 리플릿",
        expected=["리플릿"],
        protected_spans=[Span(start_idx=0, end_idx=3, error_text="전담반")],
    )
    assert await eval_ease_prompt.run([case], settings, repeat=1, save_raw=path) == 0
    row = json.loads(path.read_text(encoding="utf-8"))
    assert row["errors"] == [{"start_idx": 5, "end_idx": 8, "error_text": "리플릿"}]
    assert "overlapping_errors" not in row  # D19 로 응답에서 제거
    assert row["raw"]["content"] == fake_llm.content
    assert len(fake_llm.calls) == 1
    assert fake_llm.reasoning_efforts == ["medium"]  # 도구 CLI 기본값 medium. 서버 기본 high(D23)와 별개
    output = capsys.readouterr().out
    assert "hit=1 miss=0 extra=0" in output and "overlapping=" not in output


async def test_eval_counts_invasion_502_as_api_error_and_miss(
    tmp_path: Path,
    settings: Settings,
    fake_llm: FakeLLM,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """침범은 D19 대로 재검토 후 502 이므로 평가 도구에서는 API ERROR 행으로 남고 정답은 전부 miss 다."""
    fake_llm.respond_with([{"start_idx": 0, "end_idx": 3}, {"start_idx": 5, "end_idx": 8}])
    monkeypatch.setattr(eval_ease_prompt, "OpenAICompatibleClient", lambda _: fake_llm)
    path = tmp_path / "results.jsonl"
    case = eval_ease_prompt.Case(
        id="invading",
        text="전담반과 리플릿",
        expected=["리플릿"],
        protected_spans=[Span(start_idx=0, end_idx=3, error_text="전담반")],
    )
    assert await eval_ease_prompt.run([case], settings, repeat=1, save_raw=path) == 1  # miss 가 있으면 1
    row = json.loads(path.read_text(encoding="utf-8"))
    assert row["error"] == "PROTECTED_SPAN_DETECTED"
    assert len(fake_llm.calls) == 3
    output = capsys.readouterr().out
    assert "API ERROR PROTECTED_SPAN_DETECTED" in output and "hit=0 miss=1 extra=0" in output


async def test_eval_explicit_high_effort_is_forwarded(
    settings: Settings, fake_llm: FakeLLM, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(eval_ease_prompt, "OpenAICompatibleClient", lambda _: fake_llm)
    case = eval_ease_prompt.Case(id="high", text="쉬운 문장", expected=[])
    assert await eval_ease_prompt.run([case], settings, repeat=1, reasoning_effort="high") == 0
    assert fake_llm.reasoning_efforts == ["high"]
