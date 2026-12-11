"""
Notificações locais exibidas na interface (sino no topo da tela).
Não dependem de e-mail nem de serviços externos.
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Notificacao, Ticket, Usuario

TIPOS = {
    "novo_ticket": "Novo ticket recebido",
    "atribuido": "Ticket atribuído a você",
    "assumido": "Ticket assumido",
    "atualizado": "Ticket atualizado",
    "respondido": "Ticket respondido",
    "sla_proximo": "SLA próximo do vencimento",
    "sla_atrasado": "SLA atrasado",
    "resolvido": "Ticket resolvido",
    "encerrado": "Ticket encerrado",
    "transferido": "Ticket transferido",
}


def notificar(db: Session, destinatarios, tipo: str, ticket: Ticket | None, mensagem: str = "",
              autor: Usuario | None = None) -> None:
    """Cria uma notificação para cada destinatário (sem repetir e sem avisar o próprio autor)."""
    ids = {u.id if isinstance(u, Usuario) else u for u in destinatarios if u}
    if autor:
        ids.discard(autor.id)
    titulo = TIPOS.get(tipo, "Atualização")
    if ticket is not None:
        titulo = f"{titulo} — {ticket.codigo}"
    for uid in ids:
        db.add(Notificacao(usuario_id=uid, ticket_id=ticket.id if ticket else None, tipo=tipo,
                           titulo=titulo[:150], mensagem=(mensagem or "")[:400]))


def tecnicos_do_departamento(db: Session, departamento_id: int) -> list[Usuario]:
    return list(db.scalars(select(Usuario).where(Usuario.perfil == "tecnico", Usuario.ativo.is_(True),
                                                 Usuario.departamento_id == departamento_id)))


def gestores(db: Session) -> list[Usuario]:
    return list(db.scalars(select(Usuario).where(Usuario.perfil == "gestor", Usuario.ativo.is_(True))))


def equipe_do_ticket(db: Session, t: Ticket) -> list[Usuario]:
    """Responsável, se houver; senão todos os técnicos do departamento."""
    return [t.responsavel] if t.responsavel_id else tecnicos_do_departamento(db, t.departamento_id)
