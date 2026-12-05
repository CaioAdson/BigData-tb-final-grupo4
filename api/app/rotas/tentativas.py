"""Tentativas, respostas e acompanhamento de desempenho."""

from datetime import datetime, timezone

from elasticsearch import NotFoundError
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..servicos import busca
from ..dependencias import (
    Estado,
    UsuarioSessao,
    exigir_permissao,
    obter_es,
    obter_estado,
    usuario_obrigatorio,
)
from ..erros import ErroAPI, servico_indisponivel
from ..modelos import Resposta, Tentativa


router = APIRouter(prefix="/api", tags=["Áreas de estudantes e professores"])


# -------------------------------------------------------------------
# Schemas
# -------------------------------------------------------------------

class CriarTentativaEntrada(BaseModel):
    curso: str | None = Field(default=None, max_length=255)
    ano: int | None = Field(default=None, ge=1900, le=2100)


class ResponderEntrada(BaseModel):
    questao_id: str = Field(min_length=1, max_length=255)
    resposta: str = Field(min_length=1, max_length=10)

    @field_validator("resposta")
    @classmethod
    def normalizar_resposta(cls, valor: str) -> str:
        return valor.strip().upper()


# -------------------------------------------------------------------
# Dependências e auxiliares
# -------------------------------------------------------------------

async def obter_db(
    estado: Estado = Depends(obter_estado),
):
    """Abre uma sessão do PostgreSQL para a requisição."""
    if estado.db_sessoes is None:
        raise servico_indisponivel("PostgreSQL")

    async with estado.db_sessoes() as sessao:
        yield sessao


def exigir_estudante(
    usuario: UsuarioSessao = Depends(usuario_obrigatorio),
) -> UsuarioSessao:
    if usuario.perfil != "estudante":
        raise ErroAPI(
            403,
            "ACESSO_NEGADO",
            "Esta funcionalidade é exclusiva para estudantes.",
        )
    return usuario


def tentativa_dict(t: Tentativa) -> dict:
    return {
        "id": t.id,
        "curso": t.curso,
        "ano": t.ano,
        "status": t.status,
        "total_questoes": t.total_questoes,
        "acertos": t.acertos,
        "erros": t.erros,
        "percentual": t.percentual,
        "criada_em": t.criada_em,
        "finalizada_em": t.finalizada_em,
    }


def resposta_dict(r: Resposta) -> dict:
    return {
        "id": r.id,
        "questao_id": r.questao_id,
        "numero_questao": r.numero_questao,
        "resposta": r.resposta,
        "gabarito": r.gabarito,
        "correta": r.correta,
        "respondida_em": r.respondida_em,
    }


async def buscar_tentativa_do_estudante(
    db: AsyncSession,
    tentativa_id: int,
    estudante_id: str,
    carregar_respostas: bool = False,
) -> Tentativa:
    consulta = select(Tentativa).where(
        Tentativa.id == tentativa_id,
        Tentativa.estudante_id == estudante_id,
    )

    if carregar_respostas:
        consulta = consulta.options(selectinload(Tentativa.respostas))

    resultado = await db.execute(consulta)
    tentativa = resultado.scalar_one_or_none()

    if tentativa is None:
        # Não revela se a tentativa existe para outro estudante.
        raise ErroAPI(
            404,
            "TENTATIVA_NAO_ENCONTRADA",
            "Tentativa não encontrada.",
        )

    return tentativa


# -------------------------------------------------------------------
# Área do estudante
# -------------------------------------------------------------------

@router.post(
    "/tentativas",
    status_code=201,
    summary="Iniciar uma tentativa",
)
async def criar_tentativa(
    entrada: CriarTentativaEntrada,
    usuario: UsuarioSessao = Depends(exigir_estudante),
    db: AsyncSession = Depends(obter_db),
):
    tentativa = Tentativa(
        estudante_id=usuario.id,
        estudante_nome=usuario.nome,
        curso=entrada.curso,
        ano=entrada.ano,
    )

    db.add(tentativa)
    await db.commit()
    await db.refresh(tentativa)

    return tentativa_dict(tentativa)


@router.post(
    "/tentativas/{tentativa_id}/respostas",
    status_code=201,
    summary="Enviar resposta de uma questão",
)
async def responder_questao(
    tentativa_id: int,
    entrada: ResponderEntrada,
    usuario: UsuarioSessao = Depends(exigir_estudante),
    estado: Estado = Depends(obter_estado),
    es=Depends(obter_es),
    db: AsyncSession = Depends(obter_db),
):
    tentativa = await buscar_tentativa_do_estudante(
        db,
        tentativa_id,
        usuario.id,
    )

    if tentativa.status != "em_andamento":
        raise ErroAPI(
            409,
            "TENTATIVA_FINALIZADA",
            "Não é possível responder a uma tentativa finalizada.",
        )

    # Impede que a mesma questão seja respondida duas vezes.
    existente = await db.execute(
        select(Resposta.id).where(
            Resposta.tentativa_id == tentativa.id,
            Resposta.questao_id == entrada.questao_id,
        )
    )
    if existente.scalar_one_or_none() is not None:
        raise ErroAPI(
            409,
            "QUESTAO_JA_RESPONDIDA",
            "Esta questão já foi respondida nesta tentativa.",
        )

    # Busca a questão diretamente no Elasticsearch.
    try:
        documento = await es.get(
            index=estado.cfg.es_index,
            id=entrada.questao_id,
            source_includes=busca.CAMPOS_FONTE,
        )
    except NotFoundError as e:
        raise ErroAPI(
            404,
            "QUESTAO_NAO_ENCONTRADA",
            "Questão não encontrada.",
        ) from e
    except ErroAPI:
        raise
    except Exception as e:
        raise servico_indisponivel("Elasticsearch") from e

    questao = busca.adaptar_questao(
        documento["_id"],
        documento["_source"],
    )

    if questao["tipo_questao"] != "objetiva":
        raise ErroAPI(
            409,
            "QUESTAO_NAO_OBJETIVA",
            "Esta funcionalidade permite responder apenas questões objetivas.",
        )

    if questao["anulada"]:
        raise ErroAPI(
            409,
            "QUESTAO_ANULADA",
            "Questões anuladas não podem ser corrigidas.",
        )

    gabarito = (questao.get("gabarito") or "").strip().upper()

    if not gabarito:
        raise ErroAPI(
            409,
            "GABARITO_INDISPONIVEL",
            "Esta questão ainda não possui gabarito para correção.",
        )

    alternativas = {
        str(alternativa["letra"]).strip().upper()
        for alternativa in questao.get("alternativas", [])
        if alternativa.get("letra")
    }

    if entrada.resposta not in alternativas:
        raise ErroAPI(
            400,
            "ALTERNATIVA_INVALIDA",
            "A alternativa informada não existe nesta questão.",
        )

    if gabarito not in alternativas:
        raise ErroAPI(
            409,
            "GABARITO_INVALIDO",
            "O gabarito cadastrado para esta questão é inválido.",
        )

    correta = entrada.resposta == gabarito

    resposta = Resposta(
        tentativa_id=tentativa.id,
        questao_id=questao["id"],
        numero_questao=questao["numero"],
        resposta=entrada.resposta,
        gabarito=gabarito,
        correta=correta,
    )

    db.add(resposta)

    # Atualiza os indicadores da tentativa.
    tentativa.total_questoes += 1

    if correta:
        tentativa.acertos += 1
    else:
        tentativa.erros += 1

    tentativa.percentual = round(
        tentativa.acertos / tentativa.total_questoes * 100,
        2,
    )

    try:
        await db.commit()
        await db.refresh(resposta)
        await db.refresh(tentativa)
    except IntegrityError as e:
        await db.rollback()
        raise ErroAPI(
            409,
            "QUESTAO_JA_RESPONDIDA",
            "Esta questão já foi respondida nesta tentativa.",
        ) from e

    # O gabarito só é devolvido depois que a resposta foi persistida.
    return {
        "mensagem": "Resposta registrada.",
        "questao_id": questao["id"],
        "numero_questao": questao["numero"],
        "resposta": entrada.resposta,
        "correta": correta,
        "gabarito": gabarito,
        "desempenho": {
            "total_questoes": tentativa.total_questoes,
            "acertos": tentativa.acertos,
            "erros": tentativa.erros,
            "percentual": tentativa.percentual,
        },
    }


@router.post(
    "/tentativas/{tentativa_id}/finalizar",
    summary="Finalizar uma tentativa",
)
async def finalizar_tentativa(
    tentativa_id: int,
    usuario: UsuarioSessao = Depends(exigir_estudante),
    db: AsyncSession = Depends(obter_db),
):
    tentativa = await buscar_tentativa_do_estudante(
        db,
        tentativa_id,
        usuario.id,
    )

    if tentativa.status != "em_andamento":
        raise ErroAPI(
            409,
            "TENTATIVA_FINALIZADA",
            "Esta tentativa já foi finalizada.",
        )

    tentativa.status = "concluida"
    tentativa.finalizada_em = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(tentativa)

    return {
        "mensagem": "Tentativa finalizada.",
        **tentativa_dict(tentativa),
    }


@router.get(
    "/tentativas",
    summary="Consultar histórico do estudante",
)
async def listar_tentativas(
    usuario: UsuarioSessao = Depends(exigir_estudante),
    db: AsyncSession = Depends(obter_db),
):
    resultado = await db.execute(
        select(Tentativa)
        .where(Tentativa.estudante_id == usuario.id)
        .order_by(Tentativa.criada_em.desc())
    )

    tentativas = resultado.scalars().all()

    return {
        "total": len(tentativas),
        "tentativas": [tentativa_dict(t) for t in tentativas],
    }


@router.get(
    "/tentativas/{tentativa_id}",
    summary="Consultar detalhes de uma tentativa",
)
async def detalhar_tentativa(
    tentativa_id: int,
    usuario: UsuarioSessao = Depends(exigir_estudante),
    db: AsyncSession = Depends(obter_db),
):
    tentativa = await buscar_tentativa_do_estudante(
        db,
        tentativa_id,
        usuario.id,
        carregar_respostas=True,
    )

    return {
        **tentativa_dict(tentativa),
        "respostas": [
            resposta_dict(r)
            for r in sorted(
                tentativa.respostas,
                key=lambda item: item.respondida_em,
            )
        ],
    }


# -------------------------------------------------------------------
# Área do professor
# -------------------------------------------------------------------

@router.get(
    "/professor/alunos",
    summary="Consultar desempenho geral dos estudantes",
)
async def listar_desempenho_alunos(
    curso: str | None = Query(default=None),
    ano: int | None = Query(default=None, ge=1900, le=2100),
    usuario: UsuarioSessao = Depends(
        exigir_permissao("painel_analitico")
    ),
    db: AsyncSession = Depends(obter_db),
):
    consulta = (
        select(
            Tentativa.estudante_id.label("estudante_id"),
            Tentativa.estudante_nome.label("estudante_nome"),
            func.count(Tentativa.id).label("total_tentativas"),
            func.coalesce(func.sum(Tentativa.total_questoes), 0).label(
                "questoes_respondidas"
            ),
            func.coalesce(func.sum(Tentativa.acertos), 0).label("acertos"),
            func.coalesce(func.sum(Tentativa.erros), 0).label("erros"),
            func.coalesce(func.avg(Tentativa.percentual), 0).label(
                "media_percentual"
            ),
        )
        .group_by(
            Tentativa.estudante_id,
            Tentativa.estudante_nome,
        )
        .order_by(Tentativa.estudante_nome)
    )

    if curso:
        consulta = consulta.where(Tentativa.curso == curso)

    if ano is not None:
        consulta = consulta.where(Tentativa.ano == ano)

    resultado = await db.execute(consulta)

    alunos = [
        {
            "estudante_id": linha.estudante_id,
            "estudante_nome": linha.estudante_nome,
            "total_tentativas": linha.total_tentativas,
            "questoes_respondidas": linha.questoes_respondidas,
            "acertos": linha.acertos,
            "erros": linha.erros,
            "media_percentual": round(
                float(linha.media_percentual or 0),
                2,
            ),
        }
        for linha in resultado
    ]

    return {
        "total_alunos": len(alunos),
        "alunos": alunos,
    }


@router.get(
    "/professor/desempenho",
    summary="Consultar tentativas e resultados dos estudantes",
)
async def consultar_desempenho(
    estudante_id: str | None = Query(default=None),
    curso: str | None = Query(default=None),
    ano: int | None = Query(default=None, ge=1900, le=2100),
    limite: int = Query(default=100, ge=1, le=500),
    usuario: UsuarioSessao = Depends(
        exigir_permissao("painel_analitico")
    ),
    db: AsyncSession = Depends(obter_db),
):
    consulta = select(Tentativa).order_by(
        Tentativa.criada_em.desc()
    )

    if estudante_id:
        consulta = consulta.where(
            Tentativa.estudante_id == estudante_id
        )

    if curso:
        consulta = consulta.where(Tentativa.curso == curso)

    if ano is not None:
        consulta = consulta.where(Tentativa.ano == ano)

    consulta = consulta.limit(limite)

    resultado = await db.execute(consulta)
    tentativas = resultado.scalars().all()

    return {
        "total": len(tentativas),
        "tentativas": [
            {
                **tentativa_dict(t),
                "estudante_id": t.estudante_id,
                "estudante_nome": t.estudante_nome,
            }
            for t in tentativas
        ],
    }