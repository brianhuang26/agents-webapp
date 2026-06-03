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


if __name__ == "__main__":
    unittest.main()
