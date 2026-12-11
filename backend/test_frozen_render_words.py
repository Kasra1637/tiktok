"""Frozen render words: a render owns the words it went out with.

Audit findings 2, 3 and 4 (Dec 10 2026) shared one root gap: the
generations row froze the render's post kit, location, wardrobe and
camera, but never its hook line or script — so three readers took the
words from the LIVE project instead:

- the verdict bundle (a re-plan between render and verdict put the
  new take's words into the old take's bundle, and bundles steer
  future generation);
- the History cards and their search (an edit or re-plan rewrote
  every old card's headline and Plan context);
- the post-kit materials (regenerating copy on an old render after
  a re-plan grounded the copy in the current hook, not the render's).

The fix freezes the render's own words and the context the readers
need onto the generations row at submit (migration step 26 backfills
rows rendered before the fix from their projects), and the three
readers read the frozen record. These tests pin that behaviour.
"""
import asyncio
import importlib
import json
import os
import sys
import tempfile
import uuid
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

ANON = "anonymous"

# The words take A went out with, and the different words the project
# is re-planned to afterwards (take B's words).
WORDS_A = {
    "hook_line": "Stop writing empty pages",
    "script": "One short prompt, and the page is moving again.",
    "cta": "Try it free",
    "objective": "create_curiosity",
    "audience": "Writers who stall on the first line",
    "demo_brief": "Film the blank page, then the first line landing.",
    "voice_direction": "Warm, unhurried",
    "sound_direction": "Lo-fi bed",
    "hook_moment": "Starting a task they have been avoiding",
}
WORDS_B = {
    "hook_line": "A completely different opening",
    "script": "A completely different script.",
    "cta": "Buy the course",
    "objective": "feel_seen_and_understood",
    "audience": "An entirely different crowd",
    "demo_brief": "Film something else entirely.",
    "voice_direction": "Flat and fast",
    "sound_direction": "Silence",
    "hook_moment": "Checking the app for the tenth time today",
}

POST_KIT = {
    "caption": "The blank page loses again. Try it free.",
    "hashtags": ["#focus", "#productivity"],
    "cover_text": "Stop staring at blank pages",
}


@pytest.fixture(scope="module")
def api():
    tmpdir = tempfile.mkdtemp(prefix="frozen-words-")
    os.environ["TURSO_DATABASE_URL"] = ""
    os.environ["OPENROUTER_API_KEY"] = "test-key-not-real"
    os.environ["CLERK_JWKS_URL"] = ""
    os.environ.pop("VIDEO_MODEL_DEFAULT", None)
    os.environ.pop("VIDEO_MODEL_ALLOWLIST", None)

    if "server" in sys.modules:
        del sys.modules["server"]
    server = importlib.import_module("server")
    server.DB_PATH = Path(tmpdir) / "test.db"
    server.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    asyncio.run(server.init_db())
    try:
        yield server
    finally:
        sys.modules.pop("server", None)


def _run(coro):
    return asyncio.run(coro)


def _insert(api, table, **fields):
    from models import now_iso

    row_id = str(uuid.uuid4())
    now = now_iso()
    columns = {"id": row_id, "created_at": now, "updated_at": now}
    columns.update(fields)
    names = ", ".join(columns)
    marks = ", ".join("?" for _ in columns)
    _run(api._execute(
        f"INSERT INTO {table} ({names}) VALUES ({marks})",
        tuple(columns.values()),
    ))
    return row_id


def _insert_profile(api, user_id=ANON):
    return _insert(
        api, "brand_profiles", user_id=user_id, brand_name="Frozen Words App",
        brand_description="A focus timer for people who stall on starting.",
        target_audience="Writers",
        core_features=json.dumps(["Task timer"]),
        usage_moments=json.dumps([WORDS_A["hook_moment"], WORDS_B["hook_moment"]]),
    )


def _insert_project(api, profile_id, user_id=ANON, **overrides):
    fields = {
        "user_id": user_id,
        "brand_profile_id": profile_id,
        "kind": "video",
        "surface": "",
        **WORDS_A,
    }
    fields.update(overrides)
    return _insert(api, "studio_projects", **fields)


def _insert_render(api, project_id, profile_id, user_id=ANON, **overrides):
    """A completed render the way submit writes it now: its own words
    frozen on the row beside the kit it went out with."""
    fields = {
        "user_id": user_id,
        "studio_project_id": project_id,
        "brand_profile_id": profile_id,
        "status": "completed",
        "duration": 18,
        "post_kit": json.dumps(POST_KIT),
        **WORDS_A,
    }
    fields.update(overrides)
    return _insert(api, "generations", **fields)


def _replan(api, project_id):
    """Re-plan the project to take B's words, as a founder editing the
    plan between two renders does."""
    assignments = ", ".join(f"{key} = ?" for key in WORDS_B)
    _run(api._execute(
        f"UPDATE studio_projects SET {assignments} WHERE id = ?",
        tuple(WORDS_B.values()) + (project_id,),
    ))


class TestVerdictBundleReadsTheRender:
    def test_bundle_carries_the_renders_words_after_a_replan(self, api):
        from models import VideoVerdictRequest

        profile_id = _insert_profile(api)
        project_id = _insert_project(api, profile_id)
        generation_id = _insert_render(api, project_id, profile_id)
        _replan(api, project_id)

        _run(api.set_generation_video_verdict(
            generation_id, VideoVerdictRequest(verdict="up"), ANON))
        row = _run(api._fetch_one(
            "SELECT bundle FROM video_verdicts WHERE generation_id = ?",
            (generation_id,)))
        bundle = json.loads(row["bundle"])
        # The judged video's own words, not the re-plan's.
        assert bundle["hook_line"] == WORDS_A["hook_line"]
        assert bundle["script"] == WORDS_A["script"]
        assert bundle["audio"]["voice_direction"] == WORDS_A["voice_direction"]
        assert bundle["audio"]["sound_direction"] == WORDS_A["sound_direction"]
        assert bundle["context"]["objective"] == WORDS_A["objective"]


class TestHistoryReadsTheRender:
    def test_card_keeps_the_renders_words_after_a_replan(self, api):
        profile_id = _insert_profile(api)
        project_id = _insert_project(api, profile_id)
        generation_id = _insert_render(api, project_id, profile_id)
        _replan(api, project_id)

        history = _run(api.generation_history(user_id=ANON))
        entry = next(
            g for g in history["generations"] if g["id"] == generation_id)
        # The headline and Plan context are the render's own — these
        # are also the exact fields the History page's search matches
        # (GenerationHistory.jsx searches hook_line, audience and
        # demo_brief), so search matches the frozen words too.
        assert entry["hook_line"] == WORDS_A["hook_line"]
        assert entry["audience"] == WORDS_A["audience"]
        assert entry["demo_brief"] == WORDS_A["demo_brief"]
        # The Goal line is read from the render's frozen objective:
        # take A's objective, not the re-plan's.
        assert entry["goal"] == "Leaves them wanting the answer"


class TestPostKitReadsTheRender:
    def _capture_kit(self, api, monkeypatch):
        captured = {}

        async def fake_kit(project, profile):
            captured.update(project)
            return dict(POST_KIT)

        monkeypatch.setattr(api.ai_service, "generate_post_kit", fake_kit)
        return captured

    def test_regenerate_grounds_in_the_renders_words(self, api, monkeypatch):
        profile_id = _insert_profile(api)
        project_id = _insert_project(api, profile_id)
        generation_id = _insert_render(api, project_id, profile_id)
        _replan(api, project_id)

        captured = self._capture_kit(api, monkeypatch)
        res = _run(api.regenerate_post_kit(generation_id, ANON))
        assert res["post_kit"] == POST_KIT
        for key in ("hook_line", "script", "cta", "objective", "audience",
                    "demo_brief", "hook_moment"):
            assert captured.get(key) == WORDS_A[key], key

    def test_initial_write_grounds_in_the_renders_words(self, api, monkeypatch):
        profile_id = _insert_profile(api)
        project_id = _insert_project(api, profile_id)
        generation_id = _insert_render(
            api, project_id, profile_id, post_kit=None)
        _replan(api, project_id)

        captured = self._capture_kit(api, monkeypatch)
        from routers import post_kit as post_kit_router
        kit = _run(post_kit_router._maybe_write_post_kit(generation_id, ANON))
        assert kit == POST_KIT
        for key in ("hook_line", "script", "cta", "objective", "audience",
                    "demo_brief", "hook_moment"):
            assert captured.get(key) == WORDS_A[key], key


class TestSubmitFreezesTheWords:
    def test_submit_stamps_the_renders_words_on_its_row(self, api, monkeypatch):
        async def fake_generate_video(**kwargs):
            return {"id": "job-frozen-words", "polling_url": ""}

        monkeypatch.setattr(api, "generate_video", fake_generate_video)

        profile_id = _insert_profile(api)
        project_id = _insert_project(
            api, profile_id, duration_seconds=20, hook_seconds=3)
        project = _run(api._fetch_one(
            "SELECT * FROM studio_projects WHERE id = ?", (project_id,)))
        profile = _run(api._fetch_one(
            "SELECT * FROM brand_profiles WHERE id = ?", (profile_id,)))

        gen = _run(api._submit_generation(
            project=project, profile=profile, template={},
            user_id=ANON, model="", duration=20))
        row = _run(api._fetch_one(
            "SELECT * FROM generations WHERE id = ?", (gen["id"],)))
        for key in ("hook_line", "script", "cta", "objective", "audience",
                    "demo_brief", "voice_direction", "sound_direction",
                    "hook_moment"):
            assert row.get(key) == WORDS_A[key], key


class TestMigrationBackfill:
    def test_pre_fix_rows_gain_their_words_and_history_reads_them(
            self, api, tmp_path):
        import aiosqlite
        import schema

        kwargs = dict(
            analysis_frame_path=api._analysis_frame_path,
            normalize_analysis_frame=api._normalize_analysis_frame,
            normalize_template_thumbnail=api._normalize_template_thumbnail,
            generated_id_re=api.GENERATED_ID_RE,
        )
        db_path = tmp_path / "pre-fix.db"
        project_id = str(uuid.uuid4())
        profile_id = str(uuid.uuid4())
        generation_id = str(uuid.uuid4())

        async def build_pre_fix():
            conn = await aiosqlite.connect(str(db_path))
            try:
                await conn.execute(
                    "CREATE TABLE IF NOT EXISTS schema_migrations ("
                    "version INTEGER PRIMARY KEY, name TEXT NOT NULL,"
                    " applied_at TEXT NOT NULL)")
                await conn.commit()
                await schema._apply_baseline_schema(conn, **kwargs)
                await schema._record_migration(
                    conn, schema.MIGRATION_BASELINE_VERSION,
                    schema._MIGRATION_BASELINE_NAME)
                # Every step the pre-fix app had — and no step 26.
                for version, name, step in schema.MIGRATION_STEPS:
                    if version >= 26:
                        continue
                    await step(conn)
                    await schema._record_migration(conn, version, name)
                from models import now_iso
                now = now_iso()
                await conn.execute(
                    "INSERT INTO brand_profiles (id, user_id, brand_name,"
                    " created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                    (profile_id, ANON, "Frozen Words App", now, now))
                project_cols = {
                    "id": project_id, "user_id": ANON,
                    "brand_profile_id": profile_id, "kind": "video",
                    "surface": "", "created_at": now, "updated_at": now,
                    **WORDS_A,
                }
                names = ", ".join(project_cols)
                marks = ", ".join("?" for _ in project_cols)
                await conn.execute(
                    f"INSERT INTO studio_projects ({names}) VALUES ({marks})",
                    tuple(project_cols.values()))
                # The pre-fix render: no frozen-word columns exist yet.
                await conn.execute(
                    "INSERT INTO generations (id, user_id,"
                    " studio_project_id, brand_profile_id, status,"
                    " created_at, updated_at)"
                    " VALUES (?, ?, ?, ?, 'completed', ?, ?)",
                    (generation_id, ANON, project_id, profile_id, now, now))
                await conn.commit()
            finally:
                await conn.close()

        async def migrate():
            conn = await aiosqlite.connect(str(db_path))
            try:
                await schema.apply_schema(conn, **kwargs)
            finally:
                await conn.close()

        async def frozen_row():
            conn = await aiosqlite.connect(str(db_path))
            conn.row_factory = aiosqlite.Row
            try:
                cur = await conn.execute(
                    "SELECT * FROM generations WHERE id = ?",
                    (generation_id,))
                row = await cur.fetchone()
                return dict(row) if row else None
            finally:
                await conn.close()

        _run(build_pre_fix())
        _run(migrate())

        # The backfill carried the project's words — the best record
        # that exists for a pre-fix render — onto the row.
        row = _run(frozen_row())
        for key in WORDS_A:
            assert row.get(key) == WORDS_A[key], key

        # A retry of the step (a crash between the step and its
        # record) must not clobber the frozen record with the
        # project's newer words: the backfill fills NULLs only.
        async def replan_and_retry():
            conn = await aiosqlite.connect(str(db_path))
            try:
                await conn.execute(
                    "UPDATE studio_projects SET hook_line = ? WHERE id = ?",
                    (WORDS_B["hook_line"], project_id))
                await conn.execute(
                    "DELETE FROM schema_migrations WHERE version = 26")
                await conn.commit()
            finally:
                await conn.close()
            conn = await aiosqlite.connect(str(db_path))
            try:
                await schema.apply_schema(conn, **kwargs)
            finally:
                await conn.close()

        _run(replan_and_retry())
        row = _run(frozen_row())
        assert row.get("hook_line") == WORDS_A["hook_line"]

        # And the migrated row's History card renders with its words.
        old_path = api.DB_PATH
        api.DB_PATH = db_path
        try:
            history = _run(api.generation_history(user_id=ANON))
        finally:
            api.DB_PATH = old_path
        entry = next(
            g for g in history["generations"] if g["id"] == generation_id)
        assert entry["hook_line"] == WORDS_A["hook_line"]
        assert entry["audience"] == WORDS_A["audience"]
        assert entry["demo_brief"] == WORDS_A["demo_brief"]
        assert entry["goal"] == "Leaves them wanting the answer"
