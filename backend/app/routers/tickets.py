"""Rotas dos tickets: abertura, consulta, ações da equipe, conversa e anexos."""
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from ..database import obter_db
from ..models import CRITICIDADES, STATUS_FINALIZADOS, Anexo, Categoria, Departamento, Ticket, Usuario
from ..schemas import (AtribuirEntrada, AvaliacaoEntrada, ComentarioEntrada, CriticidadeEntrada,
                       ReclassificarEntrada, SolucaoEntrada, StatusEntrada, TicketCriar, TransferirEntrada,
                       TriagemPrevia)
from ..security import exigir_perfil
from ..services import anexos as srv_anexos
from ..services import sla
from ..services import tickets as srv
from ..services.triagem import EntradaTriagem, classificar

router = APIRouter(prefix="/api", tags=["Tickets"])

qualquer = exigir_perfil("colaborador", "tecnico", "gestor")
colaborador = exigir_perfil("colaborador")
tecnico = exigir_perfil("tecnico")


# ---------------- Dados de apoio ----------------
@router.get("/categorias")
def categorias(u: Usuario = Depends(qualquer), db: Session = Depends(obter_db)):
    q = select(Categoria).where(Categoria.ativo.is_(True)).options(selectinload(Categoria.departamento))
    return [{"id": c.id, "nome": c.nome, "descricao": c.descricao, "departamento": c.departamento.nome,
             "departamento_id": c.departamento_id} for c in db.scalars(q.order_by(Categoria.nome))]


@router.get("/departamentos")
def departamentos(u: Usuario = Depends(qualquer), db: Session = Depends(obter_db)):
    q = select(Departamento).where(Departamento.ativo.is_(True)).order_by(Departamento.nome)
    return [{"id": d.id, "nome": d.nome, "descricao": d.descricao} for d in db.scalars(q)]


@router.get("/tecnicos")
def tecnicos(departamento_id: int | None = None, u: Usuario = Depends(exigir_perfil("tecnico", "gestor")),
             db: Session = Depends(obter_db)):
    if u.perfil == "tecnico":
        departamento_id = u.departamento_id
    q = select(Usuario).where(Usuario.perfil == "tecnico", Usuario.ativo.is_(True))
    if departamento_id:
        q = q.where(Usuario.departamento_id == departamento_id)
    return [{"id": t.id, "nome": t.nome, "departamento_id": t.departamento_id}
            for t in db.scalars(q.order_by(Usuario.nome))]


@router.post("/triagem/previa")
def triagem_previa(dados: TriagemPrevia, u: Usuario = Depends(qualquer), db: Session = Depends(obter_db)):
    """Mostra a classificação enquanto o colaborador digita (nada é gravado)."""
    r = classificar(db, EntradaTriagem(dados.titulo, dados.descricao, dados.criticidade,
                                       dados.categoria_id, dados.tipo_problema))
    db.rollback()
    return r.como_dict()


# ---------------- Tickets ----------------
@router.post("/tickets", status_code=201)
def abrir(dados: TicketCriar, u: Usuario = Depends(colaborador), db: Session = Depends(obter_db)):
    t = srv.abrir(db, u, dados)
    db.commit()
    return srv.detalhe(db, u, t)


@router.get("/tickets")
def listar(escopo: str = Query("todos", pattern="^(todos|meus|nao_atribuidos|atencao)$"),
           status: str | None = None, criticidade: str | None = None, categoria_id: int | None = None,
           departamento_id: int | None = None, responsavel_id: int | None = None,
           data_inicio: date | None = None, data_fim: date | None = None,
           busca: str | None = Query(None, max_length=100),
           u: Usuario = Depends(qualquer), db: Session = Depends(obter_db)):
    q = select(Ticket).options(selectinload(Ticket.departamento), selectinload(Ticket.categoria),
                               selectinload(Ticket.responsavel), selectinload(Ticket.solicitante))
    # Escopo obrigatório por perfil (verificado no servidor)
    if u.perfil == "colaborador":
        q = q.where(Ticket.solicitante_id == u.id)
    elif u.perfil == "tecnico":
        q = q.where(Ticket.departamento_id == u.departamento_id)
    elif departamento_id:
        q = q.where(Ticket.departamento_id == departamento_id)

    if escopo == "meus" and u.perfil == "tecnico":
        q = q.where(Ticket.responsavel_id == u.id)
    if escopo == "nao_atribuidos":
        q = q.where(Ticket.responsavel_id.is_(None), Ticket.status.not_in(STATUS_FINALIZADOS))
    if status == "Pendentes":
        q = q.where(Ticket.status.not_in(STATUS_FINALIZADOS))
    elif status:
        q = q.where(Ticket.status == status)
    if criticidade in CRITICIDADES:
        q = q.where(Ticket.prioridade == criticidade)
    if categoria_id:
        q = q.where(Ticket.categoria_id == categoria_id)
    if responsavel_id and u.perfil != "colaborador":
        q = q.where(Ticket.responsavel_id == responsavel_id)
    if data_inicio:
        q = q.where(Ticket.criado_em >= datetime.combine(data_inicio, datetime.min.time()))
    if data_fim:
        q = q.where(Ticket.criado_em < datetime.combine(data_fim + timedelta(days=1), datetime.min.time()))
    if busca:
        termo = f"%{busca.strip()}%"
        cond = [Ticket.titulo.ilike(termo), Ticket.descricao.ilike(termo)]
        if busca.strip().upper().startswith("IT-") and busca.strip()[3:].isdigit():
            cond.append(Ticket.id == int(busca.strip()[3:]))
        elif busca.strip().isdigit():
            cond.append(Ticket.id == int(busca.strip()))
        if u.perfil != "colaborador":
            cond.append(Ticket.solicitante.has(Usuario.nome.ilike(termo)))
        q = q.where(or_(*cond))

    tickets = list(db.scalars(q.order_by(Ticket.criado_em.desc()).limit(500)))
    ctx = sla.contexto(db)
    itens = [srv.resumo(t, sla.estado(db, t, ctx=ctx)) for t in tickets]
    if escopo == "atencao":
        itens = [i for i in itens if i["sla"]["pior"] in ("atrasado", "proximo")]
    if u.perfil != "colaborador":
        # Fila: pendentes primeiro → SLA mais grave → maior prioridade → mais antigo
        peso_sla = {"atrasado": 0, "proximo": 1, "no_prazo": 2, "ok": 3}
        itens.sort(key=lambda i: (i["status"] in STATUS_FINALIZADOS, peso_sla.get(i["sla"]["pior"], 3),
                                  -CRITICIDADES.index(i["prioridade"]), i["criado_em"]))
    return itens


@router.get("/tickets/{ticket_id}")
def detalhe(ticket_id: int, u: Usuario = Depends(qualquer), db: Session = Depends(obter_db)):
    return srv.detalhe(db, u, srv.obter_ticket(db, u, ticket_id))


def _acao(db, u, ticket_id, funcao, *args):
    t = srv.obter_ticket(db, u, ticket_id)
    funcao(db, u, t, *args)
    db.commit()
    db.refresh(t)
    return srv.detalhe(db, u, t)


@router.post("/tickets/{ticket_id}/assumir")
def assumir(ticket_id: int, u: Usuario = Depends(tecnico), db: Session = Depends(obter_db)):
    return _acao(db, u, ticket_id, srv.assumir)


@router.post("/tickets/{ticket_id}/atribuir")
def atribuir(ticket_id: int, dados: AtribuirEntrada, u: Usuario = Depends(tecnico), db: Session = Depends(obter_db)):
    return _acao(db, u, ticket_id, srv.atribuir, dados.responsavel_id)


@router.post("/tickets/{ticket_id}/departamento")
def transferir(ticket_id: int, dados: TransferirEntrada, u: Usuario = Depends(tecnico),
               db: Session = Depends(obter_db)):
    t = srv.obter_ticket(db, u, ticket_id)
    srv.transferir_departamento(db, u, t, dados.departamento_id, dados.motivo)
    db.commit()
    return {"ok": True, "mensagem": "Ticket encaminhado. Ele saiu da fila do seu departamento."}


@router.post("/tickets/{ticket_id}/classificacao")
def reclassificar(ticket_id: int, dados: ReclassificarEntrada, u: Usuario = Depends(tecnico),
                  db: Session = Depends(obter_db)):
    t = srv.obter_ticket(db, u, ticket_id)
    dep_antes = t.departamento_id
    srv.reclassificar(db, u, t, dados.categoria_id, dados.motivo)
    db.commit()
    if t.departamento_id != dep_antes:
        return {"ok": True, "saiu_da_fila": True,
                "mensagem": "Classificação corrigida. O ticket foi encaminhado para outro departamento."}
    db.refresh(t)
    return srv.detalhe(db, u, t)


@router.post("/tickets/{ticket_id}/criticidade")
def criticidade(ticket_id: int, dados: CriticidadeEntrada, u: Usuario = Depends(tecnico),
                db: Session = Depends(obter_db)):
    return _acao(db, u, ticket_id, srv.alterar_criticidade, dados.criticidade, dados.motivo)


@router.post("/tickets/{ticket_id}/status")
def status(ticket_id: int, dados: StatusEntrada, u: Usuario = Depends(tecnico), db: Session = Depends(obter_db)):
    return _acao(db, u, ticket_id, srv.alterar_status, dados.status, dados.comentario)


@router.post("/tickets/{ticket_id}/resolver")
def resolver(ticket_id: int, dados: SolucaoEntrada, u: Usuario = Depends(tecnico), db: Session = Depends(obter_db)):
    return _acao(db, u, ticket_id, srv.resolver, dados.solucao)


@router.post("/tickets/{ticket_id}/comentarios", status_code=201)
def comentar(ticket_id: int, dados: ComentarioEntrada, u: Usuario = Depends(qualquer),
             db: Session = Depends(obter_db)):
    return _acao(db, u, ticket_id, srv.comentar, dados.texto, dados.interno)


@router.post("/tickets/{ticket_id}/avaliacao")
def avaliar(ticket_id: int, dados: AvaliacaoEntrada, u: Usuario = Depends(colaborador),
            db: Session = Depends(obter_db)):
    return _acao(db, u, ticket_id, srv.avaliar, dados.confirmar, dados.nota, dados.comentario)


# ---------------- Anexos ----------------
@router.post("/tickets/{ticket_id}/anexos", status_code=201)
async def enviar_anexo(ticket_id: int, arquivo: UploadFile = File(...), interno: bool = Form(False),
                       u: Usuario = Depends(qualquer), db: Session = Depends(obter_db)):
    t = srv.obter_ticket(db, u, ticket_id)
    if t.status == "Encerrado":
        raise HTTPException(409, "Ticket encerrado não recebe anexos.")
    if u.perfil == "gestor":
        raise HTTPException(403, "O gestor não anexa arquivos aos tickets.")
    if u.perfil == "tecnico" and t.departamento_id != u.departamento_id:
        raise HTTPException(403, "Apenas técnicos do departamento responsável.")
    if u.perfil == "colaborador":
        interno = False
    a = await srv_anexos.salvar(db, u, t, arquivo, interno)
    from ..services.auditoria import registrar_historico
    registrar_historico(db, t.id, u, "Anexo adicionado", detalhe=a.nome_original, publico=not interno)
    db.commit()
    return {"id": a.id, "nome": a.nome_original, "tamanho": a.tamanho, "tipo": a.tipo_mime}


@router.get("/anexos/{anexo_id}")
def baixar_anexo(anexo_id: int, inline: bool = False, u: Usuario = Depends(qualquer),
                 db: Session = Depends(obter_db)):
    a = db.get(Anexo, anexo_id)
    if not a:
        raise HTTPException(404, "Anexo não encontrado.")
    t = srv.obter_ticket(db, u, a.ticket_id)       # confere se pode ver o ticket
    if a.interno and u.perfil == "colaborador":
        raise HTTPException(404, "Anexo não encontrado.")
    caminho = srv_anexos.caminho(a)
    if not caminho.exists():
        raise HTTPException(404, "Arquivo não encontrado no disco.")
    # Imagens podem ser exibidas na tela; o resto é sempre baixado, nunca aberto/executado
    disposicao = "inline" if inline and a.tipo_mime.startswith("image/") else "attachment"
    return FileResponse(caminho, media_type=a.tipo_mime, filename=a.nome_original,
                        content_disposition_type=disposicao,
                        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store",
                                 "Content-Security-Policy": "default-src 'none'; img-src 'self'; sandbox"})
