"""scripts/hook-web-tests.sh (Step 20A): a type-only change of lib/api selects few tests, a runtime change selects the importers."""
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "hook-web-tests.sh"
ENV = {"PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin", "HOME": "/tmp"}

OLD = """import { req } from "./req";
// the rows
export type Row = {
  id: string;
  cents: number | null;
};
export interface Opts { a?: string }
export type Kind =
  | "single"
  | "slab";
/* block
   comment */
export const api = {
  rows: () => req<Row[]>("/api/collection/rows"),
};
"""


def sh(body: str, cwd=None) -> subprocess.CompletedProcess:
    return subprocess.run(["bash", "-c", f'. "{SCRIPT}"; {body}'], capture_output=True, text=True, env=ENV, cwd=cwd, timeout=30)


def types_only(tmp_path, new: str) -> bool:
    (tmp_path / "old.ts").write_text(OLD)
    (tmp_path / "new.ts").write_text(new)
    return sh(f'moc_type_only "{tmp_path}/old.ts" "{tmp_path}/new.ts"').returncode == 0


def changed(tmp_path, new: str) -> list[str]:
    (tmp_path / "old.ts").write_text(OLD)
    (tmp_path / "new.ts").write_text(new)
    return sh(f'moc_changed_types "{tmp_path}/old.ts" "{tmp_path}/new.ts"').stdout.split()


def test_added_property_is_type_only_and_names_the_type(tmp_path):
    new = OLD.replace("  cents: number | null;\n", "  cents: number | null;\n  note?: string;\n")
    assert types_only(tmp_path, new)
    assert changed(tmp_path, new) == ["Row"]


def test_comment_and_new_type_changes_are_type_only(tmp_path):
    new = OLD.replace("// the rows", "// the rows of the table, new wording") + "export type Fresh = { x: 1 };\n"
    assert types_only(tmp_path, new)
    assert changed(tmp_path, new) == ["Fresh"]


def test_removed_type_still_names_it(tmp_path):
    new = OLD.replace('export interface Opts { a?: string }\n', "")
    assert types_only(tmp_path, new)
    assert changed(tmp_path, new) == ["Opts"]


def test_multiline_union_change(tmp_path):
    new = OLD.replace('  | "slab";', '  | "slab"\n  | "sealed";')
    assert types_only(tmp_path, new)
    assert changed(tmp_path, new) == ["Kind"]


def test_runtime_change_is_not_type_only(tmp_path):
    assert not types_only(tmp_path, OLD.replace("/api/collection/rows", "/api/collection/rows2"))
    assert not types_only(tmp_path, OLD + "export const x = 1;\n")


def test_runtime_change_next_to_a_type_change_is_not_type_only(tmp_path):
    new = OLD.replace("  cents: number | null;\n", "  cents: number;\n").replace("rows: ()", "rows2: ()")
    assert not types_only(tmp_path, new)


def test_unterminated_type_declaration_is_not_type_only(tmp_path):
    new = OLD + 'export type Broken = "a" | "b"\nexport const hidden = 1;\n'
    assert not types_only(tmp_path, new)


@pytest.mark.skipif(shutil.which("git") is None, reason="git is not in the test image; runs on the host")
class TestInRepo:
    def _repo(self, tmp_path):
        run = lambda *a: subprocess.run(a, cwd=tmp_path, env={**ENV, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}, check=True, capture_output=True)
        run("git", "init", "-q")
        lib = tmp_path / "web/src/lib"
        lib.mkdir(parents=True)
        (lib / "api.ts").write_text(OLD)
        (tmp_path / "web/src/pages").mkdir()
        (tmp_path / "web/src/pages/A.tsx").write_text('import { api } from "../lib/api";\nexport const A = () => api;\n')
        (tmp_path / "web/src/pages/A.test.tsx").write_text('import { A } from "./A";\nit("a", () => A);\n')
        (tmp_path / "web/src/pages/B.test.tsx").write_text('// mentions Row only\nconst x: Row = null as any;\n')
        (tmp_path / "web/src/pages/C.test.tsx").write_text('import { api } from "../lib/api";\nit("c", () => api);\n')
        run("git", "add", "-A")
        run("git", "commit", "-q", "-m", "init")
        return run

    def _select(self, tmp_path) -> list[str]:
        r = subprocess.run(["bash", str(SCRIPT)], cwd=tmp_path, capture_output=True, text=True, env=ENV, timeout=30)
        assert r.returncode == 0, r.stderr
        return r.stdout.split()

    def test_type_only_selects_only_tests_mentioning_the_type(self, tmp_path):
        run = self._repo(tmp_path)
        p = tmp_path / "web/src/lib/api.ts"
        p.write_text(OLD.replace("  cents: number | null;\n", "  cents: number | null;\n  note?: string;\n"))
        run("git", "add", "-A")
        assert self._select(tmp_path) == ["web/src/pages/B.test.tsx"]

    def test_deleted_type_still_selects_its_users(self, tmp_path):
        run = self._repo(tmp_path)
        (tmp_path / "web/src/lib/api.ts").write_text(OLD.replace("export type Row = {\n  id: string;\n  cents: number | null;\n};\n", ""))
        run("git", "add", "-A")
        assert self._select(tmp_path) == ["web/src/pages/B.test.tsx"]

    def test_runtime_change_selects_the_importers(self, tmp_path):
        run = self._repo(tmp_path)
        (tmp_path / "web/src/lib/api.ts").write_text(OLD.replace("rows: ()", "rows2: ()"))
        run("git", "add", "-A")
        assert self._select(tmp_path) == ["web/src/pages/A.test.tsx", "web/src/pages/C.test.tsx"]

    def test_staged_test_and_page_files(self, tmp_path):
        run = self._repo(tmp_path)
        (tmp_path / "web/src/pages/A.tsx").write_text('import { api } from "../lib/api";\nexport const A = () => api; // x\n')
        (tmp_path / "web/src/pages/B.test.tsx").write_text("// changed\n")
        run("git", "add", "-A")
        assert self._select(tmp_path) == ["web/src/pages/A.test.tsx", "web/src/pages/B.test.tsx"]
