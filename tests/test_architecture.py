"""Contratos estructurales que mantienen las dependencias orientadas al dominio."""

from __future__ import annotations

import ast
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "kyo"
FORBIDDEN_DOMAIN_PARTS = {"application", "infrastructure", "presentation"}
LEGACY_ROOTS = {"api", "db", "pipeline", "services", "src", "state", "config"}


class ArchitectureTest(unittest.TestCase):
    def test_domain_does_not_depend_on_outer_layers(self) -> None:
        violations: list[str] = []
        for path in PACKAGE.glob("*/domain/*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                module = ""
                if isinstance(node, ast.ImportFrom):
                    module = node.module or ""
                elif isinstance(node, ast.Import):
                    module = ",".join(alias.name for alias in node.names)
                parts = set(module.split("."))
                if parts & FORBIDDEN_DOMAIN_PARTS or "fastapi" in parts:
                    violations.append(f"{path.relative_to(ROOT)}:{node.lineno} -> {module}")
        self.assertEqual([], violations)

    def test_no_source_imports_use_removed_root_packages(self) -> None:
        violations: list[str] = []
        paths = list(PACKAGE.rglob("*.py")) + list((ROOT / "tools").glob("*.py"))
        for path in paths:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                names: list[str] = []
                if isinstance(node, ast.ImportFrom) and node.module:
                    names = [node.module]
                elif isinstance(node, ast.Import):
                    names = [alias.name for alias in node.names]
                for name in names:
                    if name.split(".", 1)[0] in LEGACY_ROOTS:
                        violations.append(f"{path.relative_to(ROOT)}:{node.lineno} -> {name}")
        self.assertEqual([], violations)


if __name__ == "__main__":
    unittest.main()
