from tests.hooks.conftest import load_hook

wg = load_hook("workflow_guard")


def test_warns_on_src_edit_without_plan(monkeypatch):
    monkeypatch.setattr(wg, "has_active_plan", lambda: False)
    msg = wg.message_for("src/nexus/agents/web.py")
    assert "workflow_guard" in msg


def test_silent_on_src_edit_with_plan(monkeypatch):
    monkeypatch.setattr(wg, "has_active_plan", lambda: True)
    assert wg.message_for("src/nexus/agents/web.py") == ""


def test_silent_on_non_src_file(monkeypatch):
    monkeypatch.setattr(wg, "has_active_plan", lambda: False)
    assert wg.message_for("docs/design/x.md") == ""


def test_has_active_plan_ignores_blackboard(tmp_path, monkeypatch):
    plans = tmp_path / "plans"
    plans.mkdir()
    monkeypatch.setattr(wg, "_PLANS_DIR", plans)
    assert wg.has_active_plan() is False           # empty
    (plans / "DECISIONS.md").write_text("x", encoding="utf-8")
    (plans / "ROADMAP.md").write_text("x", encoding="utf-8")
    assert wg.has_active_plan() is False           # blackboard does not count
    (plans / "2026-06-21-feature.md").write_text("x", encoding="utf-8")
    assert wg.has_active_plan() is True            # dated feature plan counts
