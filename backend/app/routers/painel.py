"""Rotas de dashboard, relatórios e notificações."""
from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from ..database import obter_db
from ..models import Categoria, Departamento, Notificacao, Usuario
from ..security import exigir_perfil
from ..services import indicadores, relatorios
from ..services.auditoria import registrar_auditoria

router = APIRouter(prefix="/api", tags=["Painel"])
qualquer = exigir_perfil("colaborador", "tecnico", "gestor")


def filtros_da_consulta(data_inicio: date | None = None, data_fim: date | None = None,
                        departamento_id: int | None = None, responsavel_id: int | None = None,
                        criticidade: str | None = Query(None, pattern="^(Baixa|Média|Alta|Crítica)$"),
                        status: str | None = None, categoria_id: int | None = None) -> indicadores.Filtros:
    if data_inicio and data_fim and data_fim < data_inicio:
        raise HTTPException(422, "A data final deve ser igual ou posterior à data inicial.")
    return indicadores.Filtros(data_inicio, data_fim, departamento_id, responsavel_id, criticidade, status,
                               categoria_id)


@router.get("/dashboard")
def dashboard(f: indicadores.Filtros = Depends(filtros_da_consulta),
              u: Usuario = Depends(exigir_perfil("tecnico", "gestor")), db: Session = Depends(obter_db)):
    dados = indicadores.calcular(db, indicadores.aplicar_escopo(u, f))
    return {k: v for k, v in dados.items() if not k.startswith("_")}


def _descrever_filtros(db: Session, f: indicadores.Filtros) -> str:
    partes = []
    if f.data_inicio or f.data_fim:
        de = f.data_inicio.strftime("%d/%m/%Y") if f.data_inicio else "início"
        ate = f.data_fim.strftime("%d/%m/%Y") if f.data_fim else "hoje"
        partes.append(f"Período: {de} a {ate}")
    if f.departamento_id:
        d = db.get(Departamento, f.departamento_id)
        partes.append(f"Departamento: {d.nome if d else '?'}")
    if f.responsavel_id:
        r = db.get(Usuario, f.responsavel_id)
        partes.append(f"Responsável: {r.nome if r else '?'}")
    if f.categoria_id:
        c = db.get(Categoria, f.categoria_id)
        partes.append(f"Categoria: {c.nome if c else '?'}")
    if f.criticidade:
        partes.append(f"Criticidade: {f.criticidade}")
    if f.status:
        partes.append(f"Status: {f.status}")
    return " · ".join(partes) or "Sem filtros (todos os tickets)"


@router.get("/relatorios/{tipo}")
def relatorio(tipo: str, formato: str = Query("csv", pattern="^(csv|xlsx|pdf)$"),
              f: indicadores.Filtros = Depends(filtros_da_consulta),
              u: Usuario = Depends(exigir_perfil("gestor")), db: Session = Depends(obter_db)):
    if tipo not in relatorios.TIPOS:
        raise HTTPException(404, "Relatório desconhecido.")
    dados = indicadores.calcular(db, f)
    cols, linhas = relatorios.montar(tipo, dados)
    titulo, filtros_txt = relatorios.TIPOS[tipo], _descrever_filtros(db, f)
    if formato == "csv":
        conteudo, mime = relatorios.para_csv(cols, linhas), "text/csv; charset=utf-8"
    elif formato == "xlsx":
        conteudo = relatorios.para_xlsx(titulo, filtros_txt, cols, linhas)
        mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    else:
        conteudo, mime = relatorios.para_pdf(titulo, filtros_txt, cols, linhas), "application/pdf"
    registrar_auditoria(db, u, "Relatório exportado", "relatorio", tipo, f"{formato.upper()} · {filtros_txt}")
    db.commit()
    nome = f"infraticket_{tipo}_{datetime.now():%Y%m%d_%H%M}.{formato}"
    return Response(conteudo, media_type=mime, headers={"Content-Disposition": f'attachment; filename="{nome}"',
                                                        "Cache-Control": "no-store"})


@router.get("/relatorios")
def tipos_relatorio(u: Usuario = Depends(exigir_perfil("gestor"))):
    return [{"tipo": k, "titulo": v} for k, v in relatorios.TIPOS.items()]


# ---------------- Notificações ----------------
@router.get("/notificacoes")
def notificacoes(apenas_nao_lidas: bool = False, u: Usuario = Depends(qualquer), db: Session = Depends(obter_db)):
    q = select(Notificacao).where(Notificacao.usuario_id == u.id)
    if apenas_nao_lidas:
        q = q.where(Notificacao.lida.is_(False))
    itens = db.scalars(q.order_by(Notificacao.id.desc()).limit(50)).all()
    nao_lidas = db.scalar(select(func.count()).select_from(Notificacao)
                          .where(Notificacao.usuario_id == u.id, Notificacao.lida.is_(False)))
    return {"nao_lidas": nao_lidas,
            "itens": [{"id": n.id, "tipo": n.tipo, "titulo": n.titulo, "mensagem": n.mensagem, "lida": n.lida,
                       "ticket_id": n.ticket_id, "criada_em": n.criada_em.isoformat()} for n in itens]}


@router.post("/notificacoes/{notificacao_id}/lida")
def marcar_lida(notificacao_id: int, u: Usuario = Depends(qualquer), db: Session = Depends(obter_db)):
    db.execute(update(Notificacao).where(Notificacao.id == notificacao_id, Notificacao.usuario_id == u.id)
               .values(lida=True))
    db.commit()
    return {"ok": True}


@router.post("/notificacoes/ler-todas")
def ler_todas(u: Usuario = Depends(qualquer), db: Session = Depends(obter_db)):
    db.execute(update(Notificacao).where(Notificacao.usuario_id == u.id).values(lida=True))
    db.commit()
    return {"ok": True}
