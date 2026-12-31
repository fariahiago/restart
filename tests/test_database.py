from datetime import date

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from database.models import Base
from database.repositories import (
    criar_ciclo_meta,
    criar_ou_atualizar_perfil,
    listar_checkins_mensais,
    listar_pacientes_do_profissional,
    listar_refeicoes_usuario,
    registrar_agua,
    registrar_atividade,
    registrar_checkin_mensal,
    registrar_refeicao,
    salvar_bem_estar_diario,
    salvar_relatorio_semanal,
    vincular_profissional_paciente,
)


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


def test_todas_as_9_tabelas_criadas():
    tabelas = set(Base.metadata.tables.keys())
    esperadas = {
        "user_profile",
        "professional_patient",
        "monthly_checkin",
        "daily_wellness",
        "meal_log",
        "water_log",
        "activity_log",
        "goal_cycle",
        "weekly_report",
    }
    assert esperadas.issubset(tabelas)


def test_isolamento_multiusuario_e_vinculo_profissional(db_session):
    criar_ou_atualizar_perfil(db_session, "u_hiago", "Hiago", "M", 183.0, role="paciente")
    criar_ou_atualizar_perfil(db_session, "u_outro", "Carlos", "M", 175.0, role="paciente")
    criar_ou_atualizar_perfil(db_session, "u_nutri", "Dra. Ana", "F", 168.0, role="profissional")

    registrar_refeicao(db_session, "u_hiago", 580, 650, description="Alcatra e mandioca", meal_type="ALMOCO")
    registrar_refeicao(db_session, "u_outro", 400, 450, description="Frango e arroz", meal_type="ALMOCO")
    registrar_agua(db_session, "u_hiago", 500)
    registrar_atividade(db_session, "u_hiago", "Bicicleta ergonomica", 350.0, duration_min=45)

    assert len(listar_refeicoes_usuario(db_session, "u_hiago")) == 1
    assert listar_refeicoes_usuario(db_session, "u_hiago")[0].description == "Alcatra e mandioca"
    assert len(listar_refeicoes_usuario(db_session, "u_outro")) == 1

    vincular_profissional_paciente(db_session, "u_nutri", "u_hiago", status="pendente")
    assert listar_pacientes_do_profissional(db_session, "u_nutri", apenas_ativos=True) == []

    vincular_profissional_paciente(db_session, "u_nutri", "u_hiago", status="ativo")
    ativos = listar_pacientes_do_profissional(db_session, "u_nutri", apenas_ativos=True)
    assert len(ativos) == 1
    assert ativos[0].user_id == "u_hiago"


def test_checkin_mensal_versionado_com_tmb_e_navy_bf(db_session):
    criar_ou_atualizar_perfil(db_session, "u_hiago", "Hiago", "M", 183.0)

    c1 = registrar_checkin_mensal(
        db_session,
        user_id="u_hiago",
        data_checkin=date(2026, 11, 30),
        weight_kg=120.0,
        idade=31,
        neck_cm=42.0,
        waist_cm=110.0,
    )
    c2 = registrar_checkin_mensal(
        db_session,
        user_id="u_hiago",
        data_checkin=date(2026, 12, 30),
        weight_kg=117.5,
        idade=31,
        neck_cm=41.5,
        waist_cm=107.0,
    )

    historico = listar_checkins_mensais(db_session, "u_hiago")
    assert len(historico) == 2
    assert historico[0].id == c2.id
    assert historico[1].id == c1.id
    assert c2.formulas_count == 30
    assert c2.body_fat_pct is not None
    assert c2.tmb_avg > 0


def test_bem_estar_diario_e_relatorio_semanal(db_session):
    criar_ou_atualizar_perfil(db_session, "u_hiago", "Hiago", "M", 183.0)

    w1 = salvar_bem_estar_diario(
        db_session, "u_hiago", "2026-12-30", sleep_hours=7.0, mood=7, symptoms=["cansaco"]
    )
    w2 = salvar_bem_estar_diario(
        db_session, "u_hiago", "2026-12-30", mood=8, satiety=9
    )
    assert w1.date_key == w2.date_key
    assert w2.sleep_hours == 7.0
    assert w2.mood == 8
    assert w2.satiety == 9

    rep = salvar_relatorio_semanal(
        db_session,
        user_id="u_hiago",
        week_start=date(2026, 12, 28),
        narrative="Semana consistente nos registros.",
        recommendations=[{"action": "Manter proteina no jantar"}],
    )
    assert rep.id is not None


def test_ciclo_metas_respeita_guardrails(db_session):
    criar_ou_atualizar_perfil(db_session, "u_hiago", "Hiago", "M", 183.0)

    with pytest.raises(ValueError, match="15 dias"):
        criar_ciclo_meta(
            db_session,
            user_id="u_hiago",
            start_date=date(2026, 12, 30),
            end_date=date(2027, 1, 12),
            primary_goal="Registrar todas as refeicoes",
        )

    with pytest.raises(ValueError, match="Quer que eu explique o porque?"):
        criar_ciclo_meta(
            db_session,
            user_id="u_hiago",
            start_date=date(2026, 12, 30),
            end_date=date(2027, 1, 29),
            primary_goal="Registrar todas as refeicoes",
            deficit_target_kcal=1200.0,
        )

    ciclo_longo = criar_ciclo_meta(
        db_session,
        user_id="u_hiago",
        start_date=date(2026, 12, 30),
        end_date=date(2027, 12, 30),
        primary_goal="Registrar refeicoes e bater meta de agua todos os dias",
        deficit_target_kcal=600.0,
    )
    assert ciclo_longo.status == "ativo"