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
│   └── routes/        # endpoints (health, items)
└── schemas/           # modelos Pydantic
tests/                 # testes com pytest
```
