from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from agents.onboarding import obter_estado_onboarding
from database.queries_hoje import obter_resumo_dia
from database.session import DEFAULT_USER_ID, get_session, init_database
from graph.workflow import executar_fluxo

app = FastAPI(title="Restart v2 API")

BASE_DIR = Path(__file__).resolve().parent
HTML_V2_PATH = BASE_DIR / "static" / "v2.html"


@app.on_event("startup")
def startup() -> None:
    init_database()


def _resolver_user_id(x_user_id: Optional[str]) -> str:
    return (x_user_id or DEFAULT_USER_ID).strip() or DEFAULT_USER_ID


class OnboardingIn(BaseModel):
    name: str
    sex: str
    height_cm: float
    weight_kg: float
    idade: Optional[int] = None
    birth_date: Optional[str] = None
    waist_cm: Optional[float] = None
    hip_cm: Optional[float] = None
    neck_cm: Optional[float] = None
    water_goal_ml: int = 3500
    protein_goal_g: float = 160.0
    deficit_target_kcal: float = 500.0


class CicloIn(BaseModel):
    dias_ciclo: int
    primary_goal: str
    secondary_goal: Optional[str] = None
    deficit_target_kcal: Optional[float] = None


class RefeicaoIn(BaseModel):
    texto: Optional[str] = None
    description: Optional[str] = None
    meal_type: str = "OUTRO"
    kcal_min: Optional[float] = None
    kcal_max: Optional[float] = None
    protein_g: float = 0.0
    carbs_g: float = 0.0
    fat_g: float = 0.0
    satiety_post: Optional[int] = None
    usar_llm: bool = True


class AguaIn(BaseModel):
    amount_ml: int


class AtividadeIn(BaseModel):
    texto: Optional[str] = None
    type: Optional[str] = None
    duration_min: Optional[int] = None
    intensity: Optional[str] = None
    kcal_manual: Optional[float] = None
    notes: Optional[str] = None
    usar_llm: bool = True


class BemEstarIn(BaseModel):
    date_key: Optional[str] = None
    sleep_hours: Optional[float] = None
    sleep_quality: Optional[int] = None
    mood: Optional[int] = None
    anxiety: Optional[int] = None
    stress: Optional[int] = None
    hunger: Optional[int] = None
    satiety: Optional[int] = None
    symptoms: List[str] = []


@app.get("/")
def pagina_inicial():
    if not HTML_V2_PATH.exists():
        raise HTTPException(status_code=404, detail="Arquivo ui/static/v2.html nao encontrado.")
    return FileResponse(HTML_V2_PATH)


@app.get("/api/v2/hoje")
def api_hoje(date_key: Optional[str] = None, x_user_id: Optional[str] = Header(default=None)):
    uid = _resolver_user_id(x_user_id)
    with get_session() as session:
        resumo = obter_resumo_dia(session, uid, date_key=date_key)
        estado_onb = obter_estado_onboarding(session, uid)
    return {"resumo": resumo, "onboarding": estado_onb}


@app.post("/api/v2/onboarding")
def api_onboarding(body: OnboardingIn, x_user_id: Optional[str] = Header(default=None)):
    uid = _resolver_user_id(x_user_id)
    payload: Dict[str, Any] = body.model_dump()
    payload["rota_forcada"] = "ONBOARDING"
    with get_session() as session:
        res = executar_fluxo(session, uid, "onboarding", payload=payload, usar_llm=False)
    return res["resultado"]


@app.post("/api/v2/ciclo")
def api_ciclo(body: CicloIn, x_user_id: Optional[str] = Header(default=None)):
    uid = _resolver_user_id(x_user_id)
    payload: Dict[str, Any] = body.model_dump()
    payload["acao"] = "criar_ciclo"
    payload["rota_forcada"] = "ONBOARDING"
    with get_session() as session:
        res = executar_fluxo(session, uid, "criar ciclo", payload=payload, usar_llm=False)
    return res["resultado"]


@app.post("/api/v2/refeicao")
def api_refeicao(body: RefeicaoIn, x_user_id: Optional[str] = Header(default=None)):
    uid = _resolver_user_id(x_user_id)
    payload: Dict[str, Any] = body.model_dump()
    payload["subtipo"] = "refeicao"
    payload["rota_forcada"] = "DAILY_LOG"
    with get_session() as session:
        res = executar_fluxo(session, uid, "registrar refeicao", payload=payload, usar_llm=body.usar_llm)
    return res["resultado"]


@app.put("/api/v2/refeicao/{meal_id}")
def api_editar_refeicao(meal_id: int, body: RefeicaoIn, x_user_id: Optional[str] = Header(default=None)):
    uid = _resolver_user_id(x_user_id)
    payload: Dict[str, Any] = body.model_dump()
    payload["subtipo"] = "corrigir_refeicao"
    payload["meal_id"] = meal_id
    payload["rota_forcada"] = "DAILY_LOG"
    with get_session() as session:
        res = executar_fluxo(session, uid, "corrigir refeicao", payload=payload, usar_llm=body.usar_llm)
    return res["resultado"]


@app.post("/api/v2/agua")
def api_agua(body: AguaIn, x_user_id: Optional[str] = Header(default=None)):
    uid = _resolver_user_id(x_user_id)
    payload = {"subtipo": "agua", "amount_ml": body.amount_ml, "rota_forcada": "DAILY_LOG"}
    with get_session() as session:
        res = executar_fluxo(session, uid, "agua", payload=payload, usar_llm=False)
    return res["resultado"]


@app.post("/api/v2/atividade")
def api_atividade(body: AtividadeIn, x_user_id: Optional[str] = Header(default=None)):
    uid = _resolver_user_id(x_user_id)
    payload: Dict[str, Any] = body.model_dump()
    payload["subtipo"] = "atividade"
    payload["rota_forcada"] = "DAILY_LOG"
    with get_session() as session:
        res = executar_fluxo(session, uid, "atividade", payload=payload, usar_llm=body.usar_llm)
    return res["resultado"]


@app.post("/api/v2/bem-estar")
def api_bem_estar(body: BemEstarIn, x_user_id: Optional[str] = Header(default=None)):
    uid = _resolver_user_id(x_user_id)
    payload: Dict[str, Any] = body.model_dump()
    payload["subtipo"] = "bem_estar"
    payload["rota_forcada"] = "DAILY_LOG"
    with get_session() as session:
        res = executar_fluxo(session, uid, "bem estar", payload=payload, usar_llm=False)
    return res["resultado"]