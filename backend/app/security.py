"""
Segurança: senhas (Argon2id), sessões, permissões e limite de tentativas.
"""
import hashlib
import re
import secrets
from datetime import timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import config
from .database import obter_db
from .models import Sessao, TentativaLogin, Usuario, agora

# Argon2id com parâmetros recomendados pela OWASP (64 MiB, 3 iterações)
_hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=4)

# Hash "falso" usado quando o login não existe: assim o tempo de resposta é
# parecido e não revela quais logins existem.
_HASH_FALSO = _hasher.hash("senha-inexistente-" + secrets.token_hex(8))


# --------------------------------------------------------------------------
# Senhas
# --------------------------------------------------------------------------
def gerar_hash(senha: str) -> str:
    return _hasher.hash(senha)


def verificar_senha(senha: str, hash_salvo: str | None) -> bool:
    try:
        return _hasher.verify(hash_salvo or _HASH_FALSO, senha)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def precisa_rehash(hash_salvo: str) -> bool:
    return _hasher.check_needs_rehash(hash_salvo)


def validar_politica_senha(senha: str) -> str | None:
    """Devolve a mensagem de erro ou None se a senha for aceitável."""
    if len(senha) < 8:
        return "A senha deve ter pelo menos 8 caracteres."
    if len(senha) > 128:
        return "A senha deve ter no máximo 128 caracteres."
    if not re.search(r"[A-Za-z]", senha) or not re.search(r"\d", senha):
        return "A senha deve conter letras e números."
    return None


def gerar_senha_temporaria() -> str:
    """Senha temporária legível (ex.: Kp7x-Qm3a-Z9wr)."""
    alfabeto = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghjkmnpqrstuvwxyz23456789"
    blocos = ["".join(secrets.choice(alfabeto) for _ in range(4)) for _ in range(3)]
    senha = "-".join(blocos)
    return senha if re.search(r"\d", senha) else senha[:-1] + "7"


# --------------------------------------------------------------------------
# Sessões
# --------------------------------------------------------------------------
def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def criar_sessao(db: Session, usuario: Usuario) -> str:
    """Cria a sessão e devolve o token (que vai para o cookie HttpOnly)."""
    token = secrets.token_urlsafe(32)
    instante = agora()
    db.add(Sessao(token_hash=_hash_token(token), usuario_id=usuario.id,
                  criada_em=instante, ultimo_uso_em=instante,
                  expira_em=instante + timedelta(hours=config.SESSAO_DURACAO_MAX_H)))
    # Limpa sessões vencidas de todos os usuários
    db.query(Sessao).filter(Sessao.expira_em < instante).delete()
    return token


def encerrar_sessao(db: Session, token: str | None) -> None:
    if token:
        db.query(Sessao).filter(Sessao.token_hash == _hash_token(token)).delete()


def encerrar_todas_sessoes(db: Session, usuario_id: int, exceto_token: str | None = None) -> None:
    q = db.query(Sessao).filter(Sessao.usuario_id == usuario_id)
    if exceto_token:
        q = q.filter(Sessao.token_hash != _hash_token(exceto_token))
    q.delete()


def configurar_cookie(resposta, token: str) -> None:
    resposta.set_cookie(
        config.COOKIE_SESSAO, token,
        httponly=True,          # JavaScript não consegue ler (protege contra XSS)
        samesite="strict",      # não é enviado por outros sites (protege contra CSRF)
        secure=False,           # localhost usa HTTP; em rede/HTTPS deve ser True
        path="/",
        max_age=config.SESSAO_DURACAO_MAX_H * 3600,
    )


def usuario_atual(request: Request, db: Session = Depends(obter_db)) -> Usuario:
    """Dependência: devolve o usuário logado ou responde 401."""
    token = request.cookies.get(config.COOKIE_SESSAO)
    if not token:
        raise HTTPException(401, "Sessão não iniciada. Faça login.")
    sessao = db.scalar(select(Sessao).where(Sessao.token_hash == _hash_token(token)))
    instante = agora()
    if (not sessao or sessao.expira_em < instante
            or sessao.ultimo_uso_em + timedelta(minutes=config.SESSAO_INATIVIDADE_MIN) < instante):
        if sessao:
            db.delete(sessao)
            db.commit()
        raise HTTPException(401, "Sessão expirada. Faça login novamente.")
    usuario = sessao.usuario
    if not usuario.ativo:
        raise HTTPException(401, "Usuário desativado.")
    # Renova o tempo de inatividade no máximo uma vez por minuto
    if (instante - sessao.ultimo_uso_em).total_seconds() > 60:
        sessao.ultimo_uso_em = instante
        db.commit()
    request.state.usuario = usuario
    return usuario


def exigir_perfil(*perfis: str):
    """Dependência que exige um dos perfis informados (verificação no servidor)."""
    def _verificar(usuario: Usuario = Depends(usuario_atual)) -> Usuario:
        if usuario.perfil not in perfis:
            raise HTTPException(403, "Você não tem permissão para esta ação.")
        if usuario.trocar_senha:
            raise HTTPException(403, "Troque sua senha temporária antes de continuar.")
        return usuario
    return _verificar


# --------------------------------------------------------------------------
# Proteção contra tentativas excessivas de login
# --------------------------------------------------------------------------
def login_bloqueado(db: Session, identificador: str, origem: str) -> bool:
    desde = agora() - timedelta(minutes=config.LOGIN_JANELA_MIN)
    falhas_conta = db.scalar(select(func.count()).select_from(TentativaLogin).where(
        TentativaLogin.identificador == identificador, TentativaLogin.sucesso.is_(False),
        TentativaLogin.criada_em >= desde))
    falhas_origem = db.scalar(select(func.count()).select_from(TentativaLogin).where(
        TentativaLogin.origem == origem, TentativaLogin.sucesso.is_(False),
        TentativaLogin.criada_em >= desde))
    return falhas_conta >= config.LOGIN_MAX_FALHAS_CONTA or falhas_origem >= config.LOGIN_MAX_FALHAS_ORIGEM


def registrar_tentativa(db: Session, identificador: str, origem: str, sucesso: bool) -> None:
    db.add(TentativaLogin(identificador=identificador, origem=origem, sucesso=sucesso))
    if sucesso:  # login certo zera as falhas daquela conta
        db.query(TentativaLogin).filter(TentativaLogin.identificador == identificador,
                                        TentativaLogin.sucesso.is_(False)).delete()
    # mantém a tabela pequena
    db.query(TentativaLogin).filter(TentativaLogin.criada_em < agora() - timedelta(days=1)).delete()
