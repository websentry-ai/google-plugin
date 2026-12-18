"""Removes every runtime download from the vendored hook and login code, so the plugin runs only the code it ships."""

import ast
import json
import re
from pathlib import Path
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
# Text that must not survive in a stripped file.
FORBIDDEN = ("raw.githubusercontent.com", "install.sh", "install.ps1")
# The imports and process, network and exec calls a reviewer has checked; anything new fails the sync.
ALLOWLIST = Path(__file__).resolve().parent / "hook_allowlist.json"
# Calls that can start a program, open a connection or run code.
RISKY_ROOTS = {"subprocess", "webbrowser", "importlib", "socket", "http", "ctypes", "urllib", "requests", "httpx"}
RISKY_NAMES = {"os.system", "os.popen", "os.startfile", "eval", "exec", "__import__", "Popen", "urlopen"}
SAFE_PREFIXES = ("urllib.parse.",)
URL = re.compile(r"https?://([^/\s\"'`:?#{}]+)")
UNBOUND_HOSTS = re.compile(r"(^|\.)getunbound\.ai$|^(127\.0\.0\.1|localhost)$")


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


def _docstrings(tree: ast.Module) -> Set[int]:
    nodes = [tree] + [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
    return {id(n.body[0].value) for n in nodes
            if n.body and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant)}


def _dotted(node: ast.Attribute) -> bool:
    while isinstance(node, ast.Attribute):
        node = node.value
    return isinstance(node, ast.Name)


def _resolve(name: str, aliases: Dict[str, str]) -> str:
    head, _, rest = name.partition(".")
    return aliases.get(head, head) + ("." + rest if rest else "")


def _risky(name: str) -> bool:
    risky = name.split(".")[0] in RISKY_ROOTS or name in RISKY_NAMES or name.startswith(("os.exec", "os.spawn"))
    return risky and not name.startswith(SAFE_PREFIXES)


def audit(text: str) -> Dict[str, List[str]]:
    """The imports, the risky calls and other uses of risky names, and the non-Unbound URL hosts in one file."""
    tree = ast.parse(text)
    imports, calls, refs, hosts = set(), set(), set(), set()
    skip = _docstrings(tree)
    # What each imported name stands for, so `import subprocess as p` and `from os import system` still count.
    aliases: Dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                aliases[a.asname or a.name.split(".")[0]] = a.name if a.asname else a.name.split(".")[0]
        elif isinstance(node, ast.ImportFrom):
            for a in node.names:
                aliases[a.asname or a.name] = f"{node.module or ''}.{a.name}"
    called = {id(n.func) for n in ast.walk(tree) if isinstance(n, ast.Call)}
    owned = {id(n.value) for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    for node in ast.walk(tree):
        # A risky name used other than as a call (`q = p`, `f = run`, getattr(p, ...)) could be called later under
        # another name, so every such use is listed too.
        if id(node) not in called and id(node) not in owned and (
                isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load)
                or isinstance(node, ast.Attribute) and _dotted(node)):
            name = _resolve(ast.unparse(node), aliases)
            if _risky(name):
                refs.add(name)
        if isinstance(node, ast.Import):
            imports.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            imports.add(node.module or "")
            # A wildcard hides which names it brings in, so it is listed apart and needs its own review.
            imports.update(f"{node.module or ''}.*" for a in node.names if a.name == "*")
        elif isinstance(node, ast.Call):
            if _risky(_resolve(ast.unparse(node.func), aliases)):
                calls.add(ast.unparse(node))
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in skip:
            hosts.update(h.lower() for h in URL.findall(node.value) if not UNBOUND_HOSTS.search(h.lower()))
    return {"imports": sorted(imports), "calls": sorted(calls), "refs": sorted(refs), "hosts": sorted(hosts)}


def _check_allowlist(name: str, text: str) -> None:
    allowed = json.loads(ALLOWLIST.read_text()).get(name, {})
    found = audit(text)
    new = {kind: [item for item in items if item not in allowed.get(kind, [])] for kind, items in found.items()}
    if any(new.values()):
        lines = [f"  {kind}: {item}" for kind, items in new.items() for item in items]
        raise SystemExit(f"{name} has code that may download or run something new. Review it; if it only talks to "
                         f"Unbound, add it to scripts/hook_allowlist.json:\n" + "\n".join(lines))


def strip(name: str, data: bytes, login_text: str) -> bytes:
    text = data.decode("utf-8")
    if name == "unbound.py":
        for old, new in HOOK_COMMENTS.items():
            if old not in text:
                raise SystemExit("unbound.py changed upstream: a comment strip_downloads.py rewrites is gone")
            text = text.replace(old, new)
        missing = HOOK_DOWNLOADERS - {n for node in ast.parse(text).body for n in _defined(node)}
        if missing:
            raise SystemExit(f"unbound.py changed upstream: {', '.join(sorted(missing))} is gone; update strip_downloads.py")
        text = _strip(text, HOOK_DOWNLOADERS, set())
    elif name == "setup.py":
        text = _strip(text, SETUP_DOWNLOADERS, _login_uses(login_text))
    left = [word for word in FORBIDDEN if word in text]
    if left:
        raise SystemExit(f"{name} still mentions {', '.join(left)} after stripping; update strip_downloads.py")
    compile(text, name, "exec")
    _check_allowlist(name, text)
    return text.encode("utf-8")
