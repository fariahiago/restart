from datetime import date, timedelta
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session

from database.models import UserProfile
from database.repositories import (
    criar_ciclo_meta,
    criar_ou_atualizar_perfil,
    obter_ultimo_checkin,
    registrar_checkin_mensal,
)
from domain.guardrails import (
    classificar_escala_deficit,
    validar_ciclo_dias,
    validar_meta_deficit,
    validar_meta_processo,
)


def calcular_idade(birth_date: date, referencia: Optional[date] = None) -> int:
    hoje = referencia or date.today()
    idade = hoje.year - birth_date.year
    if (hoje.month, hoje.day) < (birth_date.month, birth_date.day):
        idade -= 1
    return idade


def obter_estado_onboarding(
    session: Session,
    user_id: str,
    referencia: Optional[date] = None,
) -> Dict[str, Any]:
    hoje = referencia or date.today()
    perfil = session.get(UserProfile, user_id)
    ultimo = obter_ultimo_checkin(session, user_id) if perfil else None

    if perfil is None:
        return {
            "onboarding_concluido": False,
            "checkin_mensal_pendente": True,
            "dias_desde_ultimo_checkin": None,
            "dados_preenchidos": {},
        }

    dias_passados = (hoje - ultimo.date).days if ultimo else None
    pendente = (ultimo is None) or (dias_passados is not None and dias_passados >= 30)

    dados_preenchidos = {
        "name": perfil.name,
        "sex": perfil.sex,
        "height_cm": perfil.height_cm,
        "birth_date": perfil.birth_date.isoformat() if perfil.birth_date else None,
        "water_goal_ml": perfil.water_goal_ml,
        "protein_goal_g": perfil.protein_goal_g,
        "deficit_target_kcal": perfil.deficit_target_kcal,
    }
    if ultimo:
        dados_preenchidos.update(
            {
                "weight_kg": ultimo.weight_kg,
                "waist_cm": ultimo.waist_cm,
                "hip_cm": ultimo.hip_cm,
                "neck_cm": ultimo.neck_cm,
                "arm_cm": ultimo.arm_cm,
                "thigh_cm": ultimo.thigh_cm,
                "body_fat_pct": ultimo.body_fat_pct,
                "lean_mass_kg": ultimo.lean_mass_kg,
                "tmb_avg": ultimo.tmb_avg,
                "formulas_count": ultimo.formulas_count,
                "ultimo_checkin_data": ultimo.date.isoformat(),
            }
        )

    return {
        "onboarding_concluido": ultimo is not None,
        "checkin_mensal_pendente": pendente,
        "dias_desde_ultimo_checkin": dias_passados,
        "dados_preenchidos": dados_preenchidos,
    }


def processar_onboarding_ou_checkin(
    session: Session,
    user_id: str,
    payload: Dict[str, Any],
) -> Dict[str, Any]:
    acao = payload.get("acao", "avaliacao")

    if acao == "criar_ciclo":
        return processar_criacao_ciclo(session, user_id, payload)

    obrigatorios = ["sex", "height_cm", "weight_kg"]
    faltantes = [c for c in obrigatorios if payload.get(c) is None]
    if payload.get("idade") is None and payload.get("birth_date") is None:
        faltantes.append("idade")
    if faltantes:
        return {
            "aprovado": False,
            "oferecer_explicacao": False,
            "mensagem": f"Campos obrigatorios pendentes: {', '.join(faltantes)}.",
        }

    birth_date_val: Optional[date] = None
    if payload.get("birth_date"):
        raw_bd = payload["birth_date"]
        birth_date_val = raw_bd if isinstance(raw_bd, date) else date.fromisoformat(str(raw_bd))

    idade_val = int(payload["idade"]) if payload.get("idade") is not None else calcular_idade(birth_date_val)
    deficit_alvo = float(payload.get("deficit_target_kcal", 500.0))

    val_deficit = validar_meta_deficit(deficit_alvo)
    if not val_deficit["aprovado"]:
        return {
            "aprovado": False,
            "oferecer_explicacao": val_deficit["oferecer_explicacao"],
            "mensagem": val_deficit["motivo"],
            "escala_deficit": val_deficit["escala"],
        }

    perfil = criar_ou_atualizar_perfil(
        session=session,
        user_id=user_id,
        name=str(payload.get("name") or "Usuario"),
        sex=str(payload["sex"]),
        height_cm=float(payload["height_cm"]),
        birth_date=birth_date_val,
        role=str(payload.get("role") or "paciente"),
        water_goal_ml=int(payload.get("water_goal_ml", 3500)),
        protein_goal_g=float(payload.get("protein_goal_g", 160.0)),
        deficit_target_kcal=deficit_alvo,
    )

    data_ref = payload.get("date")
    if isinstance(data_ref, str):
        data_checkin = date.fromisoformat(data_ref)
    elif isinstance(data_ref, date):
        data_checkin = data_ref
    else:
        data_checkin = date.today()

    checkin = registrar_checkin_mensal(
        session=session,
        user_id=user_id,
        data_checkin=data_checkin,
        weight_kg=float(payload["weight_kg"]),
        idade=idade_val,
        waist_cm=payload.get("waist_cm"),
        hip_cm=payload.get("hip_cm"),
        neck_cm=payload.get("neck_cm"),
        arm_cm=payload.get("arm_cm"),
        thigh_cm=payload.get("thigh_cm"),
        body_fat_pct=payload.get("body_fat_pct"),
        lean_mass_kg=payload.get("lean_mass_kg"),
    )

    return {
        "aprovado": True,
        "oferecer_explicacao": False,
        "mensagem": (
            f"Avaliacao registrada para {perfil.name}. "
            f"TMB media calculada em {round(checkin.tmb_avg)} kcal ({checkin.formulas_count} equacoes)."
        ),
        "tmb_avg": checkin.tmb_avg,
        "tmb_min": checkin.tmb_min,
        "tmb_max": checkin.tmb_max,
        "formulas_count": checkin.formulas_count,
        "body_fat_pct": checkin.body_fat_pct,
        "lean_mass_kg": checkin.lean_mass_kg,
        "escala_deficit": classificar_escala_deficit(deficit_alvo),
        "checkin_id": checkin.id,
    }


def processar_criacao_ciclo(
    session: Session,
    user_id: str,
    payload: Dict[str, Any],
) -> Dict[str, Any]:
    raw_inicio = payload.get("start_date")
    start_date = (
        raw_inicio
        if isinstance(raw_inicio, date)
        else (date.fromisoformat(raw_inicio) if raw_inicio else date.today())
    )

    if payload.get("end_date"):
        raw_fim = payload["end_date"]
        end_date = raw_fim if isinstance(raw_fim, date) else date.fromisoformat(str(raw_fim))
        dias_ciclo = (end_date - start_date).days + 1
    else:
        dias_ciclo = int(payload.get("dias_ciclo", 15))
        end_date = start_date + timedelta(days=dias_ciclo - 1)

    val_ciclo = validar_ciclo_dias(dias_ciclo)
    if not val_ciclo["aprovado"]:
        return {
            "aprovado": False,
            "oferecer_explicacao": False,
            "mensagem": val_ciclo["motivo"],
        }

    primary_goal = str(payload.get("primary_goal") or "").strip()
    val_meta = validar_meta_processo(primary_goal, dias_ciclo=dias_ciclo)
    if not val_meta["aprovado"]:
        return {
            "aprovado": False,
            "oferecer_explicacao": val_meta["oferecer_explicacao"],
            "mensagem": val_meta["motivo"],
        }

    deficit_alvo = payload.get("deficit_target_kcal")
    escala = None
    if deficit_alvo is not None:
        val_def = validar_meta_deficit(float(deficit_alvo))
        escala = val_def["escala"]
        if not val_def["aprovado"]:
            return {
                "aprovado": False,
                "oferecer_explicacao": val_def["oferecer_explicacao"],
                "mensagem": val_def["motivo"],
                "escala_deficit": escala,
            }

    ciclo = criar_ciclo_meta(
        session=session,
        user_id=user_id,
        start_date=start_date,
        end_date=end_date,
        primary_goal=primary_goal,
        secondary_goal=payload.get("secondary_goal"),
        deficit_target_kcal=float(deficit_alvo) if deficit_alvo is not None else None,
    )

    return {
        "aprovado": True,
        "oferecer_explicacao": False,
        "mensagem": f"Ciclo de {dias_ciclo} dias criado com sucesso.",
        "ciclo_id": ciclo.id,
        "dias_ciclo": dias_ciclo,
        "escala_deficit": escala,
    }