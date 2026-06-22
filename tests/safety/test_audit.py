import json

from nexus.safety.audit import record
from nexus.safety.policy import Risk


def test_record_appends_one_jsonl_line(tmp_path):
    p = tmp_path / "audit.log"
    record(p, tool="nmap_quick_scan", target_raw="127.0.0.1:3000",
           target_resolved="127.0.0.1:3000", risk=Risk.RECON,
           decision="allow", reason="in allowlist")
    record(p, tool="http_probe", target_raw="evil:80", target_resolved="8.8.8.8:80",
           risk=Risk.RECON, decision="deny", reason="not in allowlist")
    lines = p.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    first = json.loads(lines[0])
    assert first["tool"] == "nmap_quick_scan"
    assert first["risk"] == "RECON"
    assert first["decision"] == "allow"
    assert first["target_resolved"] == "127.0.0.1:3000"
    assert "timestamp" in first
    assert json.loads(lines[1])["decision"] == "deny"


def test_record_handles_null_resolved(tmp_path):
    p = tmp_path / "audit.log"
    record(p, tool="http_probe", target_raw="nx", target_resolved=None,
           risk=Risk.ACTIVE, decision="deny", reason="dns failure")
    entry = json.loads(p.read_text(encoding="utf-8").splitlines()[0])
    assert entry["target_resolved"] is None
    assert entry["risk"] == "ACTIVE"
