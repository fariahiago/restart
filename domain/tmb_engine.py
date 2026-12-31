import statistics
from typing import Any, Dict, Optional
from domain.navy_bf import (
    calcular_asc_mosteller,
    derivar_composicao_corporal,
    normalizar_sexo,
)


def calcular_tmb_completo(
    peso_kg: float,
    altura_cm: float,
    idade: int,
    sexo: str,
    body_fat_pct: Optional[float] = None,
    lean_mass_kg: Optional[float] = None,
    pescoco_cm: Optional[float] = None,
    cintura_cm: Optional[float] = None,
    quadril_cm: Optional[float] = None,
) -> Dict[str, Any]:
    if peso_kg <= 0 or altura_cm <= 0 or idade <= 0:
        raise ValueError("Peso, altura e idade devem ser maiores que zero.")

    s_str = normalizar_sexo(sexo)
    is_m = s_str == "M"
    S = 1 if is_m else 0
    P = float(peso_kg)
    A = float(altura_cm)
    I = int(idade)

    asc = calcular_asc_mosteller(P, A)

    if lean_mass_kg is not None and lean_mass_kg > 0:
        mlg = round(float(lean_mass_kg), 2)
        mg = round(max(0.0, P - mlg), 2)
        bf_derivado = round((mg / P) * 100.0, 2) if P > 0 else None
        comp = {
            "body_fat_pct": body_fat_pct if body_fat_pct is not None else bf_derivado,
            "lean_mass_kg": mlg,
            "fat_mass_kg": mg,
            "origem": "mlg_informada",
        }
    else:
        comp = derivar_composicao_corporal(
            peso_kg=P,
            body_fat_pct=body_fat_pct,
            sexo=s_str,
            altura_cm=A,
            pescoco_cm=pescoco_cm,
            cintura_cm=cintura_cm,
            quadril_cm=quadril_cm,
        )
        mlg = comp["lean_mass_kg"]
        mg = comp["fat_mass_kg"]

    formulas: Dict[str, float] = {}

    # 1. Harris e Benedict (1919)
    formulas["Harris e Benedict (1919)"] = (
        66.473 + 13.7516 * P + 5.0033 * A - 6.755 * I
        if is_m
        else 655.0955 + 9.5634 * P + 1.8496 * A - 4.6756 * I
    )

    # 2. Roza e Shizgal (1984)
    formulas["Roza e Shizgal (1984)"] = (
        88.362 + 13.397 * P + 4.799 * A - 5.677 * I
        if is_m
        else 447.593 + 9.247 * P + 3.098 * A - 4.330 * I
    )

    # 3. Mifflin e St Jeor (1990)
    formulas["Mifflin e St Jeor (1990)"] = (
        10.0 * P + 6.25 * A - 5.0 * I + 5.0
        if is_m
        else 10.0 * P + 6.25 * A - 5.0 * I - 161.0
    )

    # 4. Owen (1986/1987)
    formulas["Owen (1986/1987)"] = (879.0 + 10.2 * P) if is_m else (795.0 + 7.18 * P)

    # 5. OMS/FAO/UNU Peso (1985)
    if 18 <= I <= 60:
        if is_m:
            formulas["OMS/FAO/UNU Peso (1985)"] = (15.3 * P + 679.0) if I < 30 else (11.6 * P + 879.0)
        else:
            formulas["OMS/FAO/UNU Peso (1985)"] = (14.7 * P + 496.0) if I < 30 else (8.7 * P + 829.0)

    # 6. OMS/FAO/UNU P+A (1985)
    formulas["OMS/FAO/UNU P+A (1985)"] = (
        15.4 * P - 0.27 * A + 717.0
        if is_m
        else 13.3 * P + 3.34 * A + 35.0
    )

    # 7. Schofield (1985)
    formulas["Schofield (1985)"] = (15.057 * P + 692.2) if is_m else (14.818 * P + 486.6)

    # 8. Henry / Oxford (2005)
    formulas["Henry / Oxford (2005)"] = (16.0 * P + 545.0) if is_m else (13.1 * P + 558.0)

    # 9. IOM / DRI (2002)
    formulas["IOM / DRI (2002)"] = (
        293.0 - 3.8 * I + 4.564 * A + 10.12 * P
        if is_m
        else 247.0 - 2.67 * I + 4.015 * A + 8.6 * P
    )

    # 10. Livingston e Kohlstadt (2005)
    formulas["Livingston e Kohlstadt (2005)"] = (
        293.0 * (P ** 0.4330) - 5.92 * I
        if is_m
        else 248.0 * (P ** 0.4356) - 5.09 * I
    )

    # 11. Muller (2004)
    formulas["Muller (2004)"] = 11.23 * P + 241.15 * S - 3.47 * I + 767.19

    # 12. Kleiber (1932)
    formulas["Kleiber (1932)"] = 70.0 * (P ** 0.75)

    # 13. Fleisch (1951)
    formulas["Fleisch (1951)"] = (
        24.0 * asc * (38.0 - 0.073 * (I - 20))
        if is_m
        else 24.0 * asc * (35.5 - 0.064 * (I - 20))
    )

    # 14. Regra de Bolso ESPEN
    formulas["Regra de Bolso ESPEN"] = 20.0 * P

    # 15. Katch e McArdle (1975)
    if mlg is not None and mlg > 0:
        formulas["Katch e McArdle (1975)"] = 370.0 + 21.6 * mlg

    # 16. Cunningham (1980)
    if mlg is not None and mlg > 0:
        formulas["Cunningham (1980)"] = 500.0 + 22.0 * mlg

    # 17. Nelson (1992)
    if mlg is not None and mg is not None and mlg > 0 and mg >= 0:
        formulas["Nelson (1992)"] = 25.8 * mlg + 4.04 * mg

    # 18. De Lorenzo (1999)
    if is_m:
        formulas["De Lorenzo (1999)"] = -857.0 + 9.0 * P + 11.7 * A

    # 19. Ten Haaf Antrop. (2014)
    formulas["Ten Haaf Antrop. (2014)"] = 11.936 * P + 5.877 * A - 8.129 * I + 191.027 * S + 29.279

    # 20. Ten Haaf MLG (2014)
    if mlg is not None and mlg > 0:
        formulas["Ten Haaf MLG (2014)"] = 22.771 * mlg + 484.264

    # 21. Tinsley Peso (2019)
    formulas["Tinsley Peso (2019)"] = 24.8 * P + 10.0

    # 22. Tinsley MLG (2019)
    if mlg is not None and mlg > 0:
        formulas["Tinsley MLG (2019)"] = 25.9 * mlg + 284.0

    # 23. Jagim (2018)
    formulas["Jagim (2018)"] = (19.7 * P + 301.0) if is_m else (19.1 * P + 132.0)

    # 24. Bernstein (1983)
    formulas["Bernstein (1983)"] = (
        11.02 * P + 10.23 * A - 5.8 * I - 1032.0
        if is_m
        else 7.48 * P - 0.42 * A - 3.0 * I + 844.0
    )

    # 25. Huang (2004)
    formulas["Huang (2004)"] = 10.158 * P + 3.933 * A - 1.44 * I + 273.821 * S + 60.655

    # 26. Ganpule (2007)
    formulas["Ganpule (2007)"] = (
        11.496 * P + 5.593 * A - 3.298 * I - 101.2
        if is_m
        else 11.496 * P + 5.593 * A - 3.298 * I - 232.0
    )

    # 27. Liu (1995)
    formulas["Liu (1995)"] = 13.88 * P + 4.16 * A - 3.43 * I - 112.4 * (1 - S) + 54.34

    # 28. Valencia (1994)
    formulas["Valencia (1994)"] = (13.37 * P + 747.0) if is_m else (11.02 * P + 679.0)

    # 29. Fredrix (1990)
    formulas["Fredrix (1990)"] = 1641.0 + 10.7 * P - 9.0 * I - 203.0 * (1 - S)

    # 30. Luhrmann (2002)
    formulas["Luhrmann (2002)"] = 757.4 + 11.95 * P - 3.66 * I + 178.3 * S

    formulas_arred = {k: round(v, 2) for k, v in formulas.items()}
    valores = list(formulas_arred.values())

    return {
        "tmb_avg": round(statistics.mean(valores), 2),
        "tmb_min": round(min(valores), 2),
        "tmb_max": round(max(valores), 2),
        "tmb_std": round(statistics.stdev(valores), 2) if len(valores) > 1 else 0.0,
        "formulas_count": len(valores),
        "asc_m2": asc,
        "body_fat_pct": comp["body_fat_pct"],
        "lean_mass_kg": comp["lean_mass_kg"],
        "fat_mass_kg": comp["fat_mass_kg"],
        "formulas": formulas_arred,
    }


def calcular_tdee_diario(tmb_media: float, calorias_atividades_manuais: float) -> float:
    if tmb_media <= 0:
        raise ValueError("TMB media deve ser maior que zero.")
    if calorias_atividades_manuais < 0:
        raise ValueError("Calorias de atividades manuais nao podem ser negativas.")
    return round(float(tmb_media) + float(calorias_atividades_manuais), 1)