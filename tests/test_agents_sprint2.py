from datetime import date

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from agents.onboarding import obter_estado_onboarding
from agents.supervisor import aplicar_guardrail_saida, classificar_intencao
from database.models import Base
from graph.workflow import executar_fluxo


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:", future=True)
    Base.metadata.create_all(bind=engine)
    SessionTest = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = SessionTest()
    try:
        yield session
    finally:
        session.close()


def test_supervisor_classifica_as_5_rotas():
    assert classificar_intencao("Quero fazer meu check-in mensal de peso", usar_llm=False)["rota"] == "ONBOARDING"
    assert classificar_intencao("Almocei frango com arroz e salada", usar_llm=False)["rota"] == "DAILY_LOG"
    assert classificar_intencao("Gerar relatorio semanal da equipe", usar_llm=False)["rota"] == "WEEKLY_REPORT"
    assert classificar_intencao("Quero ver minha evolucao e correlacao", usar_llm=False)["rota"] == "QUERY_EVOLUTION"
    assert classificar_intencao("Qual a capital da Franca?", usar_llm=False)["rota"] == "OUT_OF_SCOPE"


def test_workflow_onboarding_checkin_mensal_e_ciclo(db_session):
    estado_inicial = obter_estado_onboarding(db_session, "u_hiago", referencia=date(2026, 12, 1))
    assert estado_inicial["onboarding_concluido"] is False
    assert estado_inicial["checkin_mensal_pendente"] is True

    res_onb = executar_fluxo(
        session=db_session,
        user_id="u_hiago",
        mensagem="Quero fazer meu onboarding inicial",
        payload={
            "name": "Hiago",
            "sex": "M",
            "height_cm": 183.0,
            "weight_kg": 118.0,
            "birth_date": "1995-05-20",
            "neck_cm": 42.0,
            "waist_cm": 108.0,
            "deficit_target_kcal": 600.0,
            "date": "2026-11-28",
        },
        usar_llm=False,
    )
    assert res_onb["rota"] == "ONBOARDING"
    assert res_onb["resultado"]["aprovado"] is True
    assert res_onb["resultado"]["formulas_count"] == 30
    assert res_onb["resultado"]["escala_deficit"]["cor"] == "emerald"

    estado_apos_32d = obter_estado_onboarding(db_session, "u_hiago", referencia=date(2026, 12, 30))
    assert estado_apos_32d["onboarding_concluido"] is True
    assert estado_apos_32d["checkin_mensal_pendente"] is True
    assert estado_apos_32d["dados_preenchidos"]["weight_kg"] == 118.0

    res_bloqueio = executar_fluxo(
        session=db_session,
        user_id="u_hiago",
        mensagem="Criar ciclo de nova meta",
        payload={
            "acao": "criar_ciclo",
            "dias_ciclo": 30,
            "primary_goal": "Registrar refeicoes todos os dias",
            "deficit_target_kcal": 1300.0,
        },
        usar_llm=False,
    )
    assert res_bloqueio["resultado"]["aprovado"] is False
    assert res_bloqueio["resultado"]["oferecer_explicacao"] is True
    assert "Quer que eu explique o porque?" in res_bloqueio["resposta_texto"]

    res_ciclo = executar_fluxo(
        session=db_session,
        user_id="u_hiago",
        mensagem="Criar ciclo de nova meta",
        payload={
            "acao": "criar_ciclo",
            "dias_ciclo": 365,
            "primary_goal": "Registrar refeicoes e beber 4 litros de agua",
            "deficit_target_kcal": 500.0,
        },
        usar_llm=False,
    )
    assert res_ciclo["resultado"]["aprovado"] is True
    assert res_ciclo["resultado"]["dias_ciclo"] == 365


def test_workflow_rotina_diaria_completa_e_edicao(db_session):
    executar_fluxo(
        session=db_session,
        user_id="u_hiago",
        mensagem="onboarding",
        payload={"name": "Hiago", "sex": "M", "height_cm": 183.0, "weight_kg": 118.0, "idade": 31},
        usar_llm=False,
    )

    ref = executar_fluxo(
        session=db_session,
        user_id="u_hiago",
        mensagem="Almocei alcatra e mandioca",
        payload={
            "subtipo": "refeicao",
            "description": "Alcatra assada e mandioca",
            "meal_type": "ALMOCO",
            "kcal_min": 600,
            "kcal_max": 680,
            "protein_g": 55,
            "detected_items": ["alcatra", "mandioca"],
        },
        usar_llm=False,
    )
    assert ref["rota"] == "DAILY_LOG"
    assert ref["resultado"]["aprovado"] is True
    meal_id = ref["resultado"]["id"]

    edicao = executar_fluxo(
        session=db_session,
        user_id="u_hiago",
        mensagem="Corrigir refeicao do almoco",
        payload={
            "subtipo": "corrigir_refeicao",
            "meal_id": meal_id,
            "kcal_min": 540,
            "kcal_max": 600,
            "satiety_post": 8,
        },
        usar_llm=False,
    )
    assert edicao["resultado"]["aprovado"] is True
    assert edicao["resultado"]["kcal_min"] == 540

    bem_estar = executar_fluxo(
        session=db_session,
        user_id="u_hiago",
        mensagem="Registrar sono e humor de hoje",
        payload={
            "subtipo": "bem_estar",
            "date_key": "2026-12-30",
            "sleep_hours": 7.5,
            "sleep_quality": 8,
            "mood": 8,
            "anxiety": 3,
            "stress": 4,
            "hunger": 5,
            "satiety": 8,
            "symptoms": [],
        },
        usar_llm=False,
    )
    assert bem_estar["resultado"]["aprovado"] is True
    assert bem_estar["resultado"]["date_key"] == "2026-12-30"


def test_guardrail_clinico_na_saida():
    bloqueio = aplicar_guardrail_saida("Voce tem diabetes, tome 500 mg de metformina.")
    assert bloqueio["aprovado"] is False
    assert "diagnostico_clinico" in bloqueio["violacoes"]
    assert "prescricao_medicamento" in bloqueio["violacoes"]