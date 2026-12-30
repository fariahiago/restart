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
            meta_agua_ml INTEGER NOT NULL
        )
        """,
        f"""
        CREATE TABLE IF NOT EXISTS refeicoes (
            id {pk_auto},
            data TEXT NOT NULL,
            hora TEXT NOT NULL,
            descricao TEXT NOT NULL,
            calorias REAL NOT NULL,
            proteina_g REAL NOT NULL,
            carboidrato_g REAL DEFAULT 0,
            gordura_g REAL DEFAULT 0,
            confianca INTEGER DEFAULT 100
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

        cur.execute("SELECT 1 FROM perfil WHERE id = 1")
        existe = cur.fetchone()
        if not existe:
            cur.execute(
                f"""
                INSERT INTO perfil (
                    id, nome, peso_kg, altura_cm, idade, sexo,
                    tmb_travada, meta_proteina_g, meta_agua_ml
                ) VALUES ({p}, {p}, {p}, {p}, {p}, {p}, {p}, {p}, {p})
                """,
                (1, "Hiago", 175.0, 183.0, 31, "M", 2700.0, 180.0, 4000),
            )