"""
Submit-seat backstop for the prompt ceiling (audit finding,
Dec 10 2026).

The prompt builders own the fit to the model's 4,090-char ceiling:
their budgets scale to it and their tightest tier guarantees the
assembled prompt lands under it, pinned by their saturated-fixture
tests. But the guarantee was empirical, not structural — nothing at
the submit seat itself checked the assembled length, so a builder
regression (a fixed-text change that silently moved the floors)
would have travelled all the way to the provider and failed there,
on a paid submit. The submit seat now carries a backstop: an
assembled prompt over the model's ceiling is refused before any
provider call and before any generation row is written. A prompt
at or under the ceiling passes untouched — the backstop is a defect
net, not a second fit.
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
from fastapi import HTTPException

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

ANON = "anonymous"


@pytest.fixture(scope="module")
def api():
    tmpdir = tempfile.mkdtemp(prefix="submit-backstop-")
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


def _project_and_profile(api):
    profile_id = _insert(
        api, "brand_profiles", user_id=ANON, brand_name="Backstop App",
        brand_description="A focus timer for people who stall on starting.",
        target_audience="Writers",
        core_features=json.dumps(["Task timer"]),
        usage_moments=json.dumps(["Starting a task they have been avoiding"]),
    )
    project_id = _insert(
        api, "studio_projects", user_id=ANON, brand_profile_id=profile_id,
        kind="video", surface="",
        hook_line="Stop writing empty pages",
        script="One short prompt, and the page is moving again.",
        cta="Try it free",
        objective="create_curiosity",
        audience="Writers who stall on the first line",
        demo_brief="Film the blank page, then the first line landing.",
        voice_direction="Warm, unhurried",
        sound_direction="Lo-fi bed",
        hook_moment="Starting a task they have been avoiding",
        duration_seconds=20, hook_seconds=3,
    )
    project = _run(api._fetch_one(
        "SELECT * FROM studio_projects WHERE id = ?", (project_id,)))
    profile = _run(api._fetch_one(
        "SELECT * FROM brand_profiles WHERE id = ?", (profile_id,)))
    return project, profile


class TestSubmitPromptBackstop:
    def test_an_over_ceiling_prompt_is_refused_before_the_provider(
            self, api, monkeypatch):
        calls = []

        async def fake_generate_video(**kwargs):
            calls.append(kwargs)
            return {"id": "job-should-never-exist", "polling_url": ""}

        monkeypatch.setattr(api, "generate_video", fake_generate_video)
        # A builder regression: the assembled prompt lands over the
        # model's ceiling despite the builder's fit.
        monkeypatch.setattr(
            api.generation_planning, "build_single_pass_prompt",
            lambda **kwargs: "x" * 5000)

        project, profile = _project_and_profile(api)
        with pytest.raises(HTTPException) as err:
            _run(api._submit_generation(
                project=project, profile=profile, template={},
                user_id=ANON, model="", duration=20))
        assert err.value.status_code == 502
        # Nothing was spent and nothing was recorded.
        assert calls == []
        rows = _run(api._fetch_all(
            "SELECT id FROM generations WHERE studio_project_id = ?",
            (project["id"],)))
        assert rows == []

    def test_a_prompt_at_the_ceiling_passes_untouched(self, api, monkeypatch):
        async def fake_generate_video(**kwargs):
            return {"id": "job-at-ceiling", "polling_url": ""}

        monkeypatch.setattr(api, "generate_video", fake_generate_video)
        monkeypatch.setattr(
            api.generation_planning, "build_single_pass_prompt",
            lambda **kwargs: "x" * 4090)

        project, profile = _project_and_profile(api)
        gen = _run(api._submit_generation(
            project=project, profile=profile, template={},
            user_id=ANON, model="", duration=20))
        row = _run(api._fetch_one(
            "SELECT * FROM generations WHERE id = ?", (gen["id"],)))
        assert row is not None
        assert row["prompt_used"] == "x" * 4090
