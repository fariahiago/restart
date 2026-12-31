import math
from typing import Dict, Optional


def normalizar_sexo(sexo: str) -> str:
    s = (sexo or "").strip().upper()
    if s in ("M", "MASCULINO", "H", "1"):
        return "M"
    if s in ("F", "FEMININO", "0"):
        return "F"
    raise ValueError("Sexo biologico invalido. Use 'M' ou 'F'.")


def calcular_asc_mosteller(peso_kg: float, altura_cm: float) -> float:
    if peso_kg <= 0 or altura_cm <= 0:
        raise ValueError("Peso e altura devem ser maiores que zero.")
    return round(math.sqrt((altura_cm * peso_kg) / 3600.0), 4)


def calcular_navy_bf(
    sexo: str,
    altura_cm: float,
    pescoco_cm: float,
    cintura_cm: float,
    quadril_cm: Optional[float] = None,
) -> float:
    s = normalizar_sexo(sexo)
    if altura_cm <= 0 or pescoco_cm <= 0 or cintura_cm <= 0:
        raise ValueError("Altura, pescoco e cintura devem ser maiores que zero.")

    if s == "M":
        diff = cintura_cm - pescoco_cm
        if diff <= 0:
            raise ValueError("Cintura deve ser maior que o pescoco para o calculo Navy BF.")
        bf = (
            495.0
            / (
                1.0324
                - 0.19077 * math.log10(diff)
                + 0.15456 * math.log10(altura_cm)
            )
            - 450.0
        )
    else:
        if quadril_cm is None or quadril_cm <= 0:
            raise ValueError("Quadril e obrigatorio e maior que zero para o calculo Navy BF feminino.")
        diff = cintura_cm + quadril_cm - pescoco_cm
        if diff <= 0:
            raise ValueError("Soma de cintura e quadril deve ser maior que o pescoco.")
        bf = (
            495.0
            / (
                1.29579
                - 0.35004 * math.log10(diff)
                + 0.22100 * math.log10(altura_cm)
            )
            - 450.0
        )

    return round(max(2.0, min(70.0, bf)), 2)


def derivar_composicao_corporal(
    peso_kg: float,
    body_fat_pct: Optional[float] = None,
    sexo: Optional[str] = None,
    altura_cm: Optional[float] = None,
    pescoco_cm: Optional[float] = None,
    cintura_cm: Optional[float] = None,
    quadril_cm: Optional[float] = None,
) -> Dict[str, Optional[float]]:
    if peso_kg <= 0:
        raise ValueError("Peso deve ser maior que zero.")

    bf = body_fat_pct
    origem = "informado"

    if bf is None and all(v is not None for v in (sexo, altura_cm, pescoco_cm, cintura_cm)):
        s = normalizar_sexo(sexo or "")
        if s == "M" or quadril_cm is not None:
            bf = calcular_navy_bf(
                sexo=s,
                altura_cm=float(altura_cm),
                pescoco_cm=float(pescoco_cm),
                cintura_cm=float(cintura_cm),
                quadril_cm=float(quadril_cm) if quadril_cm is not None else None,
            )
            origem = "navy_bf"

    if bf is None:
        return {
            "body_fat_pct": None,
            "lean_mass_kg": None,
            "fat_mass_kg": None,
            "origem": None,
        }

    if not (2.0 <= bf <= 70.0):
        raise ValueError("Percentual de gordura fora da faixa fisiologica (2% a 70%).")

    mlg = round(peso_kg * (1.0 - bf / 100.0), 2)
    mg = round(peso_kg - mlg, 2)
    return {
        "body_fat_pct": round(float(bf), 2),
        "lean_mass_kg": mlg,
        "fat_mass_kg": mg,
        "origem": origem,
    }