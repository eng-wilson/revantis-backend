from datetime import date

from pydantic import BaseModel, Field


class Pagina[T](BaseModel):
    total: int = Field(..., description="Total de registros que atendem aos filtros")
    limit: int
    offset: int
    items: list[T]


class RegistroANP(BaseModel):
    id: int
    arquivo_origem: str = Field(..., description="CSV da ANP de onde veio o registro")


class Producao(RegistroANP):
    estado: str | None = None
    bacia: str | None = None
    nome_poco_anp: str | None = None
    nome_poco_operador: str | None = None
    campo: str | None = None
    operador: str | None = None
    numero_do_contrato: str | None = None
    periodo: date | None = Field(None, description="Mês de referência (sempre dia 1)")
    oleo_bbl_dia: float | None = None
    condensado_bbl_dia: float | None = None
    petroleo_bbl_dia: float | None = None
    gas_natural_mm3_dia_assoc: float | None = None
    gas_natural_mm3_dia_n_assoc: float | None = None
    gas_natural_mm3_dia_total: float | None = None
    volume_gas_royalties_m3_mes: float | None = None
    agua_bbl_dia: float | None = None
    instalacao_destino: str | None = None
    tipo_instalacao: str | None = None
    tempo_de_producao_hs_por_mes: int | None = None
    periodo_da_carga: date | None = None
    corrente: str | None = None
    grau_api: float | None = None
    fracao_de_destilados_lev_cort: str | None = None
    fracao_de_destilados_lev_vol: str | None = None
    fracao_de_destilados_med_corte: str | None = None
    fracao_de_destilados_med_vol: str | None = None
    fracao_de_destilados_pes_corte: str | None = None
    fracao_de_destilados_pes_vol: str | None = None
    pct_em_volumes_metano: float | None = None
    pct_em_volumes_etano: float | None = None
    pct_em_volumes_propano: float | None = None
    pct_em_volumes_iso_butano: float | None = None
    pct_em_volumes_butano: float | None = None
    pct_em_volumes_iso_pentano: float | None = None
    pct_em_volumes_n_pentano: float | None = None
    pct_em_volumes_hexanos: float | None = None
    pct_em_volumes_heptanos: float | None = None
    pct_em_volumes_octanos: float | None = None
    pct_em_volumes_nonanos: float | None = None
    pct_em_volumes_decanos: float | None = None
    pct_em_volumes_undecanos: float | None = None
    pct_em_volumes_oxigenio: float | None = None
    pct_em_volumes_nitrogenio: float | None = None
    pct_em_volumes_gas_carbonico: float | None = None
    densidade_glp_gas: float | None = None
    densidade_glp_liquido: float | None = None
    pcs_gp_kj_m3: float | None = None
    data_de_atualizacao: date | None = None


class Intervencao(RegistroANP):
    nome_poco_anp: str | None = None
    nome_poco_operador: str | None = None
    campo: str | None = None
    bacia: str | None = None
    operador_atual: str | None = None
    operador_epoca: str | None = Field(None, description="Operador na época da intervenção")
    ambiente: str | None = None
    sonda: str | None = None
    objetivo: str | None = None
    data_inicio: date | None = None
    data_termino: date | None = None
    dias_em_intervencao: int | None = None


class SituacaoPoco(RegistroANP):
    nome_poco_anp: str | None = None
    campo: str | None = None
    bacia: str | None = None
    operador_atual: str | None = None
    data_inicio_perfuracao: date | None = None
    data_termino_perfuracao: date | None = None
    data_conclusao_poco: date | None = None
    data_inicio_operacao_mes_ano: date | None = None
    data_ultima_operacao_mes_ano: date | None = None
    data_inicio_producao_mes_ano: date | None = None
    data_ultima_producao_mes_ano: date | None = None
    data_inicio_injecao_mes_ano: date | None = None
    data_ultima_injecao_mes_ano: date | None = None
    em_operacao_producao_ou_injecao: str | None = None
    ambiente: str | None = None
    latitude_da_base: float | None = Field(None, description="Graus decimais")
    longitude_da_base: float | None = Field(None, description="Graus decimais")
    estado: str | None = None
    data_de_referencia_situacao: date | None = None
    data_atualizacao_da_situacao: date | None = None
    situacao_do_poco: str | None = None
    metodo_de_elevacao: str | None = None
    ultima_intervencao: str | None = None
    data_ultima_intervencao: date | None = None


class Sonda(RegistroANP):
    sigla_da_sonda: str | None = None
    nome_da_sonda: str | None = None
    campo: str | None = Field(None, description="Pode listar vários campos separados por ' / '")
    operador_da_sonda: str | None = None


class CodigoPoco(RegistroANP):
    numero_de_cadastro: str | None = Field(None, description="Código de cadastro do poço na ANP")
    nome_poco_anp: str | None = None
    nome_poco_operador: str | None = None
    bacia: str | None = None
    campo: str | None = None
    ambiente: str | None = None
    operador: str | None = None
    categoria: str | None = Field(None, description="Ex.: Desenvolvimento, Pioneiro, Extensão")
