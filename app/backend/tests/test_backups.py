# ⚠️ STARTERPACK CORE — DO NOT MODIFY
"""Tests for backups, with and without the CMS media archive (CMS_ENABLED)."""

import gzip
import io
import os
import re
import tarfile
from unittest.mock import MagicMock

os.environ.setdefault("APP_DB_USER", "test")
os.environ.setdefault("APP_DB_PASSWORD", "test")
os.environ.setdefault("APP_DB_NAME", "test")
os.environ.setdefault("TOKEN_HASH_SECRET", "test-secret-not-for-prod")

import pytest
from fastapi import HTTPException

from src.controllers import backups
from src.schemas.backup import BackupTag, RestoreRequest

ADMIN = MagicMock(id=1)


@pytest.fixture
def dirs(tmp_path, monkeypatch):
    """Point backups and CMS media at temp dirs and fake pg_dump/psql."""
    backup_dir = tmp_path / "backups"
    media_dir = tmp_path / "static" / "cms"
    (media_dir / "media" / "1").mkdir(parents=True)
    (media_dir / "media" / "1" / "480.webp").write_bytes(b"photo")
    monkeypatch.setattr(backups, "BACKUP_DIR", backup_dir)
    monkeypatch.setattr(backups, "CMS_MEDIA_DIR", media_dir)

    def fake_popen(*args, **kwargs):
        proc = MagicMock()
        proc.stdout = io.BytesIO(backups.DUMP_END)
        proc.wait.return_value = 0
        return proc

    monkeypatch.setattr(backups.subprocess, "Popen", MagicMock(side_effect=fake_popen))
    return backup_dir, media_dir


@pytest.fixture
def cms_on(monkeypatch):
    monkeypatch.setattr(backups, "CMS_ENABLED", True)


@pytest.fixture
def cms_off(monkeypatch):
    monkeypatch.setattr(backups, "CMS_ENABLED", False)


def _commands_run() -> list[str]:
    return [call.args[0][0] for call in backups.subprocess.Popen.call_args_list]


def _make_db_backup(backup_dir, stamp: str, mtime: int, media: bool = False) -> str:
    backup_dir.mkdir(exist_ok=True)
    name = f"db_backup_{stamp}_automatic.sql.gz"
    (backup_dir / name).write_bytes(gzip.compress(backups.DUMP_END, mtime=0))
    os.utime(backup_dir / name, (mtime, mtime))
    if media:
        (backup_dir / f"cms_media_{stamp}_automatic.tar").write_bytes(b"media")
    return name


class TestFlagOff:
    def test_backup_writes_db_dump_only(self, dirs, cms_off):
        backup_dir, _ = dirs
        info = backups.run_backup(tag=BackupTag.manual)
        assert [p.name for p in backup_dir.iterdir()] == [info.filename]
        assert info.media_filename is None
        assert info.media_size is None

    def test_listing_output_is_unchanged(self, dirs, cms_off):
        backup_dir, _ = dirs
        # A leftover archive from when CMS was on must not show up either.
        _make_db_backup(backup_dir, "2026-01-01_04-00-00", 1000, media=True)
        [item] = backups.list_backups(admin=ADMIN).items
        assert item.model_dump(exclude={"created_at"}) == {
            "filename": "db_backup_2026-01-01_04-00-00_automatic.sql.gz",
            "size": (backup_dir / item.filename).stat().st_size,
            "comment": "Automatic backup",
            "media_filename": None,
            "media_size": None,
        }

    def test_media_archive_not_downloadable(self, dirs, cms_off):
        backup_dir, _ = dirs
        _make_db_backup(backup_dir, "2026-01-01_04-00-00", 1000, media=True)
        with pytest.raises(HTTPException) as exc:
            backups.get_backup("cms_media_2026-01-01_04-00-00_automatic.tar", admin=ADMIN)
        assert exc.value.status_code == 400

    def test_restore_leaves_media_alone(self, dirs, cms_off):
        backup_dir, media_dir = dirs
        name = _make_db_backup(backup_dir, "2026-01-01_04-00-00", 1000, media=True)
        backups.restore_backup(name, RestoreRequest(confirm_filename=name), admin=ADMIN, session=MagicMock())
        assert (media_dir / "media" / "1" / "480.webp").read_bytes() == b"photo"


class TestRestoreSafety:
    def test_restoring_the_oldest_backup_survives_retention(self, dirs, cms_off, monkeypatch):
        backup_dir, _ = dirs
        monkeypatch.setattr(backups, "MAX_BACKUPS", 2)
        oldest = _make_db_backup(backup_dir, "2026-01-01_04-00-00", 1000)
        _make_db_backup(backup_dir, "2026-01-02_04-00-00", 2000)

        backups.restore_backup(oldest, RestoreRequest(confirm_filename=oldest), admin=ADMIN, session=MagicMock())

        assert (backup_dir / oldest).exists()

    def test_corrupt_dump_aborts_before_dropping_tables(self, dirs, cms_off):
        backup_dir, _ = dirs
        name = _make_db_backup(backup_dir, "2026-01-01_04-00-00", 1000)
        (backup_dir / name).write_bytes(b"not gzip")
        with pytest.raises(HTTPException):
            backups.restore_backup(name, RestoreRequest(confirm_filename=name), admin=ADMIN, session=MagicMock())
        assert "psql" not in _commands_run()

    def _restore(self, monkeypatch, path, dump: bytes, returncode: int = 0) -> bytes:
        """What psql receives."""
        path.write_bytes(gzip.compress(dump))
        sent = []
        proc = MagicMock()
        proc.stdin.write.side_effect = sent.append
        proc.stdin.writelines.side_effect = sent.extend
        proc.wait.return_value = returncode
        monkeypatch.setattr(backups.subprocess, "Popen", MagicMock(return_value=proc))
        backups.run_restore(path)
        return b"".join(sent)

    def test_restore_commits_only_after_the_whole_dump(self, tmp_path, monkeypatch):
        end = backups.DUMP_END + b"\n"
        text = b"GRANT x\nSET transaction_timeout = 0;\n\\unrestrict abc\n" * 20
        dump = b"\\restrict abc\nSET transaction_timeout = 0;\n" + b"--\n" * 30 + text + end
        sent = self._restore(monkeypatch, tmp_path / "db.sql.gz", dump + b"\\unrestrict abc\n")
        assert sent == backups.RESET_SQL + b"--\n" * 30 + text + end + b"\nCOMMIT;\n"
        assert sent.startswith(b"BEGIN;")

    def test_users_named_in_the_dump_are_created(self, tmp_path, monkeypatch):
        dump = b'ALTER TABLE public.t OWNER TO prod;\nGRANT SELECT ON TABLE public.t TO "read-only";\n'
        dump += b"REVOKE USAGE ON SCHEMA public FROM PUBLIC;\n" + backups.DUMP_END
        sent = self._restore(monkeypatch, tmp_path / "db.sql.gz", dump)
        assert re.findall(rb"CREATE ROLE ([^$]+)", sent) == [b'"read-only"', b"prod"]

    def test_failed_restore_is_reported(self, tmp_path, monkeypatch):
        with pytest.raises(HTTPException, match="Restore failed, nothing was changed"):
            self._restore(monkeypatch, tmp_path / "db.sql.gz", backups.DUMP_END, returncode=3)

    @pytest.mark.parametrize("dump", [b"", b"CREATE TABLE t (id int);\n"])
    def test_incomplete_dump_is_refused(self, tmp_path, monkeypatch, dump):
        with pytest.raises(HTTPException, match="incomplete"):
            self._restore(monkeypatch, tmp_path / "db.sql.gz", dump)
        backups.subprocess.Popen.assert_not_called()

    def test_unsaved_current_media_aborts_restore(self, dirs, cms_on, monkeypatch):
        backup_dir, media_dir = dirs
        name = _make_db_backup(backup_dir, "2026-01-01_04-00-00", 1000, media=True)
        monkeypatch.setattr(backups, "backup_media", MagicMock())  # writes nothing, like a full disk
        with pytest.raises(HTTPException):
            backups.restore_backup(name, RestoreRequest(confirm_filename=name), admin=ADMIN, session=MagicMock())
        assert "psql" not in _commands_run()
        assert (media_dir / "media" / "1" / "480.webp").read_bytes() == b"photo"

    def test_corrupt_media_archive_aborts_before_db(self, dirs, cms_on):
        backup_dir, media_dir = dirs
        name = _make_db_backup(backup_dir, "2026-01-01_04-00-00", 1000, media=True)  # archive is not a tar
        with pytest.raises(HTTPException):
            backups.restore_backup(name, RestoreRequest(confirm_filename=name), admin=ADMIN, session=MagicMock())
        assert "psql" not in _commands_run()
        assert [p.name for p in media_dir.parent.iterdir()] == ["cms"]


class TestFlagOn:
    def test_backup_pairs_media_archive(self, dirs, cms_on):
        backup_dir, _ = dirs
        info = backups.run_backup(tag=BackupTag.manual)
        stamp = info.filename.removeprefix("db_backup_").removesuffix(".sql.gz")
        assert info.media_filename == f"cms_media_{stamp}.tar"
        assert info.media_size == (backup_dir / info.media_filename).stat().st_size
        with tarfile.open(backup_dir / info.media_filename) as tar:
            assert tar.extractfile("./media/1/480.webp").read() == b"photo"

    def test_missing_media_dir_still_pairs_an_empty_archive(self, dirs, cms_on, tmp_path, monkeypatch):
        monkeypatch.setattr(backups, "CMS_MEDIA_DIR", tmp_path / "nope")
        info = backups.run_backup()
        assert info.media_filename is not None

    def test_media_failure_keeps_db_backup(self, dirs, cms_on, monkeypatch):
        backup_dir, _ = dirs
        monkeypatch.setattr(backups.tarfile, "open", MagicMock(side_effect=OSError("disk full")))
        info = backups.run_backup()
        assert info.media_filename is None
        assert [p.name for p in backup_dir.iterdir()] == [info.filename]

    def test_listing_shows_only_db_rows(self, dirs, cms_on):
        backup_dir, _ = dirs
        _make_db_backup(backup_dir, "2026-01-01_04-00-00", 1000, media=True)
        _make_db_backup(backup_dir, "2026-01-02_04-00-00", 2000)
        items = backups.list_backups(admin=ADMIN).items
        assert [i.media_filename for i in items] == [None, "cms_media_2026-01-01_04-00-00_automatic.tar"]

    def test_retention_deletes_pairs(self, dirs, cms_on, monkeypatch):
        backup_dir, _ = dirs
        monkeypatch.setattr(backups, "MAX_BACKUPS", 1)
        _make_db_backup(backup_dir, "2026-01-01_04-00-00", 1000, media=True)
        _make_db_backup(backup_dir, "2026-01-02_04-00-00", 2000, media=True)
        backups.cleanup_old_backups()
        assert sorted(p.name for p in backup_dir.iterdir()) == [
            "cms_media_2026-01-02_04-00-00_automatic.tar",
            "db_backup_2026-01-02_04-00-00_automatic.sql.gz",
        ]

    def test_delete_removes_pair(self, dirs, cms_on):
        backup_dir, _ = dirs
        name = _make_db_backup(backup_dir, "2026-01-01_04-00-00", 1000, media=True)
        backups.delete_backup(name, admin=ADMIN)
        assert list(backup_dir.iterdir()) == []

    def test_media_archive_downloadable_but_not_deletable_or_restorable(self, dirs, cms_on):
        backup_dir, _ = dirs
        _make_db_backup(backup_dir, "2026-01-01_04-00-00", 1000, media=True)
        media_name = "cms_media_2026-01-01_04-00-00_automatic.tar"
        response = backups.get_backup(media_name, admin=ADMIN)
        assert (response.path, response.media_type) == (backup_dir / media_name, "application/x-tar")
        with pytest.raises(HTTPException):
            backups.delete_backup(media_name, admin=ADMIN)
        with pytest.raises(HTTPException):
            backups.restore_backup(
                media_name, RestoreRequest(confirm_filename=media_name), admin=ADMIN, session=MagicMock()
            )

    def test_restore_swaps_media_folder(self, dirs, cms_on):
        backup_dir, media_dir = dirs
        old = backups.run_backup()
        (media_dir / "media" / "2").mkdir()
        (media_dir / "media" / "1" / "480.webp").write_bytes(b"changed")

        backups.restore_backup(
            old.filename, RestoreRequest(confirm_filename=old.filename), admin=ADMIN, session=MagicMock()
        )

        assert (media_dir / "media" / "1" / "480.webp").read_bytes() == b"photo"
        assert not (media_dir / "media" / "2").exists()
        # No leftover work dir next to the media folder.
        assert [p.name for p in media_dir.parent.iterdir()] == ["cms"]

    def test_restore_without_pair_leaves_media_alone(self, dirs, cms_on):
        backup_dir, media_dir = dirs
        name = _make_db_backup(backup_dir, "2026-01-01_04-00-00", 1000)
        backups.restore_backup(name, RestoreRequest(confirm_filename=name), admin=ADMIN, session=MagicMock())
        assert (media_dir / "media" / "1" / "480.webp").read_bytes() == b"photo"


def test_list_reports_last_automatic_backup_and_writability(dirs, cms_off):
    backups.run_backup(tag=BackupTag.automatic)
    backups.run_backup(tag=BackupTag.manual)
    listed = backups.list_backups(admin=ADMIN)
    assert listed.writable is True
    automatic = next(b for b in listed.items if b.comment == "Automatic backup")
    assert listed.last_automatic_at == automatic.created_at


def test_unwritable_backup_dir_is_reported(dirs):
    backup_dir, _ = dirs
    backup_dir.mkdir()
    backup_dir.chmod(0o500)
    try:
        assert backups.list_backups(admin=ADMIN).writable is False
    finally:
        backup_dir.chmod(0o700)
