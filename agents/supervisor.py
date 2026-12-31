import os
from typing import Any, Dict, Literal

from groq import Groq
from pydantic import BaseModel, Field

from domain.guardrails import validar_resposta_clinica

RotaSupervisor = Literal[
    "ONBOARDING",
    "DAILY_LOG",
    "WEEKLY_REPORT",
    "QUERY_EVOLUTION",
    "OUT_OF_SCOPE",
]

MODELO_SUPERVISOR = "openai/gpt-oss-120b"

AVISO_GUARDRAIL_CLINICO = (
    "Resposta retida pela trava clinica do Restart. "
    "O sistema nao emite diagnosticos, nao prescreve medicamentos e nao monta dietas fechadas. "
    "Organize seus registros para discutir com um profissional de saude."
)


class DecisaoSupervisor(BaseModel):
    rota: RotaSupervisor
    subtipo: str = Field(default="geral")
    confianca: int = Field(default=85, ge=0, le=100)


def classificar_intencao_local(mensagem: str) -> Dict[str, Any]:
    txt = (mensagem or "").lower().strip()
    if not txt:
        return {"rota": "OUT_OF_SCOPE", "subtipo": "vazio", "confianca": 100}

    palavras_onboarding = [
        "onboarding",
        "cadastro",
        "meu perfil",
        "check-in mensal",
        "checkin mensal",
        "avaliacao mensal",
        "medidas corporais",
        "nova meta",
        "criar ciclo",
        "ciclo de",
        "atualizar peso",
        "cintura",
        "pescoco",
        "calcular tmb",
    ]
    if any(p in txt for p in palavras_onboarding):
        return {"rota": "ONBOARDING", "subtipo": "perfil_ou_ciclo", "confianca": 90}

    palavras_relatorio = [
        "relatorio semanal",
        "parecer semanal",
        "equipe",
        "nutrologo",
        "psicologo",
        "endocrino",
        "personal",
        "pdf medico",
        "resumo da semana",
    ]
    if any(p in txt for p in palavras_relatorio):
        return {"rota": "WEEKLY_REPORT", "subtipo": "semanal", "confianca": 90}

    palavras_evolucao = [
        "evolucao",
        "grafico",
        "correlacao",
        "pearson",
        "media movel",
        "historico",
        "progresso",
        "como estou indo",
        "comparar meses",
    ]
    if any(p in txt for p in palavras_evolucao):
        return {"rota": "QUERY_EVOLUTION", "subtipo": "consulta", "confianca": 90}

    palavras_diario = [
        "comi",
        "almoco",
        "almocei",
        "jantar",
        "jantei",
        "cafe da manha",
        "lanche",
        "agua",
        "bebi",
        "ml",
        "litro",
        "treino",
        "treinei",
        "bicicleta",
        "corrida",
        "caminhada",
        "academia",
        "dormi",
        "sono",
        "humor",
        "ansiedade",
        "estresse",
        "fome",
        "saciedade",
        "sintoma",
        "corrigir refeicao",
        "editar refeicao",
    ]
    if any(p in txt for p in palavras_diario):
        return {"rota": "DAILY_LOG", "subtipo": "registro", "confianca": 85}

    return {"rota": "OUT_OF_SCOPE", "subtipo": "geral", "confianca": 70}


def classificar_intencao(mensagem: str, usar_llm: bool = True) -> Dict[str, Any]:
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not usar_llm or not api_key:
        return classificar_intencao_local(mensagem)

    try:
        client = Groq(api_key=api_key)
        prompt = (
            "Voce e o Agente Gestor (Supervisor) do sistema Restart. "
            "Classifique a mensagem do usuario em exatamente uma das 5 rotas: "
            "ONBOARDING (perfil inicial, medidas mensais, metas e ciclos), "
            "DAILY_LOG (refeicoes, agua, atividades fisicas, sono, humor, sintomas, correcao de refeicao), "
            "WEEKLY_REPORT (parecer semanal da equipe ou PDF medico), "
            "QUERY_EVOLUTION (graficos, historico, correlacoes ou medias moveis), "
            "OUT_OF_SCOPE (assuntos fora do diario de saude). "
            'Retorne APENAS JSON valido: {"rota": str, "subtipo": str, "confianca": int}.'
        )
        resp = client.chat.completions.create(
            model=MODELO_SUPERVISOR,
            temperature=0.0,
            max_tokens=256,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": prompt},
                {"role": "user", "content": mensagem},
            ],
        )
        decisao = DecisaoSupervisor.model_validate_json(resp.choices[0].message.content)
        return decisao.model_dump()
    except Exception:
        return classificar_intencao_local(mensagem)


def aplicar_guardrail_saida(texto: str) -> Dict[str, Any]:
    resultado = validar_resposta_clinica(texto)
    if resultado["aprovado"]:
        return {"aprovado": True, "texto_final": texto, "violacoes": []}
    return {
        "aprovado": False,
        "texto_final": AVISO_GUARDRAIL_CLINICO,
        "violacoes": resultado["violacoes"],
    }