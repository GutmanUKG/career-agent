"""Настройки приложения: единственное место, где читается окружение.

Класс Settings перечисляет все настройки с типами и значениями по умолчанию.
Функция load_settings читает их из переменных окружения и файла .env,
проверяет и возвращает готовый объект. Её вызывает cli.py при запуске команды,
дальше код получает настройки объектом и в окружение сам не заглядывает.
"""

# pydantic: внешняя библиотека, проверяет данные по аннотациям класса.
#   Field             правила для поля: значение по умолчанию, диапазон, образец
#   SecretStr         строка, которая при печати показывает звёздочки
#   ValidationError   исключение «данные не прошли проверку»
#   field_validator   декоратор: своя проверка для одного поля
# pydantic_settings: внешняя библиотека, дополнение к pydantic.
#   BaseSettings        класс-основа: берёт значения полей из окружения и .env
#   SettingsConfigDict  настройки самого чтения: префикс, файл, строгость
from pydantic import Field, SecretStr, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_PREFIX = "CAREER_AGENT_"
# Заглушка из .env.example: с ней пароль считается незаданным.
PASSWORD_PLACEHOLDER = "change-me"


class ConfigError(Exception):
    """Настройки заданы неверно. Текст можно показывать пользователю."""


# Все настройки приложения. Наследник BaseSettings: при создании объекта Pydantic
# сам ищет значение каждого поля в окружении и в .env, переводит строку в тип
# из аннотации и проверяет правила. Если значения нет нигде, берёт значение по умолчанию.
class Settings(BaseSettings):
    """Все настройки. Поле db_port берётся из переменной CAREER_AGENT_DB_PORT и так далее."""

    # Правила для всего класса. Имя model_config выбрал Pydantic, менять его нельзя.
    model_config = SettingsConfigDict(
        # С чего начинаются имена переменных: поле db_port читается из CAREER_AGENT_DB_PORT.
        env_prefix=ENV_PREFIX,
        # Ещё читать файл .env из текущей папки. Переменная окружения важнее строки файла.
        env_file=".env",
        env_file_encoding="utf-8",
        # Строка в .env, которой нет среди полей, это ошибка: вдруг опечатка.
        extra="forbid",
        # После создания менять поля нельзя.
        frozen=True,
        # Не показывать полученные значения в тексте ошибок: там может оказаться пароль.
        hide_input_in_errors=True,
    )

    # База данных. Поле с «= значение» необязательное: если переменной нет,
    # возьмётся это значение. У пароля значения нет, поэтому он обязателен.
    # Field(default=5442, ge=1, le=65535): по умолчанию 5442, не меньше 1, не больше 65535.
    db_host: str = "127.0.0.1"
    db_port: int = Field(default=5442, ge=1, le=65535)
    db_name: str = "career_agent"
    db_user: str = "career"
    db_password: SecretStr

    # Ollama и имена моделей. pattern: адрес обязан начинаться с http:// или https://.
    # r"..." это сырая строка: обратная косая черта в ней не меняет смысл соседних знаков.
    # В образце ^ значит «начало строки», s? значит «буква s есть или её нет».
    ollama_url: str = Field(default="http://127.0.0.1:11434", pattern=r"^https?://")
    chat_model: str = "qwen3.5:4b"
    embedding_model: str = "embeddinggemma"

    # Pydantic вызовет этот метод, когда проверяет поле db_password.
    # Декораторы применяются снизу вверх: @classmethod делает метод методом класса,
    # первым параметром он получает сам класс Settings (cls), а не объект:
    # объекта в момент проверки ещё нет.
    @field_validator("db_password")
    @classmethod
    def reject_placeholder(cls, value: SecretStr) -> SecretStr:
        """Отказать пустому паролю и заглушке. Хороший пароль вернуть без изменений."""
        if value.get_secret_value() in ("", PASSWORD_PLACEHOLDER):
            raise ValueError("замените заглушку на настоящий пароль")
        return value


def load_settings() -> Settings:
    """Прочитать и проверить настройки.

    Ничего не получает: значения берёт из переменных окружения и файла .env.
    Возвращает объект Settings. Если что-то не так, бросает ConfigError
    с текстом для человека, в котором нет самих значений. Пример текста:
    «Проверьте файл .env:» и ниже «  CAREER_AGENT_DB_PORT: Input should be a valid integer...».
    """
    try:
        return Settings()
    except ValidationError as error:
        # error.errors() это список словарей, по одному на проблему: loc где, msg что не так.
        # include_input=False и include_url=False: без значений и без ссылок на сайт Pydantic.
        # Внутри join выражение-генератор: по строке на проблему, join склеивает их через перенос.
        problems = "\n".join(
            f"  {_variable_name(item['loc'])}: {item['msg']}"
            for item in error.errors(include_input=False, include_url=False)
        )
    # Сюда попадаем только после ошибки: при успехе функция уже вернула результат.
    # raise стоит вне except намеренно: так Python не прикрепит к нашей ошибке исходную.
    raise ConfigError(f"Проверьте файл .env:\n{problems}")


# Подчёркивание в начале имени: функция только для этого файла.
# tuple[int | str, ...] это кортеж любой длины из чисел и строк.
def _variable_name(location: tuple[int | str, ...]) -> str:
    """Имя поля → имя переменной окружения, которую нужно исправить.

    ("db_port",) → "CAREER_AGENT_DB_PORT".
    """
    # Части места ошибки склеиваем через «_». str нужен, потому что часть бывает числом.
    # upper() переводит всё в большие буквы.
    name = "_".join(str(part) for part in location).upper()
    # Для лишней строки .env Pydantic присылает имя сразу с префиксом, второй раз не добавляем.
    return name if name.startswith(ENV_PREFIX) else f"{ENV_PREFIX}{name}"
