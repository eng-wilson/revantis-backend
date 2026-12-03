from datetime import date

from app.repositories.consulta import Consulta


def test_sem_filtros():
    c = Consulta("anp_sondas")
    assert c.sql_contagem().as_string() == 'select count(*) as total from "anp_sondas"'
    assert c.params == []


def test_filtros_combinados_e_ignora_vazios():
    c = (
        Consulta("anp_producao")
        .contem("santana", "campo")
        .contem("   ", "bacia")
        .contem(None, "operador")
        .contem("1-SA", "nome_poco_anp", "nome_poco_operador")
        .entre("periodo", date(2026, 1, 1), None)
    )
    assert c.sql_contagem().as_string() == (
        'select count(*) as total from "anp_producao" where ("campo" ilike %s) and '
        '("nome_poco_anp" ilike %s or "nome_poco_operador" ilike %s) and "periodo" >= %s'
    )
    assert c.params == ["%santana%", "%1-SA%", "%1-SA%", date(2026, 1, 1)]


def test_escapa_curingas_do_like():
    c = Consulta("t").contem("50%_a\\b", "campo")
    assert c.params == ["%50\\%\\_a\\\\b%"]


def test_ordem_e_paginacao():
    sql = Consulta("t").sql_pagina([("periodo", "desc"), ("id", "x")]).as_string()
    assert sql == 'select * from "t" order by "periodo" desc, "id" asc limit %s offset %s'


def test_igual_ignora_maiusculas_e_acentos():
    c = Consulta("t").igual("PetroRecôncavo", "operador_atual").igual(None, "campo")
    sql = c.sql_contagem().as_string()
    assert sql.startswith(
        'select count(*) as total from "t" where translate(upper("operador_atual"), '
    )
    assert sql.endswith(") = translate(upper(%s), %s, %s)")
    origem, destino = c.params[:2]
    assert c.params == [origem, destino, "PetroRecôncavo", origem, destino]
    assert "Ô" in origem and len(origem) == len(destino)
    assert "PetroRecôncavo".upper().translate(str.maketrans(origem, destino)) == "PETRORECONCAVO"
