from datetime import date, datetime, timezone
from typing import Optional

from sqlalchemy import (
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class AuditMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )


class UserProfile(AuditMixin, Base):
    __tablename__ = "user_profile"

    user_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    role: Mapped[str] = mapped_column(String(20), default="paciente", nullable=False)
    birth_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    sex: Mapped[str] = mapped_column(String(1), nullable=False)
    height_cm: Mapped[float] = mapped_column(Float, nullable=False)
    water_goal_ml: Mapped[int] = mapped_column(Integer, default=3500, nullable=False)
    protein_goal_g: Mapped[float] = mapped_column(Float, default=160.0, nullable=False)
    deficit_target_kcal: Mapped[float] = mapped_column(Float, default=500.0, nullable=False)


class ProfessionalPatient(AuditMixin, Base):
    __tablename__ = "professional_patient"
    __table_args__ = (
        UniqueConstraint("professional_id", "patient_id", name="uq_prof_patient"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    professional_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("user_profile.user_id", ondelete="CASCADE"), nullable=False, index=True
    )
    patient_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("user_profile.user_id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(String(20), default="pendente", nullable=False)


class MonthlyCheckin(AuditMixin, Base):
    __tablename__ = "monthly_checkin"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("user_profile.user_id", ondelete="CASCADE"), nullable=False, index=True
    )
    date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    weight_kg: Mapped[float] = mapped_column(Float, nullable=False)
    waist_cm: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    hip_cm: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    neck_cm: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    arm_cm: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    thigh_cm: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    body_fat_pct: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    lean_mass_kg: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    tmb_avg: Mapped[float] = mapped_column(Float, nullable=False)
    tmb_min: Mapped[float] = mapped_column(Float, nullable=False)
    tmb_max: Mapped[float] = mapped_column(Float, nullable=False)
    tmb_std: Mapped[float] = mapped_column(Float, nullable=False)
    formulas_count: Mapped[int] = mapped_column(Integer, nullable=False)


class DailyWellness(AuditMixin, Base):
    __tablename__ = "daily_wellness"

    user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("user_profile.user_id", ondelete="CASCADE"), primary_key=True
    )
    date_key: Mapped[str] = mapped_column(String(10), primary_key=True)
    sleep_hours: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    sleep_quality: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    mood: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    anxiety: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    stress: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    hunger: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    satiety: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    symptoms_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)


class MealLog(AuditMixin, Base):
    __tablename__ = "meal_log"
    __table_args__ = (Index("ix_meal_user_ts", "user_id", "timestamp"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("user_profile.user_id", ondelete="CASCADE"), nullable=False
    )
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    meal_type: Mapped[str] = mapped_column(String(30), default="OUTRO", nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    photo_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    audio_transcript: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    kcal_min: Mapped[float] = mapped_column(Float, nullable=False)
    kcal_max: Mapped[float] = mapped_column(Float, nullable=False)
    protein_g: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    carbs_g: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    fat_g: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    confidence_pct: Mapped[int] = mapped_column(Integer, default=75, nullable=False)
    satiety_post: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    detected_items_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)


class WaterLog(AuditMixin, Base):
    __tablename__ = "water_log"
    __table_args__ = (Index("ix_water_user_ts", "user_id", "timestamp"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("user_profile.user_id", ondelete="CASCADE"), nullable=False
    )
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    amount_ml: Mapped[int] = mapped_column(Integer, nullable=False)


class ActivityLog(AuditMixin, Base):
    __tablename__ = "activity_log"
    __table_args__ = (Index("ix_activity_user_ts", "user_id", "timestamp"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("user_profile.user_id", ondelete="CASCADE"), nullable=False
    )
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    type: Mapped[str] = mapped_column(String(80), nullable=False)
    duration_min: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    intensity: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    kcal_manual: Mapped[float] = mapped_column(Float, nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class GoalCycle(AuditMixin, Base):
    __tablename__ = "goal_cycle"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("user_profile.user_id", ondelete="CASCADE"), nullable=False, index=True
    )
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    primary_goal: Mapped[str] = mapped_column(Text, nullable=False)
    secondary_goal: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    deficit_target_kcal: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    daily_checks_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="ativo", nullable=False)


class WeeklyReport(AuditMixin, Base):
    __tablename__ = "weekly_report"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("user_profile.user_id", ondelete="CASCADE"), nullable=False, index=True
    )
    week_start: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    narrative: Mapped[str] = mapped_column(Text, nullable=False)
    specialists_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    correlations_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    recommendations_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    pdf_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)