import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

DB_PATH = Path(__file__).resolve().parent.parent / "restart.db"


def _database_url() -> str:
    url = os.getenv("DATABASE_URL", "").strip()
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    return url


def usa_postgres() -> bool:
    return bool(_database_url())


def placeholder() -> str:
    return "%s" if usa_postgres() else "?"


@contextmanager
def get_connection():
    if usa_postgres():
        import psycopg2
        from psycopg2.extras import RealDictCursor

        conn = psycopg2.connect(_database_url(), cursor_factory=RealDictCursor)
    else:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row

    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _garantir_coluna(cur, tabela: str, coluna: str, definicao: str) -> None:
    if usa_postgres():
        cur.execute(f"ALTER TABLE {tabela} ADD COLUMN IF NOT EXISTS {coluna} {definicao}")
        return

    cur.execute(f"PRAGMA table_info({tabela})")
    colunas_existentes = {row["name"] for row in cur.fetchall()}
    if coluna not in colunas_existentes:
        cur.execute(f"ALTER TABLE {tabela} ADD COLUMN {coluna} {definicao}")


def init_db() -> None:
    pk_auto = "SERIAL PRIMARY KEY" if usa_postgres() else "INTEGER PRIMARY KEY AUTOINCREMENT"
    p = placeholder()

    tabelas = [
        """
        CREATE TABLE IF NOT EXISTS perfil (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            nome TEXT NOT NULL,
            peso_kg REAL NOT NULL,
            altura_cm REAL NOT NULL,
            idade INTEGER NOT NULL,
            sexo TEXT NOT NULL,
            tmb_travada REAL NOT NULL,
            meta_proteina_g REAL NOT NULL,
            meta_agua_ml INTEGER NOT NULL,
            deficit_alvo_min REAL DEFAULT 300,
            deficit_alvo_max REAL DEFAULT 600,
            deficit_limite_agressivo REAL DEFAULT 1000
        )
        """,
        f"""
        CREATE TABLE IF NOT EXISTS refeicoes (
            id {pk_auto},
            data TEXT NOT NULL,
            hora TEXT NOT NULL,
            descricao TEXT NOT NULL,
            calorias REAL NOT NULL,
            calorias_min REAL,
            calorias_max REAL,
            proteina_g REAL NOT NULL,
            carboidrato_g REAL DEFAULT 0,
            gordura_g REAL DEFAULT 0,
            confianca INTEGER DEFAULT 100,
            tipo_refeicao TEXT DEFAULT 'OUTRO',
            itens_json TEXT DEFAULT '[]'
        )
        """,
        f"""
        CREATE TABLE IF NOT EXISTS hidratacao (
            id {pk_auto},
            data TEXT NOT NULL,
            hora TEXT NOT NULL,
            ml INTEGER NOT NULL
        )
        """,
        f"""
        CREATE TABLE IF NOT EXISTS atividades (
            id {pk_auto},
            data TEXT NOT NULL,
            hora TEXT NOT NULL,
            descricao TEXT NOT NULL,
            calorias_gastas REAL NOT NULL
        )
        """,
    ]

    with get_connection() as conn:
        cur = conn.cursor()
        for sql in tabelas:
            cur.execute(sql)

        _garantir_coluna(cur, "perfil", "deficit_alvo_min", "REAL DEFAULT 300")
        _garantir_coluna(cur, "perfil", "deficit_alvo_max", "REAL DEFAULT 600")
        _garantir_coluna(cur, "perfil", "deficit_limite_agressivo", "REAL DEFAULT 1000")

        _garantir_coluna(cur, "refeicoes", "calorias_min", "REAL")
        _garantir_coluna(cur, "refeicoes", "calorias_max", "REAL")
        _garantir_coluna(cur, "refeicoes", "tipo_refeicao", "TEXT DEFAULT 'OUTRO'")
        _garantir_coluna(cur, "refeicoes", "itens_json", "TEXT DEFAULT '[]'")

        cur.execute("UPDATE perfil SET deficit_alvo_min = 300 WHERE deficit_alvo_min IS NULL")
        cur.execute("UPDATE perfil SET deficit_alvo_max = 600 WHERE deficit_alvo_max IS NULL")
        cur.execute("UPDATE perfil SET deficit_limite_agressivo = 1000 WHERE deficit_limite_agressivo IS NULL")
        cur.execute("UPDATE refeicoes SET calorias_min = calorias WHERE calorias_min IS NULL")
        cur.execute("UPDATE refeicoes SET calorias_max = calorias WHERE calorias_max IS NULL")
        cur.execute("UPDATE refeicoes SET tipo_refeicao = 'OUTRO' WHERE tipo_refeicao IS NULL")
        cur.execute("UPDATE refeicoes SET itens_json = '[]' WHERE itens_json IS NULL")

        cur.execute("SELECT 1 FROM perfil WHERE id = 1")
        existe = cur.fetchone()
        if not existe:
            cur.execute(
                f"""
                INSERT INTO perfil (
                    id, nome, peso_kg, altura_cm, idade, sexo,
                    tmb_travada, meta_proteina_g, meta_agua_ml,
                    deficit_alvo_min, deficit_alvo_max, deficit_limite_agressivo
                ) VALUES ({p}, {p}, {p}, {p}, {p}, {p}, {p}, {p}, {p}, {p}, {p}, {p})
                """,
                (1, "Hiago", 175.0, 183.0, 31, "M", 2700.0, 180.0, 4000, 300.0, 600.0, 1000.0),
            )