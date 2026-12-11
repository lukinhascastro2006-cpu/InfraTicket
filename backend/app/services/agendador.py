"""
Tarefas automáticas executadas a cada minuto enquanto o sistema está aberto:
  • verifica o SLA de todos os tickets ativos e gera alertas/notificações;
  • encerra tickets resolvidos há mais de N dias sem resposta do colaborador;
  • grava a fotografia diária dos indicadores;
  • gera o backup automático diário.
"""
import asyncio
import logging
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from .. import database
from ..models import STATUS_FINALIZADOS, IndicadorDiario, SlaAlerta, Ticket, agora
from . import backup, configuracoes, indicadores, sla
from .auditoria import registrar_auditoria, registrar_historico
from .notificacoes import equipe_do_ticket, gestores, notificar

log = logging.getLogger("infraticket")
INTERVALO_SEGUNDOS = 60
_NOMES = {"primeiro": "primeiro atendimento", "resolucao": "resolução", "atualizacao": "atualização"}


def verificar_sla() -> int:
    """Gera cada alerta UMA vez por prazo (tabela sla_alerta)."""
    gerados = 0
    with database.SessaoLocal() as db:
        ctx = sla.contexto(db)
        instante = agora()
        ativos = db.scalars(select(Ticket).where(Ticket.status.not_in(STATUS_FINALIZADOS))).all()
        for t in ativos:
            estado = sla.estado(db, t, instante, ctx)
            for tipo in ("primeiro", "resolucao", "atualizacao"):
                e = estado[tipo]
                if e["situacao"] not in ("proximo", "atrasado"):
                    continue
                ref = e["prazo"].isoformat() if e["prazo"] else ""
                existe = db.scalar(select(SlaAlerta.id).where(SlaAlerta.ticket_id == t.id, SlaAlerta.tipo == tipo,
                                                              SlaAlerta.nivel == e["situacao"],
                                                              SlaAlerta.referencia == ref))
                if existe:
                    continue
                db.add(SlaAlerta(ticket_id=t.id, tipo=tipo, nivel=e["situacao"], referencia=ref))
                nome = _NOMES[tipo]
                if e["situacao"] == "proximo":
                    notificar(db, equipe_do_ticket(db, t), "sla_proximo", t,
                              f"Prazo de {nome} vence às {e['prazo']:%d/%m %H:%M} ({t.prioridade}).")
                else:
                    if tipo == "atualizacao":
                        t.sla_atualizacao_violada = True
                    notificar(db, equipe_do_ticket(db, t) + gestores(db), "sla_atrasado", t,
                              f"Prazo de {nome} venceu às {e['prazo']:%d/%m %H:%M} ({t.prioridade}).")
                    registrar_historico(db, t.id, None, "SLA atrasado",
                                        detalhe=f"Prazo de {nome} vencido em {e['prazo']:%d/%m/%Y %H:%M}.",
                                        publico=False)
                gerados += 1
        try:
            db.commit()
        except IntegrityError:  # outra execução gravou o mesmo alerta
            db.rollback()
    return gerados


def encerrar_resolvidos() -> int:
    with database.SessaoLocal() as db:
        dias = int(configuracoes.obter(db, "encerramento_automatico_dias"))
        if dias <= 0:
            return 0
        limite = agora() - timedelta(days=dias)
        tickets = db.scalars(select(Ticket).where(Ticket.status == "Resolvido", Ticket.resolvido_em < limite)).all()
        for t in tickets:
            t.status, t.encerrado_em, t.atualizado_em = "Encerrado", agora(), agora()
            registrar_historico(db, t.id, None, "Encerramento automático", status=("Resolvido", "Encerrado"),
                                detalhe=f"Sem resposta do solicitante em {dias} dia(s) após a resolução.")
            notificar(db, [t.solicitante_id], "encerrado", t, "Chamado encerrado automaticamente. "
                                                               "Você ainda pode avaliar o atendimento.")
        db.commit()
        return len(tickets)


def fotografia_diaria() -> None:
    ontem = date.today() - timedelta(days=1)
    with database.SessaoLocal() as db:
        if db.scalar(select(IndicadorDiario.id).where(IndicadorDiario.data == ontem).limit(1)):
            return
        indicadores.gravar_fotografia_diaria(db, ontem)
        db.commit()


def backup_automatico() -> None:
    with database.SessaoLocal() as db:
        if not configuracoes.obter(db, "backup_automatico"):
            return
        retencao = int(configuracoes.obter(db, "backup_retencao"))
    hoje = date.today().strftime("%Y%m%d")
    if any(b["nome"].startswith(f"infraticket_backup_{hoje}") and b["tipo"] == "automatico" for b in backup.listar()):
        return
    arq = backup.gerar("automatico")
    removidos = backup.limpar_automaticos(retencao)
    with database.SessaoLocal() as db:
        registrar_auditoria(db, None, "Backup automático gerado", "backup", "",
                            f"{arq.name}; {removidos} backup(s) antigo(s) removido(s)")
        db.commit()
    log.info("Backup automático gerado: %s", arq.name)


def ciclo() -> None:
    for tarefa in (verificar_sla, encerrar_resolvidos, fotografia_diaria, backup_automatico):
        try:
            tarefa()
        except Exception:  # noqa: BLE001 — uma tarefa com erro não derruba as demais
            log.exception("Falha na tarefa automática %s", tarefa.__name__)


async def executar_periodicamente(parar: asyncio.Event) -> None:
    await asyncio.sleep(3)  # deixa o servidor terminar de subir
    while not parar.is_set():
        await asyncio.to_thread(ciclo)
        try:
            await asyncio.wait_for(parar.wait(), timeout=INTERVALO_SEGUNDOS)
        except asyncio.TimeoutError:
            pass
