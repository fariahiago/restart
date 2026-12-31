from typing import Any, Dict, List, Optional
import numpy as np
from scipy.stats import pearsonr


def calcular_media_movel(valores: List[float], janela: int) -> List[Optional[float]]:
    if janela <= 0:
        raise ValueError("A janela da media movel deve ser maior que zero.")
    resultado: List[Optional[float]] = []
    for i in range(len(valores)):
        if i + 1 < janela:
            resultado.append(None)
        else:
            trecho = valores[i + 1 - janela : i + 1]
            resultado.append(round(float(np.mean(trecho)), 2))
    return resultado


def calcular_correlacao_pearson(
    serie_a: List[float],
    serie_b: List[float],
    nome_a: str,
    nome_b: str,
) -> Dict[str, Any]:
    if len(serie_a) != len(serie_b):
        raise ValueError("As series devem ter o mesmo tamanho.")

    if len(serie_a) < 3:
        return {
            "metric_a": nome_a,
            "metric_b": nome_b,
            "pearson_r": None,
            "p_value": None,
            "amostras": len(serie_a),
            "forca": "insuficiente",
            "interpretation": "Dados insuficientes (minimo de 3 dias em comum). Correlacao nao implica causalidade.",
        }

    arr_a = np.asarray(serie_a, dtype=float)
    arr_b = np.asarray(serie_b, dtype=float)

    if np.std(arr_a) == 0 or np.std(arr_b) == 0:
        return {
            "metric_a": nome_a,
            "metric_b": nome_b,
            "pearson_r": 0.0,
            "p_value": 1.0,
            "amostras": len(serie_a),
            "forca": "constante",
            "interpretation": "Uma das variaveis permaneceu constante no periodo. Correlacao nao implica causalidade.",
        }

    r_val, p_val = pearsonr(arr_a, arr_b)
    r_round = round(float(r_val), 3)
    p_round = round(float(p_val), 4)
    abs_r = abs(r_round)

    if abs_r >= 0.7:
        forca = "forte"
    elif abs_r >= 0.4:
        forca = "moderada"
    elif abs_r >= 0.2:
        forca = "fraca"
    else:
        forca = "desprezivel"

    direcao = "positiva" if r_round >= 0 else "negativa"
    return {
        "metric_a": nome_a,
        "metric_b": nome_b,
        "pearson_r": r_round,
        "p_value": p_round,
        "amostras": len(serie_a),
        "forca": forca,
        "interpretation": f"Correlacao {forca} {direcao} observada (r={r_round}). Correlacao nao implica causalidade.",
    }