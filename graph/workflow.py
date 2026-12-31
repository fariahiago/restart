from typing import Any, Dict, Optional, TypedDict

from langgraph.graph import END, START, StateGraph
from sqlalchemy.orm import Session

from agents.daily_log import processar_rotina_diaria
from agents.onboarding import processar_onboarding_ou_checkin
from agents.supervisor import aplicar_guardrail_saida, classificar_intencao


class RestartState(TypedDict, total=False):
    user_id: str
    mensagem: str
    payload: Dict[str, Any]
    usar_llm: bool
    rota: str
    decisao_supervisor: Dict[str, Any]
    resultado: Dict[str, Any]
    resposta_texto: str
    guardrail_aprovado: bool
    violacoes_guardrail: list


def criar_workflow(session: Session):
    def no_supervisor(state: RestartState) -> RestartState:
        rota_forcada = (state.get("payload") or {}).get("rota_forcada")
        if rota_forcada:
            decisao = {"rota": rota_forcada, "subtipo": "direto", "confianca": 100}
        else:
            decisao = classificar_intencao(
                mensagem=state.get("mensagem", ""),
                usar_llm=bool(state.get("usar_llm", True)),
            )
        return {
            "rota": decisao["rota"],
            "decisao_supervisor": decisao,
        }

    def escolher_rota(state: RestartState) -> str:
        rota = state.get("rota", "OUT_OF_SCOPE")
        if rota in ("ONBOARDING", "DAILY_LOG", "WEEKLY_REPORT", "QUERY_EVOLUTION"):
            return rota
        return "OUT_OF_SCOPE"

    def no_onboarding(state: RestartState) -> RestartState:
        res = processar_onboarding_ou_checkin(
            session=session,
            user_id=state["user_id"],
            payload=state.get("payload") or {},
        )
        return {"resultado": res, "resposta_texto": res.get("mensagem", "")}

    def no_daily_log(state: RestartState) -> RestartState:
        res = processar_rotina_diaria(
            session=session,
            user_id=state["user_id"],
            payload=state.get("payload") or {},
            usar_llm=bool(state.get("usar_llm", True)),
        )
        return {"resultado": res, "resposta_texto": res.get("mensagem", "")}

    def no_weekly_report(state: RestartState) -> RestartState:
        msg = "Os 4 especialistas com RAG e o relatorio semanal serao ativados nas Sprints 3 e 4."
        return {
            "resultado": {"aprovado": True, "pendente_sprint": 3, "mensagem": msg},
            "resposta_texto": msg,
        }

    def no_query_evolution(state: RestartState) -> RestartState:
        msg = "Os graficos de evolucao e correlacoes de Pearson serao conectados na Sprint 4."
        return {
            "resultado": {"aprovado": True, "pendente_sprint": 4, "mensagem": msg},
            "resposta_texto": msg,
        }

    def no_out_of_scope(state: RestartState) -> RestartState:
        msg = (
            "Esse pedido esta fora do escopo do Restart. "
            "Posso ajudar com seu onboarding, registros diarios, evolucao ou relatorio semanal."
        )
        return {
            "resultado": {"aprovado": False, "fora_de_escopo": True, "mensagem": msg},
            "resposta_texto": msg,
        }

    def no_guardrail_saida(state: RestartState) -> RestartState:
        texto = state.get("resposta_texto", "")
        validacao = aplicar_guardrail_saida(texto)
        return {
            "resposta_texto": validacao["texto_final"],
            "guardrail_aprovado": validacao["aprovado"],
            "violacoes_guardrail": validacao["violacoes"],
        }

    grafo = StateGraph(RestartState)
    grafo.add_node("supervisor", no_supervisor)
    grafo.add_node("ONBOARDING", no_onboarding)
    grafo.add_node("DAILY_LOG", no_daily_log)
    grafo.add_node("WEEKLY_REPORT", no_weekly_report)
    grafo.add_node("QUERY_EVOLUTION", no_query_evolution)
    grafo.add_node("OUT_OF_SCOPE", no_out_of_scope)
    grafo.add_node("guardrail_saida", no_guardrail_saida)

    grafo.add_edge(START, "supervisor")
    grafo.add_conditional_edges(
        "supervisor",
        escolher_rota,
        {
            "ONBOARDING": "ONBOARDING",
            "DAILY_LOG": "DAILY_LOG",
            "WEEKLY_REPORT": "WEEKLY_REPORT",
            "QUERY_EVOLUTION": "QUERY_EVOLUTION",
            "OUT_OF_SCOPE": "OUT_OF_SCOPE",
        },
    )

    for destino in ("ONBOARDING", "DAILY_LOG", "WEEKLY_REPORT", "QUERY_EVOLUTION", "OUT_OF_SCOPE"):
        grafo.add_edge(destino, "guardrail_saida")

    grafo.add_edge("guardrail_saida", END)
    return grafo.compile()


def executar_fluxo(
    session: Session,
    user_id: str,
    mensagem: str,
    payload: Optional[Dict[str, Any]] = None,
    usar_llm: bool = True,
) -> RestartState:
    app_grafo = criar_workflow(session)
    return app_grafo.invoke(
        {
            "user_id": user_id,
            "mensagem": mensagem,
            "payload": payload or {},
            "usar_llm": usar_llm,
        }
    )