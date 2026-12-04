import os

from backend.env import load_env


def test_load_env(tmp_path, monkeypatch):
    for key in ("CDH_A", "CDH_B", "CDH_C", "CDH_EMPTY"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("CDH_C", "from-shell")
    env = tmp_path / ".env"
    env.write_text('# comment\n\nCDH_A=1\nCDH_B = "quoted value"\nCDH_C=from-file\nCDH_EMPTY=\nnot a pair\n',
                   encoding="utf-8")
    load_env(env)
    assert os.environ["CDH_A"] == "1"
    assert os.environ["CDH_B"] == "quoted value"
    assert os.environ["CDH_C"] == "from-shell"
    assert "CDH_EMPTY" not in os.environ


def test_missing_file_is_fine(tmp_path):
    load_env(tmp_path / "nope.env")
