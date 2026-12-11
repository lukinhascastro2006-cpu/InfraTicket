"""Rotas de autenticação: login, logout, usuário atual e troca de senha."""
import logging

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .. import config
from ..database import obter_db
from ..models import Usuario, agora
from ..schemas import LoginEntrada, TrocaSenhaEntrada
from ..security import (configurar_cookie, criar_sessao, encerrar_sessao, encerrar_todas_sessoes, gerar_hash,
                        login_bloqueado, precisa_rehash, registrar_tentativa, usuario_atual,
                        validar_politica_senha, verificar_senha)
from ..services.auditoria import registrar_auditoria

router = APIRouter(prefix="/api/auth", tags=["Autenticação"])
log = logging.getLogger("infraticket")

MSG_INVALIDO = "Usuário ou senha inválidos."


def dados_usuario(u: Usuario) -> dict:
    return {"id": u.id, "nome": u.nome, "login": u.login, "email": u.email, "perfil": u.perfil,
            "departamento_id": u.departamento_id, "departamento": u.departamento.nome if u.departamento else None,
            "trocar_senha": u.trocar_senha, "demo": u.demo}


def _origem(request: Request) -> str:
    return request.client.host if request.client else "desconhecida"


@router.post("/login")
def login(dados: LoginEntrada, request: Request, response: Response, db: Session = Depends(obter_db)):
    ident = dados.identificador.lower()
    origem = _origem(request)
    if login_bloqueado(db, ident, origem):
        log.warning("Login bloqueado temporariamente por excesso de tentativas (conta/origem).")
        raise HTTPException(429, f"Muitas tentativas sem sucesso. Aguarde {config.LOGIN_JANELA_MIN} minutos "
                                 "e tente novamente.")
    u = db.scalar(select(Usuario).where(or_(func.lower(Usuario.login) == ident, func.lower(Usuario.email) == ident)))
    ok = verificar_senha(dados.senha, u.senha_hash if u else None)  # sempre roda o hash (tempo constante)
    if not u or not ok or not u.ativo:
        registrar_tentativa(db, ident, origem, False)
        db.commit()
        raise HTTPException(401, MSG_INVALIDO)

    registrar_tentativa(db, ident, origem, True)
    if precisa_rehash(u.senha_hash):
        u.senha_hash = gerar_hash(dados.senha)
    u.ultimo_login_em = agora()
    token = criar_sessao(db, u)
    registrar_auditoria(db, u, "Login", "usuario", u.id)
    db.commit()
    configurar_cookie(response, token)
    log.info("Login efetuado (usuário id=%s, perfil=%s).", u.id, u.perfil)
    return {"usuario": dados_usuario(u)}


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(obter_db)):
    token = request.cookies.get(config.COOKIE_SESSAO)
    encerrar_sessao(db, token)
    db.commit()
    response.delete_cookie(config.COOKIE_SESSAO, path="/")
    return {"ok": True}


@router.get("/eu")
def eu(u: Usuario = Depends(usuario_atual)):
    return dados_usuario(u)


@router.post("/trocar-senha")
def trocar_senha(dados: TrocaSenhaEntrada, request: Request, u: Usuario = Depends(usuario_atual),
                 db: Session = Depends(obter_db)):
    if not verificar_senha(dados.senha_atual, u.senha_hash):
        raise HTTPException(400, "A senha atual está incorreta.")
    problema = validar_politica_senha(dados.nova_senha)
    if problema:
        raise HTTPException(422, problema)
    if dados.nova_senha == dados.senha_atual:
        raise HTTPException(422, "A nova senha deve ser diferente da atual.")
    u = db.merge(u)
    u.senha_hash = gerar_hash(dados.nova_senha)
    u.trocar_senha = False
    u.demo = False  # trocou a senha: deixa de ser uma conta com senha padrão
    # encerra as outras sessões deste usuário (outros navegadores)
    encerrar_todas_sessoes(db, u.id, exceto_token=request.cookies.get(config.COOKIE_SESSAO))
    registrar_auditoria(db, u, "Senha alterada", "usuario", u.id)
    db.commit()
    return {"ok": True}
