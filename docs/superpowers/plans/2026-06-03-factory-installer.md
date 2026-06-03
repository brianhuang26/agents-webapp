# Factory Installer Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 建立 `scripts/install_factory.py`，把本 repo 的 7-agent 工廠基礎設施互動式、冪等地接入一個獨立目標專案；並順手修正 `boundary-check.js` 的絕對路徑比對 bug。

**Architecture:** 單檔 Python 腳本（互動 CLI + 可單測純函式），純函式負責「會弄壞東西」的邏輯（settings 合併、CLAUDE.md 區塊 upsert、gitignore/pre-commit 合併、factory-config 產生），互動/檔案 IO 為薄殼。boundary-check.js 新增 `toRelativePosix` 純函式，在比對前把絕對路徑正規化為相對 posix 路徑。

**Tech Stack:** Python 3（stdlib `unittest`/`argparse`/`json`/`re`/`shutil`/`subprocess`，零第三方依賴）；既有 Node.js hook（`node --test`）；Windows + PowerShell 環境。

**Spec:** `docs/superpowers/specs/2026-06-03-factory-installer-design.md`

---

## 檔案結構

- Modify: `.claude/hooks/boundary-check.js` — 新增 `toRelativePosix`，`checkBoundary` 接受 `baseDir`，CLI 傳 `process.cwd()`。
- Modify: `.claude/hooks/test/boundary-check.test.js` — 追加絕對路徑案例。
- Create: `scripts/install_factory.py` — 主腳本（純函式 + 互動殼 + CLI）。
- Create: `scripts/test_install_factory.py` — 純函式 `unittest`。

---

## Task 1: 修正 boundary-check.js 絕對路徑比對

**Files:**
- Modify: `.claude/hooks/boundary-check.js`
- Test: `.claude/hooks/test/boundary-check.test.js`

- [ ] **Step 1: 追加失敗測試（絕對路徑）**

在 `.claude/hooks/test/boundary-check.test.js` 末尾追加（用 `path` 模組產生當前平台的絕對路徑，確保跨平台）：
```js
const path = require('node:path');
const { toRelativePosix } = require('../boundary-check.js');

const beAbsState = { agent: 'backend-builder', mode: 'restricted', allowedWriteGlobs: ['src/api/**'] };
const absBase = path.resolve('proj');

test('toRelativePosix: 絕對路徑轉相對 posix', () => {
  assert.equal(toRelativePosix(path.join(absBase, 'src', 'api', 'h.cs'), absBase), 'src/api/h.cs');
});

test('toRelativePosix: 相對路徑維持不變', () => {
  assert.equal(toRelativePosix('web/App.tsx', absBase), 'web/App.tsx');
});

test('checkBoundary: 絕對路徑命中相對 glob → 放行', () => {
  const abs = path.join(absBase, 'src', 'api', 'h.cs');
  const r = checkBoundary({ tool_name: 'Edit', tool_input: { file_path: abs } }, beAbsState, absBase);
  assert.equal(r.allow, true);
});

test('checkBoundary: 絕對路徑越界 → 拒絕', () => {
  const abs = path.join(absBase, 'web', 'App.tsx');
  const r = checkBoundary({ tool_name: 'Edit', tool_input: { file_path: abs } }, beAbsState, absBase);
  assert.equal(r.allow, false);
});
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `node --test .claude/hooks/test/boundary-check.test.js`
Expected: FAIL（`toRelativePosix is not a function`，且絕對路徑 checkBoundary 案例不符預期）。

- [ ] **Step 3: 實作 toRelativePosix 並接到 checkBoundary**

在 `.claude/hooks/boundary-check.js` 的 `normalize` 之後加入：
```js
function toRelativePosix(filePath, baseDir) {
  const path = require('path');
  const f = String(filePath);
  const rel = path.isAbsolute(f) ? path.relative(baseDir, f) : f;
  return normalize(rel);
}
```
把 `checkBoundary` 簽名與取路徑處改為（新增第三參數 `baseDir`，預設 `process.cwd()`；比對前先正規化）：
```js
function checkBoundary(input, state, baseDir) {
  if (!state || state.mode !== 'restricted') return { allow: true, reason: 'unrestricted' };
  const tool = input && input.tool_name;
  if (!WRITE_TOOLS.has(tool)) return { allow: true, reason: 'read-only tool' };
  const rawPath = input.tool_input && input.tool_input.file_path;
  if (!rawPath) return { allow: false, reason: `${state.agent}: write without file_path` };
  const filePath = toRelativePosix(rawPath, baseDir || process.cwd());
  const globs = state.allowedWriteGlobs || [];
  const ok = globs.some((g) => globMatch(g, filePath));
  return ok
    ? { allow: true, reason: 'within boundary' }
    : { allow: false, reason: `${state.agent} may not write ${filePath} (allowed: ${globs.join(', ')})` };
}
```
把匯出加入 `toRelativePosix`：
```js
module.exports = { globMatch, checkBoundary, renderDecision, toRelativePosix };
```

- [ ] **Step 4: CLI 傳入 cwd**

在 `require.main === module` 區塊，把 `checkBoundary(input, loadState())` 改為：
```js
const decision = checkBoundary(input, loadState(), process.cwd());
```

- [ ] **Step 5: 跑全部 boundary 測試確認通過**

Run: `node --test .claude/hooks/test/boundary-check.test.js`
Expected: PASS（既有案例 + 4 個新案例全過）。

- [ ] **Step 6: Commit**

```
git add .claude/hooks/boundary-check.js .claude/hooks/test/boundary-check.test.js
git commit -m "fix(hooks): boundary-check matches absolute file_path against relative globs

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 2: install_factory 純函式 — LANG_COMMANDS 與 build_factory_config

**Files:**
- Create: `scripts/install_factory.py`
- Test: `scripts/test_install_factory.py`

- [ ] **Step 1: 寫失敗測試**

`scripts/test_install_factory.py`:
```python
import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import install_factory as inf


class TestBuildFactoryConfig(unittest.TestCase):
    def sample(self):
        return {
            "backend_paths": ["src/api/**"],
            "backend_lang": "dotnet",
            "backend_test": "dotnet test",
            "backend_build": "dotnet build",
            "frontend_paths": ["web/**"],
            "frontend_framework": "react",
            "frontend_test": "npm test",
            "frontend_build": "npm run build",
            "test_paths": ["tests/**", "**/*.test.*"],
        }

    def test_lang_commands_table(self):
        self.assertEqual(inf.LANG_COMMANDS["go"], ("go test ./...", "go build ./..."))
        self.assertEqual(inf.LANG_COMMANDS["python"], ("pytest", "python -m build"))

    def test_build_contains_fence_and_marker(self):
        out = inf.build_factory_config(self.sample())
        self.assertTrue(out.startswith("```yaml"))
        self.assertIn("# factory-config", out)
        self.assertTrue(out.rstrip().endswith("```"))

    def test_build_quotes_commands_and_formats_paths(self):
        out = inf.build_factory_config(self.sample())
        self.assertIn("paths: [src/api/**]", out)
        self.assertIn('test: "dotnet test"', out)
        self.assertIn('paths: ["tests/**", "**/*.test.*"]', out)


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `python -m unittest scripts.test_install_factory -v` （或 `cd scripts; python -m unittest test_install_factory -v`）
Expected: FAIL（`ModuleNotFoundError: install_factory` 或 `AttributeError`）。

- [ ] **Step 3: 實作 install_factory.py 的查表與 build_factory_config**

`scripts/install_factory.py`（先只放這段；後續 Task 追加）：
```python
#!/usr/bin/env python3
"""把 7-agent 工廠基礎設施接入目標專案。詳見
docs/superpowers/specs/2026-06-03-factory-installer-design.md"""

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
```

- [ ] **Step 4: 跑測試確認通過**

Run: `cd scripts; python -m unittest test_install_factory -v`
Expected: PASS（3 tests）。

- [ ] **Step 5: Commit**

```
git add scripts/install_factory.py scripts/test_install_factory.py
git commit -m "feat(installer): add LANG_COMMANDS and build_factory_config

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 3: 純函式 — merge_settings

**Files:**
- Modify: `scripts/install_factory.py`
- Test: `scripts/test_install_factory.py`

- [ ] **Step 1: 追加失敗測試**

在 `scripts/test_install_factory.py` 追加：
```python
class TestMergeSettings(unittest.TestCase):
    def test_empty_adds_hook(self):
        out = inf.merge_settings({}, inf.FACTORY_HOOK)
        pre = out["hooks"]["PreToolUse"]
        self.assertEqual(len(pre), 1)
        self.assertEqual(pre[0]["hooks"][0]["command"], "node .claude/hooks/boundary-check.js")

    def test_preserves_existing_unrelated_hook(self):
        existing = {"hooks": {"PreToolUse": [
            {"matcher": "Bash", "hooks": [{"type": "command", "command": "echo hi"}]}
        ]}, "env": {"FOO": "1"}}
        out = inf.merge_settings(existing, inf.FACTORY_HOOK)
        self.assertEqual(out["env"], {"FOO": "1"})
        self.assertEqual(len(out["hooks"]["PreToolUse"]), 2)

    def test_idempotent(self):
        once = inf.merge_settings({}, inf.FACTORY_HOOK)
        twice = inf.merge_settings(once, inf.FACTORY_HOOK)
        self.assertEqual(len(twice["hooks"]["PreToolUse"]), 1)
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `cd scripts; python -m unittest test_install_factory -v`
Expected: FAIL（`AttributeError: FACTORY_HOOK` / `merge_settings`）。

- [ ] **Step 3: 實作 FACTORY_HOOK 與 merge_settings**

在 `scripts/install_factory.py` 追加：
```python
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
```

- [ ] **Step 4: 跑測試確認通過**

Run: `cd scripts; python -m unittest test_install_factory -v`
Expected: PASS（含先前共 6 tests）。

- [ ] **Step 5: Commit**

```
git add scripts/install_factory.py scripts/test_install_factory.py
git commit -m "feat(installer): add idempotent merge_settings

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 4: 純函式 — upsert_factory_config_block

**Files:**
- Modify: `scripts/install_factory.py`
- Test: `scripts/test_install_factory.py`

- [ ] **Step 1: 追加失敗測試**

```python
class TestUpsertFactoryConfig(unittest.TestCase):
    BLOCK_A = "```yaml\n# factory-config\nbackend:\n  paths: [src/api/**]\n```"
    BLOCK_B = "```yaml\n# factory-config\nbackend:\n  paths: [app/**]\n```"

    def test_append_when_absent(self):
        out = inf.upsert_factory_config_block("# My Project\n", self.BLOCK_A)
        self.assertIn("# My Project", out)
        self.assertIn("paths: [src/api/**]", out)

    def test_replace_when_present(self):
        first = inf.upsert_factory_config_block("# P\n", self.BLOCK_A)
        second = inf.upsert_factory_config_block(first, self.BLOCK_B)
        self.assertIn("paths: [app/**]", second)
        self.assertNotIn("paths: [src/api/**]", second)
        self.assertEqual(second.count("# factory-config"), 1)

    def test_preserves_other_content(self):
        out = inf.upsert_factory_config_block("# P\n\nintro text\n", self.BLOCK_A)
        self.assertIn("intro text", out)
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `cd scripts; python -m unittest test_install_factory -v`
Expected: FAIL（`AttributeError: upsert_factory_config_block`）。

- [ ] **Step 3: 實作 upsert_factory_config_block**

在 `scripts/install_factory.py` 頂部 import 區加 `import re`，並追加：
```python
_FC_RE = re.compile(r"```yaml\s*\n# factory-config.*?\n```", re.DOTALL)


def upsert_factory_config_block(text, block):
    if _FC_RE.search(text):
        return _FC_RE.sub(lambda m: block, text)
    if text == "":
        return block + "\n"
    sep = "\n" if text.endswith("\n") else "\n\n"
    return text + sep + block + "\n"
```
（用 `lambda m: block` 而非字串，避免 block 內的 `\` 或群組參照被 `re.sub` 解析。）

- [ ] **Step 4: 跑測試確認通過**

Run: `cd scripts; python -m unittest test_install_factory -v`
Expected: PASS（共 9 tests）。

- [ ] **Step 5: Commit**

```
git add scripts/install_factory.py scripts/test_install_factory.py
git commit -m "feat(installer): add upsert_factory_config_block

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 5: 純函式 — gitignore_ensure 與 merge_precommit

**Files:**
- Modify: `scripts/install_factory.py`
- Test: `scripts/test_install_factory.py`

- [ ] **Step 1: 追加失敗測試**

```python
class TestGitignoreAndPrecommit(unittest.TestCase):
    def test_gitignore_adds_missing(self):
        out = inf.gitignore_ensure("node_modules/\n", [".factory/", "node_modules/"])
        self.assertIn(".factory/", out)
        self.assertEqual(out.count("node_modules/"), 1)

    def test_gitignore_idempotent(self):
        once = inf.gitignore_ensure("", [".factory/", "node_modules/"])
        twice = inf.gitignore_ensure(once, [".factory/", "node_modules/"])
        self.assertEqual(once, twice)

    def test_precommit_create_when_none(self):
        out = inf.merge_precommit(None, "node .claude/hooks/secrets-scan.js")
        self.assertTrue(out.startswith("#!/bin/sh"))
        self.assertIn("secrets-scan.js", out)

    def test_precommit_appends_to_existing(self):
        existing = "#!/bin/sh\nnpm run lint\n"
        out = inf.merge_precommit(existing, "node .claude/hooks/secrets-scan.js")
        self.assertIn("npm run lint", out)
        self.assertIn("secrets-scan.js", out)

    def test_precommit_idempotent(self):
        existing = "#!/bin/sh\nnode .claude/hooks/secrets-scan.js\n"
        out = inf.merge_precommit(existing, "node .claude/hooks/secrets-scan.js")
        self.assertEqual(out, existing)
```

- [ ] **Step 2: 跑測試確認失敗**

Run: `cd scripts; python -m unittest test_install_factory -v`
Expected: FAIL（`AttributeError`）。

- [ ] **Step 3: 實作兩個函式**

在 `scripts/install_factory.py` 追加：
```python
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
```

- [ ] **Step 4: 跑測試確認通過**

Run: `cd scripts; python -m unittest test_install_factory -v`
Expected: PASS（共 14 tests）。

- [ ] **Step 5: Commit**

```
git add scripts/install_factory.py scripts/test_install_factory.py
git commit -m "feat(installer): add gitignore_ensure and merge_precommit

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 6: 互動殼、動作計畫與 CLI（含 --dry-run）

**Files:**
- Modify: `scripts/install_factory.py`

此 Task 為薄殼整合，無單測；以 `--dry-run` 手動煙霧驗證。

- [ ] **Step 1: 追加 import、來源定位與互動 helper**

在 `scripts/install_factory.py` 頂部（緊接既有 import）加入：
```python
import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_CLAUDE = REPO_ROOT / ".claude"
COPY_DIRS = ["agents", "skills", "hooks"]
GITIGNORE_ENTRIES = [".factory/", "node_modules/"]
PRECOMMIT_LINE = "node .claude/hooks/secrets-scan.js"
```
並在檔案下方（純函式之後）加入互動 helper：
```python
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
```

- [ ] **Step 2: 追加 apply 與 main**

繼續追加：
```python
def _log(dry, msg):
    print(("[plan] " if dry else "[done] ") + msg)


def apply(target, answers, dry):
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
    else:
        print("[warn] 非 git repo，略過 pre-commit hook 安裝")


def main(argv=None):
    parser = argparse.ArgumentParser(description="接入 7-agent 工廠到目標專案")
    parser.add_argument("target", help="目標專案根路徑")
    parser.add_argument("--dry-run", action="store_true", help="只印計畫不寫檔")
    parser.add_argument("--verify", action="store_true", help="安裝後跑驗證")
    parser.add_argument("--yes", action="store_true", help="互動問答全採預設")
    args = parser.parse_args(argv)

    target = Path(args.target)
    if not target.is_dir():
        print("[error] 目標路徑不存在: %s" % target, file=sys.stderr)
        return 2
    if not SRC_CLAUDE.is_dir():
        print("[error] 找不到來源 .claude/（腳本是否被搬離 repo?）", file=sys.stderr)
        return 2
    if not (target / ".git").is_dir():
        print("[warn] 目標非 git repo：pre-commit hook 將略過")
    if shutil.which("node") is None:
        print("[warn] 找不到 node：hook 執行期需要 Node.js")

    answers = prompt_answers(args.yes)
    apply(target, answers, args.dry_run)
    if args.verify and not args.dry_run:
        rc = verify(target)
        if rc != 0:
            return rc
    print("\n完成。下一步：在目標專案開 Claude Code，說「做 XX 功能」。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 3: 加一個臨時的 verify stub（Task 7 取代）**

為使 `main` 可執行，先加最小 stub（Task 7 會以真實版取代）：
```python
def verify(target):
    print("[verify] (stub) 尚未實作")
    return 0
```

- [ ] **Step 4: --dry-run 煙霧驗證**

Run (PowerShell)：
```
$tmp = New-Item -ItemType Directory -Force "$env:TEMP\factory-target"
python scripts/install_factory.py "$tmp" --dry-run --yes
```
Expected: 印出多行 `[plan] copy .claude/agents/ ...`、`[plan] merge settings.json ...`、`[plan] upsert factory-config ...` 等，且 `$tmp` 內**沒有**任何檔案被建立（dry-run）。

- [ ] **Step 5: Commit**

```
git add scripts/install_factory.py
git commit -m "feat(installer): add interactive CLI, apply plan and --dry-run

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 7: --verify 實作與端到端煙霧驗證

**Files:**
- Modify: `scripts/install_factory.py`

- [ ] **Step 1: 以真實 verify 取代 stub**

把 Task 6 的 `verify` stub 替換為：
```python
def verify(target):
    target = Path(target)
    test_dir = target / ".claude" / "hooks" / "test"
    print("[verify] node --test %s" % test_dir)
    rc = subprocess.run(["node", "--test", str(test_dir)]).returncode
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
```

- [ ] **Step 2: 端到端實裝 + 驗證（臨時 git repo）**

Run (PowerShell)：
```
$tmp = "$env:TEMP\factory-real"
Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force $tmp | Out-Null
git -C $tmp init | Out-Null
python scripts/install_factory.py "$tmp" --yes --verify
```
Expected:
- `$tmp/.claude/agents`、`skills`、`hooks` 已複製；
- `$tmp/.claude/settings.json` 含 PreToolUse boundary hook；
- `$tmp/CLAUDE.md` 含 `# factory-config`；
- `$tmp/.gitignore` 含 `.factory/`；
- `$tmp/.git/hooks/pre-commit` 含 secrets-scan；
- `[verify]` 工廠單元測試 PASS、邊界煙霧 `-> OK`（絕對路徑誤擋已修）。

- [ ] **Step 3: 冪等驗證（重跑）**

Run (PowerShell)：
```
python scripts/install_factory.py "$tmp" --yes
Get-Content "$tmp\.claude\settings.json"
(Select-String -Path "$tmp\CLAUDE.md" -Pattern "# factory-config").Count
```
Expected: settings.json 的 PreToolUse 只有一個 boundary hook；CLAUDE.md 的 `# factory-config` 計數為 1（未疊加）。清理：`Remove-Item -Recurse -Force $tmp`。

- [ ] **Step 4: Commit**

```
git add scripts/install_factory.py
git commit -m "feat(installer): add --verify with absolute-path boundary smoke test

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Task 8: 文件與紀錄

**Files:**
- Modify: `docs/discussions/2026-06-03-factory-installer-brainstorm.md`

- [ ] **Step 1: 追加執行摘要**

在該 discussion 檔末尾追加一節「## 實作摘要」，記錄：完成的 Task、最終測試數（boundary 既有 + 4 新；installer 14 純函式測試）、端到端煙霧與冪等驗證結果、boundary-check 絕對路徑修正已生效。

- [ ] **Step 2: Commit**

```
git add docs/discussions/2026-06-03-factory-installer-brainstorm.md
git commit -m "docs: record factory-installer execution summary

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>"
```

---

## Self-Review（對照 spec）

**Spec 覆蓋檢查：**
- spec §3 檔案/來源定位 → Task 6 Step 1（`REPO_ROOT`/`SRC_CLAUDE`）✔
- spec §3.1 boundary-check 修正 → Task 1 ✔
- spec §4 CLI 旗標 → Task 6 main（`--dry-run`/`--verify`/`--yes`）✔
- spec §5 執行流程/套用順序 → Task 6 apply ✔
- spec §6 五個純函式 → Task 2–5 ✔
- spec §7 互動欄位/命令預設表 → Task 2 LANG_COMMANDS + Task 6 prompt_answers ✔
- spec §8 智慧合併/冪等 → Task 3/4/5 測試 + Task 7 Step 3 冪等驗證 ✔
- spec §9 錯誤處理 → Task 6 main（路徑不存在、來源缺、非 git、無 node）✔
- spec §10 --verify 三項（單元測試、煙霧、絕對路徑）→ Task 7 ✔
- spec §11 成功標準 1–6 → Task 7 端到端 + 冪等、Task 1 boundary ✔

**型別/命名一致性：** `build_factory_config`/`merge_settings`/`upsert_factory_config_block`/`gitignore_ensure`/`merge_precommit`/`FACTORY_HOOK`/`LANG_COMMANDS`/`prompt_answers`/`apply`/`verify`/`_run_hook` 跨 Task 一致；`toRelativePosix`/`checkBoundary(input, state, baseDir)` 在 Task 1 一致。

**Placeholder 掃描：** Task 6 的 `verify` 為刻意的 stub，已在 Task 7 Step 1 明確以完整實作取代；其餘無 TBD/TODO。

無發現缺口。
