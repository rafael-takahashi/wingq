import stat

from wingq.config import Paths, run_setup

# paths


def test_keys_live_in_the_user_config_dir(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert Paths.default().env_file == tmp_path / "wingq" / ".env"


def test_vocabulary_lives_in_the_user_data_dir(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    assert Paths.default().data == tmp_path / "wingq"


def test_checkpoints_live_in_the_user_cache_dir(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    assert Paths.default().cache == tmp_path / "wingq"


# setup


def answering(**answers):
    """A fake prompt: answers by key, recording whether a value was already saved."""
    asked = {}

    def ask(key, has_current):
        asked[key] = has_current
        return answers.get(key, "")

    ask.asked = asked
    return ask


def test_setup_saves_both_keys(tmp_path):
    env = tmp_path / "wingq" / ".env"
    run_setup(env, answering(LINGQ_API_KEY="lq", GEMINI_API_KEY="gm"))
    assert env.read_text() == "LINGQ_API_KEY=lq\nGEMINI_API_KEY=gm\n"


def test_setup_blank_answer_keeps_the_saved_key(tmp_path):
    env = tmp_path / ".env"
    env.write_text("LINGQ_API_KEY=old\nGEMINI_API_KEY=gm\n")
    ask = answering(GEMINI_API_KEY="new")
    run_setup(env, ask)
    assert env.read_text() == "LINGQ_API_KEY=old\nGEMINI_API_KEY=new\n"
    assert ask.asked == {"LINGQ_API_KEY": True, "GEMINI_API_KEY": True}


def test_setup_keeps_other_settings_in_the_file(tmp_path):
    env = tmp_path / ".env"
    env.write_text("# my notes\nGEMINI_MODEL=gemini-3.7-flash\n")
    run_setup(env, answering(LINGQ_API_KEY="lq", GEMINI_API_KEY="gm"))
    assert env.read_text() == "# my notes\nGEMINI_MODEL=gemini-3.7-flash\nLINGQ_API_KEY=lq\nGEMINI_API_KEY=gm\n"


def test_setup_file_is_readable_only_by_the_user(tmp_path):
    env = tmp_path / ".env"
    run_setup(env, answering(LINGQ_API_KEY="lq", GEMINI_API_KEY="gm"))
    assert stat.S_IMODE(env.stat().st_mode) == 0o600
