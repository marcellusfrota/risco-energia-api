"""`risco product compare`: sai com 0 sem diferença e com 1 se houver."""

import json
from pathlib import Path
from typing import Any

from typer.testing import CliRunner

from risco_energia_ce import cli


def _write(path: Path, doc: dict[str, Any]) -> Path:
    path.write_text(json.dumps(doc), encoding="utf-8")
    return path


def test_compare_exits_by_whether_anything_changed(tmp_path: Path) -> None:
    before = {"versao_esquema": 2, "dados": {"distribuidoras": [{"codigo": "x"}], "n": 1}}
    after = {"versao_esquema": 3, "dados": {"distribuidoras": [{"codigo": "x", "pagina": {}}]}}
    a = _write(tmp_path / "a.json", before)
    same = _write(tmp_path / "b.json", after | {"dados": after["dados"] | {"n": 1}})
    other = _write(tmp_path / "c.json", after | {"dados": after["dados"] | {"n": 2}})
    runner = CliRunner()
    out = runner.invoke(cli.app, ["product", "compare", "--antes", str(a), "--depois", str(same)])
    assert out.exit_code == 0 and "sem diferenças" in out.output
    out = runner.invoke(cli.app, ["product", "compare", "--antes", str(a), "--depois", str(other)])
    assert out.exit_code == 1 and "$.dados.n" in out.output
