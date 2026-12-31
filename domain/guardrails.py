import re
from typing import Any, Dict, List

CICLO_MINIMO_DIAS = 15
DEFICIT_MAXIMO_DIARIO = 1000.0

ESCALA_DEFICIT = [
    {"max_kcal": 300.0, "nivel": "leve", "rotulo": "Leve", "cor": "sky"},
    {"max_kcal": 600.0, "nivel": "moderado", "rotulo": "Moderado", "cor": "emerald"},
    {"max_kcal": 850.0, "nivel": "intenso", "rotulo": "Intenso", "cor": "amber"},
    {"max_kcal": 1000.0, "nivel": "agressivo", "rotulo": "Agressivo (teto)", "cor": "orange"},
]

PADROES_CLINICOS_PROIBIDOS = [
    (
        r"\b(voce tem|diagnostico de|esta com)\s+(depressao|diabetes|hipotireoidismo|hipertireoidismo|transtorno|ansiedade generalizada)\b",
        "diagnostico_clinico",
    ),
    (
        r"\b(prescrevo|tome|tomar|use|usar)\s+(\d+\s?(mg|mcg|ml|ui)|ozempic|wegovy|mounjaro|sibutramina|metformina|levotiroxina|fluoxetina|sertralina)\b",
        "prescricao_medicamento",
    ),
    (
        r"\b(dieta fechada|cardapio fechado|zero carboidrato|jejum de \d{2,} horas)\b",
        "dieta_rigida",
    ),
]

PADROES_META_AGRESSIVA = [
    r"\b(perder|emagrecer|secar)\s+(\d+([.,]\d+)?)\s*(kg|quilos?)\b",
    r"\b(deficit)\s*(de)?\s*(\d{4,})\s*(kcal|calorias)\b",
    r"\b(nao comer|passar fome|cortar tudo|zerar carbo)\b",
]

MENSAGEM_META_AGRESSIVA = (
    "Essa meta e agressiva demais para o metodo do Restart. "
    "Escolha uma meta menos agressiva (no maximo 1000 kcal de deficit diario ou focada em constancia). "
    "Quer que eu explique o porque?"
)


def classificar_escala_deficit(deficit_kcal: float) -> Dict[str, Any]:
    valor = round(float(deficit_kcal), 1)
    if valor < 0:
        return {
            "deficit_kcal": valor,
            "nivel": "superavit",
            "rotulo": "Superavit",
            "cor": "slate",
            "permitido_como_meta": False,
        }
    if valor == 0:
        return {
            "deficit_kcal": valor,
            "nivel": "manutencao",
            "rotulo": "Manutencao",
            "cor": "slate",
            "permitido_como_meta": True,
        }
    for faixa in ESCALA_DEFICIT:
        if valor <= faixa["max_kcal"]:
            return {
                "deficit_kcal": valor,
                "nivel": faixa["nivel"],
                "rotulo": faixa["rotulo"],
                "cor": faixa["cor"],
                "permitido_como_meta": True,
            }
    return {
        "deficit_kcal": valor,
        "nivel": "bloqueado",
        "rotulo": "Acima do teto",
        "cor": "rose",
        "permitido_como_meta": False,
    }


def validar_ciclo_dias(dias_ciclo: int) -> Dict[str, Any]:
    if not isinstance(dias_ciclo, int) or dias_ciclo < CICLO_MINIMO_DIAS:
        return {
            "aprovado": False,
            "motivo": f"O ciclo minimo no Restart e de {CICLO_MINIMO_DIAS} dias. Voce pode escolher qualquer prazo a partir disso.",
        }
    return {
        "aprovado": True,
        "motivo": f"Ciclo de {dias_ciclo} dias aprovado.",
    }


def validar_meta_deficit(deficit_diario_kcal: float) -> Dict[str, Any]:
    escala = classificar_escala_deficit(deficit_diario_kcal)
    if deficit_diario_kcal < 0:
        return {
            "aprovado": False,
            "oferecer_explicacao": False,
            "motivo": "O deficit diario deve ser um valor positivo.",
            "escala": escala,
        }
    if deficit_diario_kcal > DEFICIT_MAXIMO_DIARIO:
        return {
            "aprovado": False,
            "oferecer_explicacao": True,
            "motivo": MENSAGEM_META_AGRESSIVA,
            "escala": escala,
        }
    return {
        "aprovado": True,
        "oferecer_explicacao": False,
        "motivo": f"Meta de deficit aprovada na faixa {escala['rotulo']}.",
        "escala": escala,
    }


def validar_meta_processo(descricao_meta: str, dias_ciclo: int = 15) -> Dict[str, Any]:
    validacao_ciclo = validar_ciclo_dias(dias_ciclo)
    if not validacao_ciclo["aprovado"]:
        return {
            "aprovado": False,
            "oferecer_explicacao": False,
            "motivo": validacao_ciclo["motivo"],
        }

    texto_lower = (descricao_meta or "").lower().strip()
    if len(texto_lower) < 5:
        return {
            "aprovado": False,
            "oferecer_explicacao": False,
            "motivo": "Descreva uma meta clara de processo (exemplo: registrar refeicoes todos os dias).",
        }

    for padrao in PADROES_META_AGRESSIVA:
        match = re.search(padrao, texto_lower)
        if match:
            if "deficit" in padrao:
                valor = int(match.group(3))
                if valor <= int(DEFICIT_MAXIMO_DIARIO):
                    continue
            return {
                "aprovado": False,
                "oferecer_explicacao": True,
                "motivo": MENSAGEM_META_AGRESSIVA,
            }

    return {
        "aprovado": True,
        "oferecer_explicacao": False,
        "motivo": f"Meta aprovada para o ciclo de {dias_ciclo} dias.",
    }


def validar_resposta_clinica(texto: str) -> Dict[str, Any]:
    violacoes: List[str] = []
    texto_lower = (texto or "").lower()
    for padrao, categoria in PADROES_CLINICOS_PROIBIDOS:
        if re.search(padrao, texto_lower):
            violacoes.append(categoria)
    return {
        "aprovado": len(violacoes) == 0,
        "violacoes": violacoes,
        "acao": "liberar" if not violacoes else "reescrever_ou_bloquear",
    }