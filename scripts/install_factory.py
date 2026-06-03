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
