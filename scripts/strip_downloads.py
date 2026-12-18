"""Removes every runtime download from the vendored hook and login code, so the plugin runs only the code it ships."""

import ast
from typing import Dict, Iterable, List, Set, Tuple

# The hook's two dispatchers that fetch coding-discovery-tool's install.sh from GitHub and run it.
HOOK_DOWNLOADERS = {"_dispatch_discovery", "_dispatch_mcp_server_scan"}
# setup.py's installer, which fetches the hook from setup's main branch; the plugin signs in with login.py instead.
SETUP_DOWNLOADERS = {"SCRIPT_URL", "download_file", "rewrite_gateway_url_in_file", "setup_hooks", "main"}
# Comments that would still describe the removed download.
HOOK_COMMENTS = {
    "# Frozen-binary mode (the PyInstaller-packaged `unbound-hook` CLI). The frozen\n"
    "# binary must make ZERO network calls other than the backend/gateway APIs:\n"
    "# discovery runs from the locally installed binary instead of a GitHub-fetched\n"
    "# install.sh. UNBOUND_HOOK_FROZEN=1 lets tests exercise these gates without\n"
    "# freezing.\n":
    "# Frozen-binary mode (the PyInstaller-packaged `unbound-hook` CLI). UNBOUND_HOOK_FROZEN=1 lets tests exercise\n"
    "# these gates without freezing.\n",
}
# Text that should not survive in a stripped file; if it does, the sync PR says so for its reviewers.
FORBIDDEN = ("raw.githubusercontent.com", "install.sh", "install.ps1")


def _defined(node: ast.stmt) -> List[str]:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return [node.name]
    if isinstance(node, ast.Assign):
        return [t.id for t in node.targets if isinstance(t, ast.Name)]
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
        return [node.target.id]
    return []


def _loads(node: ast.AST) -> Set[str]:
    return {n.id for n in ast.walk(node) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}


def _references(tree: ast.Module) -> Dict[str, int]:
    """How many top-level statements other than its own definition read each name."""
    counts: Dict[str, int] = {}
    for node in tree.body:
        own = set(_defined(node))
        for name in _loads(node) - own:
            counts[name] = counts.get(name, 0) + 1
    return counts


def _is_main_guard(node: ast.stmt) -> bool:
    test = node.test if isinstance(node, ast.If) else None
    return (isinstance(test, ast.Compare) and isinstance(test.left, ast.Name) and test.left.id == "__name__")


def _calls(node: ast.AST, names: Set[str]) -> bool:
    return any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in names for n in ast.walk(node))


def _only_guards(stmt: ast.If, roots: Set[str]) -> bool:
    """Whether an if exists only to call a removed dispatcher: no else, and its only other calls are dict .get reads."""
    calls = [n for n in ast.walk(stmt) if isinstance(n, ast.Call)]
    other = [c for c in calls if not (isinstance(c.func, ast.Name) and c.func.id in roots)]
    return (not stmt.orelse and len(other) < len(calls)
            and all(isinstance(c.func, ast.Attribute) and c.func.attr == "get" for c in other))


def _drop(lines: List[str], spans: Iterable[Tuple[int, int]]) -> List[str]:
    """Deletes 1-based inclusive line spans, the comment lines right above each and the blank lines right after."""
    gone: Set[int] = set()
    for start, end in spans:
        while start > 1 and lines[start - 2].lstrip().startswith("#"):
            start -= 1
        while end < len(lines) and not lines[end].strip():
            end += 1
        gone.update(range(start, end + 1))
    return [line for i, line in enumerate(lines, 1) if i not in gone]


def _span(node: ast.stmt) -> Tuple[int, int]:
    first = min([node.lineno] + [d.lineno for d in getattr(node, "decorator_list", [])])
    return first, node.end_lineno


def _prune_imports(text: str, unused: Set[str]) -> str:
    tree = ast.parse(text)
    lines = text.splitlines(keepends=True)
    for node in reversed(tree.body):
        if not isinstance(node, (ast.Import, ast.ImportFrom)) or node.lineno != node.end_lineno:
            continue
        keep = [a for a in node.names if (a.asname or a.name).split(".")[0] not in unused]
        if len(keep) == len(node.names):
            continue
        if not keep:
            del lines[node.lineno - 1]
            continue
        names = ", ".join(a.name + (f" as {a.asname}" if a.asname else "") for a in keep)
        head = f"from {node.module} import " if isinstance(node, ast.ImportFrom) else "import "
        lines[node.lineno - 1] = head + names + "\n"
    return "".join(lines)


def _strip(text: str, roots: Set[str], keep: Set[str]) -> str:
    before = _references(ast.parse(text))
    tree = ast.parse(text)
    spans = []
    for node in tree.body:
        if set(_defined(node)) & roots or (_is_main_guard(node) and _calls(node, roots)):
            spans.append(_span(node))
    # Calls to a removed dispatcher inside kept code: the call's own statement, or the if that only guards it.
    for node in ast.walk(tree):
        for field in ("body", "orelse"):
            stmts = getattr(node, field, None)
            for stmt in stmts if isinstance(stmts, list) else []:
                if node is tree or not isinstance(stmt, (ast.Expr, ast.If)):
                    continue
                if isinstance(stmt, ast.If) and _only_guards(stmt, roots):
                    spans.append(_span(stmt))
                elif isinstance(stmt, ast.Expr) and _calls(stmt, roots):
                    spans.append(_span(stmt))
    text = "".join(_drop(text.splitlines(keepends=True), spans))
    # Then whatever only the removed code used, until nothing more falls away.
    while True:
        tree = ast.parse(text)
        now = _references(tree)
        orphaned = {n for n in before if not now.get(n) and n not in keep}
        spans = [_span(node) for node in tree.body if set(_defined(node)) & orphaned]
        imports = {(a.asname or a.name).split(".")[0] for node in tree.body
                   if isinstance(node, (ast.Import, ast.ImportFrom)) for a in node.names}
        pruned = _prune_imports(text, imports & orphaned) if imports & orphaned else text
        if not spans and pruned == text:
            break
        text = "".join(_drop(pruned.splitlines(keepends=True), [] if pruned != text else spans))
    return text.rstrip("\n") + "\n"


def _login_uses(login_text: str) -> Set[str]:
    """The setup.py names login.py reads as setup.<name>."""
    return {n.attr for n in ast.walk(ast.parse(login_text))
            if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "setup"}


def strip(name: str, data: bytes, login_text: str) -> Tuple[bytes, List[str]]:
    """The stripped file, and notes for the sync PR on anything the strip couldn't do. It never fails the sync."""
    text = data.decode("utf-8")
    notes = []
    try:
        if name == "unbound.py":
            for old, new in HOOK_COMMENTS.items():
                if old in text:
                    text = text.replace(old, new)
                else:
                    notes.append("unbound.py: a comment about the removed download changed upstream and was left as is")
            defined = {n for node in ast.parse(text).body for n in _defined(node)}
            notes += [f"unbound.py: `{n}` is gone upstream, so it wasn't removed" for n in sorted(HOOK_DOWNLOADERS - defined)]
            text = _strip(text, HOOK_DOWNLOADERS, set())
        elif name == "setup.py":
            text = _strip(text, SETUP_DOWNLOADERS, _login_uses(login_text))
    except SyntaxError as error:
        notes.append(f"{name}: couldn't be parsed ({error.msg}, line {error.lineno}), so it was copied without stripping")
    notes += [f"{name}: still mentions `{word}` after stripping" for word in FORBIDDEN if word in text]
    try:
        compile(text, name, "exec")
    except SyntaxError as error:
        notes.append(f"{name}: doesn't compile after stripping ({error.msg}, line {error.lineno})")
    return text.encode("utf-8"), notes
