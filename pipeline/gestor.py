from typing import Any, Dict, Optional
from core.agente_rotina import (
    analisar_atividade,
    analisar_refeicao,
    classificar_comando_voz,
    transcrever_audio,
)
from persistencia.repositorios import (
    obter_perfil,
    resumo_do_dia,
    salvar_agua,
    salvar_atividade,
    salvar_refeicao,
)


def registrar_refeicao_por_ia(
    texto: str = "",
    imagem_bytes: Optional[bytes] = None,
    mime_type: str = "image/jpeg",
) -> Dict[str, Any]:
    analise = analisar_refeicao(texto=texto, imagem_bytes=imagem_bytes, mime_type=mime_type)
    registro_id = salvar_refeicao(
        descricao=analise["descricao"],
        calorias=analise["calorias"],
        calorias_min=analise["calories_min"],
        calorias_max=analise["calories_max"],
        proteina_g=analise["protein_g"],
        carboidrato_g=analise["carbs_g"],
        gordura_g=analise["fat_g"],
        confianca=analise["confidence_pct"],
        tipo_refeicao=analise["meal_type"],
        itens_detectados=analise["detected_items"],
    )
    return {
        "id": registro_id,
        "analise": analise,
        "resumo_dia": resumo_do_dia(),
    }


def registrar_atividade_por_ia(texto: str) -> Dict[str, Any]:
    perfil = obter_perfil()
    peso_kg = perfil.get("peso_kg", 175.0)
    analise = analisar_atividade(texto=texto, peso_kg=peso_kg)
    registro_id = salvar_atividade(
        descricao=analise["descricao"],
        calorias_gastas=analise["calorias_gastas"],
    )
    return {
        "id": registro_id,
        "analise": analise,
        "resumo_dia": resumo_do_dia(),
    }


def registrar_agua_rapida(ml: int) -> Dict[str, Any]:
    registro_id = salvar_agua(ml=ml)
    return {
        "id": registro_id,
        "ml_adicionado": ml,
        "resumo_dia": resumo_do_dia(),
    }


def registrar_por_voz(audio_bytes: bytes, nome_arquivo: str = "audio.webm") -> Dict[str, Any]:
    transcricao = transcrever_audio(audio_bytes=audio_bytes, nome_arquivo=nome_arquivo)
    if not transcricao:
        return {
            "tipo": "desconhecido",
            "transcricao": "",
            "erro": "Audio vazio ou nao compreendido.",
            "resumo_dia": resumo_do_dia(),
        }

    intencao = classificar_comando_voz(transcricao)
    tipo = intencao["tipo"]
    texto_limpo = intencao.get("texto_limpo") or transcricao

    if tipo == "agua" and intencao.get("ml_agua", 0) > 0:
        resultado = registrar_agua_rapida(intencao["ml_agua"])
    elif tipo == "atividade":
        resultado = registrar_atividade_por_ia(texto_limpo)
    elif tipo == "refeicao":
        resultado = registrar_refeicao_por_ia(texto=texto_limpo)
    else:
        return {
            "tipo": "desconhecido",
            "transcricao": transcricao,
            "erro": "Nao foi possivel identificar se o audio era refeicao, agua ou atividade.",
            "resumo_dia": resumo_do_dia(),
        }

    resultado["tipo"] = tipo
    resultado["transcricao"] = transcricao
    return resultado