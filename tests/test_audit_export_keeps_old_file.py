"""A failed audit export must not remove the export already at ``dest``."""

import pytest

from smartmemory_client.audit_log import _write_lines


def _broken():
    yield "new-1"
    raise RuntimeError("connection dropped")


def test_failed_export_keeps_the_earlier_file(tmp_path):
    dest = tmp_path / "audit.jsonl"
    dest.write_text("old export\n")
    with pytest.raises(RuntimeError):
        _write_lines(_broken(), dest)
    assert dest.read_text() == "old export\n"
    assert list(tmp_path.iterdir()) == [dest]


def test_failed_first_export_leaves_nothing(tmp_path):
    with pytest.raises(RuntimeError):
        _write_lines(_broken(), tmp_path / "audit.jsonl")
    assert list(tmp_path.iterdir()) == []


def test_complete_export_replaces_the_file_and_keeps_mode_and_symlink(tmp_path):
    real = tmp_path / "audit.jsonl"
    real.write_text("old\n")
    real.chmod(0o600)
    link = tmp_path / "latest.jsonl"
    link.symlink_to(real)
    assert _write_lines(iter(["a", "b"]), link) == link
    assert real.read_text() == "a\nb\n"
    assert link.is_symlink() and real.stat().st_mode & 0o777 == 0o600
