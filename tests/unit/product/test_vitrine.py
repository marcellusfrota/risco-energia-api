"""Vitrine da aba Produtos (D-037): leitura, validação, contagens e cópia das fotos."""

import json
from pathlib import Path

import pytest

from risco_energia_ce.product.vitrine import EMPTY_VITRINE, Vitrine, copy_photos, load_vitrine

FORM = "https://docs.google.com/forms/d/e/x/viewform"
PHOTOS = ("foto1.webp", "foto2.webp", "foto3.webp")


def _item(n: int, **changes: object) -> dict[str, object]:
    item: dict[str, object] = {
        "titulo": f"Produto {n}",
        "fornecedor": "Loja",
        "link": f"https://loja.invalid/p/{n}",
        "foto": f"foto{n}.webp",
    }
    item.update(changes)
    return item


def _write(folder: Path, items: object, form: object = FORM) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    for name in PHOTOS:
        (folder / name).write_bytes(b"RIFF0000WEBP")
    path = folder / "vitrine.json"
    path.write_text(
        json.dumps({"formulario_anunciantes": form, "produtos": items}), encoding="utf-8"
    )
    return path


def _counts_add_up(v: Vitrine) -> None:
    assert v.read == len(v.products) + sum(v.dropped.values())


def test_valid_vitrine_keeps_order_and_local_photos(tmp_path: Path) -> None:
    v = load_vitrine(_write(tmp_path / "vitrine", [_item(2), _item(1)]))
    assert [p.title for p in v.products] == ["Produto 2", "Produto 1"]
    assert v.form_url == FORM and v.warnings == () and v.dropped == {}
    _counts_add_up(v)
    assert v.page_data() == {
        "produtos": [
            {
                "titulo": "Produto 2",
                "fornecedor": "Loja",
                "link": "https://loja.invalid/p/2",
                "foto": "vitrine/foto2.webp",
            },
            {
                "titulo": "Produto 1",
                "fornecedor": "Loja",
                "link": "https://loja.invalid/p/1",
                "foto": "vitrine/foto1.webp",
            },
        ],
        "formulario": FORM,
    }


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"titulo": "  "}, "título vazio ou longo demais"),
        ({"titulo": "x" * 121}, "título vazio ou longo demais"),
        ({"fornecedor": ""}, "loja vazia ou longa demais"),
        ({"fornecedor": "y" * 31}, "loja vazia ou longa demais"),
        ({"link": "http://loja.invalid/p/1"}, "link sem https://"),
        ({"link": "https://loja.invalid/p 1"}, "link sem https://"),
        ({"foto": "../foto1.webp"}, "nome de foto inválido"),
        ({"foto": "a/foto1.webp"}, "nome de foto inválido"),
        ({"foto": "foto1.gif"}, "nome de foto inválido"),
        ({"foto": "falta.webp"}, "foto não encontrada"),
    ],
)
def test_each_problem_drops_only_that_product(
    tmp_path: Path, changes: dict[str, object], reason: str
) -> None:
    v = load_vitrine(_write(tmp_path / "vitrine", [_item(1, **changes), _item(2)]))
    assert [p.title for p in v.products] == ["Produto 2"]
    assert v.dropped == {reason: 1}
    assert v.warnings == (f"vitrine: produto 1 descartado ({reason})",)
    _counts_add_up(v)


def test_repeated_link_and_non_object_are_dropped(tmp_path: Path) -> None:
    items = [_item(1), _item(2, link="https://loja.invalid/p/1"), "x"]
    v = load_vitrine(_write(tmp_path / "vitrine", items))
    assert [p.title for p in v.products] == ["Produto 1"]
    assert v.dropped == {"link repetido": 1, "não é um objeto": 1}
    _counts_add_up(v)


def test_missing_file_means_no_vitrine_and_no_warning(tmp_path: Path) -> None:
    v = load_vitrine(tmp_path / "vitrine" / "vitrine.json")
    assert v == EMPTY_VITRINE and v.page_data() is None


def test_malformed_json_or_missing_list_warns(tmp_path: Path) -> None:
    folder = tmp_path / "vitrine"
    folder.mkdir()
    path = folder / "vitrine.json"
    path.write_text("{ quebrado", encoding="utf-8")
    v = load_vitrine(path)
    assert v.products == () and v.page_data() is None
    assert len(v.warnings) == 1
    assert v.warnings[0].startswith("vitrine ignorada: vitrine.json ilegível")
    path.write_text(json.dumps({"formulario_anunciantes": FORM}), encoding="utf-8")
    assert load_vitrine(path).warnings == ("vitrine ignorada: vitrine.json sem a lista 'produtos'",)


def test_invalid_form_hides_only_the_footer(tmp_path: Path) -> None:
    v = load_vitrine(_write(tmp_path / "vitrine", [_item(1)], form="http://forms.invalid"))
    assert v.form_url is None and len(v.products) == 1
    assert v.warnings == (
        "vitrine: formulário de anunciantes ignorado (o link precisa começar com https://)",
    )
    data = v.page_data()
    assert data is not None and data["formulario"] is None and len(data["produtos"]) == 1


def test_all_products_dropped_warns_and_keeps_the_footer(tmp_path: Path) -> None:
    v = load_vitrine(_write(tmp_path / "vitrine", [_item(1, foto="falta.webp")]))
    assert v.products == ()
    assert v.warnings[-1] == "vitrine: nenhum produto válido; a aba Produtos fica de fora"
    assert v.page_data() == {"produtos": [], "formulario": FORM}


def test_large_photo_warns_but_keeps_the_product(tmp_path: Path) -> None:
    path = _write(tmp_path / "vitrine", [_item(1)])
    (path.parent / "foto1.webp").write_bytes(b"0" * (501 * 1024))
    v = load_vitrine(path)
    assert len(v.products) == 1
    assert v.warnings == ("vitrine: a foto do produto 1 tem 501 KB (sugestão: até 500 KB)",)


def test_copy_photos_copies_only_the_products_shown(tmp_path: Path) -> None:
    v = load_vitrine(_write(tmp_path / "vitrine", [_item(1), _item(2, link="http://x.invalid")]))
    site = tmp_path / "site"
    assert copy_photos(v, site) == 1
    assert sorted(p.name for p in (site / "vitrine").iterdir()) == ["foto1.webp"]
    assert copy_photos(EMPTY_VITRINE, tmp_path / "outro") == 0
    assert not (tmp_path / "outro").exists()
