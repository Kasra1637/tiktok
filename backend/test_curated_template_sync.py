"""
Curated-template sync compares the outcome column (audit finding,
Dec 10 2026).

The baseline schema's curated sync rewrites a stored template when
its standing fields drift from the library — but its `already_current`
check never compared the outcome column, and the outcome UPDATE below
it only ran when that check had already failed. An outcome-only edit
in the library therefore never reached existing databases: the row
read as current, the sync skipped it, and the stored outcome (and its
version) stayed stale forever. These tests pin the outcome taking
part in the comparison, and the sync staying a true no-op when a row
already matches the library whole.
"""
import asyncio
import importlib
import os
import sys
import tempfile
from pathlib import Path

import aiosqlite
import pytest

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))


@pytest.fixture(scope="module")
def api():
    tmpdir = tempfile.mkdtemp(prefix="tiktok-curated-sync-")
    os.environ["TURSO_DATABASE_URL"] = ""
    os.environ["OPENROUTER_API_KEY"] = "test-key-not-real"
    os.environ["CLERK_JWKS_URL"] = ""
    if "server" in sys.modules:
        del sys.modules["server"]
    server = importlib.import_module("server")
    server.DB_PATH = Path(tmpdir) / "test.db"
    try:
        yield server
    finally:
        sys.modules.pop("server", None)


def _schema_kwargs(api):
    return dict(
        analysis_frame_path=api._analysis_frame_path,
        normalize_analysis_frame=api._normalize_analysis_frame,
        normalize_template_thumbnail=api._normalize_template_thumbnail,
        generated_id_re=api.GENERATED_ID_RE,
    )


async def _apply_baseline(api, db_path):
    import schema

    conn = await aiosqlite.connect(str(db_path))
    try:
        await schema._apply_baseline_schema(conn, **_schema_kwargs(api))
    finally:
        await conn.close()


async def _curated_row(db_path, name):
    conn = await aiosqlite.connect(str(db_path))
    try:
        cur = await conn.execute(
            "SELECT outcome, version FROM hook_templates "
            "WHERE origin = 'curated' AND LOWER(TRIM(name)) = ?",
            (name.strip().lower(),),
        )
        return await cur.fetchone()
    finally:
        await conn.close()


async def _set_outcome(db_path, name, outcome):
    conn = await aiosqlite.connect(str(db_path))
    try:
        await conn.execute(
            "UPDATE hook_templates SET outcome = ? "
            "WHERE origin = 'curated' AND LOWER(TRIM(name)) = ?",
            (outcome, name.strip().lower()),
        )
        await conn.commit()
    finally:
        await conn.close()


class TestCuratedOutcomeSync:
    def test_an_outcome_only_drift_is_applied(self, api, tmp_path):
        import template_library

        tpl = template_library.CURATED_TEMPLATES[0]
        db_path = tmp_path / "drift.db"

        async def main():
            await _apply_baseline(api, db_path)
            outcome, version = await _curated_row(db_path, tpl["name"])
            assert outcome == tpl["outcome"]
            # Simulate a database written before a library outcome
            # edit: every compared field still matches, only the
            # stored outcome is stale.
            await _set_outcome(db_path, tpl["name"], "A stale outcome.")
            await _apply_baseline(api, db_path)
            outcome, new_version = await _curated_row(db_path, tpl["name"])
            assert outcome == tpl["outcome"]
            assert new_version == version + 1

        asyncio.run(main())

    def test_a_current_row_is_a_true_no_op(self, api, tmp_path):
        import template_library

        tpl = template_library.CURATED_TEMPLATES[0]
        db_path = tmp_path / "current.db"

        async def main():
            await _apply_baseline(api, db_path)
            before = await _curated_row(db_path, tpl["name"])
            await _apply_baseline(api, db_path)
            after = await _curated_row(db_path, tpl["name"])
            # No rewrite, no version bump: the row already matches
            # the library whole, outcome included.
            assert after == before

        asyncio.run(main())
