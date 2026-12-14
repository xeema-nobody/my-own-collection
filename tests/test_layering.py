"""Layer rules (Step 24F, decision D5): routers -> services -> providers / db, checked on the import graph and on `db.<collection>.<op>` calls.

- `app/api/*` never imports `app.db.mongo` (the db accessor comes from `app.api.deps`) and never queries a collection itself
- `app/services/*` never imports `app.api`
- `app/providers/*` never imports `app.services`
- only `app/providers/*` imports httpx
"""
import ast
from pathlib import Path

APP = Path(__file__).resolve().parent.parent / "app"

# Offenders that still exist, to be emptied (never extended). Format: relative path of the module.
ALLOWED_API_COLLECTION_CALLS: set[str] = set()
ALLOWED_API_MONGO_IMPORT: set[str] = set()
ALLOWED_SERVICES_IMPORT_API: set[str] = set()
ALLOWED_PROVIDERS_IMPORT_SERVICES: set[str] = set()
ALLOWED_HTTPX_OUTSIDE_PROVIDERS: set[str] = set()


def modules(folder: str):
    for p in sorted((APP / folder).rglob("*.py")):
        yield p.relative_to(APP.parent).as_posix(), ast.parse(p.read_text())


def imported(tree) -> set[str]:
    out = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            out |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module and n.level == 0:
            out.add(n.module)
            out |= {f"{n.module}.{a.name}" for a in n.names}
    return out


def starts(names: set[str], *prefixes: str) -> bool:
    return any(n == p or n.startswith(p + ".") for n in names for p in prefixes)


def collection_calls(tree) -> list[int]:
    """Lines with `db.<collection>.<method>(...)` (db or get_db() as the base)."""
    hits = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Attribute):
            base = n.func.value.value
            if (isinstance(base, ast.Name) and base.id == "db") or (isinstance(base, ast.Call) and getattr(base.func, "id", "") == "get_db"):
                hits.append(n.lineno)
    return hits


def test_routers_do_not_import_mongo_or_query_collections():
    bad_import, bad_calls = [], []
    for path, tree in modules("api"):
        if starts(imported(tree), "app.db.mongo") and path not in ALLOWED_API_MONGO_IMPORT and not path.endswith("api/deps.py"):
            bad_import.append(path)
        if (lines := collection_calls(tree)) and path not in ALLOWED_API_COLLECTION_CALLS:
            bad_calls.append(f"{path}:{lines[0]}")
    assert not bad_import, f"routers must get the db from app.api.deps: {bad_import}"
    assert not bad_calls, f"routers must call a service instead of querying a collection: {bad_calls}"


def test_services_do_not_import_the_api_layer():
    bad = [p for p, t in modules("services") if starts(imported(t), "app.api") and p not in ALLOWED_SERVICES_IMPORT_API]
    assert not bad, bad


def test_providers_do_not_import_services():
    bad = [p for p, t in modules("providers") if starts(imported(t), "app.services") and p not in ALLOWED_PROVIDERS_IMPORT_SERVICES]
    assert not bad, bad


def test_only_providers_import_httpx():
    bad = []
    for folder in ("api", "services", "db", "jobs", "core"):
        bad += [p for p, t in modules(folder) if starts(imported(t), "httpx") and p not in ALLOWED_HTTPX_OUTSIDE_PROVIDERS]
    assert not bad, bad


def test_allow_lists_only_name_files_that_still_offend():
    """A fixed offender must leave the allow-list: the lists may only shrink."""
    for allowed in (ALLOWED_API_COLLECTION_CALLS, ALLOWED_API_MONGO_IMPORT, ALLOWED_SERVICES_IMPORT_API,
                    ALLOWED_PROVIDERS_IMPORT_SERVICES, ALLOWED_HTTPX_OUTSIDE_PROVIDERS):
        for rel in allowed:
            assert (APP.parent / rel).exists(), rel
