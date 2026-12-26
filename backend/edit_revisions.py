"""Owner-scoped compare and set for workspace edits."""

import logging
from contextlib import asynccontextmanager

from fastapi import HTTPException

from models import row_to_dict


logger = logging.getLogger(__name__)
_TABLE_LABELS = {"brand_profiles": "App Profile", "studio_projects": "Studio project"}


def require_edit_revision(row: dict, expected: int | None) -> None:
    if expected is not None and expected != row["edit_revision"]:
        raise HTTPException(
            status_code=409,
            detail="This record changed since you opened it. Keep your edits and reload the latest version before saving again.",
            headers={"X-Edit-Revision": str(row["edit_revision"])},
        )


async def read_edit_row(conn, table: str, record_id: str, user_id: str) -> dict:
    label = _TABLE_LABELS[table]
    cursor = await conn.execute(f"SELECT * FROM {table} WHERE id = ? AND user_id = ?", (record_id, user_id))
    row = await cursor.fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail=f"{label} not found")
    return row_to_dict(row, [column[0] for column in cursor.description])


async def commit_confirmed_edit(conn) -> None:
    commit = getattr(conn, "commit_confirmed", conn.commit)
    try:
        await commit()
    except Exception as error:
        logger.warning("Could not confirm a workspace write (%s)", type(error).__name__)
        raise HTTPException(
            status_code=503,
            detail="The server could not confirm this change. Keep your edits and reload to check what was saved.",
        ) from error


@asynccontextmanager
async def edit_transaction(get_db, table: str, record_id: str, user_id: str, expected: int, *, profile=None):
    """Check the revision under the same write lock as the caller's updates."""
    async with get_db() as conn:
        await conn.execute("BEGIN IMMEDIATE")
        current = await read_edit_row(conn, table, record_id, user_id)
        require_edit_revision(current, expected)
        if profile and profile.get("edit_revision") is not None:
            current_profile = await read_edit_row(conn, "brand_profiles", profile["id"], user_id)
            require_edit_revision(current_profile, profile["edit_revision"])
        yield conn
        await commit_confirmed_edit(conn)
