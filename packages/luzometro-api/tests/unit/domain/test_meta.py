from luzometro_api.domain.meta import NOTICE, notice_for


def test_one_distributor_keeps_the_v1_text() -> None:
    assert notice_for(1) == NOTICE
    assert "sem relação com a distribuidora nem com a ANEEL" in NOTICE


def test_several_distributors_in_the_plural() -> None:
    text = notice_for(7)

    assert text.startswith("São estimativas de um projeto independente de pesquisa")
    assert "sem relação com as distribuidoras nem com a ANEEL" in text
    assert text.endswith("use os canais de atendimento da sua distribuidora.")
