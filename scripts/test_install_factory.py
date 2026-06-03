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
