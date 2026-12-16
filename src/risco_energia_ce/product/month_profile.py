"""Perfil dos meses de uma distribuidora com meses sem dado (D-051, D-054 §5.4).

Um mês sem dado não tem trecho nenhum: sem correção, aquele mês do ano pareceria mais
tranquilo. As horas de cada mês do ano são multiplicadas por (anos do perfil) ÷ (anos em que
o mês tem dado). Ex.: a CPFL Piratininga não tem jun/2022; o junho dela vale 8/7.
"""

from collections import Counter
from collections.abc import Sequence
from datetime import date

import pandas as pd


def reweight_missing_months(
    monthly: pd.DataFrame, profile: tuple[date, date], missing: Sequence[date]
) -> pd.DataFrame:
    """`monthly`: horas por município e mês do ano (`chave`), de uma distribuidora só."""
    years = profile[1].year - profile[0].year
    gone = Counter(m.month for m in missing if profile[0] <= m < profile[1])
    if not gone:
        return monthly
    factor = {month: (years / (years - n) if years > n else 0.0) for month, n in gone.items()}
    out = monthly.copy()
    out["uc_horas"] = out["uc_horas"] * out["chave"].map(factor).fillna(1.0)
    return out
