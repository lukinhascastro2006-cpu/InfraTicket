"""
InfraTicket 2.0 — aplicação FastAPI.

Responsável por:
  • servir a interface (pasta frontend/) e a API (/api/...) no MESMO endereço;
  • aplicar cabeçalhos de segurança e a proteção CSRF;
  • tratar erros sem expor detalhes internos;
  • iniciar o banco e as tarefas automáticas.
"""
import asyncio
import logging
import os
import time
from contextlib import asynccontextmanager
from logging.handlers import RotatingFileHandler

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from . import config
from .routers import auth, gestao, painel, tickets
from .seed import inicializar_banco
from .services.agendador import executar_periodicamente

log = logging.getLogger("infraticket")


def configurar_logs() -> None:
    """Log em arquivo (dados/logs/infraticket.log, com rotação) e no console.
    Nunca registramos senhas, tokens, conteúdo de tickets ou e-mails."""
    if log.handlers:
        return
    config.preparar_pastas()
    formato = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", "%Y-%m-%d %H:%M:%S")
    arquivo = RotatingFileHandler(config.PASTA_LOGS / "infraticket.log", maxBytes=1_000_000, backupCount=5,
                                  encoding="utf-8")
    arquivo.setFormatter(formato)
    console = logging.StreamHandler()
    console.setFormatter(formato)
    log.addHandler(arquivo)
    log.addHandler(console)
    log.setLevel(logging.INFO)


@asynccontextmanager
async def ciclo_de_vida(app: FastAPI):
    configurar_logs()
    inicializar_banco()
    log.info("InfraTicket %s iniciado em http://%s:%s (dados em %s)", config.VERSAO, config.HOST, config.PORTA,
             config.DADOS)
    parar = asyncio.Event()
    tarefa = None
    # INFRATICKET_SEM_AGENDADOR=1 desliga as tarefas automáticas (usado nos testes)
    if os.environ.get("INFRATICKET_SEM_AGENDADOR") != "1":
        tarefa = asyncio.create_task(executar_periodicamente(parar))
    yield
    parar.set()
    if tarefa:
        tarefa.cancel()
    log.info("InfraTicket encerrado.")


app = FastAPI(title="InfraTicket API", version=config.VERSAO, lifespan=ciclo_de_vida,
              docs_url="/api/docs", redoc_url=None, openapi_url="/api/openapi.json")

CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
       "font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; "
       "frame-ancestors 'none'")
METODOS_SEGUROS = {"GET", "HEAD", "OPTIONS"}


@app.middleware("http")
async def seguranca(request: Request, call_next):
    inicio = time.perf_counter()
    caminho = request.url.path
    # Proteção CSRF: toda alteração via API precisa do cabeçalho próprio do InfraTicket
    # (outro site não consegue enviá-lo) e, se houver Origin, ele deve ser este servidor.
    if caminho.startswith("/api/") and request.method not in METODOS_SEGUROS:
        origem = request.headers.get("origin")
        host = request.headers.get("host", "")
        if request.headers.get(config.CABECALHO_CSRF) != "1" or (origem and origem.split("://")[-1] != host):
            return JSONResponse({"detail": "Requisição bloqueada pela proteção CSRF."}, status_code=403)
    resposta = await call_next(request)
    resposta.headers.setdefault("Content-Security-Policy", CSP)
    resposta.headers["X-Content-Type-Options"] = "nosniff"
    resposta.headers["X-Frame-Options"] = "DENY"
    resposta.headers["Referrer-Policy"] = "no-referrer"
    resposta.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    if caminho.startswith("/api/"):
        resposta.headers.setdefault("Cache-Control", "no-store")
        # Log de execução: método, rota, status e duração (sem parâmetros nem corpo)
        ms = (time.perf_counter() - inicio) * 1000
        nivel = logging.WARNING if resposta.status_code >= 400 else logging.INFO
        if resposta.status_code >= 400 or request.method not in METODOS_SEGUROS:
            log.log(nivel, "%s %s → %s (%.0f ms)", request.method, caminho, resposta.status_code, ms)
    return resposta


# ---------------- Tratamento de erros ----------------
@app.exception_handler(HTTPException)
async def erro_http(request: Request, exc: HTTPException):
    return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)


CAMPOS = {"titulo": "Título", "descricao": "Descrição", "criticidade": "Criticidade", "texto": "Texto",
          "solucao": "Solução", "motivo": "Motivo", "nome": "Nome", "login": "Login", "email": "E-mail",
          "nova_senha": "Nova senha", "senha": "Senha", "identificador": "Usuário", "nota": "Nota",
          "comentario": "Comentário", "termo": "Termo", "peso": "Peso"}


@app.exception_handler(RequestValidationError)
async def erro_validacao(request: Request, exc: RequestValidationError):
    mensagens = []
    for e in exc.errors():
        campo = str(e["loc"][-1]) if e.get("loc") else ""
        nome = CAMPOS.get(campo, campo)
        ctx = e.get("ctx") or {}
        if e["type"] == "string_too_short":
            msg = f"{nome}: mínimo de {ctx.get('min_length')} caracteres."
        elif e["type"] == "string_too_long":
            msg = f"{nome}: máximo de {ctx.get('max_length')} caracteres."
        elif e["type"] == "missing":
            msg = f"{nome}: campo obrigatório."
        elif e["type"] in ("literal_error", "enum"):
            msg = f"{nome}: valor inválido."
        elif e["type"] == "string_pattern_mismatch":
            msg = f"{nome}: formato inválido."
        elif e["type"] == "extra_forbidden":
            msg = f"Campo não permitido: {campo}."
        else:
            msg = f"{nome}: valor inválido."
        mensagens.append(msg)
    return JSONResponse({"detail": " ".join(dict.fromkeys(mensagens))}, status_code=422)


@app.exception_handler(Exception)
async def erro_inesperado(request: Request, exc: Exception):
    log.exception("Erro inesperado em %s %s", request.method, request.url.path)
    return JSONResponse({"detail": "Erro interno. Consulte o arquivo de log do sistema."}, status_code=500)


# ---------------- Rotas ----------------
app.include_router(auth.router)
app.include_router(tickets.router)
app.include_router(painel.router)
app.include_router(gestao.router)


@app.get("/api/saude", include_in_schema=False)
def saude():
    return {"sistema": "InfraTicket", "versao": config.VERSAO}


@app.get("/", include_in_schema=False)
def raiz():
    return RedirectResponse("/login/login.html")


# Interface (HTML, CSS, JS) — servida pelo próprio backend
app.mount("/", StaticFiles(directory=config.FRONTEND, html=True), name="frontend")
