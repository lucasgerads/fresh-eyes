import subprocess

import pytest

from fresh_eyes import diff


@pytest.mark.parametrize("ref", ["HEAD", ":"])
def test_file_attachments_skip_binary_blobs(tmp_path, monkeypatch, ref):
    monkeypatch.chdir(tmp_path)
    subprocess.run(["git", "init", "-q"], check=True)
    (tmp_path / "icon.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    (tmp_path / "data.bin").write_bytes(b"abc\x00def")
    (tmp_path / "notes.txt").write_text("café", encoding="utf-8")
    subprocess.run(["git", "add", "."], check=True)
    subprocess.run(
        ["git", "-c", "user.name=Test", "-c", "user.email=test@example.org",
         "commit", "-qm", "fixture"],
        check=True,
    )
    assert diff.read_file_at(ref, "icon.png") is None
    assert diff.read_file_at(ref, "data.bin") is None
    assert diff.read_file_at(ref, "notes.txt") == "café"
    assert diff.read_file_at(ref, "missing") is None
