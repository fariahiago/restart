import os
import unicodedata
from typing import Any, Dict, List, Literal, Optional
from dotenv import load_dotenv
from groq import Groq
from pydantic import BaseModel, Field, field_validator, model_validator

load_dotenv()

MODELO_TEXTO = "openai/gpt-oss-120b"
MODELO_AUDIO = "whisper-large-v3-turbo"


def _criar_cliente() -> Groq:
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key:
        raise ValueError("GROQ_API_KEY nao encontrada no arquivo .env")
    return Groq(api_key=api_key)


def _normalizar_tipo_refeicao(valor: str) -> str:
    txt = unicodedata.normalize("NFKD", str(valor or "")).encode("ascii", "ignore").decode("ascii")
    txt = txt.upper().strip().replace(" ", "_").replace("-", "_")
    mapa = {
        "CAFE_DA_MANHA": "CAFE_DA_MANHA",
        "CAFE": "CAFE_DA_MANHA",
        "DESJEJUM": "CAFE_DA_MANHA",
        "LANCHE_DA_MANHA": "LANCHE_MANHA",
        "LANCHE_MANHA": "LANCHE_MANHA",
        "COLACAO": "LANCHE_MANHA",
        "ALMOCO": "ALMOCO",
        "LANCHE_DA_TARDE": "LANCHE_TARDE",
        "LANCHE_TARDE": "LANCHE_TARDE",
        "LANCHE": "LANCHE_TARDE",
        "JANTAR": "JANTAR",
        "JANTA": "JANTAR",
        "CEIA": "CEIA",
    }
    return mapa.get(txt, "OUTRO")


class AnaliseRefeicao(BaseModel):
    transcript: str = Field(default="")
    descricao: str = Field(default="Refeicao registrada")
    meal_type: str = Field(default="OUTRO")
    calories_min: float = Field(ge=0)
    calories_max: float = Field(ge=0)
    protein_g: float = Field(ge=0)
    carbs_g: float = Field(ge=0)
    fat_g: float = Field(ge=0)
    confidence_pct: int = Field(default=75)
    detected_items: List[str] = Field(default_factory=list)
    observacao: str = Field(default="")

    @field_validator("detected_items", mode="before")
    @classmethod
    def normalizar_itens(cls, v: Any) -> List[str]:
        if v is None:
            return []
        if isinstance(v, str):
            return [item.strip() for item in v.split(",") if item.strip()]
        if isinstance(v, list):
            return [str(item).strip() for item in v if str(item).strip()]
        return []

    @model_validator(mode="after")
    def validar_limites(self) -> "AnaliseRefeicao":
        self.meal_type = _normalizar_tipo_refeicao(self.meal_type)
        if self.calories_min > self.calories_max:
            self.calories_min, self.calories_max = self.calories_max, self.calories_min
        if 0 < self.confidence_pct <= 10:
            self.confidence_pct = self.confidence_pct * 10
        self.confidence_pct = max(0, min(100, int(self.confidence_pct)))
        if not self.descricao.strip() and self.transcript.strip():
            self.descricao = self.transcript.strip()
        return self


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
        '{"transcript": str, "descricao": str, "meal_type": str, "calories_min": float, "calories_max": float, '
        '"protein_g": float, "carbs_g": float, "fat_g": float, "confidence_pct": int, '
        '"detected_items": [str], "observacao": str}. '
        "Use meal_type entre: CAFE_DA_MANHA, LANCHE_MANHA, ALMOCO, LANCHE_TARDE, JANTAR, CEIA ou OUTRO. "
        "Estime calories_min e calories_max como uma faixa realista (margem aproximada de 5% a 15% conforme a clareza das gramas). "
        "O campo confidence_pct deve ser um numero inteiro de 0 a 100. "
        "Seja conservador e preciso. Nao invente alimentos que nao foram mencionados."
    )

    response = client.chat.completions.create(
        model=MODELO_TEXTO,
        temperature=0.1,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": prompt_sistema},
            {"role": "user", "content": f"Descricao do usuario: {texto}"},
        ],
    )

    conteudo_json = response.choices[0].message.content
    resultado = AnaliseRefeicao.model_validate_json(conteudo_json)
    dados = resultado.model_dump()
    if not dados["transcript"]:
        dados["transcript"] = texto
    dados["calorias"] = round((dados["calories_min"] + dados["calories_max"]) / 2.0, 1)
    dados["proteina_g"] = dados["protein_g"]
    return dados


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