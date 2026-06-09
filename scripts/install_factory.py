#!/usr/bin/env python3
"""把 7-agent 工廠基礎設施接入目標專案。詳見
docs/superpowers/specs/2026-06-03-factory-installer-design.md"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_CLAUDE = REPO_ROOT / ".claude"
COPY_DIRS = ["agents", "skills", "hooks"]
GITIGNORE_ENTRIES = [".factory/", "node_modules/"]
PRECOMMIT_LINE = "node .claude/hooks/secrets-scan.js"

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


RULES_START = "<!-- factory-rules:start -->"
RULES_END = "<!-- factory-rules:end -->"
_RULES_RE = re.compile(re.escape(RULES_START) + r".*?" + re.escape(RULES_END), re.DOTALL)


def extract_working_rules(text):
    """從本 repo CLAUDE.md 擷取 Part 0 + Rule 1–12（去標題與結尾分隔線）。"""
    start = text.find("# Part 0")
    if start < 0:
        return ""
    lines = text[start:].splitlines()
    while lines and lines[-1].strip() in ("", "---"):
        lines.pop()
    return "\n".join(lines)


def wrap_rules_block(rules):
    return RULES_START + "\n" + rules.strip() + "\n" + RULES_END


def upsert_rules_block(text, block):
    if _RULES_RE.search(text):
        return _RULES_RE.sub(lambda m: block, text)
    if text == "":
        return block + "\n"
    sep = "\n" if text.endswith("\n") else "\n\n"
    return text + sep + block + "\n"


def gitignore_ensure(text, entries):
    present = set(line.strip() for line in text.splitlines())
    add = [e for e in entries if e not in present]
    if not add:
        return text
    out = text
    if out and not out.endswith("\n"):
        out += "\n"
    return out + "\n".join(add) + "\n"


def merge_precommit(existing, line):
    if existing is None:
        return "#!/bin/sh\n" + line + "\n"
    if line in existing:
        return existing
    out = existing if existing.endswith("\n") else existing + "\n"
    return out + line + "\n"


def _ask(prompt, default, assume_yes):
    if assume_yes:
        return default
    s = input("%s [%s]: " % (prompt, default)).strip()
    return s or default


def _ask_choice(prompt, choices, default, assume_yes):
    if assume_yes:
        return default
    s = _ask("%s %s" % (prompt, "/".join(choices)), default, False)
    return s if s in choices else default


def _parse_list(raw):
    return [p.strip() for p in raw.split(",") if p.strip()]


def prompt_answers(assume_yes):
    backend_lang = _ask_choice("後端語言", list(LANG_COMMANDS), "dotnet", assume_yes)
    dtest, dbuild = LANG_COMMANDS[backend_lang]
    return {
        "backend_paths": _parse_list(_ask("後端可寫路徑(逗號分隔)", "src/api/**", assume_yes)),
        "backend_lang": backend_lang,
        "backend_test": _ask("後端測試命令", dtest, assume_yes),
        "backend_build": _ask("後端建置命令", dbuild, assume_yes),
        "frontend_paths": _parse_list(_ask("前端可寫路徑(逗號分隔)", "web/**", assume_yes)),
        "frontend_framework": _ask_choice("前端框架", ["react", "angular"], "react", assume_yes),
        "frontend_test": _ask("前端測試命令", "npm test", assume_yes),
        "frontend_build": _ask("前端建置命令", "npm run build", assume_yes),
        "test_paths": _parse_list(_ask("測試檔可寫 glob(逗號分隔)", "tests/**,**/*.test.*", assume_yes)),
    }


def _log(dry, msg):
    print(("[plan] " if dry else "[done] ") + msg)


def apply(target, answers, dry, with_rules=False):
    target = Path(target)
    dst_claude = target / ".claude"

    for d in COPY_DIRS:
        _log(dry, "copy .claude/%s/ -> %s" % (d, dst_claude / d))
        if not dry:
            shutil.copytree(SRC_CLAUDE / d, dst_claude / d, dirs_exist_ok=True)

    settings_path = dst_claude / "settings.json"
    existing = {}
    if settings_path.exists():
        existing = json.loads(settings_path.read_text(encoding="utf-8"))
    merged = merge_settings(existing, FACTORY_HOOK)
    _log(dry, "merge settings.json (PreToolUse boundary hook)")
    if not dry:
        dst_claude.mkdir(parents=True, exist_ok=True)
        settings_path.write_text(json.dumps(merged, indent=2) + "\n", encoding="utf-8")

    claude_md = target / "CLAUDE.md"
    md_text = claude_md.read_text(encoding="utf-8") if claude_md.exists() else ""
    new_md = upsert_factory_config_block(md_text, build_factory_config(answers))
    _log(dry, "upsert factory-config block in CLAUDE.md")
    if with_rules:
        rules = extract_working_rules((REPO_ROOT / "CLAUDE.md").read_text(encoding="utf-8"))
        new_md = upsert_rules_block(new_md, wrap_rules_block(rules))
        _log(dry, "upsert working-rules block in CLAUDE.md")
    if not dry:
        claude_md.write_text(new_md, encoding="utf-8")

    gi = target / ".gitignore"
    gi_text = gi.read_text(encoding="utf-8") if gi.exists() else ""
    new_gi = gitignore_ensure(gi_text, GITIGNORE_ENTRIES)
    _log(dry, "ensure .gitignore entries: %s" % ", ".join(GITIGNORE_ENTRIES))
    if not dry and new_gi != gi_text:
        gi.write_text(new_gi, encoding="utf-8")

    hook_dir = target / ".git" / "hooks"
    if (target / ".git").is_dir():
        pc = hook_dir / "pre-commit"
        existing_pc = pc.read_text(encoding="utf-8") if pc.exists() else None
        new_pc = merge_precommit(existing_pc, PRECOMMIT_LINE)
        _log(dry, "install/merge .git/hooks/pre-commit (secrets-scan)")
        if not dry:
            hook_dir.mkdir(parents=True, exist_ok=True)
            pc.write_text(new_pc, encoding="utf-8")


def verify(target):
    target = Path(target)
    test_dir = target / ".claude" / "hooks" / "test"
    # 明確列出測試檔再傳給 node：node --test <目錄> 在新版 Node 會把目錄
    # 當模組載入而失敗，傳檔案清單則跨版本穩定。
    test_files = sorted(str(p) for p in test_dir.glob("*.test.js"))
    if not test_files:
        print("[verify] 找不到 hook 測試檔: %s" % test_dir, file=sys.stderr)
        return 1
    print("[verify] node --test %s" % " ".join(test_files))
    rc = subprocess.run(["node", "--test", *test_files]).returncode
    if rc != 0:
        print("[verify] 工廠單元測試失敗", file=sys.stderr)
        return rc

    factory = target / ".factory"
    factory.mkdir(parents=True, exist_ok=True)
    state = factory / "active-agent.json"
    state.write_text(
        json.dumps({"agent": "backend-builder", "mode": "restricted",
                    "allowedWriteGlobs": ["src/api/**"]}),
        encoding="utf-8",
    )
    hook = target / ".claude" / "hooks" / "boundary-check.js"
    deny_abs = str((target / "web" / "App.tsx").resolve())
    allow_abs = str((target / "src" / "api" / "h.cs").resolve())
    deny = _run_hook(hook, target, deny_abs)
    allow = _run_hook(hook, target, allow_abs)
    state.unlink()
    ok = ("deny" in deny) and (allow.strip() == "")
    print("[verify] 邊界煙霧(絕對路徑): deny=%r allow=%r -> %s"
          % ("deny" in deny, allow.strip() == "", "OK" if ok else "FAIL"))
    return 0 if ok else 1


def _run_hook(hook, cwd, file_path):
    payload = json.dumps({"tool_name": "Edit", "tool_input": {"file_path": file_path}})
    p = subprocess.run(["node", str(hook)], input=payload, cwd=str(cwd),
                       capture_output=True, text=True)
    return p.stdout


def main(argv=None):
    parser = argparse.ArgumentParser(description="接入 7-agent 工廠到目標專案")
    parser.add_argument("target", nargs="?", default=".", help="目標專案根路徑（預設：當前目錄）")
    parser.add_argument("--dry-run", action="store_true", help="只印計畫不寫檔")
    parser.add_argument("--verify", action="store_true", help="安裝後跑驗證")
    parser.add_argument("--yes", action="store_true", help="互動問答全採預設")
    parser.add_argument("--with-rules", action="store_true",
                        help="一併把本 repo 的工作規則(Part 0 + Rule 1–12)寫入目標 CLAUDE.md")
    args = parser.parse_args(argv)

    target = Path(args.target)
    if not target.is_dir():
        print("[error] 目標路徑不存在: %s" % target, file=sys.stderr)
        return 2
    if not SRC_CLAUDE.is_dir():
        print("[error] 找不到來源 .claude/（腳本是否被搬離 repo?）", file=sys.stderr)
        return 2
    if args.with_rules and not (REPO_ROOT / "CLAUDE.md").is_file():
        print("[error] --with-rules 但找不到來源 CLAUDE.md: %s"
              % (REPO_ROOT / "CLAUDE.md"), file=sys.stderr)
        return 2
    if not (target / ".git").is_dir():
        print("[warn] 目標非 git repo：pre-commit hook 將略過")
    if shutil.which("node") is None:
        print("[warn] 找不到 node：hook 執行期需要 Node.js")

    try:
        answers = prompt_answers(args.yes)
    except EOFError:
        print("[error] 非互動終端無法進行問答：請加 --yes 採用預設值，"
              "或在互動終端執行。", file=sys.stderr)
        return 2
    apply(target, answers, args.dry_run, args.with_rules)
    if args.verify and not args.dry_run:
        rc = verify(target)
        if rc != 0:
            return rc
    print("\n完成。下一步：在目標專案開 Claude Code，說「做 XX 功能」。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
