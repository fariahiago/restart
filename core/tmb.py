import math
from typing import Dict


def calcular_mifflin_st_jeor(peso_kg: float, altura_cm: float, idade: int, sexo: str = "M") -> float:
    base = (10 * peso_kg) + (6.25 * altura_cm) - (5 * idade)
    return round(base + 5 if sexo.upper() == "M" else base - 161, 1)


def calcular_harris_benedict_revisada(peso_kg: float, altura_cm: float, idade: int, sexo: str = "M") -> float:
    if sexo.upper() == "M":
        return round(88.362 + (13.397 * peso_kg) + (4.799 * altura_cm) - (5.677 * idade), 1)
    return round(447.593 + (9.247 * peso_kg) + (3.098 * altura_cm) - (4.330 * idade), 1)


def calcular_owen(peso_kg: float, sexo: str = "M") -> float:
    if sexo.upper() == "M":
        return round(879 + (10.2 * peso_kg), 1)
    return round(795 + (7.18 * peso_kg), 1)


def calcular_superficie_corporal_mosteller(peso_kg: float, altura_cm: float) -> float:
    return round(math.sqrt((altura_cm * peso_kg) / 3600), 2)


def painel_tmb(peso_kg: float, altura_cm: float, idade: int, sexo: str = "M") -> Dict[str, float]:
    mifflin = calcular_mifflin_st_jeor(peso_kg, altura_cm, idade, sexo)
    harris = calcular_harris_benedict_revisada(peso_kg, altura_cm, idade, sexo)
    owen = calcular_owen(peso_kg, sexo)
    media = round((mifflin + harris + owen) / 3, 1)

    return {
        "mifflin_st_jeor": mifflin,
        "harris_benedict": harris,
        "owen": owen,
        "media_referencia": media,
        "superficie_corporal_m2": calcular_superficie_corporal_mosteller(peso_kg, altura_cm),
    }