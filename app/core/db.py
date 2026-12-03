from collections.abc import AsyncIterator

from fastapi import HTTPException, Request, status
from psycopg import AsyncConnection
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from app.core.config import settings


def criar_pool(url: str) -> AsyncConnectionPool:
    return AsyncConnectionPool(
        url,
        min_size=settings.db_pool_min,
        max_size=settings.db_pool_max,
        # O pooler do Supabase não aceita prepared statements.
        kwargs={"prepare_threshold": None, "row_factory": dict_row, "autocommit": True},
        # Descarta conexões que o pooler fechou por inatividade.
        check=AsyncConnectionPool.check_connection,
        open=False,
    )


async def get_conn(request: Request) -> AsyncIterator[AsyncConnection]:
    pool: AsyncConnectionPool | None = getattr(request.app.state, "pool", None)
    if pool is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Banco de dados não configurado (defina DATABASE_URL).",
        )
    async with pool.connection() as conn:
        yield conn
