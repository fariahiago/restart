import hmac
import os
from pathlib import Path
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, File, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

from persistencia.db import init_db
from persistencia.repositorios import resumo_do_dia
from pipeline.gestor import (
    registrar_agua_rapida,
    registrar_atividade_por_ia,
    registrar_por_voz,
    registrar_refeicao_por_ia,
)
from ui.pwa_icons import gerar_icone_png

load_dotenv()

WEB_DIR = Path(__file__).resolve().parent / "web"

init_db()

app = FastAPI(title="Restart API")


def verificar_acesso(x_restart_key: str = Header(default="")):
    senha = os.getenv("RESTART_SENHA", "").strip()
    if not senha:
        return
    if not hmac.compare_digest(x_restart_key, senha):
        raise HTTPException(status_code=401, detail="Senha invalida ou ausente.")


class TextoPayload(BaseModel):
    texto: str = Field(..., min_length=2)


class AguaPayload(BaseModel):
    ml: int = Field(..., gt=0, le=5000)


@app.get("/")
def pagina_inicial():
    return FileResponse(WEB_DIR / "index.html")


@app.get("/manifest.json")
def manifesto_pwa():
    return FileResponse(WEB_DIR / "manifest.json", media_type="application/manifest+json")


@app.get("/sw.js")
def service_worker():
    return FileResponse(
        WEB_DIR / "sw.js",
        media_type="application/javascript",
        headers={"Service-Worker-Allowed": "/"},
    )


@app.get("/icons/icon-192.png")
def icone_192():
    return Response(
        content=gerar_icone_png(192, False),
        media_type="image/png",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@app.get("/icons/icon-512.png")
def icone_512():
    return Response(
        content=gerar_icone_png(512, False),
        media_type="image/png",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@app.get("/icons/icon-512-maskable.png")
def icone_512_maskable():
    return Response(
        content=gerar_icone_png(512, True),
        media_type="image/png",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@app.get("/icons/apple-touch-icon.png")
def icone_apple():
    return Response(
        content=gerar_icone_png(180, False),
        media_type="image/png",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@app.get("/api/saude")
def saude():
    return {"status": "ok"}


@app.get("/api/resumo", dependencies=[Depends(verificar_acesso)])
def obter_resumo():
    return resumo_do_dia()


@app.post("/api/refeicao", dependencies=[Depends(verificar_acesso)])
def criar_refeicao(payload: TextoPayload):
    try:
        return registrar_refeicao_por_ia(texto=payload.texto.strip())
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/atividade", dependencies=[Depends(verificar_acesso)])
def criar_atividade(payload: TextoPayload):
    try:
        return registrar_atividade_por_ia(texto=payload.texto.strip())
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/agua", dependencies=[Depends(verificar_acesso)])
def criar_agua(payload: AguaPayload):
    try:
        return registrar_agua_rapida(ml=payload.ml)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.post("/api/voz", dependencies=[Depends(verificar_acesso)])
async def criar_por_voz(audio: UploadFile = File(...)):
    try:
        conteudo = await audio.read()
        if not conteudo:
            raise HTTPException(status_code=400, detail="Arquivo de audio vazio.")
        nome = audio.filename or "audio.webm"
        return registrar_por_voz(audio_bytes=conteudo, nome_arquivo=nome)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))