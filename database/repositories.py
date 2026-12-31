import json
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from database.models import (
    ActivityLog,
    DailyWellness,
    GoalCycle,
    MealLog,
    MonthlyCheckin,
    ProfessionalPatient,
    UserProfile,
    WaterLog,
    WeeklyReport,
)
from domain.guardrails import (
    validar_ciclo_dias,
    validar_meta_deficit,
    validar_meta_processo,
)
from domain.tmb_engine import calcular_tmb_completo


def criar_ou_atualizar_perfil(
    session: Session,
    user_id: str,
    name: str,
    sex: str,
    height_cm: float,
    birth_date: Optional[date] = None,
    role: str = "paciente",
    water_goal_ml: int = 3500,
    protein_goal_g: float = 160.0,
    deficit_target_kcal: float = 500.0,
) -> UserProfile:
    if role not in ("paciente", "profissional"):
        raise ValueError("Papel de usuario invalido. Use 'paciente' ou 'profissional'.")

    validacao_deficit = validar_meta_deficit(deficit_target_kcal)
    if not validacao_deficit["aprovado"]:
        raise ValueError(validacao_deficit["motivo"])

    perfil = session.get(UserProfile, user_id)
    if perfil is None:
        perfil = UserProfile(
            user_id=user_id,
            name=name,
            role=role,
            birth_date=birth_date,
            sex=sex.strip().upper()[0],
            height_cm=height_cm,
            water_goal_ml=water_goal_ml,
            protein_goal_g=protein_goal_g,
            deficit_target_kcal=deficit_target_kcal,
        )
        session.add(perfil)
    else:
        perfil.name = name
        perfil.role = role
        perfil.birth_date = birth_date
        perfil.sex = sex.strip().upper()[0]
        perfil.height_cm = height_cm
        perfil.water_goal_ml = water_goal_ml
        perfil.protein_goal_g = protein_goal_g
        perfil.deficit_target_kcal = deficit_target_kcal

    session.flush()
    return perfil


def vincular_profissional_paciente(
    session: Session,
    professional_id: str,
    patient_id: str,
    status: str = "pendente",
) -> ProfessionalPatient:
    if status not in ("pendente", "ativo", "revogado"):
        raise ValueError("Status de vinculo invalido.")
    if professional_id == patient_id:
        raise ValueError("Profissional e paciente devem ser contas diferentes.")

    stmt = select(ProfessionalPatient).where(
        ProfessionalPatient.professional_id == professional_id,
        ProfessionalPatient.patient_id == patient_id,
    )
    vinculo = session.execute(stmt).scalar_one_or_none()
    if vinculo is None:
        vinculo = ProfessionalPatient(
            professional_id=professional_id,
            patient_id=patient_id,
            status=status,
        )
        session.add(vinculo)
    else:
        vinculo.status = status

    session.flush()
    return vinculo


def listar_pacientes_do_profissional(
    session: Session,
    professional_id: str,
    apenas_ativos: bool = True,
) -> List[UserProfile]:
    stmt = (
        select(UserProfile)
        .join(ProfessionalPatient, ProfessionalPatient.patient_id == UserProfile.user_id)
        .where(ProfessionalPatient.professional_id == professional_id)
    )
    if apenas_ativos:
        stmt = stmt.where(ProfessionalPatient.status == "ativo")
    return list(session.execute(stmt).scalars().all())


def registrar_checkin_mensal(
    session: Session,
    user_id: str,
    data_checkin: date,
    weight_kg: float,
    idade: int,
    waist_cm: Optional[float] = None,
    hip_cm: Optional[float] = None,
    neck_cm: Optional[float] = None,
    arm_cm: Optional[float] = None,
    thigh_cm: Optional[float] = None,
    body_fat_pct: Optional[float] = None,
    lean_mass_kg: Optional[float] = None,
) -> MonthlyCheckin:
    perfil = session.get(UserProfile, user_id)
    if perfil is None:
        raise ValueError(f"Perfil '{user_id}' nao encontrado.")

    tmb = calcular_tmb_completo(
        peso_kg=weight_kg,
        altura_cm=perfil.height_cm,
        idade=idade,
        sexo=perfil.sex,
        body_fat_pct=body_fat_pct,
        lean_mass_kg=lean_mass_kg,
        pescoco_cm=neck_cm,
        cintura_cm=waist_cm,
        quadril_cm=hip_cm,
    )

    checkin = MonthlyCheckin(
        user_id=user_id,
        date=data_checkin,
        weight_kg=weight_kg,
        waist_cm=waist_cm,
        hip_cm=hip_cm,
        neck_cm=neck_cm,
        arm_cm=arm_cm,
        thigh_cm=thigh_cm,
        body_fat_pct=tmb["body_fat_pct"],
        lean_mass_kg=tmb["lean_mass_kg"],
        tmb_avg=tmb["tmb_avg"],
        tmb_min=tmb["tmb_min"],
        tmb_max=tmb["tmb_max"],
        tmb_std=tmb["tmb_std"],
        formulas_count=tmb["formulas_count"],
    )
    session.add(checkin)
    session.flush()
    return checkin


def listar_checkins_mensais(session: Session, user_id: str) -> List[MonthlyCheckin]:
    stmt = (
        select(MonthlyCheckin)
        .where(MonthlyCheckin.user_id == user_id)
        .order_by(MonthlyCheckin.date.desc(), MonthlyCheckin.id.desc())
    )
    return list(session.execute(stmt).scalars().all())


def salvar_bem_estar_diario(
    session: Session,
    user_id: str,
    date_key: str,
    sleep_hours: Optional[float] = None,
    sleep_quality: Optional[int] = None,
    mood: Optional[int] = None,
    anxiety: Optional[int] = None,
    stress: Optional[int] = None,
    hunger: Optional[int] = None,
    satiety: Optional[int] = None,
    symptoms: Optional[List[str]] = None,
) -> DailyWellness:
    registro = session.get(DailyWellness, (user_id, date_key))
    if registro is None:
        registro = DailyWellness(user_id=user_id, date_key=date_key)
        session.add(registro)

    if sleep_hours is not None:
        registro.sleep_hours = sleep_hours
    if sleep_quality is not None:
        registro.sleep_quality = sleep_quality
    if mood is not None:
        registro.mood = mood
    if anxiety is not None:
        registro.anxiety = anxiety
    if stress is not None:
        registro.stress = stress
    if hunger is not None:
        registro.hunger = hunger
    if satiety is not None:
        registro.satiety = satiety
    if symptoms is not None:
        registro.symptoms_json = json.dumps(symptoms, ensure_ascii=False)

    session.flush()
    return registro


def registrar_refeicao(
    session: Session,
    user_id: str,
    kcal_min: float,
    kcal_max: float,
    description: str = "",
    meal_type: str = "OUTRO",
    protein_g: float = 0.0,
    carbs_g: float = 0.0,
    fat_g: float = 0.0,
    confidence_pct: int = 75,
    satiety_post: Optional[int] = None,
    photo_path: Optional[str] = None,
    audio_transcript: Optional[str] = None,
    detected_items: Optional[List[str]] = None,
    timestamp: Optional[datetime] = None,
) -> MealLog:
    c_min, c_max = (kcal_min, kcal_max) if kcal_min <= kcal_max else (kcal_max, kcal_min)
    meal = MealLog(
        user_id=user_id,
        timestamp=timestamp or datetime.now(timezone.utc),
        meal_type=meal_type,
        description=description,
        photo_path=photo_path,
        audio_transcript=audio_transcript,
        kcal_min=c_min,
        kcal_max=c_max,
        protein_g=protein_g,
        carbs_g=carbs_g,
        fat_g=fat_g,
        confidence_pct=confidence_pct,
        satiety_post=satiety_post,
        detected_items_json=json.dumps(detected_items or [], ensure_ascii=False),
    )
    session.add(meal)
    session.flush()
    return meal


def listar_refeicoes_usuario(session: Session, user_id: str) -> List[MealLog]:
    stmt = (
        select(MealLog)
        .where(MealLog.user_id == user_id)
        .order_by(MealLog.timestamp.desc(), MealLog.id.desc())
    )
    return list(session.execute(stmt).scalars().all())


def registrar_agua(
    session: Session,
    user_id: str,
    amount_ml: int,
    timestamp: Optional[datetime] = None,
) -> WaterLog:
    if amount_ml <= 0:
        raise ValueError("Quantidade de agua deve ser maior que zero.")
    log = WaterLog(
        user_id=user_id,
        timestamp=timestamp or datetime.now(timezone.utc),
        amount_ml=amount_ml,
    )
    session.add(log)
    session.flush()
    return log


def registrar_atividade(
    session: Session,
    user_id: str,
    activity_type: str,
    kcal_manual: float,
    duration_min: Optional[int] = None,
    intensity: Optional[str] = None,
    notes: Optional[str] = None,
    timestamp: Optional[datetime] = None,
) -> ActivityLog:
    if kcal_manual < 0:
        raise ValueError("Gasto calorico nao pode ser negativo.")
    log = ActivityLog(
        user_id=user_id,
        timestamp=timestamp or datetime.now(timezone.utc),
        type=activity_type,
        duration_min=duration_min,
        intensity=intensity,
        kcal_manual=kcal_manual,
        notes=notes,
    )
    session.add(log)
    session.flush()
    return log


def criar_ciclo_meta(
    session: Session,
    user_id: str,
    start_date: date,
    end_date: date,
    primary_goal: str,
    secondary_goal: Optional[str] = None,
    deficit_target_kcal: Optional[float] = None,
) -> GoalCycle:
    dias_ciclo = (end_date - start_date).days + 1
    validacao_ciclo = validar_ciclo_dias(dias_ciclo)
    if not validacao_ciclo["aprovado"]:
        raise ValueError(validacao_ciclo["motivo"])

    validacao_meta = validar_meta_processo(primary_goal, dias_ciclo=dias_ciclo)
    if not validacao_meta["aprovado"]:
        raise ValueError(validacao_meta["motivo"])

    if deficit_target_kcal is not None:
        validacao_deficit = validar_meta_deficit(deficit_target_kcal)
        if not validacao_deficit["aprovado"]:
            raise ValueError(validacao_deficit["motivo"])

    ciclo = GoalCycle(
        user_id=user_id,
        start_date=start_date,
        end_date=end_date,
        primary_goal=primary_goal,
        secondary_goal=secondary_goal,
        deficit_target_kcal=deficit_target_kcal,
        status="ativo",
    )
    session.add(ciclo)
    session.flush()
    return ciclo


def salvar_relatorio_semanal(
    session: Session,
    user_id: str,
    week_start: date,
    narrative: str,
    specialists: Optional[List[Dict[str, Any]]] = None,
    correlations: Optional[List[Dict[str, Any]]] = None,
    recommendations: Optional[List[Dict[str, Any]]] = None,
    pdf_path: Optional[str] = None,
) -> WeeklyReport:
    report = WeeklyReport(
        user_id=user_id,
        week_start=week_start,
        narrative=narrative,
        specialists_json=json.dumps(specialists or [], ensure_ascii=False),
        correlations_json=json.dumps(correlations or [], ensure_ascii=False),
        recommendations_json=json.dumps(recommendations or [], ensure_ascii=False),
        pdf_path=pdf_path,
    )
    session.add(report)
    session.flush()
    return report

def obter_ultimo_checkin(session: Session, user_id: str) -> Optional[MonthlyCheckin]:
    stmt = (
        select(MonthlyCheckin)
        .where(MonthlyCheckin.user_id == user_id)
        .order_by(MonthlyCheckin.date.desc(), MonthlyCheckin.id.desc())
        .limit(1)
    )
    return session.execute(stmt).scalar_one_or_none()


def atualizar_refeicao(
    session: Session,
    user_id: str,
    meal_id: int,
    kcal_min: float,
    kcal_max: float,
    description: Optional[str] = None,
    meal_type: Optional[str] = None,
    protein_g: Optional[float] = None,
    carbs_g: Optional[float] = None,
    fat_g: Optional[float] = None,
    confidence_pct: Optional[int] = None,
    satiety_post: Optional[int] = None,
    detected_items: Optional[List[str]] = None,
) -> MealLog:
    meal = session.get(MealLog, meal_id)
    if meal is None or meal.user_id != user_id:
        raise ValueError("Refeicao nao encontrada para este usuario.")

    c_min, c_max = (kcal_min, kcal_max) if kcal_min <= kcal_max else (kcal_max, kcal_min)
    meal.kcal_min = c_min
    meal.kcal_max = c_max
    if description is not None:
        meal.description = description
    if meal_type is not None:
        meal.meal_type = meal_type
    if protein_g is not None:
        meal.protein_g = protein_g
    if carbs_g is not None:
        meal.carbs_g = carbs_g
    if fat_g is not None:
        meal.fat_g = fat_g
    if confidence_pct is not None:
        meal.confidence_pct = confidence_pct
    if satiety_post is not None:
        meal.satiety_post = satiety_post
    if detected_items is not None:
        meal.detected_items_json = json.dumps(detected_items, ensure_ascii=False)

    session.flush()
    return meal
