import pytest
from pydantic import ValidationError

from app.cli import init_env
from app.config import ROOT, Settings


def test_short_jwt_secret_is_rejected(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "short")
    with pytest.raises(ValidationError, match="at least 32"):
        Settings()


def test_init_env_creates_working_settings_once(tmp_path, monkeypatch, capsys):
    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    (tmp_path / ".env.example").write_text(example, encoding="utf-8")
    init_env(tmp_path)

    for name in ("DATABASE_URL", "JWT_SECRET", "DEMO_PASSWORD"):
        monkeypatch.delenv(name, raising=False)
    settings = Settings(_env_file=tmp_path / ".env")
    created = (tmp_path / ".env").read_text(encoding="utf-8")
    password = settings.database_url.split(":")[2].split("@")[0]
    assert len(password) == 32
    assert f"POSTGRES_PASSWORD={password}" in created
    assert settings.demo_password.get_secret_value() not in capsys.readouterr().out

    with pytest.raises(SystemExit, match="already exists"):
        init_env(tmp_path)
    assert (tmp_path / ".env").read_text(encoding="utf-8") == created
