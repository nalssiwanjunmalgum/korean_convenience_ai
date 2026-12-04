"""The existing evaluation helper must retain both arrays without new model calls."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.config import Settings
from app.schemas.common import Span
from tests.conftest import FakeLLM
from tools import eval_ease_prompt


async def test_eval_retains_overlapping_results_separately(
    tmp_path: Path,
    settings: Settings,
    fake_llm: FakeLLM,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    fake_llm.respond_with([{"start_idx": 0, "end_idx": 3}, {"start_idx": 5, "end_idx": 8}])
    monkeypatch.setattr(eval_ease_prompt, "OpenAICompatibleClient", lambda _: fake_llm)
    path = tmp_path / "results.jsonl"
    case = eval_ease_prompt.Case(
        id="mixed",
        text="전담반과 리플릿",
        expected=["리플릿"],
        protected_spans=[Span(start_idx=0, end_idx=3, error_text="전담반")],
    )
    assert await eval_ease_prompt.run([case], settings, repeat=1, save_raw=path) == 0
    row = json.loads(path.read_text(encoding="utf-8"))
    assert row["errors"] == [{"start_idx": 5, "end_idx": 8, "error_text": "리플릿"}]
    assert row["overlapping_errors"] == [
        {"start_idx": 0, "end_idx": 3, "error_text": "전담반", "overlap_types": ["protected_span"]}
    ]
    assert row["raw"]["content"] == fake_llm.content
    assert len(fake_llm.calls) == 1
    assert fake_llm.reasoning_efforts == ["medium"]
    output = capsys.readouterr().out
    assert "hit=1 miss=0 extra=0 overlapping=1" in output


async def test_eval_explicit_high_effort_is_forwarded(
    settings: Settings, fake_llm: FakeLLM, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(eval_ease_prompt, "OpenAICompatibleClient", lambda _: fake_llm)
    case = eval_ease_prompt.Case(id="high", text="쉬운 문장", expected=[])
    assert await eval_ease_prompt.run([case], settings, repeat=1, reasoning_effort="high") == 0
    assert fake_llm.reasoning_efforts == ["high"]
