
"""Rotas administrativas para gerenciamento de alunos."""

import logging

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field

from ..dependencias import Estado, exigir_permissao, obter_estado
from ..erros import ErroAPI, servico_indisponivel
from ..seguranca.ldap import (
    GerenciadorUsuariosLDAP,
    LDAPIndisponivel,
    UsuarioJaExiste,
)

log = logging.getLogger("enade.api")

router = APIRouter(
    prefix="/api/professor",
    tags=["Gerenciamento de alunos"],
)


class CriarAlunoEntrada(BaseModel):
    nome: str = Field(min_length=3, max_length=120)
    usuario: str = Field(
        min_length=3,
        max_length=32,
        pattern=r"^[a-zA-Z0-9._-]+$",
    )
    senha: str = Field(min_length=8, max_length=256)


@router.post(
    "/alunos",
    status_code=status.HTTP_201_CREATED,
    summary="Cadastrar novo aluno",
)
async def cadastrar_aluno(
    dados: CriarAlunoEntrada,
    estado: Estado = Depends(obter_estado),
    professor=Depends(exigir_permissao("painel_analitico")),
):
    """Cria uma conta de estudante no LDAP."""

    gerenciador = GerenciadorUsuariosLDAP(estado.cfg)

    try:
        aluno = gerenciador.criar_aluno(
            nome=dados.nome,
            usuario=dados.usuario,
            senha=dados.senha,
        )

    except UsuarioJaExiste as e:
        raise ErroAPI(
            409,
            "USUARIO_JA_EXISTE",
            str(e),
        ) from e

    except ValueError as e:
        raise ErroAPI(
            400,
            "DADOS_ALUNO_INVALIDOS",
            str(e),
        ) from e

    except LDAPIndisponivel as e:
        log.error("Não foi possível cadastrar aluno no LDAP.")
        raise servico_indisponivel("LDAP") from e

    return {
        "mensagem": "Aluno cadastrado com sucesso.",
        "aluno": {
            "id": aluno.id,
            "nome": aluno.nome,
            "perfil": aluno.perfil,
        },
    }
