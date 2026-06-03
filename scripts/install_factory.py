#!/usr/bin/env python3
"""把 7-agent 工廠基礎設施接入目標專案。詳見
docs/superpowers/specs/2026-06-03-factory-installer-design.md"""

import re

LANG_COMMANDS = {
    "dotnet": ("dotnet test", "dotnet build"),
    "go": ("go test ./...", "go build ./..."),
    "rust": ("cargo test", "cargo build"),
    "python": ("pytest", "python -m build"),
    "java": ("mvn test", "mvn package"),
}


def _fmt_paths(items):
    return "[" + ", ".join(items) + "]"


def _fmt_quoted_paths(items):
    return "[" + ", ".join('"%s"' % i for i in items) + "]"


def build_factory_config(a):
    lines = [
        "```yaml",
        "# factory-config",
        "backend:",
        "  paths: %s" % _fmt_paths(a["backend_paths"]),
        "  lang: %s" % a["backend_lang"],
        '  test: "%s"' % a["backend_test"],
        '  build: "%s"' % a["backend_build"],
        "frontend:",
        "  paths: %s" % _fmt_paths(a["frontend_paths"]),
        "  framework: %s" % a["frontend_framework"],
        '  test: "%s"' % a["frontend_test"],
        '  build: "%s"' % a["frontend_build"],
        "test:",
        "  paths: %s" % _fmt_quoted_paths(a["test_paths"]),
        "```",
    ]
    return "\n".join(lines)


FACTORY_HOOK = {
    "matcher": "Edit|Write|NotebookEdit",
    "hooks": [{"type": "command", "command": "node .claude/hooks/boundary-check.js"}],
}


def merge_settings(existing, factory_hook):
    settings = dict(existing or {})
    hooks = dict(settings.get("hooks") or {})
    pre = list(hooks.get("PreToolUse") or [])
    cmd = factory_hook["hooks"][0]["command"]
    already = any(
        any(h.get("command") == cmd for h in (entry.get("hooks") or []))
        for entry in pre
    )
    if not already:
        pre.append(factory_hook)
    hooks["PreToolUse"] = pre
    settings["hooks"] = hooks
    return settings


_FC_RE = re.compile(r"```yaml\s*\n# factory-config.*?\n```", re.DOTALL)


def upsert_factory_config_block(text, block):
    if _FC_RE.search(text):
        return _FC_RE.sub(lambda m: block, text)
    if text == "":
        return block + "\n"
    sep = "\n" if text.endswith("\n") else "\n\n"
    return text + sep + block + "\n"
