import os
import subprocess
import sys
import tempfile
import unittest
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


class TestNonInteractiveCLI(unittest.TestCase):
    """黑箱：非互動 stdin（無 TTY）下的行為。回歸先前 bug：
    無 --yes 時 prompt 階段 EOFError 崩潰，apply 從未執行→一檔未複製。"""

    SCRIPT = str(Path(inf.__file__).resolve())

    def _run(self, target, *extra):
        return subprocess.run(
            [sys.executable, self.SCRIPT, target, *extra],
            stdin=subprocess.DEVNULL, capture_output=True, text=True,
        )

    def test_non_interactive_without_yes_fails_loud(self):
        with tempfile.TemporaryDirectory() as d:
            p = self._run(d)
            self.assertNotEqual(p.returncode, 0)
            self.assertIn("--yes", p.stderr)
            self.assertNotIn("EOFError", p.stderr)
            self.assertFalse((Path(d) / ".claude").exists())

    def test_non_interactive_with_yes_copies_claude(self):
        with tempfile.TemporaryDirectory() as d:
            p = self._run(d, "--yes")
            self.assertEqual(p.returncode, 0, p.stderr)
            for sub in ("agents", "skills", "hooks"):
                self.assertTrue((Path(d) / ".claude" / sub).is_dir(),
                                "缺少 .claude/%s" % sub)

    def test_with_rules_writes_rules_into_claude_md(self):
        with tempfile.TemporaryDirectory() as d:
            p = self._run(d, "--yes", "--with-rules")
            self.assertEqual(p.returncode, 0, p.stderr)
            md = (Path(d) / "CLAUDE.md").read_text(encoding="utf-8")
            self.assertIn("## Rule 12 — Fail loud", md)
            self.assertIn(inf.RULES_START, md)
            self.assertIn("# factory-config", md)  # 兩區塊並存

    def test_without_rules_omits_rules(self):
        with tempfile.TemporaryDirectory() as d:
            p = self._run(d, "--yes")
            self.assertEqual(p.returncode, 0, p.stderr)
            md = (Path(d) / "CLAUDE.md").read_text(encoding="utf-8")
            self.assertNotIn(inf.RULES_START, md)
            self.assertNotIn("## Rule 12", md)


class TestWorkingRules(unittest.TestCase):
    SAMPLE = (
        "# CLAUDE.md\n\n---\n\n"
        "# Part 0 — 前言\n序言內容\n\n"
        "# Part 1 — Working Rules\n\n簡介\n\n"
        "## Rule 1 — Think Before Coding\n內文\n\n"
        "## Rule 12 — Fail loud\n別靜默跳過\n\n---\n\n---\n"
    )

    def test_extract_starts_at_part0_drops_title(self):
        out = inf.extract_working_rules(self.SAMPLE)
        self.assertTrue(out.startswith("# Part 0"))
        self.assertNotIn("# CLAUDE.md", out)

    def test_extract_includes_all_rules_no_trailing_hr(self):
        out = inf.extract_working_rules(self.SAMPLE)
        self.assertIn("# Part 1 — Working Rules", out)
        self.assertIn("## Rule 12 — Fail loud", out)
        self.assertFalse(out.rstrip().endswith("---"))

    def test_extract_missing_part0_returns_empty(self):
        self.assertEqual(inf.extract_working_rules("# Other\nnope\n"), "")

    def test_upsert_rules_append_when_absent(self):
        block = inf.wrap_rules_block("規則 A")
        out = inf.upsert_rules_block("# P\n", block)
        self.assertIn("# P", out)
        self.assertIn(inf.RULES_START, out)
        self.assertIn("規則 A", out)

    def test_upsert_rules_replace_when_present(self):
        first = inf.upsert_rules_block("# P\n", inf.wrap_rules_block("規則 A"))
        second = inf.upsert_rules_block(first, inf.wrap_rules_block("規則 B"))
        self.assertIn("規則 B", second)
        self.assertNotIn("規則 A", second)
        self.assertEqual(second.count(inf.RULES_START), 1)


if __name__ == "__main__":
    unittest.main()
