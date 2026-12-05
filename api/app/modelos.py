
"""Modelos de persistência das tentativas e respostas dos estudantes."""

from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    mapped_column,
    relationship,
)


class Base(DeclarativeBase):
    """Classe base dos modelos."""


class Tentativa(Base):
    """Simulado ou tentativa de resolução de questões."""

    __tablename__ = "tentativas"

    id: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True
    )

    estudante_id: Mapped[str] = mapped_column(
        String(255), nullable=False, index=True
    )
    estudante_nome: Mapped[str] = mapped_column(
        String(255), nullable=False
    )

    curso: Mapped[str | None] = mapped_column(String(255), nullable=True)
    ano: Mapped[int | None] = mapped_column(Integer, nullable=True)

    status: Mapped[str] = mapped_column(
        String(30),
        nullable=False,
        default="em_andamento",
        server_default="em_andamento",
    )

    total_questoes: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    acertos: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    erros: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    percentual: Mapped[float] = mapped_column(
        Float, nullable=False, default=0.0, server_default="0"
    )

    criada_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    finalizada_em: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    respostas: Mapped[list["Resposta"]] = relationship(
        back_populates="tentativa",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class Resposta(Base):
    """Resposta enviada por um estudante para uma questão."""

    __tablename__ = "respostas"

    id: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True
    )

    tentativa_id: Mapped[int] = mapped_column(
        ForeignKey("tentativas.id", ondelete="CASCADE"),
        nullable=False,
    )

    questao_id: Mapped[str] = mapped_column(String(255), nullable=False)
    numero_questao: Mapped[int | None] = mapped_column(
        Integer, nullable=True
    )

    resposta: Mapped[str] = mapped_column(String(10), nullable=False)
    gabarito: Mapped[str | None] = mapped_column(String(10), nullable=True)
    correta: Mapped[bool | None] = mapped_column(Boolean, nullable=True)

    respondida_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    tentativa: Mapped["Tentativa"] = relationship(
        back_populates="respostas"
    )

    __table_args__ = (
        UniqueConstraint(
            "tentativa_id",
            "questao_id",
            name="uq_resposta_tentativa_questao",
        ),
        Index("ix_respostas_tentativa", "tentativa_id"),
    )
