# HackIA Backend

API em Python com [FastAPI](https://fastapi.tiangolo.com/), gerenciada com [uv](https://docs.astral.sh/uv/).

## Requisitos

- Python 3.13+
- uv

## Instalação

```bash
uv sync
cp .env.example .env
```

## Executando

```bash
# desenvolvimento (com reload)
uv run fastapi dev app/main.py

# produção
uv run fastapi run app/main.py
```

## Documentação

Com o servidor rodando:

- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc
- OpenAPI JSON: http://localhost:8000/openapi.json

## Carga mensal da ANP

Depois de carregar os CSVs da ANP no Supabase (`data/anp/carregar_supabase.py`), recalcule
as curvas de declínio de Arps dos poços:

```bash
uv run python -m app.jobs.calcular_curvas
```

O job grava `anp_curvas` (uma curva por poço) e `anp_meta` (último mês publicado) e cria os
índices por poço. Rode-o de novo a cada carga, inclusive depois de `--recriar`, que apaga os
índices. As rotas `/pocos/{nome}/serie` e `/operadoras/{operadora}/pocos?incluir=curva` leem
essas tabelas; a API guarda `anp_meta` em memória por 5 minutos.

## Testes e lint

```bash
uv run pytest
uv run ruff check .
uv run ruff format .
```

## Estrutura

```
app/
├── main.py            # criação da aplicação FastAPI e config do Swagger
├── core/config.py     # configurações via variáveis de ambiente
├── api/
│   ├── router.py      # agrega as rotas
│   └── routes/        # endpoints (health, items, anp, pocos)
├── jobs/              # tarefas da carga mensal (curvas de Arps)
├── repositories/      # consultas ao Postgres
├── services/          # regras puras: curva de Arps e série mensal do poço
└── schemas/           # modelos Pydantic
tests/                 # testes com pytest
```
