import json
from datetime import datetime, timedelta, timezone
from typing import Any, Dict

from sqlalchemy import select
from sqlalchemy.orm import Session

from database.models import (
    ActivityLog,
    DailyWellness,
    GoalCycle,
    MealLog,
    UserProfile,
    WaterLog,
)
from database.repositories import obter_ultimo_checkin
from domain.guardrails import classificar_escala_deficit
from domain.tmb_engine import calcular_tdee_diario

FUSO_BR = timezone(timedelta(hours=-3))

PESO_NOTURNO_TMB = 0.85  # 23h as 06h (15% menor que o periodo diurno)
PESO_DIURNO_TMB = 1.0    # 06h as 23h
MINUTO_INICIO_DIA = 6 * 60      # 360 (06:00)
MINUTO_INICIO_NOITE = 23 * 60   # 1380 (23:00)
TOTAL_PONDERADO_DIA = (
    (MINUTO_INICIO_DIA * PESO_NOTURNO_TMB)
    + ((MINUTO_INICIO_NOITE - MINUTO_INICIO_DIA) * PESO_DIURNO_TMB)
    + ((1440 - MINUTO_INICIO_NOITE) * PESO_NOTURNO_TMB)
)


def data_hoje_br() -> str:
    return datetime.now(FUSO_BR).strftime("%Y-%m-%d")


def _fator_progresso_dia(dia: str) -> float:
    agora_br = datetime.now(FUSO_BR)
    hoje_str = agora_br.strftime("%Y-%m-%d")
    if dia < hoje_str:
        return 1.0
    if dia > hoje_str:
        return 0.0

    minutos_passados = (agora_br.hour * 60) + agora_br.minute + (agora_br.second / 60.0)
    m = min(1440.0, max(0.0, minutos_passados))

    if m <= MINUTO_INICIO_DIA:
        ponderado = m * PESO_NOTURNO_TMB
    elif m <= MINUTO_INICIO_NOITE:
        ponderado = (
            (MINUTO_INICIO_DIA * PESO_NOTURNO_TMB)
            + ((m - MINUTO_INICIO_DIA) * PESO_DIURNO_TMB)
        )
    else:
        ponderado = (
            (MINUTO_INICIO_DIA * PESO_NOTURNO_TMB)
            + ((MINUTO_INICIO_NOITE - MINUTO_INICIO_DIA) * PESO_DIURNO_TMB)
            + ((m - MINUTO_INICIO_NOITE) * PESO_NOTURNO_TMB)
        )

    return min(1.0, max(0.0, ponderado / TOTAL_PONDERADO_DIA))


def _mesmo_dia_br(ts: datetime, date_key: str) -> bool:
    if ts.tzinfo is None:
        ts_aware = ts.replace(tzinfo=timezone.utc)
    else:
        ts_aware = ts
    return ts_aware.astimezone(FUSO_BR).strftime("%Y-%m-%d") == date_key


def obter_resumo_dia(
    session: Session,
    user_id: str,
    date_key: str | None = None,
) -> Dict[str, Any]:
    dia = date_key or data_hoje_br()
    perfil = session.get(UserProfile, user_id)
    ultimo_checkin = obter_ultimo_checkin(session, user_id) if perfil else None

    ciclo_stmt = (
        select(GoalCycle)
        .where(GoalCycle.user_id == user_id, GoalCycle.status == "ativo")
        .order_by(GoalCycle.id.desc())
        .limit(1)
    )
    ciclo_ativo = session.execute(ciclo_stmt).scalar_one_or_none()

    refeicoes_todas = (
        session.execute(
            select(MealLog)
            .where(MealLog.user_id == user_id)
            .order_by(MealLog.timestamp.desc(), MealLog.id.desc())
        )
        .scalars()
        .all()
    )
    refeicoes_dia = [m for m in refeicoes_todas if _mesmo_dia_br(m.timestamp, dia)]

    atividades_todas = (
        session.execute(
            select(ActivityLog)
            .where(ActivityLog.user_id == user_id)
            .order_by(ActivityLog.timestamp.desc(), ActivityLog.id.desc())
        )
        .scalars()
        .all()
    )
    atividades_dia = [a for a in atividades_todas if _mesmo_dia_br(a.timestamp, dia)]

    aguas_todas = (
        session.execute(select(WaterLog).where(WaterLog.user_id == user_id))
        .scalars()
        .all()
    )
    agua_total_ml = sum(w.amount_ml for w in aguas_todas if _mesmo_dia_br(w.timestamp, dia))

    bem_estar = session.get(DailyWellness, (user_id, dia))

    kcal_in_min = round(sum(m.kcal_min for m in refeicoes_dia), 1)
    kcal_in_max = round(sum(m.kcal_max for m in refeicoes_dia), 1)
    kcal_in_media = round((kcal_in_min + kcal_in_max) / 2.0, 1)
    proteina_g = round(sum(m.protein_g for m in refeicoes_dia), 1)
    carbo_g = round(sum(m.carbs_g for m in refeicoes_dia), 1)
    gordura_g = round(sum(m.fat_g for m in refeicoes_dia), 1)
    kcal_atividades = round(sum(a.kcal_manual for a in atividades_dia), 1)

    fator_dia = _fator_progresso_dia(dia)
    tmb_diaria = ultimo_checkin.tmb_avg if ultimo_checkin else 0.0
    tmb_acumulada = round(tmb_diaria * fator_dia, 1)

    tdee_acumulado = (
        calcular_tdee_diario(tmb_acumulada, kcal_atividades)
        if tmb_acumulada > 0
        else kcal_atividades
    )
    tdee_24h = (
        calcular_tdee_diario(tmb_diaria, kcal_atividades)
        if tmb_diaria > 0
        else kcal_atividades
    )
    deficit_atual = round(tdee_acumulado - kcal_in_media, 1) if tmb_diaria > 0 else 0.0
    escala_atual = (
        classificar_escala_deficit(deficit_atual)
        if tmb_diaria > 0
        else {"nivel": "neutro", "rotulo": "Sem TMB", "cor": "slate"}
    )

    deficit_meta = perfil.deficit_target_kcal if perfil else 500.0
    escala_meta = classificar_escala_deficit(deficit_meta)

    return {
        "date_key": dia,
        "perfil": (
            {
                "user_id": perfil.user_id,
                "name": perfil.name,
                "role": perfil.role,
                "sex": perfil.sex,
                "height_cm": perfil.height_cm,
                "water_goal_ml": perfil.water_goal_ml,
                "protein_goal_g": perfil.protein_goal_g,
                "deficit_target_kcal": perfil.deficit_target_kcal,
            }
            if perfil
            else None
        ),
        "ultimo_checkin": (
            {
                "date": ultimo_checkin.date.isoformat(),
                "weight_kg": ultimo_checkin.weight_kg,
                "body_fat_pct": ultimo_checkin.body_fat_pct,
                "lean_mass_kg": ultimo_checkin.lean_mass_kg,
                "tmb_avg": ultimo_checkin.tmb_avg,
                "tmb_min": ultimo_checkin.tmb_min,
                "tmb_max": ultimo_checkin.tmb_max,
                "formulas_count": ultimo_checkin.formulas_count,
            }
            if ultimo_checkin
            else None
        ),
        "ciclo_ativo": (
            {
                "id": ciclo_ativo.id,
                "start_date": ciclo_ativo.start_date.isoformat(),
                "end_date": ciclo_ativo.end_date.isoformat(),
                "dias_totais": (ciclo_ativo.end_date - ciclo_ativo.start_date).days + 1,
                "primary_goal": ciclo_ativo.primary_goal,
                "deficit_target_kcal": ciclo_ativo.deficit_target_kcal,
            }
            if ciclo_ativo
            else None
        ),
        "totais": {
            "tmb_media": tmb_acumulada,
            "tmb_diaria": round(tmb_diaria, 1),
            "progresso_dia_pct": round(fator_dia * 100, 1),
            "kcal_atividades": kcal_atividades,
            "tdee_estimado": tdee_acumulado,
            "tdee_24h": tdee_24h,
            "kcal_in_min": kcal_in_min,
            "kcal_in_max": kcal_in_max,
            "kcal_in_media": kcal_in_media,
            "deficit_atual": deficit_atual,
            "escala_atual": escala_atual,
            "escala_meta": escala_meta,
            "proteina_g": proteina_g,
            "carbo_g": carbo_g,
            "gordura_g": gordura_g,
            "agua_total_ml": agua_total_ml,
        },
        "refeicoes": [
            {
                "id": m.id,
                "meal_type": m.meal_type,
                "description": m.description,
                "kcal_min": m.kcal_min,
                "kcal_max": m.kcal_max,
                "protein_g": m.protein_g,
                "carbs_g": m.carbs_g,
                "fat_g": m.fat_g,
                "satiety_post": m.satiety_post,
                "hora": m.timestamp.astimezone(FUSO_BR).strftime("%H:%M")
                if m.timestamp.tzinfo
                else m.timestamp.replace(tzinfo=timezone.utc).astimezone(FUSO_BR).strftime("%H:%M"),
            }
            for m in refeicoes_dia
        ],
        "atividades": [
            {
                "id": a.id,
                "type": a.type,
                "duration_min": a.duration_min,
                "intensity": a.intensity,
                "kcal_manual": a.kcal_manual,
            }
            for a in atividades_dia
        ],
        "bem_estar": (
            {
                "sleep_hours": bem_estar.sleep_hours,
                "sleep_quality": bem_estar.sleep_quality,
                "mood": bem_estar.mood,
                "anxiety": bem_estar.anxiety,
                "stress": bem_estar.stress,
                "hunger": bem_estar.hunger,
                "satiety": bem_estar.satiety,
                "symptoms": json.loads(bem_estar.symptoms_json or "[]"),
            }
            if bem_estar
            else None
        ),
    }