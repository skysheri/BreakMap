from __future__ import annotations
import ast
import collections
import subprocess
from pathlib import Path, PurePosixPath

LIMIT = 1024 * 1024
IGNORED = {".git", ".venv", "venv", "node_modules", "__pycache__", "build", "dist", ".tox", ".pytest_cache"}

def git(root, *args):
    result = subprocess.run(["git", "-C", str(root), *args], capture_output=True, check=True, timeout=90)
    return result.stdout

def safe_path(name):
    p = PurePosixPath(name)
    return bool(p.parts) and not p.is_absolute() and not (set(p.parts) & (IGNORED | {".."}))

def current_files(root):
    root = Path(root).resolve()
    files, skipped = {}, []
    for p in sorted(root.rglob("*.py")):
        rel = p.relative_to(root).as_posix()
        if not safe_path(rel) or p.is_symlink() or not p.resolve().is_relative_to(root): continue
        try:
            if p.stat().st_size > LIMIT: raise ValueError("large file")
            files[rel] = p.read_bytes()
        except (OSError, ValueError): skipped.append(rel)
    return files, skipped

def base_files(root, ref):
    commit = git(root, "rev-parse", "--verify", "--end-of-options", ref + "^{commit}").decode().strip()
    files, skipped = {}, []
    for row in git(root, "ls-tree", "-rz", "-l", commit).split(b"\0"):
        if not row: continue
        meta, name = row.split(b"\t", 1)
        mode, kind, oid, size = meta.split()
        path = name.decode("utf-8", "surrogateescape")
        if not path.endswith(".py") or not safe_path(path) or kind != b"blob" or mode == b"120000": continue
        if int(size) > LIMIT: skipped.append(path); continue
        files[path] = git(root, "cat-file", "blob", oid.decode())
    return files, skipped, commit

def module_name(path):
    p = PurePosixPath(path).with_suffix("")
    parts = list(p.parts)
    if parts and parts[0] == "src": parts.pop(0)
    if parts and parts[-1] == "__init__": parts.pop()
    return ".".join(parts)

def graph(files):
    modules = collections.defaultdict(set)
    for p in files: modules[module_name(p)].add(p)
    out, issues = {}, []
    for p, data in sorted(files.items()):
        deps = set()
        try: tree = ast.parse(data, filename=p)
        except (SyntaxError, ValueError, UnicodeError):
            issues.append({"file": p, "reason": "parse-error"}); out[p] = deps; continue
        def add(name):
            for i in range(1, len(name.split(".")) + 1):
                deps.update(modules.get(".".join(name.split(".")[:i]), ()))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names: add(alias.name)
            elif isinstance(node, ast.ImportFrom):
                name = node.module or ""
                if node.level:
                    package = module_name(p).split(".")
                    if not p.endswith("/__init__.py") and p != "__init__.py": package = package[:-1]
                    if node.level > len(package): continue
                    name = ".".join(package[:len(package)-node.level+1] + ([name] if name else []))
                if name: add(name)
                for alias in node.names:
                    if alias.name != "*": add(".".join(filter(None, [name, alias.name])))
            elif isinstance(node, ast.Call) and ((isinstance(node.func, ast.Name) and node.func.id == "__import__") or (isinstance(node.func, ast.Attribute) and node.func.attr == "import_module")):
                issues.append({"file": p, "reason": "dynamic-import-not-resolved"})
        out[p] = deps - {p}
    return out, issues

def is_test(path):
    p = PurePosixPath(path)
    return p.name.startswith("test_") or p.name.endswith("_test.py") or "tests" in p.parts

def analyze(root, base=None, changed=(), max_depth=20):
    root = Path(root).resolve()
    if not root.is_dir(): raise ValueError("Root must be a directory")
    current, skipped = current_files(root)
    old, old_skipped, commit = base_files(root, base) if base else ({}, [], None)
    now, warnings = graph(current)
    before, old_warnings = graph(old)
    seeds = set(changed)
    if base:
        seeds |= {p for p in old.keys() | current.keys() if old.get(p) != current.get(p)}
    if not seeds and not base: raise ValueError("No changed files; pass --changed or choose a different --base")
    if any(not safe_path(p) for p in seeds): raise ValueError("Changed paths must be workspace-relative")
    unknown = sorted(seeds - (current.keys() | old.keys()))
    reverse = collections.defaultdict(set)
    edge_states = {}
    for src in now.keys() | before.keys():
        for dest in now.get(src, set()) | before.get(src, set()):
            reverse[dest].add(src)
            edge_states[(src, dest)] = "both" if dest in now.get(src, ()) and dest in before.get(src, ()) else "current" if dest in now.get(src, ()) else "base"
    paths = {p: [p] for p in sorted(seeds)}
    queue = collections.deque(paths)
    truncated = False
    while queue:
        p = queue.popleft()
        for dep in sorted(reverse[p]):
            if dep in paths: continue
            if len(paths[p]) - 1 >= max_depth: truncated = True; continue
            paths[dep] = paths[p] + [dep]; queue.append(dep)
    rows = [{"file": p, "distance": len(path)-1, "chain": path, "test": is_test(p), "state": "deleted" if p in old and p not in current else "current" if p in current else "unknown"} for p,path in sorted(paths.items(), key=lambda x:(len(x[1]), x[0]))]
    impacted = [r for r in rows if r["distance"] and r["state"] == "current"]
    tests = [r["file"] for r in rows if r["test"] and r["state"] == "current"]
    signals = {"impacted_files": min(40, 4*len(impacted)), "depth": min(25, 5*max((r["distance"] for r in rows),default=0)), "test_gap": 20 if impacted and not tests else 0, "uncertainty": 15 if warnings or old_warnings or unknown or skipped or old_skipped or truncated else 0}
    return {"schema":1,"base":commit,"changed":sorted(seeds),"nodes":rows,"edges":[{"from":s,"to":d,"state":state} for (s,d),state in sorted(edge_states.items()) if s in paths and d in paths],"tests":tests,"risk":sum(signals.values()),"signals":signals,"warnings":warnings+old_warnings,"skipped":sorted(set(skipped+old_skipped)),"unknown":unknown,"truncated":truncated}
