"""Команды терминала."""

import argparse
from collections.abc import Sequence

from career_agent import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="career-agent", description="Локальный AI-агент")
    commands = parser.add_subparsers(dest="command", required=True, metavar="КОМАНДА")
    commands.add_parser("version", help="показать версию")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Выполнить команду и вернуть код завершения процесса."""
    args = build_parser().parse_args(argv)
    match args.command:
        case "version":
            print(f"career-agent {__version__}")
            return 0
        case unknown:
            raise AssertionError(f"Комманда без обработчика: {unknown}")
