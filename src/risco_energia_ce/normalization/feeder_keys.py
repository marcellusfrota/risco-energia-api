"""Chave do alimentador por distribuidora.

No leiaute até 2025, a Elektro publica em `DscAlimentadorSubestacao` só o número do
alimentador dentro da subestação ('22'); a subestação vem em `DscSubestacaoDistribuicao`
('IGU02'). Sozinho, o número dá de 54 a 247 alimentadores por ano; com a subestação, de 795 a
952, perto dos 851 códigos de 2026, que já vêm completos ('BJP01_AL005'). Por isso a chave
segue o formato de 2026: 615 das 952 chaves de 2025 aparecem em 2026. Em 2024, 29.218 linhas
vieram com as colunas trocadas (subestação '05', alimentador 'GUP01'); a troca é desfeita.
Medido em 2026-12-15 no retrato de 14/12. O formato ainda precisa bater com a BDGD.
"""

from dataclasses import replace

from risco_energia_ce.normalization.schema_map import InterruptionSchema

FEEDER_ONLY = "alimentador"
SUBSTATION_FEEDER = "subestacao_alimentador"
FEEDER_KEYS = (FEEDER_ONLY, SUBSTATION_FEEDER)

# O leiaute de 2026 traz o código do alimentador completo em CodAlimentador.
_FULL_CODE_FROM = 2026
_SUB = 'trim("DscSubestacaoDistribuicao")'
_FEEDER = 'trim("DscAlimentadorSubestacao")'
_SUBSTATION_FEEDER_SQL = (
    f"CASE WHEN regexp_matches({_SUB}, '^[0-9]+$') AND NOT regexp_matches({_FEEDER}, '^[0-9]+$') "
    f"THEN {_FEEDER} || '_AL' || lpad({_SUB}, 3, '0') "
    f"WHEN regexp_matches({_FEEDER}, '^[0-9]+$') "
    f"THEN {_SUB} || '_AL' || lpad({_FEEDER}, 3, '0') "
    f"ELSE {_SUB} || '_' || {_FEEDER} END"
)


def schema_with_feeder_key(schema: InterruptionSchema, feeder_key: str) -> InterruptionSchema:
    """O esquema do ano com a chave de alimentador da distribuidora."""
    if feeder_key not in FEEDER_KEYS:
        raise ValueError(f"Chave de alimentador desconhecida: {feeder_key!r}")
    if feeder_key == FEEDER_ONLY or schema.year >= _FULL_CODE_FROM:
        return schema
    return replace(schema, feeder_sql=_SUBSTATION_FEEDER_SQL)
