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
