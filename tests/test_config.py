"""Тесты настроек: значения по умолчанию, секреты, опечатки.

Тесты задают переменные окружения через monkeypatch или пишут временный .env
и вызывают load_settings.
Настоящий .env разработчика тестам не виден: об этом заботится фикстура
isolated_environment. SECRET это пароль для тестов: по нему проверяем,
что значение не попало в печать и в текст ошибок.
"""

# Path: путь к файлу из стандартной библиотеки. Нужен как тип фикстуры tmp_path.
from pathlib import Path

# pytest: внешняя библиотека из группы dev. Отсюда фикстуры, parametrize и raises.

import pytest

# То, что проверяем.
from career_agent.config import ConfigError, load_settings

SECRET = "correct-horse-battery"

# @pytest.fixture: функция-заготовка, pytest вызывает её сам перед тестом.
# autouse=True: применить ко всем тестам этого файла, даже если они её не просили.
# tmp_path и monkeypatch это готовые фикстуры pytest: временная папка и временные подмены.

@pytest.fixture(autouse=True)
def isolated_environment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Тесты не должны видеть настоящий .env разработчика.

    Ничего не возвращает, только готовит обстановку. После теста monkeypatch
    вернёт прежнюю текущую папку и прежние переменные сам.
    """
    # Перейти в пустую папку: там файла .env нет.
    monkeypatch.chdir(tmp_path)
    # Убрать переменную. raising=False: не ругаться, если её и не было.
    monkeypatch.delenv("CAREER_AGENT_DB_PASSWORD", raising=False)
def test_defaults_are_applied(monkeypatch: pytest.MonkeyPatch) -> None:
    """Задан только пароль: остальное берётся из значений по умолчанию."""
    # setenv задаёт переменную окружения только на время этого теста.
    monkeypatch.setenv("CAREER_AGENT_DB_PASSWORD", SECRET)

    settings = load_settings()

    assert settings.db_port == 5442
    assert settings.chat_model == "qwen3.5:4b"

def test_password_is_hidden_when_printed(monkeypatch: pytest.MonkeyPatch) -> None:
    """При печати настроек пароля не видно, но получить его явно можно."""
    monkeypatch.setenv("CAREER_AGENT_DB_PASSWORD", SECRET)

    settings = load_settings()
    # repr(x) это текст, который вы увидели бы при печати объекта в журнал.
    assert SECRET not in repr(settings)
    assert settings.db_password.get_secret_value() == SECRET
# Тест выполнится дважды: value сначала пустая строка, потом "change-me".
@pytest.mark.parametrize("value", ["", "change-me"])
def test_placeholder_password_is_rejected(value: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Пустой пароль и заглушка из .env.example не принимаются."""
    monkeypatch.setenv("CAREER_AGENT_DB_PASSWORD", value)
    # Код внутри with обязан бросить ConfigError, а текст ошибки содержать имя переменной.
    with pytest.raises(ConfigError, match= "CAREER_AGENT_DB_PASSWORD"):
        load_settings()

def test_typo_in_env_file_is_reported_without_secrets(tmp_path: Path) -> None:
    """Опечатка DB_PROT названа в ошибке, а пароль в текст ошибки не попал."""

    (tmp_path / ".env").write_text(
         f"CAREER_AGENT_DB_PASSWORD={SECRET}\nCAREER_AGENT_DB_PROT=5442\n", encoding="utf-8"
    )
    with pytest.raises(ConfigError) as error:
        load_settings()
    assert "CAREER_AGENT_DB_PROT" in str(error.value)
    assert SECRET not in str(error.value)