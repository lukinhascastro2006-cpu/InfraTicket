"""
REGRAS DE NEGÓCIO dos tickets — executadas no servidor.

Toda ação:
  1. verifica a permissão de quem está pedindo;
  2. valida a transição;
  3. altera o ticket;
  4. registra o histórico (antes/depois);
  5. gera as notificações.
O commit é feito pela rota, ao final, para que tudo aconteça junto
(ou nada aconteça, em caso de erro).
"""
import json

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import (CRITICIDADES, STATUS_FINALIZADOS, Categoria, Comentario, CorrecaoTriagem,
                      Departamento, Ticket, Usuario, agora)
from . import sla
from .auditoria import registrar_historico
from .notificacoes import equipe_do_ticket, gestores, notificar, tecnicos_do_departamento
from .triagem import EntradaTriagem, classificar


def erro(status: int, mensagem: str):
    raise HTTPException(status, mensagem)


# --------------------------------------------------------------------------
# Permissões
# --------------------------------------------------------------------------
def pode_ver(u: Usuario, t: Ticket) -> bool:
    if u.perfil == "gestor":
        return True
    if u.perfil == "tecnico":
        return t.departamento_id == u.departamento_id
    return t.solicitante_id == u.id


def obter_ticket(db: Session, u: Usuario, ticket_id: int) -> Ticket:
    t = db.get(Ticket, ticket_id)
    # 404 também quando não tem permissão: não revela que o ticket existe
    if not t or not pode_ver(u, t):
        erro(404, "Ticket não encontrado.")
    return t


def _exigir_tecnico_da_area(u: Usuario, t: Ticket) -> None:
    if u.perfil != "tecnico" or t.departamento_id != u.departamento_id:
        erro(403, "Apenas técnicos do departamento responsável podem executar esta ação.")


def _exigir_responsavel(u: Usuario, t: Ticket) -> None:
    _exigir_tecnico_da_area(u, t)
    if t.responsavel_id != u.id:
        erro(409, "Assuma o ticket antes de executar esta ação.")


def _exigir_aberto(t: Ticket) -> None:
    if t.status == "Encerrado":
        erro(409, "Ticket encerrado: disponível apenas para consulta.")


def _toque_equipe(db: Session, t: Ticket, u: Usuario) -> None:
    """Registra uma atualização feita pela equipe (conta para o SLA)."""
    instante = agora()
    t.atualizado_em = instante
    if u.perfil == "tecnico":
        # a primeira ação de um técnico da área conta como primeiro atendimento
        sla.registrar_primeiro_atendimento(db, t, instante)


# --------------------------------------------------------------------------
# Abertura
# --------------------------------------------------------------------------
def abrir(db: Session, u: Usuario, dados) -> Ticket:
    if u.perfil != "colaborador":
        erro(403, "Somente colaboradores abrem tickets por esta área.")
    if dados.categoria_id is not None:
        cat = db.get(Categoria, dados.categoria_id)
        if not cat or not cat.ativo:
            erro(422, "Categoria inválida.")

    r = classificar(db, EntradaTriagem(titulo=dados.titulo, descricao=dados.descricao,
                                       criticidade_informada=dados.criticidade,
                                       categoria_informada_id=dados.categoria_id,
                                       tipo_problema=dados.tipo_problema))
    instante = agora()
    t = Ticket(solicitante_id=u.id, departamento_id=r.departamento_id, categoria_id=r.categoria_id,
               categoria_informada_id=dados.categoria_id, titulo=dados.titulo, descricao=dados.descricao,
               tipo_problema=dados.tipo_problema, criticidade_informada=dados.criticidade,
               criticidade=dados.criticidade, criticidade_sugerida=r.criticidade_sugerida,
               prioridade=r.prioridade, status="Aberto", triagem_json=json.dumps(r.como_dict(), ensure_ascii=False),
               triagem_confianca=r.confianca, criado_em=instante, atualizado_em=instante)
    db.add(t)
    db.flush()
    sla.recalcular_prazos(db, t)

    registrar_historico(db, t.id, u, "Ticket aberto", status=(None, "Aberto"),
                        detalhe=f"Criticidade informada: {dados.criticidade}.")
    registrar_historico(db, t.id, None, "Triagem automática", departamento=(None, r.departamento),
                        detalhe=f"Categoria: {r.categoria}. Departamento: {r.departamento}. "
                                f"Criticidade sugerida: {r.criticidade_sugerida}. Prioridade: {r.prioridade}. "
                                f"Confiança: {r.confianca}.")

    msg = f"{t.titulo} — prioridade {t.prioridade}"
    notificar(db, tecnicos_do_departamento(db, t.departamento_id), "novo_ticket", t, msg)
    if t.prioridade == "Crítica":
        notificar(db, gestores(db), "novo_ticket", t, "Ticket CRÍTICO: " + msg)
    return t


# --------------------------------------------------------------------------
# Ações da equipe técnica
# --------------------------------------------------------------------------
def assumir(db: Session, u: Usuario, t: Ticket) -> None:
    _exigir_tecnico_da_area(u, t)
    _exigir_aberto(t)
    if t.responsavel_id == u.id:
        erro(409, "Você já é o responsável por este ticket.")
    anterior = t.responsavel
    st_ant = t.status
    t.responsavel_id = u.id
    if t.status == "Aberto":
        t.status = "Em atendimento"
    db.flush()
    db.refresh(t)
    _toque_equipe(db, t, u)
    registrar_historico(db, t.id, u, "Ticket assumido", status=(st_ant, t.status),
                        responsavel=(anterior.nome if anterior else None, u.nome),
                        detalhe="Responsabilidade transferida." if anterior else "")
    notificar(db, [t.solicitante_id], "assumido", t, f"{u.nome} está cuidando do seu chamado.")
    if anterior:
        notificar(db, [anterior], "atualizado", t, f"{u.nome} assumiu este ticket.", autor=u)


def atribuir(db: Session, u: Usuario, t: Ticket, novo_id: int) -> None:
    _exigir_tecnico_da_area(u, t)
    _exigir_aberto(t)
    novo = db.get(Usuario, novo_id)
    if not novo or novo.perfil != "tecnico" or not novo.ativo or novo.departamento_id != t.departamento_id:
        erro(422, "O novo responsável deve ser um técnico ativo do mesmo departamento.")
    if t.responsavel_id == novo.id:
        erro(409, "Este técnico já é o responsável.")
    anterior = t.responsavel
    st_ant = t.status
    t.responsavel_id = novo.id
    if t.status == "Aberto":
        t.status = "Em atendimento"
    t.atualizado_em = agora()
    registrar_historico(db, t.id, u, "Responsável alterado", status=(st_ant, t.status),
                        responsavel=(anterior.nome if anterior else None, novo.nome))
    notificar(db, [novo], "atribuido", t, f"{u.nome} atribuiu este ticket a você.", autor=u)
    if anterior:
        notificar(db, [anterior], "atualizado", t, f"Ticket reatribuído para {novo.nome}.", autor=u)


def _mover_departamento(db: Session, u: Usuario, t: Ticket, novo_dep: Departamento, acao: str, motivo: str):
    dep_ant = t.departamento.nome
    resp_ant = t.responsavel.nome if t.responsavel else None
    st_ant = t.status
    t.departamento_id = novo_dep.id
    t.responsavel_id = None
    if t.status not in STATUS_FINALIZADOS:
        if t.status == "Aguardando informações":
            sla.retomar(db, t, agora())
        t.status = "Aberto"
    t.atualizado_em = agora()
    registrar_historico(db, t.id, u, acao, status=(st_ant, t.status), departamento=(dep_ant, novo_dep.nome),
                        responsavel=(resp_ant, None), detalhe=motivo)
    notificar(db, tecnicos_do_departamento(db, novo_dep.id), "transferido", t,
              f"Encaminhado por {u.nome} ({dep_ant}). Motivo: {motivo}", autor=u)
    notificar(db, [t.solicitante_id], "atualizado", t, f"Seu chamado foi encaminhado para {novo_dep.nome}.")


def transferir_departamento(db: Session, u: Usuario, t: Ticket, departamento_id: int, motivo: str) -> None:
    _exigir_tecnico_da_area(u, t)
    _exigir_aberto(t)
    novo = db.get(Departamento, departamento_id)
    if not novo or not novo.ativo:
        erro(422, "Departamento inválido.")
    if novo.id == t.departamento_id:
        erro(409, "O ticket já está neste departamento.")
    _mover_departamento(db, u, t, novo, "Departamento alterado", motivo)


def reclassificar(db: Session, u: Usuario, t: Ticket, categoria_id: int, motivo: str) -> None:
    """Corrige a classificação automática. Se a nova categoria pertence a
    outro departamento, o ticket é encaminhado para ele."""
    _exigir_tecnico_da_area(u, t)
    _exigir_aberto(t)
    cat = db.get(Categoria, categoria_id)
    if not cat or not cat.ativo:
        erro(422, "Categoria inválida.")
    if cat.id == t.categoria_id:
        erro(409, "O ticket já está nesta categoria.")
    cat_ant, dep_ant = t.categoria.nome, t.departamento.nome
    db.add(CorrecaoTriagem(ticket_id=t.id, usuario_id=u.id, categoria_anterior=cat_ant, categoria_nova=cat.nome,
                           departamento_anterior=dep_ant, departamento_novo=cat.departamento.nome,
                           texto=f"{t.titulo}\n{t.descricao}"))
    t.categoria_id = cat.id
    detalhe = f"Categoria: {cat_ant} → {cat.nome}. Motivo: {motivo}"
    if cat.departamento_id != t.departamento_id:
        _mover_departamento(db, u, t, cat.departamento, "Classificação corrigida", detalhe)
    else:
        t.atualizado_em = agora()
        registrar_historico(db, t.id, u, "Classificação corrigida", detalhe=detalhe)


def alterar_criticidade(db: Session, u: Usuario, t: Ticket, nova: str, motivo: str) -> None:
    _exigir_tecnico_da_area(u, t)
    _exigir_aberto(t)
    if nova not in CRITICIDADES:
        erro(422, "Criticidade inválida.")
    if nova == t.criticidade and nova == t.prioridade:
        erro(409, "O ticket já está com esta criticidade.")
    ant = f"criticidade {t.criticidade} / prioridade {t.prioridade}"
    t.criticidade = nova
    t.prioridade = nova
    sla.recalcular_prazos(db, t)
    if t.primeiro_atendimento_em is not None:
        t.sla_primeiro_cumprido = t.primeiro_atendimento_em <= t.sla_primeiro_prazo
    _toque_equipe(db, t, u)
    registrar_historico(db, t.id, u, "Criticidade alterada",
                        detalhe=f"De {ant} para {nova}. Prazos de SLA recalculados. Motivo: {motivo}")
    notificar(db, [t.solicitante_id], "atualizado", t, f"Criticidade ajustada para {nova}.")


def alterar_status(db: Session, u: Usuario, t: Ticket, novo: str, comentario: str | None) -> None:
    _exigir_responsavel(u, t)
    _exigir_aberto(t)
    atual = t.status
    if novo == atual:
        erro(409, "O ticket já está com este status.")
    if novo == "Resolvido":
        erro(409, "Use a ação RESOLVER e descreva a solução aplicada.")
    if novo == "Encerrado" and atual != "Resolvido":
        erro(409, "Somente tickets resolvidos podem ser encerrados.")
    if novo == "Aguardando informações" and not comentario:
        erro(422, "Informe quais informações o solicitante precisa enviar.")

    instante = agora()
    detalhe = comentario or ""
    if atual == "Aguardando informações":
        sla.retomar(db, t, instante)
    if novo == "Aguardando informações":
        sla.pausar(t, instante)
        db.add(Comentario(ticket_id=t.id, autor_id=u.id, texto=comentario, interno=False))
    if atual == "Resolvido" and novo != "Encerrado":       # reabertura
        t.solucao, t.resolvido_em, t.sla_resolucao_cumprido = None, None, None
        detalhe = ("Ticket reaberto. A solução anterior permanece no histórico. " + detalhe).strip()
    resp_ant = t.responsavel.nome if t.responsavel else None
    if novo == "Aberto":
        t.responsavel_id = None
        detalhe = ("Devolvido para a fila do departamento. " + detalhe).strip()
    if novo == "Encerrado":
        t.encerrado_em = instante
    t.status = novo
    _toque_equipe(db, t, u)
    registrar_historico(db, t.id, u, "Status alterado", status=(atual, novo),
                        responsavel=(resp_ant, None) if novo == "Aberto" else (None, None), detalhe=detalhe)
    tipo = "encerrado" if novo == "Encerrado" else "atualizado"
    notificar(db, [t.solicitante_id], tipo, t, f"Status: {atual} → {novo}. {comentario or ''}".strip())


def resolver(db: Session, u: Usuario, t: Ticket, solucao: str) -> None:
    _exigir_responsavel(u, t)
    if t.status in STATUS_FINALIZADOS:
        erro(409, "Este ticket já foi resolvido.")
    instante = agora()
    atual = t.status
    sla.registrar_resolucao(db, t, instante)
    t.status, t.solucao, t.resolvido_em = "Resolvido", solucao, instante
    _toque_equipe(db, t, u)
    registrar_historico(db, t.id, u, "Ticket resolvido", status=(atual, "Resolvido"), detalhe=f"Solução: {solucao}")
    notificar(db, [t.solicitante_id], "resolvido", t,
              "Confira a solução e confirme o encerramento ou informe se o problema continua.")


# --------------------------------------------------------------------------
# Conversa
# --------------------------------------------------------------------------
def comentar(db: Session, u: Usuario, t: Ticket, texto: str, interno: bool) -> Comentario:
    _exigir_aberto(t)
    if u.perfil == "gestor":
        erro(403, "O gestor acompanha os tickets, mas não participa da conversa.")
    if u.perfil == "colaborador":
        interno = False  # colaborador nunca escreve notas internas
    else:
        _exigir_tecnico_da_area(u, t)

    c = Comentario(ticket_id=t.id, autor_id=u.id, texto=texto, interno=interno)
    db.add(c)
    db.flush()
    if u.perfil == "colaborador":
        t.atualizado_em = agora()
        if t.status == "Aguardando informações":
            # A resposta do solicitante retoma o atendimento automaticamente
            sla.retomar(db, t, agora())
            t.status = "Em atendimento"
            registrar_historico(db, t.id, u, "Informação enviada pelo solicitante",
                                status=("Aguardando informações", "Em atendimento"),
                                detalhe="Atendimento retomado automaticamente.")
        notificar(db, equipe_do_ticket(db, t), "respondido", t, f"{u.nome}: {texto[:150]}", autor=u)
    else:
        _toque_equipe(db, t, u)
        if not interno:
            notificar(db, [t.solicitante_id], "respondido", t, f"{u.nome}: {texto[:150]}")
    return c


def avaliar(db: Session, u: Usuario, t: Ticket, confirmar: bool, nota: int | None, comentario: str | None) -> None:
    """Colaborador confirma a solução (e avalia) ou informa que o problema continua."""
    if u.perfil != "colaborador" or t.solicitante_id != u.id:
        erro(403, "Apenas o solicitante pode avaliar o atendimento.")
    instante = agora()
    if t.status == "Resolvido" and not confirmar:
        if not comentario:
            erro(422, "Explique o que ainda não está funcionando.")
        t.status, t.solucao, t.resolvido_em, t.sla_resolucao_cumprido = "Em atendimento", None, None, None
        t.atualizado_em = instante
        db.add(Comentario(ticket_id=t.id, autor_id=u.id, texto=comentario, interno=False))
        registrar_historico(db, t.id, u, "Solução recusada pelo solicitante",
                            status=("Resolvido", "Em atendimento"), detalhe=comentario)
        notificar(db, equipe_do_ticket(db, t), "atualizado", t, "O solicitante informou que o problema continua.")
        return
    if t.status not in ("Resolvido", "Encerrado"):
        erro(409, "O atendimento só pode ser avaliado depois da resolução.")
    if t.avaliacao_nota is not None:
        erro(409, "Este atendimento já foi avaliado.")
    if nota is None:
        erro(422, "Informe uma nota de 1 a 5.")
    t.avaliacao_nota, t.avaliacao_comentario, t.avaliado_em = nota, comentario, instante
    st_ant = t.status
    if t.status == "Resolvido":
        t.status, t.encerrado_em = "Encerrado", instante
    t.atualizado_em = instante
    registrar_historico(db, t.id, u, "Atendimento avaliado", status=(st_ant, t.status),
                        detalhe=f"Nota {nota}/5." + (f" {comentario}" if comentario else ""))
    if t.responsavel_id:
        notificar(db, [t.responsavel_id], "encerrado", t, f"Avaliação do solicitante: {nota}/5.")


# --------------------------------------------------------------------------
# Serialização para a API (o que cada perfil pode ver)
# --------------------------------------------------------------------------
def _iso(d):
    return d.isoformat() if d else None


def _sla_json(e: dict) -> dict:
    return {k: ({**v, "prazo": _iso(v["prazo"])} if isinstance(v, dict) else v) for k, v in e.items()}


def resumo(t: Ticket, estado_sla: dict | None = None) -> dict:
    d = {
        "id": t.id, "codigo": t.codigo, "titulo": t.titulo, "status": t.status,
        "criticidade": t.criticidade, "criticidade_informada": t.criticidade_informada,
        "prioridade": t.prioridade, "categoria": t.categoria.nome, "departamento": t.departamento.nome,
        "departamento_id": t.departamento_id,
        "solicitante": t.solicitante.nome, "responsavel": t.responsavel.nome if t.responsavel else None,
        "responsavel_id": t.responsavel_id, "criado_em": _iso(t.criado_em), "atualizado_em": _iso(t.atualizado_em),
        "triagem_confianca": t.triagem_confianca,
    }
    if estado_sla:
        d["sla"] = _sla_json(estado_sla)
    return d


def detalhe(db: Session, u: Usuario, t: Ticket) -> dict:
    from ..models import Anexo, Historico
    equipe = u.perfil != "colaborador"
    d = resumo(t, sla.estado(db, t))
    d.update({
        "descricao": t.descricao, "tipo_problema": t.tipo_problema,
        "criticidade_sugerida": t.criticidade_sugerida,
        "categoria_informada": t.categoria_informada.nome if t.categoria_informada else None,
        "categoria_id": t.categoria_id,
        "solicitante_email": t.solicitante.email if equipe else None,
        "solucao": t.solucao, "resolvido_em": _iso(t.resolvido_em), "encerrado_em": _iso(t.encerrado_em),
        "primeiro_atendimento_em": _iso(t.primeiro_atendimento_em),
        "avaliacao": {"nota": t.avaliacao_nota, "comentario": t.avaliacao_comentario,
                      "em": _iso(t.avaliado_em)} if t.avaliacao_nota else None,
    })
    triagem = json.loads(t.triagem_json or "{}")
    d["procedimentos"] = triagem.get("procedimentos", [])
    if equipe:
        d["triagem"] = triagem

    comentarios = db.scalars(select(Comentario).where(Comentario.ticket_id == t.id).order_by(Comentario.id)).all()
    d["comentarios"] = [{"id": c.id, "autor": c.autor.nome, "perfil": c.autor.perfil, "texto": c.texto,
                         "interno": c.interno, "criado_em": _iso(c.criado_em)}
                        for c in comentarios if equipe or not c.interno]

    anexos = db.scalars(select(Anexo).where(Anexo.ticket_id == t.id).order_by(Anexo.id)).all()
    d["anexos"] = [{"id": a.id, "nome": a.nome_original, "tipo": a.tipo_mime, "tamanho": a.tamanho,
                    "enviado_por": a.enviado_por.nome, "interno": a.interno, "criado_em": _iso(a.criado_em),
                    "imagem": a.tipo_mime.startswith("image/")}
                   for a in anexos if equipe or not a.interno]

    hist = db.scalars(select(Historico).where(Historico.ticket_id == t.id).order_by(Historico.id)).all()
    d["historico"] = [{
        "acao": h.acao, "usuario": h.usuario_nome, "criado_em": _iso(h.criado_em), "detalhe": h.detalhe,
        "status": [h.status_anterior, h.status_novo], "departamento": [h.departamento_anterior, h.departamento_novo],
        "responsavel": [h.responsavel_anterior, h.responsavel_novo]}
        for h in hist if equipe or h.publico]

    # Ações disponíveis (a interface usa para mostrar/ocultar botões;
    # o servidor valida de novo em cada ação)
    tecnico_area = u.perfil == "tecnico" and t.departamento_id == u.departamento_id
    sou_resp = tecnico_area and t.responsavel_id == u.id
    ativo = t.status != "Encerrado"
    d["permissoes"] = {
        "assumir": tecnico_area and ativo and not sou_resp,
        "gerenciar": tecnico_area and ativo,
        "alterar_status": sou_resp and ativo,
        "resolver": sou_resp and t.status not in STATUS_FINALIZADOS,
        "comentar": ativo and (u.perfil == "colaborador" or tecnico_area),
        "anexar": ativo and (u.perfil == "colaborador" or tecnico_area),
        "avaliar": u.perfil == "colaborador" and t.status in STATUS_FINALIZADOS and t.avaliacao_nota is None,
        "recusar_solucao": u.perfil == "colaborador" and t.status == "Resolvido",
    }
    return d
