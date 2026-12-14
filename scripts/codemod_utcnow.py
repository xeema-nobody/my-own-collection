#!/usr/bin/env python3
"""One-off codemod (Step 24E): `datetime.now(timezone.utc)` -> `utcnow()` (app.core.time), fixing the imports.
Usage: codemod_utcnow.py <files...>. Skips app/core/time.py. Prints what it changed."""
import ast
import re
import sys
from pathlib import Path

CALL = "datetime.now(timezone.utc)"
IMPORT = "from app.core.time import utcnow"


def names_used(tree, skip):
    used = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node not in skip:
            used.add(node.id)
        elif isinstance(node, ast.Attribute):
            pass
    return used


def process(path: Path) -> bool:
    src = path.read_text()
    if CALL not in src or path.name == "time.py" and path.parent.name == "core":
        return False
    new = src.replace(CALL, "utcnow()")
    tree = ast.parse(new)
    lines = new.split("\n")
    # 1. clean `from datetime import ...` at module level when a name is no longer used
    used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    last_import_end = 0
    docstring_end = 0
    for i, node in enumerate(tree.body):
        if i == 0 and isinstance(node, ast.Expr) and isinstance(getattr(node, "value", None), ast.Constant):
            docstring_end = node.end_lineno
            continue
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            last_import_end = node.end_lineno
        elif isinstance(node, ast.If) or isinstance(node, ast.Try):
            continue
        else:
            break
    edits = []
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module == "datetime" and node.level == 0:
            keep = [a for a in node.names if (a.asname or a.name) in used]
            if len(keep) != len(node.names):
                edits.append((node.lineno, node.end_lineno, keep))
    for start, end, keep in sorted(edits, reverse=True):
        if keep:
            text = "from datetime import " + ", ".join(a.name + (f" as {a.asname}" if a.asname else "") for a in keep)
            repl = [text]
        else:
            repl = []
        lines[start - 1:end] = repl
        if not repl:
            last_import_end -= (end - start + 1)
        else:
            last_import_end -= (end - start + 1) - 1
    # 2. add the helper import after the leading import block (or after the docstring when there is none)
    at = last_import_end or docstring_end
    insert = [IMPORT] if at else [IMPORT, ""]
    lines[at:at] = insert if at else insert
    path.write_text("\n".join(lines))
    return True


if __name__ == "__main__":
    for f in sys.argv[1:]:
        if process(Path(f)):
            print("changed", f)
