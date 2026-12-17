import pytest

from career_agent import __version__
from career_agent.cli import main


def test_version_command_prints_version(capsys: pytest.CaptureFixture[str]) -> None:
    exit_code = main(["version"])

    assert exit_code == 0
    assert capsys.readouterr().out == f"career-agent {__version__}\n"


def test_unknown_command_is_rejected(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as error:
        main(["fly-to-the-moon"])

    assert error.value.code == 2
    assert "fly-to-the-moon" in capsys.readouterr().err
