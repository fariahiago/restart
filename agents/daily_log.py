from datetime import datetime, timedelta, timezone
from typing import Any, Dict

from sqlalchemy.orm import Session

from core.agente_rotina import analisar_atividade, analisar_refeicao
from database.repositories import (
    atualizar_refeicao,
    obter_ultimo_checkin,
    registrar_agua,
    registrar_atividade,
    registrar_refeicao,
    salvar_bem_estar_diario,
)

FUSO_BR = timezone(timedelta(hours=-3))


def _data_hoje_br() -> str:
    return datetime.now(FUSO_BR).strftime("%Y-%m-%d")


def processar_rotina_diaria(
    session: Session,
    user_id: str,
    payload: Dict[str, Any],
    usar_llm: bool = True,
) -> Dict[str, Any]:
    subtipo = str(payload.get("subtipo") or "refeicao").lower()

    if subtipo == "agua":
        ml = int(payload.get("amount_ml") or payload.get("ml") or 0)
        log = registrar_agua(session=session, user_id=user_id, amount_ml=ml)
        return {
            "aprovado": True,
            "subtipo": "agua",
            "id": log.id,
            "mensagem": f"+{ml} ml de agua registrados.",
        }

    if subtipo == "bem_estar":
        date_key = str(payload.get("date_key") or _data_hoje_br())
        registro = salvar_bem_estar_diario(
            session=session,
            user_id=user_id,
            date_key=date_key,
            sleep_hours=payload.get("sleep_hours"),
            sleep_quality=payload.get("sleep_quality"),
            mood=payload.get("mood"),
            anxiety=payload.get("anxiety"),
            stress=payload.get("stress"),
            hunger=payload.get("hunger"),
            satiety=payload.get("satiety"),
            symptoms=payload.get("symptoms"),
        )
        return {
            "aprovado": True,
            "subtipo": "bem_estar",
            "date_key": registro.date_key,
            "mensagem": f"Check-in diario de bem-estar salvo para {registro.date_key}.",
        }

    if subtipo == "atividade":
        texto = str(payload.get("texto") or payload.get("type") or "").strip()
        kcal_manual = payload.get("kcal_manual")
        if kcal_manual is None and usar_llm and texto:
            ultimo = obter_ultimo_checkin(session, user_id)
            peso_kg = ultimo.weight_kg if ultimo else 90.0
            analise = analisar_atividade(texto=texto, peso_kg=peso_kg)
            kcal_manual = analise["calorias_gastas"]
            activity_type = analise["descricao"]
        else:
            kcal_manual = float(kcal_manual or 0.0)
            activity_type = str(payload.get("type") or texto or "Atividade fisica")

        log = registrar_atividade(
            session=session,
            user_id=user_id,
            activity_type=activity_type,
            kcal_manual=float(kcal_manual),
            duration_min=payload.get("duration_min"),
            intensity=payload.get("intensity"),
            notes=payload.get("notes"),
        )
        return {
            "aprovado": True,
            "subtipo": "atividade",
            "id": log.id,
            "kcal_manual": log.kcal_manual,
            "mensagem": f"Atividade registrada: {log.type} ({round(log.kcal_manual)} kcal).",
        }

    if subtipo == "corrigir_refeicao":
        meal_id = int(payload["meal_id"])
        texto_correcao = str(payload.get("texto") or "").strip()
        if payload.get("kcal_min") is None and usar_llm and texto_correcao:
            analise = analisar_refeicao(texto=texto_correcao)
            meal = atualizar_refeicao(
                session=session,
                user_id=user_id,
                meal_id=meal_id,
                kcal_min=analise["calories_min"],
                kcal_max=analise["calories_max"],
                description=analise["descricao"],
                meal_type=analise["meal_type"],
                protein_g=analise["protein_g"],
                carbs_g=analise["carbs_g"],
                fat_g=analise["fat_g"],
                confidence_pct=analise["confidence_pct"],
                satiety_post=payload.get("satiety_post"),
                detected_items=analise["detected_items"],
            )
        else:
            meal = atualizar_refeicao(
                session=session,
                user_id=user_id,
                meal_id=meal_id,
                kcal_min=float(payload["kcal_min"]),
                kcal_max=float(payload["kcal_max"]),
                description=payload.get("description"),
                meal_type=payload.get("meal_type"),
                protein_g=payload.get("protein_g"),
                carbs_g=payload.get("carbs_g"),
                fat_g=payload.get("fat_g"),
                confidence_pct=payload.get("confidence_pct"),
                satiety_post=payload.get("satiety_post"),
                detected_items=payload.get("detected_items"),
            )
        return {
            "aprovado": True,
            "subtipo": "corrigir_refeicao",
            "id": meal.id,
            "kcal_min": meal.kcal_min,
            "kcal_max": meal.kcal_max,
            "mensagem": f"Refeicao atualizada: {round(meal.kcal_min)} a {round(meal.kcal_max)} kcal.",
        }

    texto = str(payload.get("texto") or payload.get("description") or "").strip()
    if payload.get("kcal_min") is None and usar_llm and texto:
        analise = analisar_refeicao(texto=texto)
        meal = registrar_refeicao(
            session=session,
            user_id=user_id,
            kcal_min=analise["calories_min"],
            kcal_max=analise["calories_max"],
            description=analise["descricao"],
            meal_type=analise["meal_type"],
            protein_g=analise["protein_g"],
            carbs_g=analise["carbs_g"],
            fat_g=analise["fat_g"],
            confidence_pct=analise["confidence_pct"],
            satiety_post=payload.get("satiety_post"),
            audio_transcript=analise.get("transcript") or texto,
            detected_items=analise["detected_items"],
        )
    else:
        c_min = float(payload.get("kcal_min", 0.0))
        c_max = float(payload.get("kcal_max", c_min))
        meal = registrar_refeicao(
            session=session,
            user_id=user_id,
            kcal_min=c_min,
            kcal_max=c_max,
            description=str(payload.get("description") or texto or "Refeicao"),
            meal_type=str(payload.get("meal_type") or "OUTRO"),
            protein_g=float(payload.get("protein_g", 0.0)),
            carbs_g=float(payload.get("carbs_g", 0.0)),
            fat_g=float(payload.get("fat_g", 0.0)),
            confidence_pct=int(payload.get("confidence_pct", 80)),
            satiety_post=payload.get("satiety_post"),
            audio_transcript=payload.get("audio_transcript"),
            detected_items=payload.get("detected_items"),
        )

    return {
        "aprovado": True,
        "subtipo": "refeicao",
        "id": meal.id,
        "kcal_min": meal.kcal_min,
        "kcal_max": meal.kcal_max,
        "protein_g": meal.protein_g,
        "mensagem": f"Refeicao salva: {round(meal.kcal_min)} a {round(meal.kcal_max)} kcal e {round(meal.protein_g)}g de proteina.",
    }