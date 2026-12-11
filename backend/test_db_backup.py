"""
Database snapshot/restore for the operator backup tool (ADR 0120).

The helpers in db_backup are stdlib-only on purpose: the restore path is
exercised here against temp databases without booting the server, loading
.env, or touching whatever keys a developer's machine happens to hold —
the same reason recovery_report is split out of repair_failed_saves.
"""
import sqlite3
import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BACKEND_DIR))

import db_backup


def _make_db(path: Path, rows):
    conn = sqlite3.connect(str(path))
    conn.execute("CREATE TABLE things (id TEXT PRIMARY KEY, note TEXT)")
    conn.executemany("INSERT INTO things (id, note) VALUES (?, ?)", rows)
    conn.commit()
    conn.close()


def _read_rows(path: Path):
    conn = sqlite3.connect(str(path))
    try:
        return conn.execute("SELECT id, note FROM things ORDER BY id").fetchall()
    finally:
        conn.close()


class TestSnapshotRestore:
    def test_round_trip_restores_rows(self, tmp_path):
        source = tmp_path / "live.db"
        _make_db(source, [("a", "first"), ("b", "second")])

        snapshot = db_backup.snapshot_database(source, tmp_path / "backups")
        assert snapshot.is_file()

        # The live database moves on after the snapshot.
        conn = sqlite3.connect(str(source))
        conn.execute("DELETE FROM things WHERE id = 'a'")
        conn.execute("INSERT INTO things (id, note) VALUES ('c', 'third')")
        conn.commit()
        conn.close()
        assert _read_rows(source) == [("b", "second"), ("c", "third")]

        db_backup.restore_database(snapshot, source)
        assert _read_rows(source) == [("a", "first"), ("b", "second")]

    def test_snapshots_are_timestamped_and_distinct(self, tmp_path):
        source = tmp_path / "live.db"
        _make_db(source, [("a", "first")])
        one = db_backup.snapshot_database(source, tmp_path / "backups")
        two = db_backup.snapshot_database(source, tmp_path / "backups")
        assert one != two
        assert one.parent == two.parent == tmp_path / "backups"

    def test_snapshot_of_missing_source_raises(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            db_backup.snapshot_database(tmp_path / "nope.db", tmp_path / "backups")

    def test_restore_creates_a_missing_target(self, tmp_path):
        source = tmp_path / "live.db"
        _make_db(source, [("a", "first")])
        snapshot = db_backup.snapshot_database(source, tmp_path / "backups")
        target = tmp_path / "restored.db"
        db_backup.restore_database(snapshot, target)
        assert _read_rows(target) == [("a", "first")]

    def test_restore_of_missing_snapshot_raises(self, tmp_path):
        with pytest.raises(FileNotFoundError):
            db_backup.restore_database(tmp_path / "nope.db", tmp_path / "out.db")

    def test_restore_keeps_a_safety_snapshot_of_the_target(self, tmp_path):
        # The audit's restore finding (Dec 10 2026): restoring an old
        # snapshot over a live database silently discarded everything
        # newer — no age comparison, no snapshot of the target first.
        # The restore now files a safety snapshot of the target's
        # standing state before it overwrites anything, so the data a
        # restore replaces is itself recoverable.
        live = tmp_path / "live.db"
        _make_db(live, [("a", "first")])
        snapshot = db_backup.snapshot_database(live, tmp_path / "backups")

        conn = sqlite3.connect(str(live))
        conn.execute("INSERT INTO things (id, note) VALUES ('b', 'newer')")
        conn.commit()
        conn.close()

        safety = db_backup.restore_database(snapshot, live)
        assert _read_rows(live) == [("a", "first")]
        assert safety is not None and safety.is_file()
        assert db_backup._integrity_ok(safety)
        # The safety snapshot holds the state the restore replaced.
        assert _read_rows(safety) == [("a", "first"), ("b", "newer")]

    def test_restore_of_a_missing_target_takes_no_safety_snapshot(self, tmp_path):
        source = tmp_path / "live.db"
        _make_db(source, [("a", "first")])
        snapshot = db_backup.snapshot_database(source, tmp_path / "backups")
        target = tmp_path / "restored.db"
        safety = db_backup.restore_database(snapshot, target)
        assert safety is None
        assert _read_rows(target) == [("a", "first")]


class TestOperatorCliWarnings:
    """The CLI half of the same findings: ages are compared out loud
    before a restore, and Turso mode warns that its snapshot seat is
    the local embedded replica, which syncs only inside the app
    process and can lag the cloud primary (Dec 10 2026)."""

    def _cli(self):
        import backup_db
        return backup_db

    def test_restore_warns_when_the_snapshot_is_older_than_the_target(
            self, tmp_path, capsys, monkeypatch):
        monkeypatch.delenv("TURSO_DATABASE_URL", raising=False)
        cli = self._cli()
        live = tmp_path / "live.db"
        _make_db(live, [("a", "first")])
        snapshot = db_backup.snapshot_database(live, tmp_path / "backups")
        # Age the snapshot well behind the target's last write.
        import os
        import time
        target_mtime = live.stat().st_mtime
        os.utime(snapshot, (target_mtime - 7200, target_mtime - 7200))
        assert time.time()  # keep the import honest; ages ride mtimes

        rc = cli.main([
            "--restore", str(snapshot), "--db", str(live),
            "--out", str(tmp_path / "backups"), "--yes",
        ])
        assert rc == 0
        captured = capsys.readouterr()
        assert "older than the target" in captured.err
        # The restore reports the safety snapshot it kept.
        assert "safety snapshot" in captured.out

    def test_snapshot_in_turso_mode_warns_about_the_replica(
            self, tmp_path, capsys, monkeypatch):
        monkeypatch.setenv("TURSO_DATABASE_URL", "libsql://example.turso.io")
        cli = self._cli()
        live = tmp_path / "live.db"
        _make_db(live, [("a", "first")])
        rc = cli.main([
            "--snapshot", "--db", str(live), "--out", str(tmp_path / "backups"),
        ])
        assert rc == 0
        err = capsys.readouterr().err
        assert "replica" in err
        assert "Turso" in err

    def test_snapshot_without_turso_stays_quiet(self, tmp_path, capsys, monkeypatch):
        monkeypatch.delenv("TURSO_DATABASE_URL", raising=False)
        cli = self._cli()
        live = tmp_path / "live.db"
        _make_db(live, [("a", "first")])
        rc = cli.main([
            "--snapshot", "--db", str(live), "--out", str(tmp_path / "backups"),
        ])
        assert rc == 0
        assert "replica" not in capsys.readouterr().err
