"""Build a local, reviewable starter guide from known project markers."""

import json
import os
import tomllib
from pathlib import Path

from .tools.files import ignore_patterns, ignored, open_parent, read_text, save_text


def draft_instructions(root: Path) -> str:
    with open_parent(root, "AGENTS.md") as (directory, name):
        patterns = ignore_patterns(root)
        files, folders = set(), set()
        with os.scandir(directory) as entries:
            for entry in entries:
                if entry.name == name:
                    raise ValueError("AGENTS.md already exists. No changes made.")
                if ignored(entry.name, patterns):
                    continue
                if entry.is_dir(follow_symlinks=False):
                    folders.add(entry.name)
                elif entry.is_file(follow_symlinks=False):
                    files.add(entry.name)

        def manifest(filename, parse):
            if filename in files:
                try:
                    data = parse(read_text(directory, filename)[0])
                    if isinstance(data, dict):
                        return data
                except (ValueError, OSError, RecursionError):
                    pass
            return {}

        guide = ["# Project instructions", "", "## Repository", ""]
        if "README.md" in files:
            guide.append("- Read `README.md` for setup and project conventions.")
        for folder in ("src", "app", "lib", "tests", "test", "docs", "web", "packages", "examples"):
            if folder in folders:
                guide.append(f"- Inspect `{folder}/` when changes affect that area.")
        checks = []
        if files & {"pyproject.toml", "requirements.txt", "setup.py", "uv.lock"}:
            prefix = "uv run " if "uv.lock" in files else ""
            guide.append("- Use " + ("`uv` for the Python environment." if prefix else "the project's Python environment."))
            tools = manifest("pyproject.toml", tomllib.loads).get("tool")
            if "ruff.toml" in files or (isinstance(tools, dict) and "ruff" in tools):
                checks.append(prefix + "ruff check .")
            if "pytest.ini" in files or (isinstance(tools, dict) and "pytest" in tools):
                checks.append(prefix + "python -m pytest")
        if "package.json" in files:
            manager = next((m for f, m in (("pnpm-lock.yaml", "pnpm"), ("yarn.lock", "yarn"), ("bun.lock", "bun")) if f in files), "npm")
            guide.append(f"- Use `{manager}` for the JavaScript workspace. Review scripts before running them.")
            scripts = manifest("package.json", json.loads).get("scripts")
            if isinstance(scripts, dict):
                checks.extend(f"{manager} run {s}" for s in ("lint", "typecheck", "test", "build") if s in scripts)
        for filename, check in (("Cargo.toml", "cargo test"), ("go.mod", "go test ./...")):
            if filename in files:
                guide.append(f"- Check `{filename}` for dependencies and toolchain requirements.")
                checks.append(check)

    guide.extend(
        [
            "- Follow nearby conventions and preserve unrelated work.",
            "",
            "## Verification",
            "",
            "- Reproduce the issue and run focused tests for the affected paths.",
        ]
    )
    guide.extend(f"- When relevant, run `{check}`." for check in checks)
    guide.append("- Review the final diff and report any checks you could not run.")
    return "\n".join(guide) + "\n"


def create_instructions(root: Path, draft: str) -> None:
    with open_parent(root, "AGENTS.md") as (directory, name):
        try:
            save_text(directory, name, draft)
        except FileExistsError:
            raise ValueError("AGENTS.md already exists. No changes made.") from None
