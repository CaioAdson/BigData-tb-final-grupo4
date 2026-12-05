"""Conexao e sessoes do PostgreSQL."""
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)


def criar_conexao(database_url: str):
    engine = create_async_engine(
        database_url,
        pool_pre_ping=True,
    )
    sessoes = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    return engine, sessoes
