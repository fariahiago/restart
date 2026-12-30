import os
from typing import Any, Dict, Literal, Optional
from dotenv import load_dotenv
from groq import Groq
from pydantic import BaseModel, Field

load_dotenv()

MODELO_TEXTO = "openai/gpt-oss-120b"
MODELO_AUDIO = "whisper-large-v3-turbo"


def _criar_cliente() -> Groq:
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key:
        raise ValueError("GROQ_API_KEY nao encontrada no arquivo .env")
    return Groq(api_key=api_key)


class AnaliseRefeicao(BaseModel):
    descricao: str = Field(description="Resumo curto e claro dos alimentos identificados")
    calorias: float = Field(description="Total estimado de calorias em kcal")
    proteina_g: float = Field(description="Total estimado de proteinas em gramas")
    carboidrato_g: float = Field(description="Total estimado de carboidratos em gramas")
    gordura_g: float = Field(description="Total estimado de gorduras em gramas")
    confianca: int = Field(description="Nivel de confianca da estimativa em escala inteira de 0 a 100")
    observacao: str = Field(description="Comentario breve e objetivo de ate 1 frase")


class AnaliseAtividade(BaseModel):
    descricao: str = Field(description="Resumo curto da atividade fisica")
    calorias_gastas: float = Field(description="Estimativa realista de gasto calorico em kcal")
    observacao: str = Field(description="Comentario breve de ate 1 frase")


class IntencaoVoz(BaseModel):
    tipo: Literal["refeicao", "agua", "atividade", "desconhecido"]
    texto_limpo: str = Field(description="Comando organizado de forma direta")
    ml_agua: int = Field(default=0, description="Quantidade em ml caso o tipo seja agua")


def transcrever_audio(audio_bytes: bytes, nome_arquivo: str = "audio.webm") -> str:
    client = _criar_cliente()
    transcricao = client.audio.transcriptions.create(
        file=(nome_arquivo, audio_bytes),
        model=MODELO_AUDIO,
        language="pt",
        prompt="Comida brasileira, refeicao, gramas, ml de agua, academia, bicicleta, alcatra, frango, mandioca, arroz.",
    )
    return transcricao.text.strip()


def classificar_comando_voz(texto: str) -> Dict[str, Any]:
    client = _criar_cliente()

    prompt_sistema = (
        "Classifique o comando de voz de um diario de saude em uma das opcoes de tipo: "
        "'refeicao', 'agua', 'atividade' ou 'desconhecido'. "
        "Retorne APENAS um objeto JSON valido com estas chaves exatas: "
        '{"tipo": str, "texto_limpo": str, "ml_agua": int}. '
        "Se o tipo for 'agua', converta para mililitros inteiros em ml_agua "
        "(exemplo: meio litro = 500, 1 copo = 250, 1 litro e meio = 1500). "
        "Para outros tipos, use ml_agua igual a 0."
    )

    response = client.chat.completions.create(
        model=MODELO_TEXTO,
        temperature=0.0,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": prompt_sistema},
            {"role": "user", "content": texto},
        ],
    )

    conteudo_json = response.choices[0].message.content
    resultado = IntencaoVoz.model_validate_json(conteudo_json)
    return resultado.model_dump()


def analisar_refeicao(
    texto: str = "",
    imagem_bytes: Optional[bytes] = None,
    mime_type: str = "image/jpeg",
) -> Dict[str, Any]:
    if imagem_bytes:
        raise ValueError("Analise por imagem nao esta habilitada nos modelos atuais da sua conta Groq.")

    client = _criar_cliente()

    prompt_sistema = (
        "Voce e um nutricionista clinico especialista em estimativa de porcoes brasileiras (tabela TACO). "
        "Analise a refeicao descrita e retorne APENAS um objeto JSON valido com estas chaves exatas: "
        '{"descricao": str, "calorias": float, "proteina_g": float, "carboidrato_g": float, '
        '"gordura_g": float, "confianca": int, "observacao": str}. '
        "O campo confianca deve ser um numero inteiro de 0 a 100 (exemplo: 85 para alta confianca). "
        "Seja conservador e preciso. Nao invente alimentos que nao estao presentes."
    )

    response = client.chat.completions.create(
        model=MODELO_TEXTO,
        temperature=0.2,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": prompt_sistema},
            {"role": "user", "content": f"Descricao do usuario: {texto}"},
        ],
    )

    conteudo_json = response.choices[0].message.content
    resultado = AnaliseRefeicao.model_validate_json(conteudo_json)
    return resultado.model_dump()


def analisar_atividade(texto: str, peso_kg: float) -> Dict[str, Any]:
    client = _criar_cliente()

    prompt_sistema = (
        "Voce e um fisiologista do exercicio. Calcule o gasto calorico realista usando valores conservadores de MET. "
        "Retorne APENAS um objeto JSON valido com estas chaves exatas: "
        '{"descricao": str, "calorias_gastas": float, "observacao": str}.'
    )

    response = client.chat.completions.create(
        model=MODELO_TEXTO,
        temperature=0.2,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": prompt_sistema},
            {
                "role": "user",
                "content": f"Peso da pessoa: {peso_kg} kg. Atividade realizada: {texto}",
            },
        ],
    )

    conteudo_json = response.choices[0].message.content
    resultado = AnaliseAtividade.model_validate_json(conteudo_json)
    return resultado.model_dump()