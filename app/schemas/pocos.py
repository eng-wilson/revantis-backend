from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.anp import SituacaoPoco

Qualidade = Literal["boa", "historico_curto", "ajuste_fraco", "sem_declinio", "sem_producao"]
MES = "Mês no formato AAAA-MM"


class PocoInfo(BaseModel):
    nome_anp: str
    nome_operador: str | None = None
    campo: str | None = None
    bacia: str | None = None
    operador: str | None = Field(None, description="Operadora atual do poço")
    situacao: str | None = None
    metodo_elevacao: str | None = None
    latitude: float | None = Field(None, description="Graus decimais")
    longitude: float | None = Field(None, description="Graus decimais")


class MesSerie(BaseModel):
    mes: str = Field(..., description=MES)
    oleo_bbl_dia: float | None = Field(None, description="Somado entre os campos do rateio")
    agua_bbl_dia: float | None = None
    gas_mil_m3_dia: float | None = Field(None, description="Gás total, em mil m³/dia")
    bsw_pct: float | None = Field(None, description="Água ÷ (óleo + água) × 100")
    horas_mes: int | None = Field(None, description="Horas de produção no mês")
    esperado_bbl_dia: float | None = Field(
        None, description="Óleo esperado pela curva; null antes do início do ajuste"
    )
    desvio_pct: float | None = Field(
        None, description="(óleo ÷ esperado − 1) × 100; −100 com o poço parado (0 h)"
    )
    usado_no_ajuste: bool = Field(..., description="Se o mês entrou no ajuste da curva")


class CurvaArps(BaseModel):
    modelo: Literal["hiperbolico", "exponencial", "plano"] | None = Field(
        None, description="null quando o poço não tem produção"
    )
    qi_bbl_dia: float | None = Field(None, description="Vazão de óleo no início do ajuste")
    di_anual: float | None = Field(None, description="Declínio inicial, fração por ano")
    b: float | None = Field(None, description="Expoente de Arps, entre 0 e 1")
    inicio_ajuste: str | None = Field(None, description=MES)
    fim_ajuste: str | None = Field(None, description=MES)
    pontos: int = Field(..., description="Meses válidos usados no ajuste")
    r2: float | None = Field(None, description="R² no log da vazão; null sem ajuste por regressão")
    qualidade: Qualidade
    motivo: str | None = Field(None, description="Explicação da qualidade, para exibir na tela")


class MesProjecao(BaseModel):
    mes: str = Field(..., description=MES)
    esperado_bbl_dia: float | None = None


class EventoPoco(BaseModel):
    tipo: Literal["intervencao", "parada"]
    inicio: str = Field(..., description="Intervenção: AAAA-MM-DD. Parada: AAAA-MM")
    fim: str | None = Field(
        None, description="Intervenção: AAAA-MM-DD ou null se não terminou. Parada: AAAA-MM"
    )
    dias: int | None = None
    objetivo: str | None = None
    sonda: str | None = None
    intervencao_id: int | None = Field(None, description="`id` em /intervencoes")


class SeriePoco(BaseModel):
    poco: PocoInfo
    atualizado_em: str | None = Field(None, description="Data de atualização da ANP (AAAA-MM-DD)")
    meses: list[MesSerie] = Field(..., description="Ordem crescente, sem buracos")
    curva: CurvaArps
    projecao: list[MesProjecao]
    eventos: list[EventoPoco] = Field(
        ..., description="Intervenções (mais recente primeiro) e depois as paradas"
    )


# --- Resumo para a lista de poços (incluir=curva) -------------------------------------


class ResumoCurva(CurvaArps):
    ultimo_mes: str | None = Field(None, description="Último mês publicado pela ANP")
    desvio_ultimo_mes_pct: float | None = Field(
        None, description="Desvio no último mês publicado; o mesmo número da série do poço"
    )


class MesResumo(BaseModel):
    mes: str = Field(..., description=MES)
    oleo_bbl_dia: float | None = None
    esperado_bbl_dia: float | None = None


class PocoComCurva(SituacaoPoco):
    curva: ResumoCurva | None = Field(None, description="Só com incluir=curva")
    ultimos_12_meses: list[MesResumo] | None = Field(None, description="Só com incluir=curva")
