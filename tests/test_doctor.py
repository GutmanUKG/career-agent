"""Тесты диагностики. Настоящие Ollama и база не нужны.

Проверка Ollama получает HTTP-клиент с подменённым транспортом: запрос попадает
не в сеть, а в нашу функцию, которая отвечает так, как ответила бы Ollama.
Проверка базы обращается к порту 1, где никто не слушает, и получает настоящий отказ.
"""

# asyncio: стандартная библиотека. asyncio.run запускает асинхронные проверки
# из обычных тестов.
import asyncio

# httpx: внешняя библиотека. MockTransport подменяет сеть, Request и Response
# это запрос и ответ, ConnectError ошибка «нет соединения».
import httpx

# pytest: внешняя библиотека из группы dev, здесь нужен декоратор фикстуры.
import pytest

# SecretStr: строка-секрет из Pydantic, в ней передаём пароль в Settings.
from pydantic import SecretStr

# То, что проверяем.
from career_agent.config import Settings
from career_agent.doctor import (
    CheckResult,
    Status,
    check_database,
    check_ollama,
    format_report,
    has_failures,
)


@pytest.fixture
def settings() -> Settings:
    """Настройки для тестов. На порту 1 никто не слушает: база будет недоступна."""
    # Значения, переданные при создании, важнее окружения и файла .env.
    return Settings(db_password=SecretStr("test-only"), db_port=1)


# *models собирает все аргументы в кортеж: ollama_with("a", "b") даст models == ("a", "b").
def ollama_with(*models: str) -> httpx.MockTransport:
    """Ненастоящая Ollama, в которой скачаны перечисленные модели.

    Получает имена моделей. Возвращает транспорт для httpx.AsyncClient:
    на /api/version он отвечает версией, на любой другой адрес списком моделей.
    """

    # Функция внутри функции видит переменные внешней, здесь models.
    # handle «запомнила» models и пользуется ими, когда её вызовет httpx.
    def handle(request: httpx.Request) -> httpx.Response:
        """Получить запрос, вернуть заготовленный ответ, как его вернула бы Ollama."""
        if request.url.path == "/api/version":
            return httpx.Response(200, json={"version": "0.40.16"})
        return httpx.Response(200, json={"models": [{"name": name} for name in models]})

    return httpx.MockTransport(handle)


def run_ollama_check(settings: Settings, transport: httpx.MockTransport) -> list[CheckResult]:
    """Выполнить check_ollama с подменённой сетью и вернуть её результаты."""

    # Тест это обычная функция, await в нём запрещён. Поэтому заворачиваем ожидание
    # в маленькую async-функцию и запускаем её через asyncio.run.
    async def run() -> list[CheckResult]:
        # transport=transport: клиент отправит запросы в нашу функцию, а не в сеть.
        async with httpx.AsyncClient(transport=transport, base_url="http://ollama") as client:
            return await check_ollama(settings, client)

    return asyncio.run(run())


def test_all_models_installed(settings: Settings) -> None:
    """Обе модели на месте: сбоев нет."""
    results = run_ollama_check(settings, ollama_with("qwen3.5:4b", "embeddinggemma:latest"))

    assert not has_failures(results)


def test_missing_model_comes_with_a_command(settings: Settings) -> None:
    """Одной модели нет: сбой ровно один, и в нём готовая команда для скачивания."""
    results = run_ollama_check(settings, ollama_with("qwen3.5:4b"))

    # Список только из сбоев: цикл в одну строку с условием.
    failed = [result for result in results if result.status is Status.FAILED]
    assert [result.hint for result in failed] == ["Выполните: ollama pull embeddinggemma"]


def test_unreachable_ollama_is_a_result_not_an_exception(settings: Settings) -> None:
    """Ollama не отвечает: функция возвращает описание сбоя и не падает."""

    def refuse(request: httpx.Request) -> httpx.Response:
        """Вместо ответа изобразить отказ в соединении."""
        # Ту же ошибку httpx бросает, когда Ollama не запущена.
        raise httpx.ConnectError("refused", request=request)

    results = run_ollama_check(settings, httpx.MockTransport(refuse))

    assert len(results) == 1
    assert "ConnectError" in results[0].message


def test_unreachable_database_is_a_result_not_an_exception(settings: Settings) -> None:
    """База не отвечает: тоже описание сбоя, с подсказкой про Docker."""
    results = asyncio.run(check_database(settings))

    assert has_failures(results)
    assert "docker compose up" in results[0].hint


def test_report_shows_hint_under_failed_check() -> None:
    """Подсказка печатается отдельной строкой под сбоем."""
    report = format_report([CheckResult("База", Status.FAILED, "молчит", "Запустите её")])

    assert report == "[ сбой ] База: молчит\n         → Запустите её"
