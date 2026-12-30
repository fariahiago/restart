import json
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from persistencia.db import get_connection, placeholder, usa_postgres

FUSO_BR = timezone(timedelta(hours=-3))


def _agora() -> Tuple[str, str]:
    now = datetime.now(FUSO_BR)
    return now.strftime("%Y-%m-%d"), now.strftime("%H:%M")


def _executar_insert(cur, sql_base: str, params: tuple) -> int:
    if usa_postgres():
        cur.execute(sql_base + " RETURNING id", params)
        row = cur.fetchone()
        return int(row["id"])
    cur.execute(sql_base, params)
    return int(cur.lastrowid)


def _avaliar_deficit(
    gasto_total: float,
    ingerido_medio: float,
    alvo_min: float,
    alvo_max: float,
    limite_agressivo: float,
) -> Tuple[str, str]:
    if ingerido_medio <= 0:
        return "sem_registros", "Aguardando primeiro registro alimentar do dia"

    deficit = gasto_total - ingerido_medio
    if deficit < 0:
        return "superavit", "Consumo acima do gasto estimado hoje"
    if deficit < alvo_min:
        return "deficit_leve", "Deficit leve, abaixo da faixa moderada"
    if deficit <= alvo_max:
        return "na_faixa", "Dentro da faixa de deficit moderado"
    if deficit <= limite_agressivo:
        return "deficit_elevado", "Deficit elevado, observe fome e saciedade"
    return "deficit_agressivo", "Deficit muito alto, evite restricao radical"


def obter_perfil() -> Dict[str, Any]:
    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute("SELECT * FROM perfil WHERE id = 1")
        row = cur.fetchone()
        return dict(row) if row else {}


def salvar_refeicao(
    descricao: str,
    calorias: float,
    proteina_g: float,
    carboidrato_g: float = 0.0,
    gordura_g: float = 0.0,
    confianca: int = 100,
    calorias_min: Optional[float] = None,
    calorias_max: Optional[float] = None,
    tipo_refeicao: str = "OUTRO",
    itens_detectados: Optional[List[str]] = None,
    data: Optional[str] = None,
) -> int:
    data_atual, hora_atual = _agora()
    data_reg = data or data_atual
    c_min = float(calorias if calorias_min is None else calorias_min)
    c_max = float(calorias if calorias_max is None else calorias_max)
    if c_min > c_max:
        c_min, c_max = c_max, c_min
    c_mid = round((c_min + c_max) / 2.0, 1)
    itens_json = json.dumps(itens_detectados or [], ensure_ascii=False)

    p = placeholder()
    sql = f"""
        INSERT INTO refeicoes (
            data, hora, descricao, calorias, calorias_min, calorias_max,
            proteina_g, carboidrato_g, gordura_g, confianca, tipo_refeicao, itens_json
        ) VALUES ({p}, {p}, {p}, {p}, {p}, {p}, {p}, {p}, {p}, {p}, {p}, {p})
    """
    with get_connection() as conn:
        cur = conn.cursor()
        return _executar_insert(
            cur,
            sql,
            (
                data_reg,
                hora_atual,
                descricao,
                c_mid,
                c_min,
                c_max,
                proteina_g,
                carboidrato_g,
                gordura_g,
                confianca,
                tipo_refeicao or "OUTRO",
                itens_json,
            ),
        )


def salvar_agua(ml: int, data: Optional[str] = None) -> int:
    data_atual, hora_atual = _agora()
    data_reg = data or data_atual
    p = placeholder()
    sql = f"INSERT INTO hidratacao (data, hora, ml) VALUES ({p}, {p}, {p})"
    with get_connection() as conn:
        cur = conn.cursor()
        return _executar_insert(cur, sql, (data_reg, hora_atual, ml))


def salvar_atividade(descricao: str, calorias_gastas: float, data: Optional[str] = None) -> int:
    data_atual, hora_atual = _agora()
    data_reg = data or data_atual
    p = placeholder()
    sql = f"INSERT INTO atividades (data, hora, descricao, calorias_gastas) VALUES ({p}, {p}, {p}, {p})"
    with get_connection() as conn:
        cur = conn.cursor()
        return _executar_insert(cur, sql, (data_reg, hora_atual, descricao, calorias_gastas))


def resumo_do_dia(data: Optional[str] = None) -> Dict[str, Any]:
    data_reg = data or _agora()[0]
    perfil = obter_perfil()
    p = placeholder()

    with get_connection() as conn:
        cur = conn.cursor()
        cur.execute(
            f"""
            SELECT
                COALESCE(SUM(calorias), 0) AS calorias_ingeridas,
                COALESCE(SUM(COALESCE(calorias_min, calorias)), 0) AS calorias_min,
                COALESCE(SUM(COALESCE(calorias_max, calorias)), 0) AS calorias_max,
                COALESCE(SUM(proteina_g), 0) AS proteina_total
            FROM refeicoes WHERE data = {p}
            """,
            (data_reg,),
        )
        ref = cur.fetchone()

        cur.execute(
            f"SELECT COALESCE(SUM(ml), 0) AS agua_ml FROM hidratacao WHERE data = {p}",
            (data_reg,),
        )
        agua = cur.fetchone()

        cur.execute(
            f"SELECT COALESCE(SUM(calorias_gastas), 0) AS calorias_treino FROM atividades WHERE data = {p}",
            (data_reg,),
        )
        ativ = cur.fetchone()

        cur.execute(
            f"""
            SELECT
                id, hora, descricao, calorias,
                COALESCE(calorias_min, calorias) AS calorias_min,
                COALESCE(calorias_max, calorias) AS calorias_max,
                proteina_g,
                COALESCE(tipo_refeicao, 'OUTRO') AS tipo_refeicao,
                COALESCE(itens_json, '[]') AS itens_json
            FROM refeicoes WHERE data = {p} ORDER BY id DESC
            """,
            (data_reg,),
        )
        lista_refeicoes: List[Dict[str, Any]] = []
        for r in cur.fetchall():
            try:
                itens = json.loads(r["itens_json"] or "[]")
                if not isinstance(itens, list):
                    itens = []
            except Exception:
                itens = []

            lista_refeicoes.append(
                {
                    "id": int(r["id"]),
                    "hora": r["hora"],
                    "descricao": r["descricao"],
                    "tipo_refeicao": r["tipo_refeicao"],
                    "calorias": float(r["calorias"]),
                    "calorias_min": float(r["calorias_min"]),
                    "calorias_max": float(r["calorias_max"]),
                    "proteina_g": float(r["proteina_g"]),
                    "itens_detectados": itens,
                }
            )

    tmb = float(perfil.get("tmb_travada", 2700.0))
    calorias_treino = float(ativ["calorias_treino"])
    gasto_total = tmb + calorias_treino

    ing_mid = float(ref["calorias_ingeridas"])
    ing_min = float(ref["calorias_min"])
    ing_max = float(ref["calorias_max"])

    deficit_atual = gasto_total - ing_mid
    deficit_min = gasto_total - ing_max
    deficit_max = gasto_total - ing_min

    alvo_min = float(perfil.get("deficit_alvo_min", 300.0))
    alvo_max = float(perfil.get("deficit_alvo_max", 600.0))
    limite_agressivo = float(perfil.get("deficit_limite_agressivo", 1000.0))

    status_deficit, mensagem_deficit = _avaliar_deficit(
        gasto_total=gasto_total,
        ingerido_medio=ing_mid,
        alvo_min=alvo_min,
        alvo_max=alvo_max,
        limite_agressivo=limite_agressivo,
    )

    return {
        "data": data_reg,
        "tmb_base": tmb,
        "calorias_treino": round(calorias_treino, 1),
        "gasto_total": round(gasto_total, 1),
        "calorias_ingeridas": round(ing_mid, 1),
        "calorias_ingeridas_min": round(ing_min, 1),
        "calorias_ingeridas_max": round(ing_max, 1),
        "saldo_calorico": round(deficit_atual, 1),
        "deficit_atual": round(deficit_atual, 1),
        "deficit_min": round(deficit_min, 1),
        "deficit_max": round(deficit_max, 1),
        "deficit_alvo_min": round(alvo_min, 1),
        "deficit_alvo_max": round(alvo_max, 1),
        "deficit_limite_agressivo": round(limite_agressivo, 1),
        "status_deficit": status_deficit,
        "mensagem_deficit": mensagem_deficit,
        "proteina_g": round(float(ref["proteina_total"]), 1),
        "meta_proteina_g": float(perfil.get("meta_proteina_g", 180.0)),
        "agua_ml": int(agua["agua_ml"]),
        "meta_agua_ml": int(perfil.get("meta_agua_ml", 4000)),
        "refeicoes": lista_refeicoes,
    }