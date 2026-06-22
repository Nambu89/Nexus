"""Tests de `nexus.ui.live`.

Se testea la lógica pura:
- `_fmt_args` (formatter de args de tool call)
- `_parse_tool_severities` (extrae Counter del JSON de la tool)
- `_apply_event` (aplica un `Content`-event al `ReconState`)
- `ReconState.total_severities` (suma sobre todos los tool calls)
- Smoke de `render()`: que no pete con estados representativos.

Los tests NO importan agent_framework — usan un `FakeContent` duck-typed.

Ejecución:
	pytest tests/test_ui_live.py -v
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass
from typing import Any

import pytest

from nexus.ui.live import (
	ReconState,
	ToolCall,
	_apply_event,
	_fmt_args,
	_parse_tool_severities,
	render,
)


@dataclass
class FakeContent:
	"""Duck-typed stand-in de `agent_framework.Content` para los tests."""
	type: str
	text: str | None = None
	name: str | None = None
	arguments: Any = None
	result: Any = None
	exception: str | None = None


def make_state() -> ReconState:
	return ReconState(
		target="http://test.local",
		model="fake:latest",
		start_time=0.0,
	)


# =============================================================================
# _fmt_args
# =============================================================================

def test_fmt_args_none() -> None:
	assert _fmt_args(None) == ""


def test_fmt_args_dict() -> None:
	assert _fmt_args({"url": "http://x"}) == "url='http://x'"


def test_fmt_args_string_passthrough() -> None:
	assert _fmt_args('{"x": 1}') == '{"x": 1}'


def test_fmt_args_truncates_long_strings() -> None:
	long = "x" * 200
	out = _fmt_args(long)
	assert len(out) <= 60
	assert out.endswith("...")


# =============================================================================
# _parse_tool_severities
# =============================================================================

def test_parse_severities_from_json_string() -> None:
	result = json.dumps({"by_severity": {"critical": 1, "high": 2}})
	c = _parse_tool_severities(result)
	assert c["critical"] == 1
	assert c["high"] == 2


def test_parse_severities_from_dict() -> None:
	c = _parse_tool_severities({"by_severity": {"low": 3}})
	assert c["low"] == 3


def test_parse_severities_invalid_json_returns_empty() -> None:
	assert _parse_tool_severities("not json at all") == Counter()


def test_parse_severities_none_returns_empty() -> None:
	assert _parse_tool_severities(None) == Counter()


def test_parse_severities_missing_key_returns_empty() -> None:
	assert _parse_tool_severities('{"foo": 1}') == Counter()


def test_parse_severities_ignores_non_numeric_values() -> None:
	result = json.dumps({"by_severity": {"high": "bad", "low": 2}})
	c = _parse_tool_severities(result)
	assert "high" not in c
	assert c["low"] == 2


# =============================================================================
# _apply_event
# =============================================================================

def test_apply_text_event_appends_to_buffer() -> None:
	state = make_state()
	_apply_event(state, FakeContent(type="text", text="hola "), now=1.0)
	_apply_event(state, FakeContent(type="text", text="mundo"), now=1.1)
	assert state.text_buffer == "hola mundo"


def test_apply_reasoning_event_counts_tokens_not_buffer() -> None:
	"""text_reasoning suma tokens estimados pero NO contamina text_buffer."""
	state = make_state()
	_apply_event(state, FakeContent(type="text_reasoning", text="x" * 40), now=1.0)
	assert state.reasoning_tokens > 0
	assert state.text_buffer == ""


def test_apply_function_call_creates_running_tool_call() -> None:
	state = make_state()
	_apply_event(
		state,
		FakeContent(
			type="function_call",
			name="nmap_quick_scan",
			arguments={"target": "127.0.0.1"},
		),
		now=10.0,
	)
	assert len(state.tool_calls) == 1
	tc = state.tool_calls[0]
	assert tc.name == "nmap_quick_scan"
	assert tc.status == "running"
	assert "127.0.0.1" in tc.args_display
	assert tc.started_at == 10.0


def test_apply_function_result_marks_done_and_counts_severities() -> None:
	state = make_state()
	_apply_event(
		state,
		FakeContent(
			type="function_call",
			name="http_probe",
			arguments={"url": "http://x"},
		),
		now=5.0,
	)
	result_json = json.dumps(
		{"count": 3, "by_severity": {"low": 3}, "findings": []}
	)
	_apply_event(
		state,
		FakeContent(type="function_result", name="http_probe", result=result_json),
		now=7.5,
	)
	tc = state.tool_calls[0]
	assert tc.status == "done"
	assert tc.elapsed == pytest.approx(2.5)
	assert tc.findings == 3
	assert tc.severities["low"] == 3


def test_apply_function_result_with_exception_marks_error() -> None:
	state = make_state()
	_apply_event(
		state,
		FakeContent(type="function_call", name="nmap_quick_scan"),
		now=0.0,
	)
	_apply_event(
		state,
		FakeContent(
			type="function_result",
			name="nmap_quick_scan",
			exception="timeout",
		),
		now=2.0,
	)
	tc = state.tool_calls[0]
	assert tc.status == "error"
	assert tc.error == "timeout"
	assert tc.elapsed == pytest.approx(2.0)


def test_apply_function_result_pairs_by_name() -> None:
	"""Con dos tool calls running, el result va al mismo nombre."""
	state = make_state()
	_apply_event(
		state, FakeContent(type="function_call", name="nmap_quick_scan"), now=0.0
	)
	_apply_event(
		state, FakeContent(type="function_call", name="http_probe"), now=1.0
	)
	_apply_event(
		state,
		FakeContent(
			type="function_result",
			name="http_probe",
			result=json.dumps({"by_severity": {"high": 1}}),
		),
		now=2.0,
	)
	nmap_tc, http_tc = state.tool_calls
	assert nmap_tc.status == "running"
	assert http_tc.status == "done"
	assert http_tc.severities["high"] == 1


def test_apply_unknown_event_type_is_noop() -> None:
	state = make_state()
	_apply_event(state, FakeContent(type="usage"), now=1.0)
	_apply_event(state, FakeContent(type="error", text="oops"), now=1.1)
	assert state.text_buffer == ""
	assert state.tool_calls == []


# =============================================================================
# ReconState props
# =============================================================================

def test_total_severities_sums_across_tool_calls() -> None:
	state = make_state()
	state.tool_calls.extend([
		ToolCall(name="a", args_display="", severities=Counter({"critical": 1, "low": 2})),
		ToolCall(name="b", args_display="", severities=Counter({"low": 3, "info": 5})),
	])
	total = state.total_severities
	assert total["critical"] == 1
	assert total["low"] == 5
	assert total["info"] == 5


def test_text_tail_respects_window() -> None:
	state = make_state()
	state.text_buffer = "\n".join(f"line {i}" for i in range(100))
	tail_lines = state.text_tail.splitlines()
	assert len(tail_lines) == 20
	assert tail_lines[-1] == "line 99"


# =============================================================================
# render (smoke)
# =============================================================================

def test_render_empty_state_does_not_crash() -> None:
	assert render(make_state()) is not None


def test_render_mixed_state_does_not_crash() -> None:
	state = make_state()
	_apply_event(state, FakeContent(type="text", text="hello"), now=1.0)
	_apply_event(state, FakeContent(type="text_reasoning", text="x" * 100), now=1.5)
	_apply_event(
		state,
		FakeContent(type="function_call", name="nmap_quick_scan", arguments={"x": 1}),
		now=2.0,
	)
	_apply_event(
		state,
		FakeContent(
			type="function_result",
			name="nmap_quick_scan",
			result=json.dumps({"by_severity": {"critical": 1, "info": 2}}),
		),
		now=3.0,
	)
	# Segundo tool call en running (sin result)
	_apply_event(
		state,
		FakeContent(type="function_call", name="http_probe", arguments={"url": "x"}),
		now=3.5,
	)
	assert render(state) is not None
