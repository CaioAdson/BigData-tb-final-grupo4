
"""Autenticação de usuários no LDAP e gerenciamento de alunos.

AutenticadorLDAP:
  - Procura usuários usando a conexão de leitura.
  - Valida a senha por bind com o DN do usuário.
  - Identifica o perfil pelos grupos LDAP.

GerenciadorUsuariosLDAP:
  - Usa a conexão administrativa para cadastrar alunos.
  - Armazena senhas com hash SSHA.
  - Adiciona os novos usuários ao grupo estudantes.
"""
import logging
import re
from dataclasses import dataclass

from ldap3 import (
    HASHED_SALTED_SHA,
    NONE,
    SIMPLE,
    MODIFY_ADD,
    Connection,
    Server,
)
from ldap3.core.exceptions import (
    LDAPBindError,
    LDAPException,
    LDAPInvalidCredentialsResult,
    LDAPSocketOpenError,
)
from ldap3.utils.conv import escape_filter_chars
from ldap3.utils.hashed import hashed

from ..config import Config

log = logging.getLogger("enade.ldap")


class CredenciaisInvalidas(Exception):
    pass


class SemPerfil(Exception):
    pass


class LDAPIndisponivel(Exception):
    pass


class UsuarioJaExiste(Exception):
    pass


@dataclass
class UsuarioLDAP:
    id: str
    nome: str
    perfil: str
    dn: str


class AutenticadorLDAP:
    """Autentica usuários e identifica seus perfis."""

    def __init__(self, cfg: Config, servidor: Server | None = None, estrategia=None):
        self.cfg = cfg
        self.servidor = servidor or Server(
            cfg.ldap_url,
            get_info=NONE,
            connect_timeout=cfg.ldap_timeout,
        )
        self.estrategia = estrategia

    def _conectar(self, usuario=None, senha=None) -> Connection:
        kwargs = {
            "user": usuario,
            "password": senha,
            "receive_timeout": self.cfg.ldap_timeout,
            "raise_exceptions": True,
        }

        if usuario:
            kwargs["authentication"] = SIMPLE

        if self.estrategia:
            kwargs["client_strategy"] = self.estrategia

        conn = Connection(self.servidor, **kwargs)
        conn.bind()
        return conn

    def autenticar(self, login: str, senha: str) -> UsuarioLDAP:
        login = (login or "").strip()

        # Impede autenticação com campos vazios.
        if not login or not senha:
            raise CredenciaisInvalidas()

        try:
            servico = self._conectar(
                self.cfg.ldap_bind_dn,
                self.cfg.ldap_bind_password,
            )
        except LDAPSocketOpenError as e:
            raise LDAPIndisponivel() from e
        except LDAPException as e:
            log.error(
                "Bind de serviço no LDAP falhou: %s",
                type(e).__name__,
            )
            raise LDAPIndisponivel() from e

        try:
            filtro = (
                f"(&(objectClass=inetOrgPerson)"
                f"({self.cfg.ldap_atributo_usuario}="
                f"{escape_filter_chars(login)}))"
            )

            servico.search(
                self.cfg.ldap_usuarios_dn,
                filtro,
                attributes=[
                    "cn",
                    "displayName",
                    self.cfg.ldap_atributo_usuario,
                ],
            )

            if len(servico.entries) != 1:
                raise CredenciaisInvalidas()

            entrada = servico.entries[0]
            dn = entrada.entry_dn
            attrs = entrada.entry_attributes_as_dict

            nome = str(
                (attrs.get("displayName") or attrs.get("cn") or [login])[0]
            )

            # O LDAP valida a senha por meio do bind do próprio usuário.
            try:
                conexao_usuario = self._conectar(dn, senha)
                conexao_usuario.unbind()
            except (LDAPBindError, LDAPInvalidCredentialsResult) as e:
                raise CredenciaisInvalidas() from e

            # Identifica os grupos dos quais o usuário participa.
            servico.search(
                self.cfg.ldap_grupos_dn,
                (
                    "(&(objectClass=groupOfNames)"
                    f"(member={escape_filter_chars(dn)}))"
                ),
                attributes=["cn"],
            )

            grupos = {
                str(g.cn.value).lower()
                for g in servico.entries
            }

        except LDAPSocketOpenError as e:
            raise LDAPIndisponivel() from e
        except LDAPException as e:
            log.error(
                "Consulta ao LDAP falhou: %s",
                type(e).__name__,
            )
            raise LDAPIndisponivel() from e
        finally:
            try:
                servico.unbind()
            except Exception:
                pass

        if self.cfg.ldap_grupo_professor.lower() in grupos:
            perfil = "professor"
        elif self.cfg.ldap_grupo_estudante.lower() in grupos:
            perfil = "estudante"
        else:
            raise SemPerfil()

        return UsuarioLDAP(
            id=login,
            nome=nome,
            perfil=perfil,
            dn=dn,
        )


class GerenciadorUsuariosLDAP:
    """Realiza operações administrativas de cadastro no LDAP."""

    def __init__(self, cfg: Config, servidor: Server | None = None):
        self.cfg = cfg
        self.servidor = servidor or Server(
            cfg.ldap_url,
            get_info=NONE,
            connect_timeout=cfg.ldap_timeout,
        )

    def _conectar_admin(self) -> Connection:
        if not self.cfg.ldap_admin_password:
            raise LDAPIndisponivel(
                "Credenciais administrativas do LDAP não configuradas."
            )

        try:
            conexao = Connection(
                self.servidor,
                user=self.cfg.ldap_admin_dn,
                password=self.cfg.ldap_admin_password,
                authentication=SIMPLE,
                receive_timeout=self.cfg.ldap_timeout,
                raise_exceptions=True,
            )
            conexao.bind()
            return conexao

        except LDAPException as e:
            log.error(
                "Conexão administrativa LDAP falhou: %s",
                type(e).__name__,
            )
            raise LDAPIndisponivel() from e

    def criar_aluno(
        self,
        nome: str,
        usuario: str,
        senha: str,
    ) -> UsuarioLDAP:
        """Cria um aluno e o adiciona ao grupo estudantes."""

        nome = " ".join((nome or "").split())
        usuario = (usuario or "").strip()
        senha = senha or ""

        # Validação do nome.
        if len(nome) < 3 or len(nome) > 120:
            raise ValueError("O nome deve ter entre 3 e 120 caracteres.")

        # Permite somente caracteres seguros para o atributo uid.
        if not re.fullmatch(r"[a-zA-Z0-9._-]{3,32}", usuario):
            raise ValueError(
                "O usuário deve ter de 3 a 32 caracteres "
                "e conter somente letras, números, ponto, hífen ou sublinhado."
            )

        if len(senha) < 8 or len(senha) > 256:
            raise ValueError("A senha deve ter entre 8 e 256 caracteres.")

        # DN do novo usuário.
        dn = f"uid={usuario},{self.cfg.ldap_usuarios_dn}"

        # Grupo ao qual todo novo aluno será associado.
        grupo_dn = (
            f"cn={self.cfg.ldap_grupo_estudante},"
            f"{self.cfg.ldap_grupos_dn}"
        )

        # inetOrgPerson exige o atributo sn.
        sobrenome = nome.split()[-1]

        # Gera hash SSHA. A senha original não é armazenada.
        senha_hash = hashed(HASHED_SALTED_SHA, senha)

        conexao = self._conectar_admin()
        usuario_criado = False

        try:
            # Verifica duplicidade antes de cadastrar.
            filtro = (
                f"(&(objectClass=inetOrgPerson)"
                f"({self.cfg.ldap_atributo_usuario}="
                f"{escape_filter_chars(usuario)}))"
            )

            conexao.search(
                self.cfg.ldap_usuarios_dn,
                filtro,
                attributes=["uid"],
            )

            if conexao.entries:
                raise UsuarioJaExiste(
                    "Já existe um usuário com esse login."
                )

            # Cria a conta do aluno no LDAP.
            sucesso = conexao.add(
                dn,
                object_class=[
                    "top",
                    "person",
                    "organizationalPerson",
                    "inetOrgPerson",
                ],
                attributes={
                    "uid": usuario,
                    "cn": nome,
                    "sn": sobrenome,
                    "displayName": nome,
                    "userPassword": senha_hash,
                },
            )

            if not sucesso:
                codigo = (conexao.result or {}).get("result")

                if codigo == 68:
                    raise UsuarioJaExiste(
                        "Já existe um usuário com esse login."
                    )

                log.error(
                    "Falha ao criar usuário LDAP. Código: %s",
                    codigo,
                )
                raise LDAPIndisponivel()

            usuario_criado = True

            # Adiciona o DN ao atributo member do grupo estudantes.
            sucesso = conexao.modify(
                grupo_dn,
                {
                    "member": [
                        (MODIFY_ADD, [dn])
                    ]
                },
            )

            if not sucesso:
                codigo = (conexao.result or {}).get("result")

                log.error(
                    "Falha ao adicionar aluno ao grupo estudantes. "
                    "Código: %s",
                    codigo,
                )

                # Evita deixar uma conta criada sem perfil.
                try:
                    conexao.delete(dn)
                    usuario_criado = False
                except LDAPException:
                    log.exception(
                        "Não foi possível remover o usuário após falha "
                        "na inclusão no grupo."
                    )

                raise LDAPIndisponivel()

            log.info(
                "Aluno cadastrado no LDAP com sucesso: %s",
                usuario,
            )

            return UsuarioLDAP(
                id=usuario,
                nome=nome,
                perfil="estudante",
                dn=dn,
            )

        except (UsuarioJaExiste, LDAPIndisponivel):
            raise

        except LDAPException as e:
            log.error(
                "Operação de cadastro LDAP falhou: %s",
                type(e).__name__,
            )

            if usuario_criado:
                try:
                    conexao.delete(dn)
                except LDAPException:
                    log.exception(
                        "Falha ao desfazer cadastro incompleto no LDAP."
                    )

            raise LDAPIndisponivel() from e

        finally:
            try:
                conexao.unbind()
            except Exception:
                pass


__all__ = [
    "AutenticadorLDAP",
    "GerenciadorUsuariosLDAP",
    "UsuarioLDAP",
    "CredenciaisInvalidas",
    "SemPerfil",
    "LDAPIndisponivel",
    "UsuarioJaExiste",
]
