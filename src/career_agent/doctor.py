"""Диагностика окружения: что готово к работе, а что нет.

Каждая проверка обращается к одной части окружения (Python, Ollama, база)
и возвращает результат как данные, объекты CheckResult. Сама она ничего
не печатает и при сбое не падает. Команда doctor в cli.py вызывает run_checks,
печатает format_report и выбирает код завершения по has_failures.
"""

# Из стандартной библиотеки Python:
#   platform       версия Python строкой: platform.python_version() даёт "3.12.15"
#   sys            sys.version_info: та же версия числами, её удобно сравнивать
#   Iterable       тип «то, что можно перебрать в цикле for»: список, кортеж
#   dataclass      декоратор: класс для данных, __init__ напишется сам
#   StrEnum        закрытый список строковых значений

import platform
import sys
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum

# Внешние библиотеки из dependencies в pyproject.toml:
#   asyncpg  подключение к PostgreSQL и запросы к ней
#   httpx    HTTP-запросы, здесь к Ollama

import asyncpg
import httpx

from career_agent.config import Settings

# Версия Python, на которой проект проверен. Кортеж удобно сравнивать с sys.version_info

SUPPORTED_PYTHON = (3, 12)
# Сколько секунд ждать ответа Ollama и базы, прежде чем признать сбой.
TIMEOUT_SECONDS = 5.0

# Перечисление: у Status ровно два варианта, Status.OK и Status.FAILED.
# Наследник StrEnum, поэтому каждый вариант ещё и строка: Status.OK == "ok".

class Status(StrEnum):
    """Чем закончилась проверка. Других вариантов нет."""
    OK = "ok"
    FAILED = "failed"
# Итог одной проверки. dataclass сам напишет __init__ по списку полей.
# frozen: после создания менять нельзя. slots: поля хранятся компактнее,
# и завести атрибут, которого нет в описании, нельзя.
@dataclass(frozen=True, slots=True)
class CheckResult:
    """Итог одной проверки: что проверяли, чем кончилось, подробность и совет."""
    name: str
    status : Status
    message: str
     # Совет, что сделать. У успешной проверки его нет, поэтому есть значение по умолчанию.
    hint: str = "" 

def check_python() -> CheckResult:
    """Проверить версию Python, на которой запущена программа.

    Ничего не получает. Возвращает один результат.
    Пример: на Python 3.12.15 вернёт CheckResult("Python", Status.OK, "3.12.15").
    """
    # Версия строкой для отчёта, например "3.12.15".
    current = platform.python_version()

    if(sys.version_info[:2] == SUPPORTED_PYTHON):
        return CheckResult('Python', Status.OK, current)
    return CheckResult(
        "Python",
        Status.FAILED,
        f"{current}, нужен 3.12",
        "Запускайте через uv run из папки project",
    )

# async def: внутри есть ожидание сети. Вызов такой функции только создаёт корутину,
# выполнить её можно через await внутри другой async-функции.

async def check_ollama(settings: Settings, client: httpx.AsyncClient) -> list[CheckResult]:
    """Проверить сервер Ollama и наличие обеих моделей.

    Получает настройки (из них имена моделей) и готовый HTTP-клиент с адресом Ollama.
    Клиент приходит снаружи, чтобы тест мог подставить ненастоящую сеть.
    Возвращает три результата: сервер и две модели. Если сервер не ответил, один.
    """
    try:
        # Цепочка слева направо: дождаться ответа, проверить статус, разобрать JSON, взять поле.
        version = (await client.get('/api/version')).raise_for_status().json()['version']
        # /api/tags отвечает списком скачанных моделей: {"models": [{"name": ...}, ...]}.
        models = (await client.get("/api/tags")).raise_for_status().json()["models"]
        # httpx.HTTPError: общий предок ошибок httpx, от «нет соединения» до ответа 500.
    except httpx.HTTPError as error:
        # Сбой это ожидаемый исход:
        return[
            CheckResult(
                "Ollama",
                Status.FAILED,
                f"нет ответа от {settings.ollama_url} ({type(error).__name__})",
                "Запустите Ollama из меню «Пуск» или командой: ollama serve",
            )
        ]
        # Множество имён скачанных моделей: цикл в одну строку в фигурных скобках.
        # Получится {"qwen3.5:4b", "embeddinggemma:latest"}.
    installed = {
        model['name'] for model in models
    }
    return [
        CheckResult('Ollama', Status.OK, f"version {version}"),
        _check_model("Модель для текста", settings.chat_model, installed),
        _check_model("Модель для вектора", settings.embedding_model, installed)
    ]

def _check_model(name: str, model: str, installed: set[str]) -> CheckResult:
    """Скачана ли модель. name это подпись в отчёте, model имя модели.

    installed: множество полных имён, которые прислала Ollama.
    Пример: _check_model("Модель для текста", "nope:1b", {"qwen3.5:4b"})
    вернёт сбой с советом «Выполните: ollama pull nope:1b».
    """
    # Ollama хранит полное имя: embeddinggemma у неё записана как embeddinggemma:latest.

    full_name = model if ":" in model else f"{model}:latest"
    if full_name in installed:
        return CheckResult(name, Status.OK, full_name)
    return CheckResult(
        name, Status.FAILED, f"{full_name} не скачана", f"Выполните: ollama pull {model}"
    )

async def check_database(settings: Settings) -> list[CheckResult] :
    """Проверить подключение к PostgreSQL и расширение pgvector."""
    address = f"{settings.db_host} : {settings.db_port}"
    try:
        connection = await asyncpg.connect(
            host = settings.db_host,
            port= settings.db_port,
            user = settings.db_user,
            password= settings.db_password.get_secret_value(),
            database=settings.db_name,
            timeout=TIMEOUT_SECONDS
        )
         # OSError: ошибка сети, до базы не дошли. Сюда же относится истёкшее время ожидания
    except OSError:
        return[
            CheckResult(
                "PostgreSQL",
                Status.FAILED,
                f"нет ответа от {address}",
                "Запустите Docker Desktop, затем: docker compose up -d --wait",
            )
        ]
      # Частная ошибка базы стоит раньше общей: неверный пароль это тоже PostgresError.
    except asyncpg.InvalidPasswordError:
        return[
            CheckResult(
                "PostgreSQL",
                Status.FAILED,
                "пароль не подошёл",
                ""
            )
        ]
    #Любой другой отказ
    except asyncpg.PostgresError as error:
        return [CheckResult("PostgreSQL", Status.FAILED, str(error))]
    # Соединение открыто.
    try:
        # fetchval выполняет запрос и возвращает одно значение: первую ячейку первой строки.
        version = await connection.fetchval("SHOW server_version")
        # Если строк нет, придёт None: расширение не подключено.
        vector = await connection.fetchval(
            "SELECT extversion FROM pg_extension WHERE extname = 'vector'"
        )
    finally:
        await connection.close()

    results = [CheckResult("PostgreSQL", Status.OK, f"Версия {version}, {address}")]

    if(vector):
        results.append(CheckResult("pgvector", Status.OK, f"Версия {vector}"))
    else:
        results.append(
            CheckResult(
                'pgvector',
                Status.FAILED,
                "расширение не подключено",
                "Выполните в базе: CREATE EXTENSION vector",
            )
        )
    return results

async def run_checks(settings: Settings) -> list[CheckResult]:
    """Выполнить все проверки по очереди и собрать результаты в один список."""
    results = [check_python()]

    async with httpx.AsyncClient(base_url=settings.ollama_url, timeout=TIMEOUT_SECONDS) as client:
        # += добавляет в конец списка элементы другого списка.
        results += await check_ollama(settings, client)
    results += await check_database(settings)
    return results

def has_failures(results: Iterable[CheckResult]) -> bool:
    """Есть ли среди результатов хотя бы один сбой.

    Получает результаты проверок. Возвращает True, если хотя бы у одного
    статус FAILED. Пример: для результатов «ok, сбой, ok» вернёт True.
    """
    # Внутри any выражение-генератор: для каждого результата True или False.
    # any вернёт True на первом же True. is: сравнение с вариантом перечисления.
    return any(result.status is Status.FAILED for result in results)

def format_report(results: Iterable[CheckResult]) -> str:
   
    """Превратить результаты в текст: строка на проверку и подсказка под сбоем."""
    lines = []
    for result in results:
        mark = "[  ok  ]" if result.status is Status.OK else "[ сбой ]"
        lines.append(f"{mark} {result.name}: {result.message}")
        # Пустая строка считается ложью: подсказку печатаем, только если она есть.
        if result.hint:
            lines.append(f"         → {result.hint}")
    # Склеить строки через перенос: на выходе один текст.
    return "\n".join(lines)
    

