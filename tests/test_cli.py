import sqlite3
import stat

import pytest

from on_loan import app as cli
from on_loan.contracts import CrackSealCommand, GameHostError, OpticsTier


@pytest.fixture
def launched(monkeypatch):
    """Replace the blocking UI loop and capture the app that would have run."""
    apps = []
    monkeypatch.setattr(cli.OnLoanApp, "run", lambda self: apps.append(self))
    return apps


def saved_ledger(path):
    host = cli.LocalHost(path, seed=1)
    host.new_session().save()
    return host


def test_flags_reach_the_game(tmp_path, launched):
    path = tmp_path / "deep" / "ledger.db"
    assert cli.main(["--seed", "7", "--start-blind", "--reduced-motion", "--ledger-path", str(path)]) == 0
    app = launched[0]
    engine = app.host.new_session()
    assert app.reduced_motion
    assert engine.snapshot.world.seed == 7
    assert engine.snapshot.lease.tier is OpticsTier.REPO_BLACKOUT
    assert path.exists()


def test_same_seed_same_night(tmp_path):
    host = cli.LocalHost(tmp_path / "l.db", seed=3)
    a, b = host.new_session(), host.new_session()
    assert a.view() == b.view()
    assert a.snapshot.run_id != b.snapshot.run_id


def test_reset_shows_the_path_and_needs_a_typed_yes(tmp_path, monkeypatch, capsys):
    path = tmp_path / "ledger.db"
    host = saved_ledger(path)
    monkeypatch.setattr("builtins.input", lambda prompt: "y")
    assert cli.main(["--reset-ledger", "--ledger-path", str(path)]) == 1
    assert str(path.resolve()) in capsys.readouterr().out
    assert host.title().has_checkpoint
    monkeypatch.setattr("builtins.input", lambda prompt: "yes")
    assert cli.main(["--reset-ledger", "--ledger-path", str(path)]) == 0
    assert not host.title().has_checkpoint


def test_reset_leaves_other_tables_alone(tmp_path, monkeypatch):
    path = tmp_path / "ledger.db"
    saved_ledger(path)
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE recipes (name TEXT)")
    db.execute("INSERT INTO recipes VALUES ('soup')")
    db.commit()
    db.close()
    monkeypatch.setattr("builtins.input", lambda prompt: "yes")
    cli.main(["--reset-ledger", "--ledger-path", str(path)])
    db = sqlite3.connect(path)
    assert db.execute("SELECT name FROM recipes").fetchall() == [("soup",)]
    db.close()


def test_reset_of_a_missing_ledger_creates_nothing(tmp_path, capsys):
    path = tmp_path / "none.db"
    assert cli.main(["--reset-ledger", "--ledger-path", str(path)]) == 0
    assert not path.exists()


def test_a_file_that_is_not_a_ledger_is_reported_and_untouched(tmp_path, launched, capsys):
    path = tmp_path / "notes.txt"
    path.write_text("my diary, not a database " * 50)
    before = path.read_bytes()
    assert cli.main(["--ledger-path", str(path)]) == 1
    said = capsys.readouterr().err
    assert "notes.txt" in said and "--ledger-path" in said
    assert path.read_bytes() == before
    assert not launched


def test_checkpoint_keeps_a_broken_seal(tmp_path):
    host = cli.LocalHost(tmp_path / "l.db", seed=1)
    engine = host.new_session()
    engine.submit(CrackSealCommand())
    engine.save()
    assert not host.resume_session().view().seal_intact


def test_a_read_only_ledger_fails_the_save_and_keeps_the_run(tmp_path):
    path = tmp_path / "l.db"
    engine = cli.LocalHost(path, seed=1).new_session()
    path.chmod(stat.S_IREAD)
    try:
        with pytest.raises(GameHostError, match="l.db"):
            engine.save()
        assert engine.submit(CrackSealCommand()).ok
    finally:
        path.chmod(stat.S_IREAD | stat.S_IWRITE)


def test_ctrl_c_at_the_reset_prompt_changes_nothing(tmp_path, monkeypatch):
    path = tmp_path / "ledger.db"
    host = saved_ledger(path)

    def interrupted(prompt):
        raise KeyboardInterrupt

    monkeypatch.setattr("builtins.input", interrupted)
    assert cli.main(["--reset-ledger", "--ledger-path", str(path)]) == 1
    assert host.title().has_checkpoint
