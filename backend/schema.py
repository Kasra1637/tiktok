"""Schema bootstrap and versioned migrations.

`apply_schema(conn, ...)` is called by `db.init_db`. It runs the historical
bootstrap (recorded as migration version 1, the baseline) and then any
numbered migration steps in `MIGRATION_STEPS`, in order, recording each in
`schema_migrations` so a database carries proof of what has been applied to
it (ADR 0120). The baseline body stays idempotent and runs on every boot —
it also carries the per-boot curated-template sync, which is data
maintenance, not schema change. Numbered steps after the baseline run
exactly once per database.

The few media helpers the backfills need (`_analysis_frame_path`,
`_normalize_analysis_frame`, `_normalize_template_thumbnail`, `GENERATED_ID_RE`)
stay owned by `server` and are passed in by `db.init_db`, so this module never
imports the composition root.
"""

import json
import logging
import uuid

import pipeline
import template_library
from models import now_iso

logger = logging.getLogger(__name__)


async def _apply_baseline_schema(conn, *, analysis_frame_path, normalize_analysis_frame,
                                 normalize_template_thumbnail, generated_id_re):
    """The pre-versioning bootstrap, verbatim: every CREATE TABLE, guarded
    ALTER, and backfill the app shipped before migration records existed.
    Recorded as version 1 by `apply_schema` after it runs."""
    await conn.executescript("""
        CREATE TABLE IF NOT EXISTS videos (
            id TEXT PRIMARY KEY,
            tiktok_url TEXT,
            niche TEXT,
            video_platform_id TEXT,
            creator TEXT,
            creator_display TEXT,
            title TEXT,
            description TEXT,
            view_count INTEGER DEFAULT 0,
            like_count INTEGER DEFAULT 0,
            comment_count INTEGER DEFAULT 0,
            share_count INTEGER DEFAULT 0,
            bookmark_count INTEGER DEFAULT 0,
            duration REAL DEFAULT 0,
            thumbnail_url TEXT,
            direct_video_url TEXT,
            hashtags TEXT,
            song_id TEXT,
            song_title TEXT,
            song_artist TEXT,
            song_album TEXT,
            song_duration INTEGER DEFAULT 0,
            song_cover_url TEXT,
            subtitles_url TEXT,
            subtitles_language TEXT,
            is_ad INTEGER DEFAULT 0,
            creator_followers INTEGER DEFAULT 0,
            creator_following INTEGER DEFAULT 0,
            creator_verified INTEGER DEFAULT 0,
            creator_bio TEXT,
            creator_avatar TEXT,
            status TEXT DEFAULT 'metadata_ready',
            local_video_path TEXT,
            last_analysis_id TEXT,
            error TEXT,
            created_at TEXT
        );

        CREATE TABLE IF NOT EXISTS analyses (
            id TEXT PRIMARY KEY,
            video_id TEXT,
            frames TEXT,
            facial_expressions TEXT,
            body_language_gestures TEXT,
            pacing_cuts TEXT,
            text_overlays_timing TEXT,
            audio_cues_inferred TEXT,
            hook_summary TEXT,
            effectiveness_score INTEGER,
            key_hook_frame_index INTEGER,
            replicable_mechanics TEXT,
            created_at TEXT
        );

        -- Durable backups for the small extracted JPEGs listed in
        -- analyses.frames. The public frame URLs are metadata only; the
        -- actual files otherwise disappear on a clean container deploy.
        CREATE TABLE IF NOT EXISTS analysis_frame_assets (
            video_hash TEXT NOT NULL,
            filename TEXT NOT NULL,
            image_bytes BLOB NOT NULL,
            created_at TEXT NOT NULL,
            PRIMARY KEY (video_hash, filename)
        );
        CREATE INDEX IF NOT EXISTS idx_analysis_frame_assets_lookup
            ON analysis_frame_assets (video_hash, filename);

        CREATE TABLE IF NOT EXISTS customizations (
            id TEXT PRIMARY KEY,
            video_id TEXT,
            analysis_id TEXT,
            mode TEXT,
            person_photo_url TEXT,
            reference_frame_url TEXT,
            environment TEXT,
            background TEXT,
            clothing TEXT,
            custom_instructions TEXT,
            generation_spec TEXT,
            generated_images TEXT,
            generated_image_url TEXT,
            video_title TEXT,
            video_niche TEXT,
            created_at TEXT
        );

        CREATE TABLE IF NOT EXISTS video_jobs (
            id TEXT PRIMARY KEY,
            customization_id TEXT,
            video_id TEXT,
            brand_name TEXT,
            brand_goal TEXT,
            brand_details TEXT,
            target_duration_seconds INTEGER,
            prompt_breakdown TEXT,
            full_prompt_text TEXT,
            reference_image_ids TEXT,
            selected_image_ids TEXT,
            use_original_sound INTEGER DEFAULT 0,
            sound_reference TEXT,
            status TEXT DEFAULT 'prompt_ready',
            openrouter_job_id TEXT,
            video_url TEXT,
            error TEXT,
            created_at TEXT,
            requested_at TEXT
        );

        CREATE TABLE IF NOT EXISTS brand_profiles (
            id TEXT PRIMARY KEY,
            website_url TEXT,
            brand_name TEXT,
            brand_description TEXT,
            niche TEXT,
            products_services TEXT,
            target_audience TEXT,
            ideal_customer_profile TEXT,
            differentiation TEXT,
            tone_voice TEXT,
            raw_extracted_text TEXT,
            created_at TEXT,
            updated_at TEXT,
            appstore_url TEXT,
            play_url TEXT,
            support_urls TEXT,
            notes TEXT,
            app_category TEXT,
            platforms TEXT,
            platform_kind TEXT,
            core_features TEXT,
            primary_use_cases TEXT,
            problems_solved TEXT,
            icp_segments TEXT,
            desired_outcomes TEXT,
            known_limitations TEXT,
            must_not_show TEXT,
            usage_moments TEXT,
            proof_moment TEXT,
            viewer_objections TEXT,
            outcome_statements TEXT,
            claims_approved TEXT,
            claims_review TEXT,
            claims_banned TEXT,
            ctas TEXT,
            video_themes TEXT,
            status TEXT DEFAULT 'draft',
            version INTEGER DEFAULT 1,
            approved_at TEXT,
            last_research_at TEXT,
            research_sources TEXT,
            pending_research TEXT
        );

        CREATE TABLE IF NOT EXISTS generated_images (
            id TEXT PRIMARY KEY,
            origin TEXT,
            job_id TEXT,
            target_image_url TEXT,
            user_id TEXT DEFAULT 'anonymous',
            image_bytes BLOB,
            created_at TEXT
        );

        CREATE TABLE IF NOT EXISTS hook_templates (
            id TEXT PRIMARY KEY,
            name TEXT,
            category TEXT,
            notes TEXT,
            source_video_id TEXT,
            source_analysis_id TEXT,
            source_tiktok_url TEXT,
            source_creator TEXT,
            source_title TEXT,
            thumbnail_url TEXT,
            thumbnail_bytes BLOB,
            facial_expressions TEXT,
            body_language_gestures TEXT,
            pacing_cuts TEXT,
            text_overlays_timing TEXT,
            audio_cues_inferred TEXT,
            hook_summary TEXT,
            effectiveness_score INTEGER,
            replicable_mechanics TEXT,
            prompt_template TEXT,
            reference_video_path TEXT,
            song_title TEXT,
            song_artist TEXT,
            times_used INTEGER DEFAULT 0,
            last_used_at TEXT,
            created_at TEXT,
            updated_at TEXT,
            app_categories TEXT,
            audiences TEXT,
            objective TEXT,
            opening_structure TEXT,
            hook_seconds INTEGER,
            middle_structure TEXT,
            continuation_structure TEXT,
            cta_pattern TEXT,
            visual_style TEXT,
            camera_pacing TEXT,
            required_assets TEXT,
            default_duration INTEGER,
            content_slots TEXT,
            example_preview TEXT,
            outcome TEXT,
            version INTEGER DEFAULT 1,
            archived INTEGER DEFAULT 0,
            is_favorite INTEGER DEFAULT 0,
            evidence_note TEXT,
            trend_evidence TEXT,
            origin TEXT DEFAULT 'bookmark',
            review_status TEXT DEFAULT 'approved',
            brand_profile_id TEXT,
            angle_id TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_templates_brand
            ON hook_templates (brand_profile_id, archived);

        CREATE TABLE IF NOT EXISTS content_angles (
            id TEXT PRIMARY KEY,
            brand_profile_id TEXT,
            kind TEXT,
            label TEXT,
            target_audience TEXT,
            user_problem TEXT,
            hook_promise TEXT,
            app_feature TEXT,
            desired_emotion TEXT,
            viewer_outcome TEXT,
            recommended_cta TEXT,
            claims_to_respect TEXT,
            evidence TEXT,
            rank INTEGER DEFAULT 0,
            created_at TEXT,
            user_id TEXT DEFAULT 'anonymous'
        );
        CREATE INDEX IF NOT EXISTS idx_content_angles_profile
            ON content_angles (brand_profile_id, rank);

        CREATE TABLE IF NOT EXISTS template_favorites (
            template_id TEXT NOT NULL,
            user_id TEXT NOT NULL,
            created_at TEXT,
            PRIMARY KEY (template_id, user_id)
        );

        CREATE TABLE IF NOT EXISTS studio_projects (
            id TEXT PRIMARY KEY,
            brand_profile_id TEXT,
            content_angle_id TEXT,
            template_id TEXT,
            template_version INTEGER,
            objective TEXT,
            audience TEXT,
            duration_seconds INTEGER,
            tone TEXT,
            hook_line TEXT,
            script TEXT,
            plan_trimmed_chars INTEGER DEFAULT 0,
            beat_timeline TEXT,
            location TEXT,
            visual_direction TEXT,
            feature_emphasis TEXT,
            demo_brief TEXT,
            overlays TEXT,
            voice_direction TEXT,
            sound_direction TEXT,
            cta TEXT,
            assets TEXT,
            safety_report TEXT,
            safety_summary TEXT,
            strategy TEXT,
            strategy_version INTEGER DEFAULT 0,
            hook_seconds INTEGER DEFAULT 0,
            extend_intent INTEGER DEFAULT 1,
            script_version INTEGER DEFAULT 0,
            status TEXT DEFAULT 'draft',
            created_at TEXT,
            updated_at TEXT,
            user_id TEXT DEFAULT 'anonymous'
        );
        CREATE INDEX IF NOT EXISTS idx_studio_projects_user
            ON studio_projects (user_id, updated_at);

        CREATE TABLE IF NOT EXISTS generations (
            id TEXT PRIMARY KEY,
            studio_project_id TEXT,
            brand_profile_id TEXT,
            template_id TEXT,
            template_version INTEGER,
            script_version INTEGER,
            model TEXT,
            model_id TEXT,
            requested_duration INTEGER,
            duration INTEGER,
            status TEXT DEFAULT 'submitted',
            segment_role TEXT DEFAULT 'primary',
            segment_index INTEGER DEFAULT 0,
            strategy_version INTEGER DEFAULT 0,
            continuity TEXT,
            post_kit TEXT,
            quality_report TEXT,
            tiktok_url TEXT,
            tiktok_views INTEGER,
            tiktok_views_at TEXT,
            approved INTEGER DEFAULT 0,
            approved_at TEXT,
            trim_to_seconds INTEGER DEFAULT 0,
            final_beat TEXT,
            attempt INTEGER DEFAULT 1,
            openrouter_job_id TEXT,
            polling_url TEXT,
            video_url TEXT,
            r2_url TEXT,
            prompt_used TEXT,
            adjustments TEXT,
            error TEXT,
            storage_error TEXT,
            retryable INTEGER DEFAULT 1,
            requested_at TEXT,
            started_at TEXT,
            completed_at TEXT,
            created_at TEXT,
            updated_at TEXT,
            location TEXT,
            user_id TEXT DEFAULT 'anonymous'
        );
        CREATE INDEX IF NOT EXISTS idx_generations_user
            ON generations (user_id, created_at);
        CREATE INDEX IF NOT EXISTS idx_generations_project
            ON generations (studio_project_id, created_at);

        CREATE TABLE IF NOT EXISTS performance_snapshots (
            id TEXT PRIMARY KEY,
            generation_id TEXT NOT NULL,
            user_id TEXT DEFAULT 'anonymous',
            views INTEGER,
            retention_3s_pct INTEGER,
            avg_watch_pct INTEGER,
            saves INTEGER,
            shares INTEGER,
            recorded_at TEXT,
            created_at TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_performance_snapshots_generation
            ON performance_snapshots (generation_id, recorded_at);

        CREATE TABLE IF NOT EXISTS assets (
            id TEXT PRIMARY KEY,
            brand_profile_id TEXT NOT NULL,
            kind TEXT NOT NULL,
            name TEXT,
            notes TEXT,
            file_path TEXT NOT NULL,
            preview_path TEXT,
            content_type TEXT,
            duration_seconds REAL,
            face_count INTEGER,
            rights_confirmed INTEGER DEFAULT 0,
            label TEXT,
            status TEXT DEFAULT 'active',
            created_at TEXT,
            updated_at TEXT,
            user_id TEXT DEFAULT 'anonymous'
        );
        CREATE INDEX IF NOT EXISTS idx_assets_profile
            ON assets (brand_profile_id, status);

        CREATE TABLE IF NOT EXISTS feedback_events (
            id TEXT PRIMARY KEY,
            brand_profile_id TEXT,
            studio_project_id TEXT,
            generation_id TEXT,
            template_id TEXT,
            event TEXT,
            signal TEXT,
            reason TEXT,
            detail TEXT,
            step TEXT,
            created_at TEXT,
            user_id TEXT DEFAULT 'anonymous'
        );
        CREATE INDEX IF NOT EXISTS idx_feedback_app
            ON feedback_events (brand_profile_id, created_at);
        CREATE INDEX IF NOT EXISTS idx_feedback_event
            ON feedback_events (event, reason);
        CREATE INDEX IF NOT EXISTS idx_feedback_generation
            ON feedback_events (user_id, generation_id, created_at);

        CREATE TABLE IF NOT EXISTS video_assets (
            job_id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL DEFAULT 'anonymous',
            r2_url TEXT NOT NULL,
            phase TEXT DEFAULT 'hook',
            source_video_id TEXT,
            source_hook_template_id TEXT,
            duration INTEGER,
            created_at TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_video_assets_user
            ON video_assets (user_id, created_at);

        CREATE TABLE IF NOT EXISTS model_requests (
            id TEXT PRIMARY KEY,
            operation TEXT NOT NULL,
            modality TEXT NOT NULL,
            model TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'completed',
            latency_ms INTEGER,
            error TEXT,
            brand_profile_id TEXT,
            studio_project_id TEXT,
            generation_id TEXT,
            template_id TEXT,
            research_run_id TEXT,
            created_at TEXT,
            user_id TEXT DEFAULT 'anonymous'
        );
        CREATE INDEX IF NOT EXISTS idx_model_requests_user
            ON model_requests (user_id, created_at);
        CREATE INDEX IF NOT EXISTS idx_model_requests_operation
            ON model_requests (operation, status);

        CREATE TABLE IF NOT EXISTS asset_events (
            id TEXT PRIMARY KEY,
            kind TEXT NOT NULL,
            reason TEXT NOT NULL,
            brand_profile_id TEXT,
            studio_project_id TEXT,
            generation_id TEXT,
            asset_id TEXT,
            asset_kind TEXT,
            filename TEXT,
            created_at TEXT,
            user_id TEXT DEFAULT 'anonymous'
        );
        CREATE INDEX IF NOT EXISTS idx_asset_events_user
            ON asset_events (user_id, created_at);
    """)
    await conn.commit()

    # Migration: add columns that may be missing on a pre-existing DB (e.g. on Render's
    # persistent-ish free-tier disk from a previous deploy of this table).
    cursor = await conn.execute("PRAGMA table_info(brand_profiles)")
    existing_cols = {row[1] for row in await cursor.fetchall()}
    for col in ("ideal_customer_profile", "differentiation"):
        if col not in existing_cols:
            await conn.execute(f"ALTER TABLE brand_profiles ADD COLUMN {col} TEXT")
    for col in (
        "appstore_url", "play_url", "support_urls", "notes", "app_category",
        "platforms", "core_features", "primary_use_cases",
        "problems_solved", "icp_segments", "desired_outcomes",
        "known_limitations", "must_not_show", "usage_moments", "proof_moment",
        "viewer_objections", "outcome_statements", "claims_approved", "claims_review",
        "claims_banned", "ctas", "video_themes", "status",
        "approved_at", "last_research_at", "research_sources",
        "pending_research", "platform_kind",
    ):
        if col not in existing_cols:
            default = " DEFAULT 'draft'" if col == "status" else ""
            await conn.execute(f"ALTER TABLE brand_profiles ADD COLUMN {col} TEXT{default}")
    if "version" not in existing_cols:
        await conn.execute("ALTER TABLE brand_profiles ADD COLUMN version INTEGER DEFAULT 1")
    await conn.commit()

    # Migration: Template Library columns for hook_templates.
    cursor = await conn.execute("PRAGMA table_info(hook_templates)")
    template_cols = {row[1] for row in await cursor.fetchall()}
    for col in (
        "app_categories", "audiences", "objective", "opening_structure",
        "middle_structure", "continuation_structure", "cta_pattern", "visual_style",
        "camera_pacing", "required_assets", "content_slots", "evidence_note",
        "trend_evidence", "outcome",
        "origin", "review_status",
    ):
        if col not in template_cols:
            await conn.execute(f"ALTER TABLE hook_templates ADD COLUMN {col} TEXT")
    for col, decl in (
        ("hook_seconds", "INTEGER"),
        ("default_duration", "INTEGER"),
        ("version", "INTEGER DEFAULT 1"),
        ("archived", "INTEGER DEFAULT 0"),
        ("is_favorite", "INTEGER DEFAULT 0"),
    ):
        if col not in template_cols:
            await conn.execute(f"ALTER TABLE hook_templates ADD COLUMN {col} {decl}")
    await conn.execute(
        "UPDATE hook_templates SET origin = 'bookmark' "
        "WHERE origin IS NULL OR origin = ''"
    )
    await conn.commit()

    # Migration: drop and recreate cache tables if they're missing new columns.
    cache_tables_to_check = {
        "videos": "is_ad",
        "video_jobs": "use_original_sound",
    }
    for table, required_col in cache_tables_to_check.items():
        cursor = await conn.execute(f"PRAGMA table_info({table})")
        cols = {row[1] for row in await cursor.fetchall()}
        if cols and required_col not in cols:
            logger.info(f"Migration: dropping and recreating {table} (missing column '{required_col}')")
            await conn.execute(f"DROP TABLE IF EXISTS {table}")
    await conn.commit()

    # Retired feed caches.
    for table in (
        "trending_videos", "trending_cache_meta",
        "niche_cache_meta", "curated_videos",
    ):
        await conn.execute(f"DROP TABLE IF EXISTS {table}")
        logger.info(f"Migration: dropped retired feed-cache table {table}")
    await conn.commit()

    # Recreate any tables that were just dropped
    await conn.executescript("""
        CREATE TABLE IF NOT EXISTS videos (
            id TEXT PRIMARY KEY,
            tiktok_url TEXT,
            niche TEXT,
            video_platform_id TEXT,
            creator TEXT,
            creator_display TEXT,
            title TEXT,
            description TEXT,
            view_count INTEGER DEFAULT 0,
            like_count INTEGER DEFAULT 0,
            comment_count INTEGER DEFAULT 0,
            share_count INTEGER DEFAULT 0,
            bookmark_count INTEGER DEFAULT 0,
            duration REAL DEFAULT 0,
            thumbnail_url TEXT,
            direct_video_url TEXT,
            hashtags TEXT,
            song_id TEXT,
            song_title TEXT,
            song_artist TEXT,
            song_album TEXT,
            song_duration INTEGER DEFAULT 0,
            song_cover_url TEXT,
            subtitles_url TEXT,
            subtitles_language TEXT,
            is_ad INTEGER DEFAULT 0,
            creator_followers INTEGER DEFAULT 0,
            creator_following INTEGER DEFAULT 0,
            creator_verified INTEGER DEFAULT 0,
            creator_bio TEXT,
            creator_avatar TEXT,
            status TEXT DEFAULT 'metadata_ready',
            local_video_path TEXT,
            last_analysis_id TEXT,
            error TEXT,
            created_at TEXT
        );

        CREATE TABLE IF NOT EXISTS video_jobs (
            id TEXT PRIMARY KEY,
            customization_id TEXT,
            video_id TEXT,
            brand_name TEXT,
            brand_goal TEXT,
            brand_details TEXT,
            target_duration_seconds INTEGER,
            prompt_breakdown TEXT,
            full_prompt_text TEXT,
            reference_image_ids TEXT,
            selected_image_ids TEXT,
            use_original_sound INTEGER DEFAULT 0,
            sound_reference TEXT,
            status TEXT DEFAULT 'prompt_ready',
            openrouter_job_id TEXT,
            video_url TEXT,
            error TEXT,
            created_at TEXT,
            requested_at TEXT
        );
    """)
    await conn.commit()

    # Migration: add user_id column to all per-user tables.
    user_id_tables = [
        "videos", "analyses", "customizations", "video_jobs",
        "brand_profiles", "hook_templates",
        "studio_projects", "content_angles", "generations",
        "assets",
        "feedback_events",
    ]
    for table in user_id_tables:
        cursor = await conn.execute(f"PRAGMA table_info({table})")
        cols = {row[1] for row in await cursor.fetchall()}
        if "user_id" not in cols:
            logger.info(f"Migration: adding user_id column to {table}")
            await conn.execute(
                f"ALTER TABLE {table} ADD COLUMN user_id TEXT DEFAULT 'anonymous'"
            )
    await conn.commit()

    # Migration: the app-specific influencer workflow.
    influencer_migrations = [
        ("studio_projects", "strategy", "TEXT"),
        ("studio_projects", "strategy_version", "INTEGER DEFAULT 0"),
        ("studio_projects", "strategy_script_version", "INTEGER DEFAULT 0"),
        ("studio_projects", "camera_setup", "TEXT NOT NULL DEFAULT 'handheld'"),
        ("studio_projects", "hook_seconds", "INTEGER DEFAULT 0"),
        ("studio_projects", "extend_intent", "INTEGER DEFAULT 1"),
        ("generations", "segment_index", "INTEGER DEFAULT 0"),
        ("generations", "strategy_version", "INTEGER DEFAULT 0"),
        ("generations", "camera_setup", "TEXT NOT NULL DEFAULT 'handheld'"),
        ("generations", "voice_mode", "TEXT NOT NULL DEFAULT 'talking'"),
        ("generations", "continuity", "TEXT"),
        ("generations", "approved", "INTEGER DEFAULT 0"),
        ("generations", "approved_at", "TEXT"),
        ("generations", "trim_to_seconds", "INTEGER DEFAULT 0"),
        ("studio_projects", "demo_brief", "TEXT"),
        ("studio_projects", "plan_trimmed_chars", "INTEGER DEFAULT 0"),
        ("generations", "idempotency_key", "TEXT"),
        ("content_angles", "goal_variant", "INTEGER DEFAULT 0"),
        ("content_angles", "origin", "TEXT DEFAULT 'generated'"),
        ("generations", "post_kit", "TEXT"),
        ("generations", "quality_report", "TEXT"),
        ("generations", "tiktok_url", "TEXT"),
        ("generations", "tiktok_views", "INTEGER"),
        ("generations", "tiktok_views_at", "TEXT"),
        ("content_angles", "viewer_outcome", "TEXT"),
        ("studio_projects", "angle_scene_note", "TEXT"),
        ("studio_projects", "location", "TEXT"),
        ("generations", "location", "TEXT"),
    ]
    for table, column, decl in influencer_migrations:
        cursor = await conn.execute(f"PRAGMA table_info({table})")
        cols = {r[1] for r in await cursor.fetchall()}
        if column not in cols:
            logger.info(f"Migration: adding {table}.{column}")
            await conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {decl}")
    await conn.commit()

    await conn.execute(
        "UPDATE content_angles SET origin = 'generated' WHERE origin IS NULL OR origin = ''"
    )
    await conn.commit()

    await conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_generations_chain "
        "ON generations (studio_project_id, segment_index)"
    )
    await conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_generations_idempotency "
        "ON generations (user_id, idempotency_key) "
        "WHERE idempotency_key IS NOT NULL AND idempotency_key != ''"
    )
    await conn.commit()

    # Seed the curated template library once.
    cursor = await conn.execute("SELECT name FROM hook_templates WHERE origin = 'curated'")
    seeded_names = {(r[0] or "").strip().lower() for r in await cursor.fetchall()}
    seeded = 0
    for tpl in template_library.curated_template_rows():
        if tpl["name"].strip().lower() in seeded_names:
            continue
        now = now_iso()
        await conn.execute(
            """INSERT INTO hook_templates
               (id, name, category, notes, app_categories, audiences, objective,
                  opening_structure, hook_seconds, middle_structure, visual_style,
                  camera_pacing, required_assets, default_duration,
                  content_slots, evidence_note, outcome, version, archived, is_favorite,
                  origin, review_status, times_used, created_at, updated_at, user_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                str(uuid.uuid4()), tpl["name"],
                template_library.normalize_category(tpl["category"]), "",
                json.dumps(tpl.get("app_categories") or []),
                json.dumps(tpl.get("audiences") or []),
                template_library.normalize_objective(tpl.get("objective")),
                tpl["opening_structure"], int(tpl["hook_seconds"] or 3),
                tpl["middle_structure"], tpl["visual_style"],
                tpl["camera_pacing"], json.dumps(tpl.get("required_assets") or []),
                int(tpl["default_duration"] or 10),
                json.dumps(tpl.get("content_slots") or {}), tpl.get("evidence_note") or "",
                tpl.get("outcome") or "",
                1, 0, 0, "curated", "approved", 0, now, now, "system",
            ),
        )
        seeded += 1
    if seeded:
        logger.info("Seeded %d curated hook template(s)", seeded)

    now = now_iso()
    for tpl in template_library.CURATED_TEMPLATES:
        desired_slots = json.dumps(tpl.get("content_slots") or {})
        desired_outcome = tpl.get("outcome") or ""
        cursor = await conn.execute(
            """SELECT opening_structure, hook_seconds, middle_structure,
                      visual_style, camera_pacing, content_slots, default_duration,
                      outcome
                 FROM hook_templates
                WHERE origin = 'curated' AND LOWER(TRIM(name)) = ?""",
            (tpl["name"].strip().lower(),),
        )
        current = await cursor.fetchone()
        if current is not None:
            stored_slots = current[5]
            if isinstance(stored_slots, str):
                try:
                    stored_slots = json.loads(stored_slots)
                except (json.JSONDecodeError, TypeError):
                    stored_slots = None
            # The outcome takes part in the comparison (audit
            # finding, Dec 10 2026): it was selected and applied
            # below, but never compared here, so an outcome-only
            # library edit read as already current and the stored
            # outcome stayed stale in every existing database.
            already_current = (
                current[0] == tpl["opening_structure"]
                and int(current[1] or 0) == int(tpl["hook_seconds"] or 3)
                and (current[2] or "") == tpl["middle_structure"]
                and (current[3] or "") == tpl["visual_style"]
                and (current[4] or "") == tpl["camera_pacing"]
                and stored_slots == (tpl.get("content_slots") or {})
                and int(current[6] or 0) == int(tpl["default_duration"] or 10)
                and (current[7] or "") == desired_outcome
            )
            if already_current:
                continue
        await conn.execute(
            """UPDATE hook_templates
               SET opening_structure = ?, hook_seconds = ?, middle_structure = ?,
                   visual_style = ?, camera_pacing = ?, content_slots = ?,
                   default_duration = ?, version = COALESCE(version, 1) + 1,
                   updated_at = ?
               WHERE origin = 'curated' AND LOWER(TRIM(name)) = ?""",
            (
                tpl["opening_structure"], int(tpl["hook_seconds"] or 3),
                tpl["middle_structure"], tpl["visual_style"], tpl["camera_pacing"],
                desired_slots,
                int(tpl["default_duration"] or 10),
                now, tpl["name"].strip().lower(),
            ),
        )
        stored_outcome = current[7] if current is not None else None
        if stored_outcome != desired_outcome:
            await conn.execute(
                """UPDATE hook_templates
                    SET outcome = ?, updated_at = ?
                    WHERE origin = 'curated' AND LOWER(TRIM(name)) = ?""",
                (desired_outcome, now, tpl["name"].strip().lower()),
            )

    # Face-only library.
    retired_names = (
        "Before and After",
        "Quick App Demonstration",
        "Feature Reveal",
        "Competitor Alternative",
        "Fast Tutorial",
        "Screen-Recording Reveal",
        "Problem, App, Result",
        "Three Taps to Solve This",
    )
    face_only = json.dumps(["character_reference"])
    cursor = await conn.execute(
        "SELECT name, required_assets, archived FROM hook_templates "
        "WHERE origin = 'curated'"
    )
    for row in await cursor.fetchall():
        name, current_raw, archived = (row[0] or ""), (row[1] or "[]"), (row[2] or 0)
        if name in retired_names:
            if not archived:
                await conn.execute(
                    "UPDATE hook_templates SET archived = 1 WHERE name = ? "
                    "AND origin = 'curated'",
                    (name,),
                )
                logger.info("Archived retired template %s", name)
            continue
        try:
            current = json.loads(current_raw)
        except (json.JSONDecodeError, TypeError):
            current = None
        if current != ["character_reference"]:
            await conn.execute(
                "UPDATE hook_templates SET required_assets = ? "
                "WHERE name = ? AND origin = 'curated'",
                (face_only, name),
            )
            logger.info(
                "Backfilled %s: required_assets %s -> %s", name, current, face_only
            )

    await conn.commit()

    # Migration: feedback_events gains a `signal` column.
    cursor = await conn.execute("PRAGMA table_info(feedback_events)")
    if "signal" not in {row[1] for row in await cursor.fetchall()}:
        logger.info("Migration: adding signal column to feedback_events")
        await conn.execute("ALTER TABLE feedback_events ADD COLUMN signal TEXT")
    await conn.commit()
    cursor = await conn.execute("PRAGMA table_info(feedback_events)")
    if "step" not in {row[1] for row in await cursor.fetchall()}:
        logger.info("Migration: adding step column to feedback_events")
        await conn.execute("ALTER TABLE feedback_events ADD COLUMN step TEXT")
    await conn.commit()

    # Migration: assets gains a face count.
    cursor = await conn.execute("PRAGMA table_info(assets)")
    if "duration_seconds" not in {row[1] for row in await cursor.fetchall()}:
        logger.info("Migration: adding duration_seconds column to assets")
        await conn.execute("ALTER TABLE assets ADD COLUMN duration_seconds REAL")
    await conn.commit()

    # Migration: hook_templates gains brand scoping.
    cursor = await conn.execute("PRAGMA table_info(hook_templates)")
    if "brand_profile_id" not in {row[1] for row in await cursor.fetchall()}:
        logger.info("Migration: adding brand_profile_id column to hook_templates")
        await conn.execute("ALTER TABLE hook_templates ADD COLUMN brand_profile_id TEXT")
        await conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_templates_brand "
            "ON hook_templates (brand_profile_id, archived)"
        )
    await conn.commit()

    # Migration: hook_templates gains the selected angle.
    cursor = await conn.execute("PRAGMA table_info(hook_templates)")
    if "angle_id" not in {row[1] for row in await cursor.fetchall()}:
        logger.info("Migration: adding angle_id column to hook_templates")
        await conn.execute("ALTER TABLE hook_templates ADD COLUMN angle_id TEXT")
    await conn.commit()

    # Migration: assets gains a face count.
    cursor = await conn.execute("PRAGMA table_info(assets)")
    if "face_count" not in {row[1] for row in await cursor.fetchall()}:
        logger.info("Migration: adding face_count column to assets")
        await conn.execute("ALTER TABLE assets ADD COLUMN face_count INTEGER")
    await conn.commit()

    # Migration: generations storage_error.
    cursor = await conn.execute("PRAGMA table_info(generations)")
    if "storage_error" not in {row[1] for row in await cursor.fetchall()}:
        logger.info("Migration: adding storage_error column to generations")
        await conn.execute("ALTER TABLE generations ADD COLUMN storage_error TEXT")
    await conn.commit()

    # Migration: generations final_beat.
    cursor = await conn.execute("PRAGMA table_info(generations)")
    if "final_beat" not in {row[1] for row in await cursor.fetchall()}:
        logger.info("Migration: adding final_beat column to generations")
        await conn.execute("ALTER TABLE generations ADD COLUMN final_beat TEXT")
    await conn.commit()

    # Best-effort backfill for analyses frames.
    frame_backfilled = 0
    cursor = await conn.execute("SELECT frames FROM analyses WHERE frames IS NOT NULL")
    for (frames_json,) in await cursor.fetchall():
        try:
            frame_docs = json.loads(frames_json)
        except (TypeError, ValueError):
            continue
        for frame_doc in frame_docs if isinstance(frame_docs, list) else []:
            media_url = frame_doc.get("media_url") if isinstance(frame_doc, dict) else ""
            import re as _re
            match = _re.fullmatch(r"/api/media/frames/([0-9a-f]{16})/(frame_\d{3}\.jpg)", media_url or "")
            if not match:
                continue
            video_hash, filename = match.groups()
            try:
                frame_path = analysis_frame_path(video_hash, filename)
                if not frame_path.is_file():
                    continue
                image_bytes = normalize_analysis_frame(frame_path.read_bytes())
                await conn.execute(
                    """INSERT OR IGNORE INTO analysis_frame_assets
                       (video_hash, filename, image_bytes, created_at)
                       VALUES (?, ?, ?, ?)""",
                    (video_hash, filename, image_bytes, now_iso()),
                )
                frame_backfilled += 1
            except (OSError, ValueError) as exc:
                logger.warning("Could not backfill extracted frame %s/%s: %s", video_hash, filename, exc)
    if frame_backfilled:
        logger.info("Migration: backfilled %d durable extracted frame(s)", frame_backfilled)
    await conn.commit()

    # Migration: generated_images image_bytes.
    cursor = await conn.execute("PRAGMA table_info(generated_images)")
    generated_image_cols = {row[1] for row in await cursor.fetchall()}
    if "image_bytes" not in generated_image_cols:
        logger.info("Migration: adding durable image_bytes backup to generated_images")
        await conn.execute("ALTER TABLE generated_images ADD COLUMN image_bytes BLOB")
    await conn.commit()

    # Migration: hook_templates thumbnail_bytes/example_preview.
    cursor = await conn.execute("PRAGMA table_info(hook_templates)")
    template_cols = {row[1] for row in await cursor.fetchall()}
    if "thumbnail_bytes" not in template_cols:
        logger.info("Migration: adding durable thumbnail_bytes backup to hook_templates")
        await conn.execute("ALTER TABLE hook_templates ADD COLUMN thumbnail_bytes BLOB")
    if "example_preview" not in template_cols:
        logger.info("Migration: adding example_preview column to hook_templates")
        await conn.execute("ALTER TABLE hook_templates ADD COLUMN example_preview TEXT")
    await conn.commit()

    # Best-effort backfill for templates thumbnail.
    cursor = await conn.execute(
        "SELECT id FROM hook_templates WHERE thumbnail_bytes IS NULL"
    )
    for (template_id,) in await cursor.fetchall():
        if not generated_id_re.match(template_id or ""):
            continue
        thumbnail_path = pipeline.TEMPLATES_DIR / f"{template_id}.jpg"
        if not thumbnail_path.is_file():
            continue
        try:
            thumbnail_bytes = normalize_template_thumbnail(thumbnail_path.read_bytes())
            await conn.execute(
                "UPDATE hook_templates SET thumbnail_bytes = ? WHERE id = ?",
                (thumbnail_bytes, template_id),
            )
        except (OSError, ValueError) as exc:
            logger.warning("Could not backfill thumbnail for template %s: %s", template_id, exc)
    await conn.commit()

    # Migration: backfill the generated_images provenance registry.
    cursor = await conn.execute("SELECT COUNT(*) FROM generated_images")
    (existing_rows,) = await cursor.fetchone()
    if not existing_rows:
        backfilled = 0
        cursor = await conn.execute(
            """SELECT id, generated_images, user_id FROM customizations
               WHERE generated_images IS NOT NULL"""
        )
        for cust_id, images_json, cust_user in await cursor.fetchall():
            try:
                images = json.loads(images_json)
            except (TypeError, ValueError):
                continue
            if not isinstance(images, list):
                continue
            for image in images:
                if not isinstance(image, dict) or not image.get("id"):
                    continue
                await conn.execute(
                    """INSERT OR IGNORE INTO generated_images
                       (id, origin, job_id, target_image_url, user_id, created_at)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (
                        image["id"],
                        "customize",
                        cust_id,
                        image.get("reference_frame_url") or "",
                        cust_user or "anonymous",
                        now_iso(),
                    ),
                )
                backfilled += 1

        if backfilled:
            logger.info(
                f"Migration: backfilled provenance for {backfilled} generated image(s)"
            )
        await conn.commit()


# ---------------------------------------------------------------------------
# Versioned migrations (ADR 0120)
# ---------------------------------------------------------------------------
#
# Version 1 is the baseline above: the entire bootstrap the app shipped
# before migration records existed. It is fully idempotent, and parts of it
# (the curated-template sync) are per-boot data maintenance rather than
# schema change, so its body still runs on every boot exactly as before;
# the record exists so a database can prove the baseline has been applied
# and so later steps have an ordering to build on.
#
# Every change AFTER the baseline is a numbered step below: it runs exactly
# once per database, in version order, and is recorded in schema_migrations
# in the same pass. Steps must stay idempotent anyway (CREATE TABLE IF NOT
# EXISTS, guarded ALTERs) — a crash between the step and its record must
# not make the retry fail.

MIGRATION_BASELINE_VERSION = 1
_MIGRATION_BASELINE_NAME = "bootstrap baseline (pre-versioning schema)"


async def _migration_0002_jobs(conn):
    """The durable job queue (ADR 0120): work that must survive a restart —
    starting with persisting a completed render — is recorded here before
    it is attempted, and claimed under a lease by whichever process runs it."""
    await conn.executescript("""
        CREATE TABLE IF NOT EXISTS jobs (
            id TEXT PRIMARY KEY,
            kind TEXT NOT NULL,
            payload TEXT,
            dedupe_key TEXT,
            status TEXT NOT NULL DEFAULT 'pending',
            attempts INTEGER NOT NULL DEFAULT 0,
            max_attempts INTEGER NOT NULL DEFAULT 3,
            worker TEXT,
            lease_expires_at TEXT,
            last_error TEXT,
            result TEXT,
            created_at TEXT,
            updated_at TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_jobs_claim
            ON jobs (status, created_at);
        CREATE INDEX IF NOT EXISTS idx_jobs_dedupe
            ON jobs (dedupe_key, status);
    """)
    await conn.commit()


async def _migration_0003_video_verdicts(conn):
    """Whole-video verdicts (ADR 0124): one current verdict per finished
    video per user, each carrying the frozen bundle of everything that
    went out with that render — the snapshot generation learns from."""
    await conn.executescript("""
        CREATE TABLE IF NOT EXISTS video_verdicts (
            generation_id TEXT NOT NULL,
            user_id TEXT NOT NULL,
            verdict TEXT NOT NULL,
            bundle TEXT,
            created_at TEXT,
            updated_at TEXT,
            PRIMARY KEY (generation_id, user_id)
        );
        CREATE INDEX IF NOT EXISTS idx_video_verdicts_user
            ON video_verdicts (user_id, updated_at);
    """)
    await conn.commit()


async def _migration_0004_offered_angle_history(conn):
    """Per-profile history of offered angles (ADR 0132): every generated
    angle a profile has ever been offered, kept after the live
    content_angles set is replaced, so a later generation can be checked
    against all of them. Stores the comparison signature the uniqueness
    judges read — problem and promise — plus the label that names the
    angle in prompts and corrections."""
    await conn.executescript("""
        CREATE TABLE IF NOT EXISTS offered_angle_history (
            id TEXT PRIMARY KEY,
            brand_profile_id TEXT NOT NULL,
            user_id TEXT,
            kind TEXT,
            label TEXT,
            user_problem TEXT,
            hook_promise TEXT,
            created_at TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_offered_angle_history_profile
            ON offered_angle_history (brand_profile_id, created_at);
    """)
    await conn.commit()


async def _migration_0005_hashtag_volume_cache(conn):
    """Researched hashtag post counts (ADR 0139): the post kit's volume
    research caches what it learns per tag, with the fetch time, so the
    same niche is not re-researched on every render. Counts are
    approximate and best-effort; the cache is a courtesy, never a gate —
    a missing or stale row only means the next kit looks again."""
    await conn.executescript("""
        CREATE TABLE IF NOT EXISTS hashtag_volume_cache (
            tag TEXT PRIMARY KEY,
            post_count INTEGER NOT NULL,
            fetched_at TEXT NOT NULL
        );
    """)
    await conn.commit()


async def _migration_0006_project_cover_text(conn):
    """Project cover text (ADR 0145): the plan drafts the clip's cover
    text with the hook and script, so Review can show it, the craft
    score can read it, and the founder can regenerate it before any
    render exists — it needs a home on the project row. One TEXT
    column, added only when missing, so a database that already has it
    (or gets it from a later baseline) passes through untouched."""
    cursor = await conn.execute("PRAGMA table_info(studio_projects)")
    cols = {row[1] for row in await cursor.fetchall()}
    if "cover_text" not in cols:
        await conn.execute(
            "ALTER TABLE studio_projects ADD COLUMN cover_text TEXT"
        )
    await conn.commit()


async def _migration_0007_project_kind(conn):
    """Project kind marker (ADR 0227): a studio project is a hook video
    unless it is a story. Stories are project rows, not a second table —
    their renders are ordinary generations — so the row itself carries
    the marker that tells the two apart. Every existing row becomes
    'video' by the column default; story rows are created with 'story'
    from the Stories build onward. Added only when missing, so a
    database that already has it passes through untouched."""
    cursor = await conn.execute("PRAGMA table_info(studio_projects)")
    cols = {row[1] for row in await cursor.fetchall()}
    if "kind" not in cols:
        await conn.execute(
            "ALTER TABLE studio_projects ADD COLUMN kind TEXT NOT NULL DEFAULT 'video'"
        )
    await conn.commit()


async def _migration_0008_story_fields(conn):
    """Story fields and the story kit column (ADR 0228): a story project
    carries its type, the accepted on-screen text, the sticker plan and
    its frame count on the project row, and a story render carries its
    frozen story kit beside the post kit's column. Hook-video rows leave
    every one of these NULL (frame_count 1), and nothing reads them for
    a 'video' row. Each column is added only when missing, so a database
    that already has it passes through untouched."""
    cursor = await conn.execute("PRAGMA table_info(studio_projects)")
    project_cols = {row[1] for row in await cursor.fetchall()}
    for name, ddl in (
        ("story_type", "ALTER TABLE studio_projects ADD COLUMN story_type TEXT"),
        ("screen_text", "ALTER TABLE studio_projects ADD COLUMN screen_text TEXT"),
        ("sticker_plan", "ALTER TABLE studio_projects ADD COLUMN sticker_plan TEXT"),
        ("frame_count", "ALTER TABLE studio_projects ADD COLUMN frame_count INTEGER DEFAULT 1"),
    ):
        if name not in project_cols:
            await conn.execute(ddl)
    cursor = await conn.execute("PRAGMA table_info(generations)")
    generation_cols = {row[1] for row in await cursor.fetchall()}
    if "story_kit" not in generation_cols:
        await conn.execute(
            "ALTER TABLE generations ADD COLUMN story_kit TEXT"
        )
    await conn.commit()


async def _migration_0009_project_surface(conn):
    """Project surface marker (ADR 0244): a Hook + CTA draft is a VIDEO
    project — History, post kits and analytics must treat its renders
    as video renders — but the page's own surfaces (its draft list, its
    endpoints' guards) still have to tell its rows apart from wizard
    projects, and no existing field can carry that without lying to a
    prompt that reads it (objective, cta and tone are all prompt
    inputs; story_type's name would lie on a video row). So the row
    carries the surface it was created on, NULL for every row the
    wizard made and for all existing rows. Added only when missing, so
    a database that already has it passes through untouched."""
    cursor = await conn.execute("PRAGMA table_info(studio_projects)")
    cols = {row[1] for row in await cursor.fetchall()}
    if "surface" not in cols:
        await conn.execute(
            "ALTER TABLE studio_projects ADD COLUMN surface TEXT"
        )
    await conn.commit()


async def _migration_0010_project_voice_mode(conn):
    """Project voice mode (ADR 0246): whether the presenter talks in
    the render — "talking" (voice, lips moving with the words) or
    "silent" (no voice, and no lip movement at all; the founder gives
    the post a voice with the platform's text-to-speech instead). The
    pick is per project, so the row carries it; every existing row
    becomes 'talking' by the column default, which is the behavior
    every render has had until now. Added only when missing, so a
    database that already has it passes through untouched. Rows
    created at the endpoint are likewise written 'talking'
    explicitly at creation (Kasra's order, Nov 27 2026: toggles
    rest on the left by default; this supersedes ADR 0248's brief
    silent start)."""
    cursor = await conn.execute("PRAGMA table_info(studio_projects)")
    cols = {row[1] for row in await cursor.fetchall()}
    if "voice_mode" not in cols:
        await conn.execute(
            "ALTER TABLE studio_projects ADD COLUMN voice_mode TEXT NOT NULL DEFAULT 'talking'"
        )
    await conn.commit()


async def _migration_0011_project_hook_picks(conn):
    """Project hook picks (ADR 0247): the Hook + CTA founder's focus
    and shape for the generated hook. hook_focus stores the picked
    outcome line verbatim — one of the app profile's own outcome
    lines, validated against them when it saves — and stays NULL
    while the founder lets the app choose, so it is nullable with no
    default, like the surface marker (step 9). hook_shape is a
    closed pick whose default is the behavior every hook has had
    until now: "auto", the line taking the shape the doctrine gives
    it; the other values are "question" and "statement". The tone
    pick needs no column here: it rides the project's existing tone
    column, which this surface's create already writes. Added only
    when missing, so a database that already has them passes through
    untouched."""
    cursor = await conn.execute("PRAGMA table_info(studio_projects)")
    cols = {row[1] for row in await cursor.fetchall()}
    if "hook_focus" not in cols:
        await conn.execute(
            "ALTER TABLE studio_projects ADD COLUMN hook_focus TEXT"
        )
    if "hook_shape" not in cols:
        await conn.execute(
            "ALTER TABLE studio_projects ADD COLUMN hook_shape TEXT NOT NULL DEFAULT 'auto'"
        )
    await conn.commit()


async def _migration_0012_project_hook_opening(conn):
    """Project hook opening (the Opening pick, Nov 27 2026): the
    HookSnap founder's third steering pick, riding beside the shape
    from step 11. A closed pick whose default is the behavior every
    hook has had until now: "auto", the app choosing how the line
    opens; the other values are "action" (open on the verb in
    motion) and "feeling" (open on the felt sensation). Added only
    when missing, so a database that already has it passes through
    untouched."""
    cursor = await conn.execute("PRAGMA table_info(studio_projects)")
    cols = {row[1] for row in await cursor.fetchall()}
    if "hook_opening" not in cols:
        await conn.execute(
            "ALTER TABLE studio_projects ADD COLUMN hook_opening TEXT NOT NULL DEFAULT 'auto'"
        )
    await conn.commit()


async def _migration_0013_project_quality_report(conn):
    """The project's stored model craft report (Nov 29 2026): the
    single-project read used to await a live model evaluation on every
    open, re-judging words that usually had not changed since the
    generation that wrote them — a judgment that generation had
    already paid for and thrown away. The row now carries that
    judgment (quality_report_model, the report as JSON) beside a stamp
    of the exact inputs it judged (quality_report_stamp), so the read
    can serve the stored report while the words stand and re-judge
    once when they move. Both columns stay NULL until a judgment is
    stored — every existing row starts unstamped, is judged once on
    its next open, and is instant from then on. Added only when
    missing, so a database that already has them passes through
    untouched."""
    cursor = await conn.execute("PRAGMA table_info(studio_projects)")
    cols = {row[1] for row in await cursor.fetchall()}
    if "quality_report_model" not in cols:
        await conn.execute(
            "ALTER TABLE studio_projects ADD COLUMN quality_report_model TEXT"
        )
    if "quality_report_stamp" not in cols:
        await conn.execute(
            "ALTER TABLE studio_projects ADD COLUMN quality_report_stamp TEXT"
        )
    await conn.commit()


async def _migration_0014_generation_wardrobe(conn):
    """The generation row's own wardrobe (Nov 29 2026): a render has
    always frozen its scene's location onto the row, but the wardrobe
    the scene locked lived only inside the project's strategy — so
    History's Plan context could show the place and had nowhere to
    show the outfit, and when a crossed direction pair put the
    outfit in the location seat (Kasra's live bug) the card showed
    the outfit AS the location with no wardrobe line at all. The
    row now carries the wardrobe beside the location, written at
    the same seat. Nullable with no default: rows rendered before
    this step carry no wardrobe, and History shows no Wardrobe
    line for them rather than inventing one. Added only when
    missing, so a database that already has it passes through
    untouched."""
    cursor = await conn.execute("PRAGMA table_info(generations)")
    cols = {row[1] for row in await cursor.fetchall()}
    if "wardrobe" not in cols:
        await conn.execute(
            "ALTER TABLE generations ADD COLUMN wardrobe TEXT"
        )
    await conn.commit()


async def _migration_0015_project_hook_alternates(conn):
    """The HookSnap generation's runner-up hooks (Nov 29 2026):
    the hook bake-off writes several gate-passing lines and ships
    one; the two runners-up were thrown away, so a founder who
    liked a near-miss had to regenerate everything. The row now
    carries them (hook_alternates, a JSON list of at most two
    lines) beside the hook they lost to, so the page can offer
    them as one-tap swaps. Nullable with no default: rows from
    before this step, and every wizard row, carry none, and the
    page shows no alternates for them rather than inventing any.
    Added only when missing, so a database that already has it
    passes through untouched."""
    cursor = await conn.execute("PRAGMA table_info(studio_projects)")
    cols = {row[1] for row in await cursor.fetchall()}
    if "hook_alternates" not in cols:
        await conn.execute(
            "ALTER TABLE studio_projects ADD COLUMN hook_alternates TEXT"
        )
    await conn.commit()


async def _migration_0016_project_hook_moment(conn):
    """The HookSnap Moment pick (Kasra's own idea, Nov 30 2026):
    the exact situation a potential user is in when they reach for
    the app — one of the profile's own recorded usage_moments,
    picked on HookSnap beside Location so the moment is guaranteed
    to steer the hook and show in the render, instead of riding
    the profile as ambient facts alone. The pick rides its own
    column (hook_moment) beside hook_focus (step 11), stored
    verbatim. Nullable with no default: rows from before this
    step, and every wizard row, carry no pick, and generation
    resolves the unset state to the profile's first standing
    moment rather than inventing a stored value. Added only when
    missing, so a database that already has it passes through
    untouched."""
    cursor = await conn.execute("PRAGMA table_info(studio_projects)")
    cols = {row[1] for row in await cursor.fetchall()}
    if "hook_moment" not in cols:
        await conn.execute(
            "ALTER TABLE studio_projects ADD COLUMN hook_moment TEXT"
        )
    await conn.commit()


async def _migration_0017_project_hook_location_pick(conn):
    """HookSnap's Location pick (Kasra's orders, Nov 30 2026):
    the founder's raw Location choice — the "App chooses" stop
    he restored as a Location-only exception, or a manual place
    name — rides its own column (hook_location_pick) beside
    hook_moment (step 16), stored verbatim. The pick needs its
    own seat because the location column carries the RESOLVED
    place (derived from the Moment under "App chooses", or
    qualified by it under a manual pick), and a Moment change
    must re-resolve from the pick the founder actually made.
    Nullable with no default: rows from before this step, and
    every wizard row, carry no pick, and resolution falls back
    to the row's legacy place (or rests on "App chooses").
    Added only when missing, so a database that already has it
    passes through untouched."""
    cursor = await conn.execute("PRAGMA table_info(studio_projects)")
    cols = {row[1] for row in await cursor.fetchall()}
    if "hook_location_pick" not in cols:
        await conn.execute(
            "ALTER TABLE studio_projects ADD COLUMN hook_location_pick TEXT"
        )
    await conn.commit()


async def _migration_0018_project_backdrop(conn):
    """The demo backdrop picks (Dec 2 2026, Kasra's order): Create
    gains a backdrop choice — the scene's place, as always, or the
    founder's own demo clip playing behind the presenter. The pick
    and its three controls (which demo asset, the presenter's size,
    her position, the demo's fit) ride their own columns on
    studio_projects, and the same five are frozen onto generations
    at submit (the step-14 wardrobe pattern) so the persist step
    can tell a demo-backdrop render from any other without trusting
    the project's later state. backdrop_mode defaults to 'place':
    every row from before this step, and every HookSnap row, is a
    place render exactly as today. Added only when missing, so a
    database that already has them passes through untouched."""
    cursor = await conn.execute("PRAGMA table_info(studio_projects)")
    cols = {row[1] for row in await cursor.fetchall()}
    project_columns = (
        ("backdrop_mode", "ALTER TABLE studio_projects ADD COLUMN backdrop_mode TEXT DEFAULT 'place'"),
        ("backdrop_demo_asset_id", "ALTER TABLE studio_projects ADD COLUMN backdrop_demo_asset_id TEXT"),
        ("backdrop_presenter_size", "ALTER TABLE studio_projects ADD COLUMN backdrop_presenter_size TEXT"),
        ("backdrop_presenter_position", "ALTER TABLE studio_projects ADD COLUMN backdrop_presenter_position TEXT"),
        ("backdrop_demo_fit", "ALTER TABLE studio_projects ADD COLUMN backdrop_demo_fit TEXT"),
    )
    for name, ddl in project_columns:
        if name not in cols:
            await conn.execute(ddl)
    cursor = await conn.execute("PRAGMA table_info(generations)")
    gen_cols = {row[1] for row in await cursor.fetchall()}
    generation_columns = (
        ("backdrop_mode", "ALTER TABLE generations ADD COLUMN backdrop_mode TEXT"),
        ("backdrop_demo_asset_id", "ALTER TABLE generations ADD COLUMN backdrop_demo_asset_id TEXT"),
        ("backdrop_presenter_size", "ALTER TABLE generations ADD COLUMN backdrop_presenter_size TEXT"),
        ("backdrop_presenter_position", "ALTER TABLE generations ADD COLUMN backdrop_presenter_position TEXT"),
        ("backdrop_demo_fit", "ALTER TABLE generations ADD COLUMN backdrop_demo_fit TEXT"),
    )
    for name, ddl in generation_columns:
        if name not in gen_cols:
            await conn.execute(ddl)
    await conn.commit()


async def _migration_0019_asset_poster(conn):
    """A video asset's server poster (Dec 4 2026, Kasra's live
    report): the demo picker's tiles stood blank because a browser
    that will not decode a frame from a clip in that seat paints
    nothing, and assets carried no poster of their own. A video
    asset now records the local path of a JPEG extracted once on
    the server (poster_path), served signed as the asset's
    poster_url — the History generations' poster pattern, carried
    to the library. Nullable with no default: rows from before
    this step carry none, and the asset read produces and records
    one lazily for a video asset that has media, so old libraries
    heal without a backfill job. Added only when missing, so a
    database that already has it passes through untouched."""
    cursor = await conn.execute("PRAGMA table_info(assets)")
    cols = {row[1] for row in await cursor.fetchall()}
    if "poster_path" not in cols:
        await conn.execute("ALTER TABLE assets ADD COLUMN poster_path TEXT")
    await conn.commit()


async def _migration_0020_backdrop_adjust(conn):
    """The after-render backdrop adjust (Dec 5 2026, Kasra's
    order): a finished demo-backdrop generation can be re-combined
    with the demo starting later (backdrop_demo_offset_seconds)
    and the demo placed and sized on the canvas
    (backdrop_demo_layout, a small JSON object of fractions). Both
    record what the founder last LOCKED IN; NULL on both is the
    untouched state — the demo from its start, filling the frame,
    exactly as every render before this step was delivered. Added
    only when missing, so a database that already has them passes
    through untouched."""
    cursor = await conn.execute("PRAGMA table_info(generations)")
    cols = {row[1] for row in await cursor.fetchall()}
    if "backdrop_demo_offset_seconds" not in cols:
        await conn.execute(
            "ALTER TABLE generations ADD COLUMN backdrop_demo_offset_seconds REAL")
    if "backdrop_demo_layout" not in cols:
        await conn.execute(
            "ALTER TABLE generations ADD COLUMN backdrop_demo_layout TEXT")
    await conn.commit()


async def _migration_0021_job_progress(conn):
    """A persist job's real progress stamps (Dec 6 2026, Kasra's
    stuck save): the queue's heartbeat proves the claiming process
    lives, but it says nothing about whether the save itself is
    moving — a save whose download drip-stalled sat under a live,
    heartbeating claim for over ten minutes while every poll was
    answered "still saving" and the panel's check-again could do
    nothing. The pipeline now stamps progress_at / progress_phase on
    the job as its work crosses phases and moves bytes, apart from
    the heartbeat, so a poll can tell a moving save from a stalled
    one and recover the stalled one. Nullable with no default: jobs
    from before this step carry none, and the watchdog reads a
    missing stamp as the job's creation time. Added only when
    missing, so a database that already has them passes through
    untouched."""
    cursor = await conn.execute("PRAGMA table_info(jobs)")
    cols = {row[1] for row in await cursor.fetchall()}
    if "progress_at" not in cols:
        await conn.execute("ALTER TABLE jobs ADD COLUMN progress_at TEXT")
    if "progress_phase" not in cols:
        await conn.execute("ALTER TABLE jobs ADD COLUMN progress_phase TEXT")
    await conn.commit()


async def _migration_0022_backdrop_end(conn):
    """The backdrop adjust's Ends at (Dec 7 2026, Kasra's order):
    the demo window the founder locks in gains an end —
    backdrop_demo_end_seconds records it beside the offset from
    step 20. NULL is the untouched state: the demo plays its
    full remaining length from the start, exactly as every
    render before this step behaved, and a start-only record
    from an earlier video reads the same way. Added only when
    missing, so a database that already has it passes through
    untouched."""
    cursor = await conn.execute("PRAGMA table_info(generations)")
    cols = {row[1] for row in await cursor.fetchall()}
    if "backdrop_demo_end_seconds" not in cols:
        await conn.execute(
            "ALTER TABLE generations ADD COLUMN backdrop_demo_end_seconds REAL")
    await conn.commit()


async def _migration_0023_project_wardrobe_wearer(conn):
    """The wardrobe wearer pick (Kasra's order, Dec 8 2026): who
    wears the clothes in this project's videos — "woman" or
    "man" — rides its own column (wardrobe_wearer) beside the
    other closed picks, validated in the update path like them.
    The pick steers the wardrobe offers only (the standing lists
    and the refresh grounding); it names no gender in any
    video-facing text, and the character policy's neutrality
    stands untouched. Nullable with no default: rows from before
    this step carry no pick, and no pick is exactly the behaviour
    every project has today — the offers follow the app alone.
    Added only when missing, so a database that already has it
    passes through untouched."""
    cursor = await conn.execute("PRAGMA table_info(studio_projects)")
    cols = {row[1] for row in await cursor.fetchall()}
    if "wardrobe_wearer" not in cols:
        await conn.execute(
            "ALTER TABLE studio_projects ADD COLUMN wardrobe_wearer TEXT"
        )
    await conn.commit()


async def _migration_0024_project_energy(conn):
    """The Energy pick (Kasra's own idea, Dec 9 2026): how alive
    the presenter is on screen — "steady", "lively" or "bold" —
    rides its own column (energy) beside the other closed picks,
    validated in the update path like them. The pick steers the
    character's whole performance in the filming instructions
    (the strategy's action and delivery writing, the render
    prompt's performance section) and nothing else. Nullable
    with no default: rows from before this step carry no pick,
    and no pick resolves to Lively — the middle stop, the
    deliberate default exception recorded in template_library
    (DEFAULT_ENERGY) — so an old project's behaviour is
    Lively's. Added only when missing, so a database that
    already has it passes through untouched."""
    cursor = await conn.execute("PRAGMA table_info(studio_projects)")
    cols = {row[1] for row in await cursor.fetchall()}
    if "energy" not in cols:
        await conn.execute(
            "ALTER TABLE studio_projects ADD COLUMN energy TEXT"
        )
    await conn.commit()


async def _migration_0025_project_opening_tools(conn):
    """The Opening Tools (Kasra's order, Dec 10 2026): four
    add-only on/off tools in the hook area — belief-breaking
    hook, cost-first opening, charged middle beats, first-frame
    match — each riding its own column (opening_tool_*) beside
    the other closed picks, validated in the update path like
    them. A tool stores "on" while it stands; NULL is off, so
    rows from before this step carry no tool and behave exactly
    as every project behaves today. Added only when missing,
    so a database that already has them passes through
    untouched."""
    cursor = await conn.execute("PRAGMA table_info(studio_projects)")
    cols = {row[1] for row in await cursor.fetchall()}
    for column in (
        "opening_tool_belief",
        "opening_tool_cost",
        "opening_tool_charges",
        "opening_tool_frame",
    ):
        if column not in cols:
            await conn.execute(
                f"ALTER TABLE studio_projects ADD COLUMN {column} TEXT"
            )
    await conn.commit()


async def _migration_0026_generation_frozen_words(conn):
    """The generation row's own frozen words (Dec 10 2026, audit
    findings 2, 3 and 4): a render froze its post kit, location,
    wardrobe and camera onto its row, but never its hook line or
    script — so the verdict bundle, the History cards (and their
    search) and the post-kit materials all read the words from the
    LIVE project, and a re-plan between render and read quietly
    rewrote what an old render was judged, shown and captioned by.
    The row now carries the render's own record: the spoken words
    (hook line and script), the call to action, and the plan context
    the three readers consume (objective, audience, demo brief,
    voice and sound directions, the angle it rendered under, the
    resolved Moment pick, and the project's kind and surface).
    Written at submit from the render's own plan copy; readers
    never join the project for words again. Nullable with no
    default: a row carries a word only once a render has frozen
    it. Rows rendered before this step are backfilled from their
    project's current values — the best record that exists for
    them — so their History cards keep the words they show today;
    the backfill fills NULLs only, so a retried step (a crash
    between the step and its record) can never clobber a record
    a submit already froze. Added only when missing, so a
    database that already has them passes through untouched."""
    cursor = await conn.execute("PRAGMA table_info(generations)")
    cols = {row[1] for row in await cursor.fetchall()}
    frozen_columns = (
        "hook_line", "script", "cta", "objective", "audience",
        "demo_brief", "voice_direction", "sound_direction",
        "content_angle_id", "hook_moment", "kind", "surface",
    )
    for column in frozen_columns:
        if column not in cols:
            await conn.execute(
                f"ALTER TABLE generations ADD COLUMN {column} TEXT"
            )
    await conn.commit()
    for column in frozen_columns:
        await conn.execute(
            f"UPDATE generations SET {column} = "
            f"(SELECT p.{column} FROM studio_projects p "
            f"WHERE p.id = generations.studio_project_id) "
            f"WHERE {column} IS NULL AND studio_project_id IS NOT NULL"
        )
    await conn.commit()


async def _migration_0027_project_hook_birth_picks(conn):
    """The hook line's birth selection (Kasra's order, Dec 11
    2026): the steering picks the standing hook line was
    written under, stamped on the project row by the generation
    seats that write the line (the HookSnap hook endpoint, the
    Create plan) at the moment they consume them. The pages
    read the stamp beside the live picks: a pick changed since
    the line was born makes the line stale for the new picks
    and raises the Generate button that rewrites it under the
    current selection, while the regeneration icon keeps its
    one job — a fresh line under the stamped selection, applied
    to the generation's working copy only, never written over
    the row's standing picks. One JSON column holds the whole
    stamp (the pick fields and the four Opening Tools), so the
    two surfaces stamp the same shape. NULL is a line written
    before this step, or by hand: it carries no birth record,
    and every surface behaves for it exactly as it does today.
    Added only when missing, so a database that already has it
    passes through untouched."""
    cursor = await conn.execute("PRAGMA table_info(studio_projects)")
    cols = {row[1] for row in await cursor.fetchall()}
    if "hook_birth_picks" not in cols:
        await conn.execute(
            "ALTER TABLE studio_projects ADD COLUMN hook_birth_picks TEXT"
        )
    await conn.commit()


async def _migration_0028_character_voice_clone(conn):
    """The character's own cloned voice (Kasra's order, Dec 21
    2026): a founder can record or upload a short sample of their
    own voice, have it cloned, and pick that clone — "My voice" —
    to speak a render's lines in place of the model's own voice.

    Three seats carry it. The profile row holds the clone itself:
    `voice_id` (the voice service's id for the clone), the moment
    the sample was taken (`voice_sampled_at`), and the library
    asset that holds the sample (`voice_asset_id`); the sample
    asset's own row carries the agreement mark, in the assets
    table's standing `rights_confirmed` column. The project row
    holds the founder's pick, `voice_source` — "model" or "mine" —
    beside `voice_mode`, and the generation row freezes the pick
    the render actually used in its own `voice_source`, the way
    `voice_mode` already freezes. Every column is nullable with no
    default: a row from before this step carries none of it, and
    every surface behaves for it exactly as it does today — no
    saved voice, the model's own voice. Each column is added only
    when missing, so a database that already has it passes through
    untouched."""
    for table, columns in (
        ("brand_profiles", ("voice_id", "voice_sampled_at", "voice_asset_id")),
        ("studio_projects", ("voice_source",)),
        ("generations", ("voice_source",)),
    ):
        cursor = await conn.execute(f"PRAGMA table_info({table})")
        cols = {row[1] for row in await cursor.fetchall()}
        for column in columns:
            if column not in cols:
                await conn.execute(
                    f"ALTER TABLE {table} ADD COLUMN {column} TEXT"
                )
    await conn.commit()


async def _migration_0029_character_voice_reference(conn):
    """The presenter's voice reference, sent direct to the video
    model (Kasra's order, Dec 22 2026): the founder uploads one
    audio clip of the presenter's voice in the character's voice
    setup, and a talking render carries that clip to the model
    itself as an audio reference — no clone, no second service.

    Two seats carry it, both on the profile row beside the voice
    clone's own columns (step 28): the library asset that holds
    the clip (`voice_reference_asset_id`) and the moment it was
    given (`voice_reference_at`). The clip itself is an assets
    row of the new `voice_reference` kind. Both columns are
    nullable with no default: a row from before this step
    carries no reference, and every surface behaves for it
    exactly as it does today. Each column is added only when
    missing, so a database that already has it passes through
    untouched."""
    cursor = await conn.execute("PRAGMA table_info(brand_profiles)")
    cols = {row[1] for row in await cursor.fetchall()}
    for column in ("voice_reference_asset_id", "voice_reference_at"):
        if column not in cols:
            await conn.execute(
                f"ALTER TABLE brand_profiles ADD COLUMN {column} TEXT"
            )
    await conn.commit()


async def _migration_0030_edit_revisions(conn):
    """Backfill saved profiles and drafts without changing plan versions."""
    derived_fields = {"edit_revision", "updated_at", "quality_report_stamp", "quality_report_model"}
    for table in ("brand_profiles", "studio_projects"):
        cursor = await conn.execute(f"PRAGMA table_info({table})")
        columns = [row[1] for row in await cursor.fetchall()]
        if "edit_revision" not in columns:
            await conn.execute(f"ALTER TABLE {table} ADD COLUMN edit_revision INTEGER NOT NULL DEFAULT 1")
        tracked = ", ".join(f'"{column}"' for column in columns if column not in derived_fields)
        await conn.execute(f"""
            CREATE TRIGGER IF NOT EXISTS {table}_advance_edit_revision
            AFTER UPDATE OF {tracked} ON {table}
            FOR EACH ROW WHEN NEW.edit_revision = OLD.edit_revision
            BEGIN
                UPDATE {table} SET edit_revision = OLD.edit_revision + 1 WHERE id = OLD.id;
            END
        """)
    await conn.commit()


async def _migration_0031_export_media(conn):
    """Keep inspected export properties with the durable History row."""
    cursor = await conn.execute("PRAGMA table_info(generations)")
    if "export_media" not in {row[1] for row in await cursor.fetchall()}:
        await conn.execute("ALTER TABLE generations ADD COLUMN export_media TEXT")
    await conn.commit()


MIGRATION_STEPS = (
    (2, "jobs queue for post-render persistence", _migration_0002_jobs),
    (3, "whole-video verdicts with frozen bundles", _migration_0003_video_verdicts),
    (4, "per-profile offered angle history", _migration_0004_offered_angle_history),
    (5, "hashtag volume research cache", _migration_0005_hashtag_volume_cache),
    (6, "project cover text", _migration_0006_project_cover_text),
    (7, "project kind marker", _migration_0007_project_kind),
    (8, "story fields and the story kit column", _migration_0008_story_fields),
    (9, "project surface marker", _migration_0009_project_surface),
    (10, "project voice mode", _migration_0010_project_voice_mode),
    (11, "project hook picks", _migration_0011_project_hook_picks),
    (12, "project hook opening", _migration_0012_project_hook_opening),
    (13, "project stored craft report", _migration_0013_project_quality_report),
    (14, "generation wardrobe", _migration_0014_generation_wardrobe),
    (15, "project hook alternates", _migration_0015_project_hook_alternates),
    (16, "project hook moment", _migration_0016_project_hook_moment),
    (17, "project hook location pick", _migration_0017_project_hook_location_pick),
    (18, "project backdrop picks", _migration_0018_project_backdrop),
    (19, "asset poster", _migration_0019_asset_poster),
    (20, "generation backdrop adjust", _migration_0020_backdrop_adjust),
    (21, "persist job progress stamps", _migration_0021_job_progress),
    (22, "generation backdrop demo end", _migration_0022_backdrop_end),
    (23, "project wardrobe wearer", _migration_0023_project_wardrobe_wearer),
    (24, "project energy", _migration_0024_project_energy),
    (25, "project opening tools", _migration_0025_project_opening_tools),
    (26, "generation frozen words", _migration_0026_generation_frozen_words),
    (27, "project hook birth picks", _migration_0027_project_hook_birth_picks),
    (28, "character voice clone", _migration_0028_character_voice_clone),
    (29, "character voice reference", _migration_0029_character_voice_reference),
    (30, "edit revisions", _migration_0030_edit_revisions),
    (31, "validated export metadata", _migration_0031_export_media),
)


async def _recorded_migration_versions(conn) -> set:
    cursor = await conn.execute("SELECT version FROM schema_migrations")
    return {row[0] for row in await cursor.fetchall()}


async def _record_migration(conn, version: int, name: str) -> None:
    await conn.execute(
        "INSERT OR IGNORE INTO schema_migrations (version, name, applied_at) "
        "VALUES (?, ?, ?)",
        (version, name, now_iso()),
    )
    await conn.commit()


async def apply_schema(conn, *, analysis_frame_path, normalize_analysis_frame,
                       normalize_template_thumbnail, generated_id_re):
    """Create and migrate the schema: baseline first, then numbered steps.

    Called by `db.init_db` on every boot. A fresh database and a database
    created by the pre-versioning bootstrap converge here to the same
    schema and the same recorded versions (pinned by
    test_schema_migrations).
    """
    await conn.execute("""
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            applied_at TEXT NOT NULL
        )
    """)
    await conn.commit()
    applied = await _recorded_migration_versions(conn)

    await _apply_baseline_schema(
        conn,
        analysis_frame_path=analysis_frame_path,
        normalize_analysis_frame=normalize_analysis_frame,
        normalize_template_thumbnail=normalize_template_thumbnail,
        generated_id_re=generated_id_re,
    )
    if MIGRATION_BASELINE_VERSION not in applied:
        await _record_migration(
            conn, MIGRATION_BASELINE_VERSION, _MIGRATION_BASELINE_NAME
        )
        applied.add(MIGRATION_BASELINE_VERSION)

    for version, name, step in MIGRATION_STEPS:
        if version in applied:
            continue
        logger.info("Migration: applying %d (%s)", version, name)
        await step(conn)
        await _record_migration(conn, version, name)
        applied.add(version)
