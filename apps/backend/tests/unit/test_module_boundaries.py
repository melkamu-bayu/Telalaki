"""DOC-07 §6.2 rule 1: a module may import another module only through its ``api``.

import-linter (pyproject) enforces the layers; this test enforces the api-only rule.
"""

import ast
import pathlib

MODULES = pathlib.Path(__file__).resolve().parents[2] / "src" / "telalaki" / "modules"


def _imports(path: pathlib.Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names += [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.append(node.module)
            names += [f"{node.module}.{a.name}" for a in node.names]
    return names


def test_cross_module_imports_use_api_only() -> None:
    violations = []
    for module_dir in sorted(p for p in MODULES.iterdir() if p.is_dir()):
        for py in module_dir.rglob("*.py"):
            for name in _imports(py):
                parts = name.split(".")
                if parts[:2] != ["telalaki", "modules"] or len(parts) < 3:
                    continue
                other = parts[2]
                if other == module_dir.name:
                    continue
                if len(parts) == 3 or parts[3] == "api":
                    continue
                violations.append(f"{py.relative_to(MODULES)} imports {name}")
    assert violations == []


def test_every_module_has_public_api() -> None:
    dirs = [p for p in MODULES.iterdir() if p.is_dir() and p.name != "__pycache__"]
    assert len(dirs) == 20
    assert all((d / "api.py").exists() for d in dirs)
