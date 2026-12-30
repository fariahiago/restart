from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from persistencia.db import get_connection, placeholder, usa_postgres

FUSO_BR = timezone(timedelta(hours=-3))


def _agora() -> tuple[str, str]:
    now = datetime.now(FUSO_BR)
    return now.strftime("%Y-%m-%d"), now.strftime("%H:%M")


def _executar_insert(cur, sql_base: str, params: tuple) -> int:
    if usa_postgres():
        cur.execute(sql_base + " RETURNING id", params)
        row = cur.fetchone()
        return int(row["id"])
    cur.execute(sql_base, params)
    return int(cur.lastrowid)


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
    data: Optional[str] = None,
) -> int:
    data_atual, hora_atual = _agora()
    data_reg = data or data_atual
    p = placeholder()
    sql = f"""
        INSERT INTO refeicoes (
            data, hora, descricao, calorias, proteina_g,
            carboidrato_g, gordura_g, confianca
        ) VALUES ({p}, {p}, {p}, {p}, {p}, {p}, {p}, {p})
    """
    with get_connection() as conn:
        cur = conn.cursor()
        return _executar_insert(
            cur,
            sql,
            (data_reg, hora_atual, descricao, calorias, proteina_g, carboidrato_g, gordura_g, confianca),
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
            f"SELECT id, hora, descricao, calorias, proteina_g FROM refeicoes WHERE data = {p} ORDER BY id DESC",
            (data_reg,),
        )
        lista_refeicoes: List[Dict[str, Any]] = [
            {
                "id": int(r["id"]),
                "hora": r["hora"],
                "descricao": r["descricao"],
                "calorias": float(r["calorias"]),
                "proteina_g": float(r["proteina_g"]),
            }
            for r in cur.fetchall()
        ]

    tmb = float(perfil.get("tmb_travada", 2700.0))
    calorias_treino = float(ativ["calorias_treino"])
    gasto_total = tmb + calorias_treino
    ingerido = float(ref["calorias_ingeridas"])
    saldo = gasto_total - ingerido

    return {
        "data": data_reg,
        "tmb_base": tmb,
        "calorias_treino": round(calorias_treino, 1),
        "gasto_total": round(gasto_total, 1),
        "calorias_ingeridas": round(ingerido, 1),
        "saldo_calorico": round(saldo, 1),
        "proteina_g": round(float(ref["proteina_total"]), 1),
        "meta_proteina_g": float(perfil.get("meta_proteina_g", 180.0)),
        "agua_ml": int(agua["agua_ml"]),
        "meta_agua_ml": int(perfil.get("meta_agua_ml", 4000)),
        "refeicoes": lista_refeicoes,
    }