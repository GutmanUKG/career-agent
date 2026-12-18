"""Команды терминала."""
# argparse: модуль стандартной библиотеки. Разбирает слова из терминала,
# проверяет их и сам печатает справку и сообщения об ошибках.
import argparse
# asyncio: модуль стандартной библиотеки для асинхронного кода.
# Отсюда asyncio.run: выполнить асинхронную run_checks из обычной функции
import asyncio
# io: модуль стандартной библиотеки о потоках ввода и вывода. Нужен класс
# io.TextIOWrapper: таким объектом устроен настоящий поток вывода
import io
# sys: модуль стандартной библиотеки, связь с системой.
# Отсюда потоки sys.stdout (обычный вывод) и sys.stderr (поток ошибок).
import sys
from collections.abc import Sequence

from career_agent import __version__
# Настройки: load_settings читает их, ConfigError бросает, если они неверны.
from career_agent.config import ConfigError, load_settings

#Проверки окружения, итог «есть ли сбои» и отчёт текстом.
from career_agent.doctor import format_report, has_failures, run_checks

# Коды завершения: успех, 
# что-то сломано, программу неправильно настроили или вызвали.

EXIT_OK = 0
EXIT_FAILED = 1
EXIT_USAGE = 2
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="career-agent", description="Локальный AI-агент")
    commands = parser.add_subparsers(dest="command", required=True, metavar="КОМАНДА")
    commands.add_parser("version", help="показать версию")
    commands.add_parser("doctor", help="проверить окружение")
    return parser

def use_utf8_output() -> None:
    """Переключить обычный вывод и поток ошибок на кодировку UTF-8."""
    for stream in (sys.stdout, sys.stderr):
        if isinstance(stream, io.TextIOWrapper):
            stream.reconfigure(encoding="utf-8")

def run_doctor() -> int:
    """Выполнить все проверки, напечатать отчёт, вернуть код завершения."""
    results = asyncio.run(run_checks(load_settings()))
    print(format_report(results))
    return EXIT_FAILED if has_failures(results) else EXIT_OK


def main(argv: Sequence[str] | None = None) -> int:
    """Выполнить команду и вернуть код завершения процесса."""
    use_utf8_output()
    args = build_parser().parse_args(argv)
    try:
        match args.command:
            case "version":
                print(f"career-agent {__version__}")
                return EXIT_OK
            case "doctor":
                return run_doctor()
            case unknown:
                raise AssertionError(f"Команда без обработчика: {unknown}")
    except ConfigError as error:
        print(error, file = sys.stderr)
        return EXIT_USAGE
