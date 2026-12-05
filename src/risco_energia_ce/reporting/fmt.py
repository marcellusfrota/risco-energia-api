"""Formatação numérica em pt-BR para os relatórios."""


def n(value: int | float | None) -> str:
    """Inteiro com ponto de milhar; '—' para ausente."""
    if value is None:
        return "—"
    if isinstance(value, float) and not value.is_integer():
        return f"{value:,.1f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return f"{int(value):,}".replace(",", ".")


def pct(part: int | float, whole: int | float) -> str:
    """Percentual com uma casa e vírgula decimal; '—' se o denominador for zero."""
    return "—" if not whole else f"{100 * part / whole:.1f}%".replace(".", ",")


def frac(part: int, whole: int) -> str:
    """'parte / todo (x%)', a forma padrão de mostrar numerador e denominador."""
    return f"{n(part)} / {n(whole)} ({pct(part, whole)})"


def dec(x: float | None, digits: int = 2) -> str:
    """Decimal com vírgula; '—' para ausente ou NaN."""
    if x is None or x != x:
        return "—"
    return f"{x:.{digits}f}".replace(".", ",")


def share(x: float | None, digits: int = 0) -> str:
    """Fração como percentual: 0,123 → '12%' (ou '12,3%' com uma casa)."""
    if x is None or x != x:
        return "—"
    return f"{100 * x:.{digits}f}%".replace(".", ",")


def signed(x: float | None, digits: int = 2) -> str:
    """Decimal com sinal de + quando positivo."""
    if x is None or x != x:
        return "—"
    return ("+" if x > 0 else "") + dec(x, digits)


def signed_share(x: float | None) -> str:
    """Percentual com sinal de + quando positivo."""
    if x is None or x != x:
        return "—"
    return ("+" if x > 0 else "") + share(x)
