"""`risco product distributors-report`: sem as publicações de teste, para com aviso."""

from pathlib import Path

from typer.testing import CliRunner

from risco_energia_ce import cli


def test_distributors_report_needs_the_publications(tmp_path: Path) -> None:
    out = CliRunner().invoke(
        cli.app, ["product", "distributors-report", "--publicacoes", str(tmp_path)]
    )
    assert out.exit_code != 0 and "ce.json" in out.output
