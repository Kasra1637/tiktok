"""
The History list carries each render's plan Goal in plain language.

Kasra's order (Nov 30 2026): Plan context on a History card gains a
closing Goal line — the plan's single goal, what the viewer should
feel or do after watching. The line's words come from the plan's own
stored goal data, never invented per page: the project's stored
objective (the goal picked for the plan) read through the library's
own outcome sentence for that objective — the same sentence the goal
picker shows under the goal's name. A plan with no stored objective,
or one outside the objective vocabulary, carries no goal, and the
line simply does not stand for that row.
"""
import asyncio
import importlib
import os
import sys
import tempfile
import uuid
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

ANON = "anonymous"


def _run(coro):
    return asyncio.run(coro)


@pytest.fixture(scope="module")
def api():
    tmpdir = tempfile.mkdtemp(prefix="tiktok-history-goal-")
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

    original_dirs = (
        server.pipeline.VIDEOS_DIR, server.pipeline.GENERATED_DIR,
        server.posters.POSTERS_DIR,
    )
    server.pipeline.VIDEOS_DIR = Path(tmpdir) / "videos"
    server.pipeline.GENERATED_DIR = Path(tmpdir) / "generated"
    server.posters.POSTERS_DIR = Path(tmpdir) / "posters"
    for d in (server.pipeline.VIDEOS_DIR, server.pipeline.GENERATED_DIR,
              server.posters.POSTERS_DIR):
        d.mkdir(parents=True, exist_ok=True)

    asyncio.run(server.init_db())
    try:
        yield server
    finally:
        (server.pipeline.VIDEOS_DIR, server.pipeline.GENERATED_DIR,
         server.posters.POSTERS_DIR) = original_dirs
        sys.modules.pop("server", None)


def _insert_render(api, objective, with_project=True):
    from models import now_iso

    now = now_iso()
    project_id = None
    if with_project:
        project_id = str(uuid.uuid4())
        _run(api._execute(
            "INSERT INTO studio_projects (id, user_id, objective)"
            " VALUES (?, ?, ?)",
            (project_id, ANON, objective),
        ))
    generation_id = str(uuid.uuid4())
    # The render's objective rides its own row, frozen at submit
    # (migration step 26): the card's Goal line reads the render's
    # record, not the live project.
    _run(api._execute(
        "INSERT INTO generations (id, user_id, studio_project_id, status,"
        " objective, created_at, updated_at)"
        " VALUES (?, ?, ?, 'completed', ?, ?, ?)",
        (generation_id, ANON, project_id, objective, now, now),
    ))
    return generation_id


def _entry(api, generation_id):
    history = _run(api.generation_history(user_id=ANON))["generations"]
    return next(g for g in history if g["id"] == generation_id)


class TestHistoryGoalLine:
    def test_a_stored_objective_reads_as_its_plain_language_goal(self, api):
        generation_id = _insert_render(api, "create_curiosity")
        assert _entry(api, generation_id)["goal"] == \
            "Leaves them wanting the answer"

    def test_each_objective_carries_its_own_outcome_sentence(self, api):
        generation_id = _insert_render(api, "feel_seen_and_understood")
        assert _entry(api, generation_id)["goal"] == \
            "Makes them feel described, not sold to"

    def test_a_render_with_no_project_carries_no_goal(self, api):
        generation_id = _insert_render(api, None, with_project=False)
        assert _entry(api, generation_id)["goal"] is None

    def test_a_project_with_no_objective_carries_no_goal(self, api):
        generation_id = _insert_render(api, None)
        assert _entry(api, generation_id)["goal"] is None

    def test_an_objective_outside_the_vocabulary_carries_no_goal(self, api):
        generation_id = _insert_render(api, "some_custom_goal")
        assert _entry(api, generation_id)["goal"] is None
