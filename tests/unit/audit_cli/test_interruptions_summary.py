import json
from pathlib import Path

from risco_energia_ce.audit_cli.interruptions import state_summary, summary_row


def _payload(total: int) -> dict[str, object]:
    return {
        "trechos_total": total,
        "publicacao": {"ultimo_mes_com_volume": 10, "atraso_dias": 44},
        "causas": {"sem_grupo": {"manutencao": 3, "vazio": 1}},
        "quase_duplicados": {"2026-01": {"excesso": 5}, "2026-02": {"excesso": 2}},
        "por_ano": {"2025": {"codigo_repetido": 1}, "2026": {"codigo_repetido": 0}},
    }


def test_summary_row_adds_up_the_counts() -> None:
    assert summary_row(_payload(100)) == {
        "trechos_total": 100,
        "ultimo_mes_com_volume": 10,
        "atraso_dias": 44,
        "causas_sem_grupo": 4,
        "quase_duplicados": 7,
        "codigo_repetido": 1,
    }


def test_state_summary_keeps_every_distributor_on_disk(tmp_path: Path) -> None:
    a = tmp_path / "a.json"
    b = tmp_path / "b.json"
    a.write_text(json.dumps(_payload(10)), encoding="utf-8")
    b.write_text(json.dumps(_payload(20)), encoding="utf-8")
    missing = tmp_path / "c.json"

    summary = state_summary([("a", a), ("b", b), ("c", missing)])

    assert list(summary) == ["a", "b"]
    assert summary["b"]["trechos_total"] == 20
