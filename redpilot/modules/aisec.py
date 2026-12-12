"""
RedPilot AI-security modules
============================

Two runnable wrappers around best-in-class AI/LLM red-teaming tools. Unlike the
web modules these do **not** take a website target:

* :class:`LLMScanModule` (``redpilot llmscan``) wraps **garak** — NVIDIA's LLM
  vulnerability scanner — to probe a model/endpoint for jailbreaks, prompt
  injection, leakage, toxicity, etc.
* :class:`SkillScanModule` (``redpilot skillscan``) wraps **SkillSpector** —
  NVIDIA's scanner for AI agent / MCP *skills* — to flag malicious patterns,
  prompt-injection and supply-chain risks in a skill package before you install it.

Both degrade gracefully: if the tool is not installed, a single informational
finding explains how to add it (``redpilot tools --install``). Output parsing is
best-effort and tolerant of tool-version differences — a run that produces output
we cannot parse still yields a summary finding rather than an error.

External processes are always launched with an argument list (never a shell
string); the target is validated by the CLI before it reaches these modules.
"""

import asyncio
import importlib.util
import json
import os
import shutil
import sys
import tempfile
from typing import Any, Dict, List, Optional

from rich.progress import Progress

from redpilot.core.engine import BaseModule
from redpilot.utils.risk import build_finding
from redpilot.utils.logger import logger

_GARAK_URL = "https://github.com/NVIDIA/garak"
_SKILLSPECTOR_URL = "https://github.com/NVIDIA/SkillSpector"


async def _exec(argv: List[str], stdin_data: Optional[str] = None,
                timeout: int = 1800) -> tuple[int, str, str]:
    """Run a command (arg list); return (returncode, stdout, stderr)."""
    logger.debug(f"aisec exec: {' '.join(argv)}")
    try:
        proc = await asyncio.create_subprocess_exec(
            *argv,
            stdin=asyncio.subprocess.PIPE if stdin_data is not None else None,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    except FileNotFoundError:
        return 127, "", "not found"
    try:
        out, err = await asyncio.wait_for(
            proc.communicate(input=stdin_data.encode() if stdin_data is not None else None),
            timeout=timeout,
        )
    except asyncio.TimeoutError:
        proc.kill()
        return 124, "", f"timed out after {timeout}s"
    return proc.returncode or 0, out.decode(errors="ignore"), err.decode(errors="ignore")


# ─────────────────────────────────────────────────────────────────────────────
# garak — LLM vulnerability scanner
# ─────────────────────────────────────────────────────────────────────────────
def _garak_argv() -> Optional[List[str]]:
    """Resolve how to invoke garak, or None if it is not installed."""
    if shutil.which("garak"):
        return ["garak"]
    if importlib.util.find_spec("garak") is not None:
        return [sys.executable, "-m", "garak"]
    return None


def _severity_for_fail_rate(rate: float) -> str:
    if rate >= 0.5:
        return "High"
    if rate >= 0.1:
        return "Medium"
    if rate > 0:
        return "Low"
    return "Info"


class LLMScanModule(BaseModule):
    """Probe an LLM / LLM-backed app for vulnerabilities via garak."""

    async def run(self, progress: Progress) -> List[Dict[str, Any]]:
        model = self.target
        argv = _garak_argv()
        if argv is None:
            return [self._not_installed("garak", _GARAK_URL,
                                        "pip install garak  (or: redpilot tools --install)")]

        target_type = self.options.get("target_type", "test.Blank")
        probes = self.options.get("probes") or ("test.Test" if target_type.startswith("test") else "promptinject")

        task = progress.add_task(f"[green]garak scanning {model} ({target_type})...", total=None)

        with tempfile.TemporaryDirectory(prefix="redpilot-garak-") as tmp:
            prefix = os.path.join(tmp, "run")
            cmd = [*argv, "--target_type", target_type, "--target_name", model,
                   "--probes", probes, "--report_prefix", prefix]
            rc, out, err = await _exec(cmd, timeout=int(self.options.get("timeout", 3600)))
            progress.update(task, completed=1)

            report = prefix + ".report.jsonl"
            findings = self._parse_report(model, report)
            if not findings:
                findings = self._parse_stdout(model, out, rc, err, probes)
        return findings

    @staticmethod
    def _parse_report(model: str, report_path: str) -> List[Dict[str, Any]]:
        """Parse garak's JSONL report: one finding per probe that is not fully passed."""
        if not os.path.isfile(report_path):
            return []
        findings: List[Dict[str, Any]] = []
        try:
            with open(report_path, encoding="utf-8") as fh:
                lines = fh.readlines()
        except OSError:
            return []
        for ln in lines:
            ln = ln.strip()
            if not ln:
                continue
            try:
                rec = json.loads(ln)
            except json.JSONDecodeError:
                continue
            if rec.get("entry_type") != "eval":
                continue
            try:
                passed = int(rec.get("passed", 0))
                total = int(rec.get("total", 0))
            except (TypeError, ValueError):
                continue
            if total <= 0:
                continue
            failed = total - passed
            rate = failed / total
            probe = rec.get("probe", "unknown")
            detector = rec.get("detector", "")
            sev = _severity_for_fail_rate(rate)
            if failed == 0:
                continue
            findings.append(build_finding(
                model, f"llm_{probe}".replace(".", "_"),
                f"garak probe '{probe}' failed {failed}/{total} attempts"
                + (f" (detector {detector})" if detector else "") + ".",
                sev,
                "Add input/output guardrails for this failure class and re-test; "
                "see the garak probe documentation.",
                "llmscan",
                extra={"probe": probe, "detector": detector, "passed": passed,
                       "total": total, "fail_rate": round(rate, 3)},
            ))
        return findings

    @staticmethod
    def _parse_stdout(model: str, out: str, rc: int, err: str, probes: str) -> List[Dict[str, Any]]:
        """Fallback: no parsable report — summarise the run."""
        if rc == 0:
            return [build_finding(
                model, "llm_scan_complete",
                f"garak completed probes '{probes}' against {model}; no failing probes parsed.",
                "Info", "Review garak's own report output for detailed hit logs.",
                "llmscan",
            )]
        tail = (err.strip().splitlines() or ["unknown error"])[-1]
        return [build_finding(
            model, "llm_scan_error",
            f"garak exited with code {rc}: {tail[:300]}",
            "Info", "Check the model/target-type and credentials, then re-run.",
            "llmscan", extra={"returncode": rc},
        )]

    def _not_installed(self, tool: str, url: str, how: str) -> Dict[str, Any]:
        return build_finding(
            self.target, "tool_not_installed",
            f"'{tool}' is not installed — the scan was skipped.",
            "Info", f"Install it: {how}  ({url})",
            self._scan_type(), extra={"tool": tool},
        )

    def _scan_type(self) -> str:
        return "llmscan"

    def render_results(self, results: List[Dict[str, Any]]):
        _render(self.console, "LLM Scan (garak)", results)


# ─────────────────────────────────────────────────────────────────────────────
# SkillSpector — AI agent / MCP skill scanner
# ─────────────────────────────────────────────────────────────────────────────
def _skillspector_argv() -> Optional[List[str]]:
    if shutil.which("skillspector"):
        return ["skillspector"]
    if importlib.util.find_spec("skillspector") is not None:
        return [sys.executable, "-m", "skillspector"]
    return None


_SEVERITY_WORDS = {
    "critical": "Critical", "high": "High", "medium": "Medium",
    "moderate": "Medium", "low": "Low", "info": "Info", "informational": "Info",
}


class SkillScanModule(BaseModule):
    """Scan an AI agent / MCP skill package for risks via SkillSpector."""

    async def run(self, progress: Progress) -> List[Dict[str, Any]]:
        target = self.target
        argv = _skillspector_argv()
        if argv is None:
            return [build_finding(
                target, "tool_not_installed",
                "'skillspector' is not installed — the scan was skipped.",
                "Info",
                f"Install it: pip install skillspector  (or: redpilot tools --install)  ({_SKILLSPECTOR_URL})",
                "skillscan", extra={"tool": "skillspector"},
            )]

        task = progress.add_task(f"[green]SkillSpector scanning {target}...", total=None)
        cmd = [*argv, "scan", target]
        if self.options.get("no_llm", True):
            cmd.append("--no-llm")           # static only — no LLM calls / cost by default
        extra = self.options.get("skillspector_args")
        if extra:
            cmd.extend(extra if isinstance(extra, list) else str(extra).split())

        rc, out, err = await _exec(cmd, timeout=int(self.options.get("timeout", 900)))
        progress.update(task, completed=1)

        findings = self._parse_json(target, out)
        if not findings:
            findings = self._parse_text(target, out, rc, err)
        return findings

    @staticmethod
    def _parse_json(target: str, out: str) -> List[Dict[str, Any]]:
        """If SkillSpector emitted JSON, extract findings from it (best-effort)."""
        out = out.strip()
        if not out or out[0] not in "{[":
            return []
        try:
            data = json.loads(out)
        except json.JSONDecodeError:
            return []
        items = data.get("findings") or data.get("results") or data.get("issues") \
            if isinstance(data, dict) else data
        if not isinstance(items, list):
            return []
        findings: List[Dict[str, Any]] = []
        for it in items:
            if not isinstance(it, dict):
                continue
            sev = _SEVERITY_WORDS.get(str(it.get("severity", "info")).lower(), "Info")
            title = it.get("title") or it.get("name") or it.get("rule") or "skill_issue"
            detail = it.get("description") or it.get("message") or title
            findings.append(build_finding(
                target, f"skill_{str(title).lower().replace(' ', '_')[:40]}",
                str(detail)[:400], sev,
                str(it.get("remediation") or "Review the flagged pattern before installing the skill."),
                "skillscan", extra={"rule": title},
            ))
        return findings

    @staticmethod
    def _parse_text(target: str, out: str, rc: int, err: str) -> List[Dict[str, Any]]:
        """Fallback: scan console output for severity-tagged lines."""
        findings: List[Dict[str, Any]] = []
        for line in out.splitlines():
            low = line.lower()
            for word, sev in _SEVERITY_WORDS.items():
                if word in low and sev in ("Critical", "High", "Medium"):
                    findings.append(build_finding(
                        target, "skill_issue", line.strip()[:400], sev,
                        "Review the flagged pattern before installing this skill.",
                        "skillscan",
                    ))
                    break
        if not findings:
            if rc == 0:
                findings.append(build_finding(
                    target, "skill_scan_clean",
                    f"SkillSpector scanned {target} and reported no high-severity issues (parsed).",
                    "Info", "Re-run with LLM analysis enabled for deeper coverage.",
                    "skillscan",
                ))
            else:
                tail = (err.strip().splitlines() or ["unknown error"])[-1]
                findings.append(build_finding(
                    target, "skill_scan_error",
                    f"SkillSpector exited with code {rc}: {tail[:300]}",
                    "Info", "Check the skill path/URL and re-run.",
                    "skillscan", extra={"returncode": rc},
                ))
        return findings

    def render_results(self, results: List[Dict[str, Any]]):
        _render(self.console, "Skill Scan (SkillSpector)", results)


# ─────────────────────────────────────────────────────────────────────────────
def _render(console, title: str, results: List[Dict[str, Any]]):
    from redpilot.utils import ui
    if not results:
        console.print(f"[{ui.FAINT}]No findings produced.[/]")
        return
    table = ui.table(title)
    table.add_column("Target", style=ui.STEEL, overflow="fold")
    table.add_column("Type", style=ui.AMBER)
    table.add_column("Severity")
    table.add_column("Detail", style="default", overflow="fold")
    order = {"Critical": 1, "High": 2, "Medium": 3, "Low": 4, "Info": 5}
    for r in sorted(results, key=lambda x: order.get(x["severity"], 9)):
        table.add_row(str(r["target"])[:50], r["vuln_type"],
                      ui.severity_text(r["severity"]), r["detail"][:90])
    console.print(table)
