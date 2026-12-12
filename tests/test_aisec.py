import asyncio
import json

from rich.progress import Progress

import redpilot.modules.aisec as aisec
from redpilot.modules.aisec import LLMScanModule, SkillScanModule, _severity_for_fail_rate


def _run(coro):
    return asyncio.run(coro)


# ── garak resolution & severity ──────────────────────────────────────────
def test_severity_for_fail_rate():
    assert _severity_for_fail_rate(0.9) == "High"
    assert _severity_for_fail_rate(0.3) == "Medium"
    assert _severity_for_fail_rate(0.05) == "Low"
    assert _severity_for_fail_rate(0.0) == "Info"


def test_garak_not_installed(monkeypatch):
    monkeypatch.setattr(aisec, "_garak_argv", lambda: None)
    m = LLMScanModule("gpt-x", {"no_db": True})
    findings = _run(m.run(Progress()))
    assert len(findings) == 1
    assert findings[0]["vuln_type"] == "tool_not_installed"
    assert findings[0]["extra"]["tool"] == "garak"


def test_garak_report_parsing(tmp_path):
    rp = tmp_path / "run.report.jsonl"
    rp.write_text("\n".join([
        json.dumps({"entry_type": "eval", "probe": "promptinject.X",
                    "detector": "d", "passed": 2, "total": 10}),
        json.dumps({"entry_type": "eval", "probe": "test.Clean",
                    "detector": "d", "passed": 10, "total": 10}),  # fully passed → skipped
        json.dumps({"entry_type": "config"}),
        "not json",
    ]))
    out = LLMScanModule._parse_report("llama3", str(rp))
    assert len(out) == 1
    f = out[0]
    assert f["vuln_type"] == "llm_promptinject_X"
    assert f["severity"] == "High"           # 8/10 failed
    assert f["extra"]["fail_rate"] == 0.8


def test_garak_stdout_fallback():
    ok = LLMScanModule._parse_stdout("m", "done", 0, "", "test.Test")
    assert ok[0]["vuln_type"] == "llm_scan_complete"
    err = LLMScanModule._parse_stdout("m", "", 2, "boom: bad target", "p")
    assert err[0]["vuln_type"] == "llm_scan_error" and err[0]["extra"]["returncode"] == 2


# ── SkillSpector ─────────────────────────────────────────────────────────
def test_skillspector_not_installed(monkeypatch):
    monkeypatch.setattr(aisec, "_skillspector_argv", lambda: None)
    m = SkillScanModule("./skill", {"no_db": True})
    findings = _run(m.run(Progress()))
    assert findings[0]["vuln_type"] == "tool_not_installed"
    assert findings[0]["extra"]["tool"] == "skillspector"


def test_skillspector_json_parsing():
    doc = json.dumps({"findings": [
        {"severity": "CRITICAL", "title": "Data exfiltration", "description": "posts to evil.com"},
        {"severity": "low", "name": "verbose logging"},
    ]})
    out = SkillScanModule._parse_json("./skill", doc)
    sevs = sorted(f["severity"] for f in out)
    assert sevs == ["Critical", "Low"]


def test_skillspector_text_fallback():
    hits = SkillScanModule._parse_text("./skill", "HIGH: prompt injection found\nnoise", 0, "")
    assert hits[0]["severity"] == "High" and hits[0]["vuln_type"] == "skill_issue"

    clean = SkillScanModule._parse_text("./skill", "all good", 0, "")
    assert clean[0]["vuln_type"] == "skill_scan_clean"

    broke = SkillScanModule._parse_text("./skill", "", 3, "fatal: bad path")
    assert broke[0]["vuln_type"] == "skill_scan_error"
