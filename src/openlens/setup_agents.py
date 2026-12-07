"""``openlens setup <agent>``: connect openlens to a coding agent.

Supported: ``claude-code``, ``codex``, ``cursor``, ``claude-desktop``. Prints what it
would change; ``write=True`` (CLI ``--write``) applies it. Existing config is merged,
never replaced, and an existing ``openlens`` entry is left alone.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import List, Optional

AGENTS = ("claude-code", "codex", "cursor", "claude-desktop")


def server_command() -> List[str]:
    """How to start the MCP server with *this* Python (works inside venvs)."""
    return [sys.executable, "-m", "openlens", "mcp"]


def skill_text() -> str:
    from importlib.resources import files

    return files("openlens").joinpath("data/SKILL.md").read_text(encoding="utf-8")


class Plan:
    def __init__(self, agent: str):
        self.agent = agent
        self.steps: List[dict] = []

    def add(self, kind: str, target: str, detail: str, apply=None, done: bool = False):
        self.steps.append({"kind": kind, "target": target, "detail": detail, "apply": apply, "done": done})

    def run(self, write: bool) -> List[dict]:
        out = []
        for s in self.steps:
            status = "already set" if s["done"] else ("written" if write else "would write")
            if write and not s["done"] and s["apply"] is not None:
                s["apply"]()
            out.append({"kind": s["kind"], "target": s["target"], "status": status, "detail": s["detail"]})
        return out


def _merge_json(path: Path, key: str = "mcpServers") -> tuple:
    data = {}
    if path.exists():
        txt = path.read_text(encoding="utf-8").strip()
        data = json.loads(txt) if txt else {}
    exists = "openlens" in data.get(key, {})
    cmd = server_command()
    entry = {"command": cmd[0], "args": cmd[1:]}

    def apply():
        data.setdefault(key, {})["openlens"] = entry
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

    return exists, apply, json.dumps({key: {"openlens": entry}})


def _write_file(path: Path, text: str):
    def apply():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    return apply


def plan(agent: str, *, project: bool = False, home: Optional[Path] = None, cwd: Optional[Path] = None) -> Plan:
    if agent not in AGENTS:
        raise ValueError(f"unknown agent {agent!r}; choose from {', '.join(AGENTS)}")
    home = Path(home or Path.home())
    cwd = Path(cwd or Path.cwd())
    cmd = server_command()
    p = Plan(agent)

    if agent == "claude-code":
        if project:
            path = cwd / ".mcp.json"
            exists, apply, detail = _merge_json(path)
            p.add("mcp", str(path), detail, apply, exists)
        else:
            claude = shutil.which("claude")
            args = ["claude", "mcp", "add", "--scope", "user", "openlens", "--", *cmd]

            def apply_cli():
                if claude is None:
                    raise RuntimeError("the claude CLI is not on PATH; run: " + " ".join(args))
                subprocess.run(args, check=True, capture_output=True, text=True)

            p.add("mcp", "claude mcp (user scope)", " ".join(args), apply_cli, _claude_has_openlens(claude))
        skill = (cwd / ".claude" if project else home / ".claude") / "skills" / "openlens" / "SKILL.md"
        p.add("skill", str(skill), "agent skill: when to verify and how", _write_file(skill, skill_text()), skill.exists())

    elif agent == "codex":
        path = (cwd / ".codex" if project else home / ".codex") / "config.toml"
        text = path.read_text(encoding="utf-8") if path.exists() else ""
        block = "\n[mcp_servers.openlens]\ncommand = " + json.dumps(cmd[0]) + "\nargs = " + json.dumps(cmd[1:]) + "\n"

        def apply_toml():
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as f:
                f.write(block)

        p.add("mcp", str(path), block.strip(), apply_toml, "[mcp_servers.openlens]" in text)
        agents_md = (cwd if project else home / ".codex") / "AGENTS.md"
        note = AGENTS_NOTE
        has = agents_md.exists() and "openlens" in agents_md.read_text(encoding="utf-8")

        def apply_md():
            agents_md.parent.mkdir(parents=True, exist_ok=True)
            with agents_md.open("a", encoding="utf-8") as f:
                f.write(("\n" if agents_md.exists() and agents_md.stat().st_size else "") + note)

        p.add("instructions", str(agents_md), "short openlens section for AGENTS.md", apply_md, has)

    elif agent == "cursor":
        path = (cwd if project else home) / ".cursor" / "mcp.json"
        exists, apply, detail = _merge_json(path)
        p.add("mcp", str(path), detail, apply, exists)

    else:  # claude-desktop
        path = _desktop_config(home)
        exists, apply, detail = _merge_json(path)
        p.add("mcp", str(path), detail, apply, exists)
    return p


def _claude_has_openlens(claude: Optional[str]) -> bool:
    if claude is None:
        return False
    try:
        r = subprocess.run([claude, "mcp", "get", "openlens"], capture_output=True, text=True, timeout=20)
        return r.returncode == 0
    except Exception:
        return False


def _desktop_config(home: Path) -> Path:
    if sys.platform == "darwin":
        return home / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"
    if os.name == "nt":
        return Path(os.environ.get("APPDATA", home / "AppData" / "Roaming")) / "Claude" / "claude_desktop_config.json"
    return home / ".config" / "Claude" / "claude_desktop_config.json"


AGENTS_NOTE = """## Documents (openlens)

PDFs and images: read them with the `openlens` MCP tools (or `openlens read FILE`), cite line ids like
[p1:l4], and before reporting any number, date, amount, ID or quote from a document, verify it:
`check_fields` for extracted values, `check_answer` for a drafted answer, `check_quotes` for quotes.
On verdict `fix`, use the page's value (`page_value` / `nearest`). Search many files with
`openlens search DIR "query"`; compare versions with `openlens diff OLD NEW`.
"""
