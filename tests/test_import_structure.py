from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import irminsul

PACKAGE_ROOT = Path(irminsul.__file__).resolve().parent
TESTS = Path(__file__).resolve().parent
START_UP_MODULE = "irminsul.cli"

HELD_BY_A_TEST = {
    ("irminsul.checks.acknowledgement", "_trailers_in", "irminsul.git.changes"): (
        "test_acknowledgement.py",
        "test_a_trailer_whose_later_changes_git_cannot_read_acknowledges_nothing",
    ),
    ("irminsul.init.command", "action_ref", "irminsul"): (
        "test_init.py",
        "test_the_action_ref_follows_the_installed_version",
    ),
}


@dataclass(frozen=True)
class OwnImport:
    module: str
    function: str | None
    line: int
    imported: str
    loads: frozenset[str]


def _modules() -> dict[str, Path]:
    modules = {}
    for path in sorted(PACKAGE_ROOT.rglob("*.py")):
        parts = ["irminsul", *path.relative_to(PACKAGE_ROOT).with_suffix("").parts]
        if parts[-1] == "__init__":
            parts.pop()
        modules[".".join(parts)] = path
    return modules


def _is_type_checking(test: ast.expr) -> bool:
    return (isinstance(test, ast.Name) and test.id == "TYPE_CHECKING") or (
        isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING"
    )


def _imports_in(
    node: ast.AST, function: str | None = None
) -> Iterator[tuple[ast.stmt, str | None]]:
    if isinstance(node, ast.Import | ast.ImportFrom):
        yield node, function
    elif isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
        for child in node.body:
            yield from _imports_in(child, node.name)
    else:
        children = ast.iter_child_nodes(node)
        if isinstance(node, ast.If) and _is_type_checking(node.test):
            children = iter(node.orelse)
        elif (
            isinstance(node, ast.If)
            and isinstance(node.test, ast.UnaryOp)
            and isinstance(node.test.op, ast.Not)
            and _is_type_checking(node.test.operand)
        ):
            children = iter(node.body)
        for child in children:
            yield from _imports_in(child, function)


def _own_modules_named(
    node: ast.stmt, module: str, is_package: bool, modules: dict[str, Path]
) -> list[str]:
    if isinstance(node, ast.Import):
        return [alias.name for alias in node.names if alias.name in modules]
    assert isinstance(node, ast.ImportFrom)
    parts = module.split(".")
    if node.level:
        parts = parts[: len(parts) - node.level + (1 if is_package else 0)]
        package = ".".join([*parts, *([node.module] if node.module else [])])
    else:
        package = node.module or ""
    submodules = [f"{package}.{alias.name}" for alias in node.names]
    named = [name for name in submodules if name in modules]
    if len(named) < len(submodules) and package in modules:
        named.append(package)
    return named


def _own_imports(modules: dict[str, Path]) -> list[OwnImport]:
    found = []
    for module, path in modules.items():
        is_package = path.name == "__init__.py"
        for node, function in _imports_in(ast.parse(path.read_text(encoding="utf-8"))):
            for target in _own_modules_named(node, module, is_package, modules):
                parts = target.split(".")
                parents = {".".join(parts[:i]) for i in range(1, len(parts))}
                running = {p for p in parents if module != p and not module.startswith(p + ".")}
                found.append(
                    OwnImport(module, function, node.lineno, target, frozenset({target, *running}))
                )
    return found


def _edges(imports: list[OwnImport]) -> dict[str, set[str]]:
    edges: dict[str, set[str]] = {}
    for item in imports:
        edges.setdefault(item.module, set()).update(item.loads)
    return edges


def _reachable(edges: dict[str, set[str]], start: set[str]) -> set[str]:
    seen, pending = set(start), list(start)
    while pending:
        for module in edges.get(pending.pop(), ()):
            if module not in seen:
                seen.add(module)
                pending.append(module)
    return seen


def _loaded_with(module: str, at_top: dict[str, set[str]]) -> set[str]:
    parts = module.split(".")
    return _reachable(at_top, {".".join(parts[:i]) for i in range(1, len(parts) + 1)})


def _imports_with_no_reason() -> list[OwnImport]:
    imports = _own_imports(_modules())
    at_top = _edges([item for item in imports if item.function is None])
    start_up = _reachable(at_top, {"irminsul", START_UP_MODULE})
    everywhere = _edges(imports)
    return [
        item
        for item in imports
        if item.function is not None
        and item.loads <= start_up | _loaded_with(item.module, at_top)
        and not any(item.module in _reachable(everywhere, {load}) for load in item.loads)
    ]


def test_an_import_of_a_package_module_inside_a_function_has_a_reason() -> None:
    flagged = {(i.module, i.function, i.imported): i for i in _imports_with_no_reason()}
    modules = _modules()

    problems = [
        f"src/irminsul/{modules[module].relative_to(PACKAGE_ROOT).as_posix()}:{flagged[key].line}"
        f" imports {imported} inside {function}()"
        for key in sorted(set(flagged) - set(HELD_BY_A_TEST))
        for module, function, imported in [key]
    ]
    problems += [
        f"HELD_BY_A_TEST lists {function}() in {module} importing {imported}, which no longer"
        " needs an entry: remove it"
        for module, function, imported in sorted(set(HELD_BY_A_TEST) - set(flagged))
    ]

    assert not problems, (
        "An import of a package module stays inside a function for one of three reasons: a"
        " module it loads leads back to the module it sits in, through imports at the top or"
        " inside functions; it loads a module that neither `import irminsul.cli` nor importing"
        " its own module loads; or a test replaces the imported name on the module that"
        " defines it, and then"
        " HELD_BY_A_TEST lists it with that test. Move the import to the top of its module"
        " unless one holds:\n" + "\n".join(problems)
    )


def test_each_import_held_by_a_test_names_a_test_that_exists() -> None:
    missing = [
        f"{file}::{name}"
        for file, name in HELD_BY_A_TEST.values()
        if f"def {name}(" not in (TESTS / file).read_text(encoding="utf-8")
    ]

    assert not missing
