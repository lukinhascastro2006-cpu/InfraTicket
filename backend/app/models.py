"""
Modelo de dados do InfraTicket (tabelas do SQLite).

Diagrama resumido:
  departamento 1──N usuario (técnicos)      departamento 1──N categoria 1──N palavra_chave
  usuario 1──N ticket (solicitante)         ticket N──1 departamento / categoria / responsável
  ticket 1──N comentario / historico / anexo / notificacao / sla_alerta
"""
from datetime import datetime

from sqlalchemy import (Boolean, CheckConstraint, DateTime, ForeignKey, Integer,
                        String, Text, UniqueConstraint, Date)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base

CRITICIDADES = ("Baixa", "Média", "Alta", "Crítica")
STATUS = ("Aberto", "Em atendimento", "Aguardando informações", "Resolvido", "Encerrado")
STATUS_FINALIZADOS = ("Resolvido", "Encerrado")
PERFIS = ("colaborador", "tecnico", "gestor")


def agora() -> datetime:
    """Hora local da máquina, sem microssegundos (o SLA usa horário local)."""
    return datetime.now().replace(microsecond=0)


def _lista_sql(valores) -> str:
    return ", ".join(f"'{v}'" for v in valores)


# --------------------------------------------------------------------------
# Estrutura organizacional
# --------------------------------------------------------------------------
class Departamento(Base):
    __tablename__ = "departamento"
    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(60), unique=True)
    descricao: Mapped[str] = mapped_column(String(255), default="")
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)
    criado_em: Mapped[datetime] = mapped_column(DateTime, default=agora)


class Usuario(Base):
    __tablename__ = "usuario"
    __table_args__ = (CheckConstraint(f"perfil IN ({_lista_sql(PERFIS)})", name="ck_usuario_perfil"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(100))
    login: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    email: Mapped[str] = mapped_column(String(120), unique=True)
    senha_hash: Mapped[str] = mapped_column(String(255))
    perfil: Mapped[str] = mapped_column(String(20))
    departamento_id: Mapped[int | None] = mapped_column(ForeignKey("departamento.id", ondelete="RESTRICT"))
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)
    trocar_senha: Mapped[bool] = mapped_column(Boolean, default=False)
    demo: Mapped[bool] = mapped_column(Boolean, default=False)   # conta de demonstração
    criado_em: Mapped[datetime] = mapped_column(DateTime, default=agora)
    ultimo_login_em: Mapped[datetime | None] = mapped_column(DateTime)

    departamento: Mapped[Departamento | None] = relationship()


class Sessao(Base):
    """Sessões de login. Guardamos apenas o HASH do token, nunca o token."""
    __tablename__ = "sessao"
    id: Mapped[int] = mapped_column(primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"))
    criada_em: Mapped[datetime] = mapped_column(DateTime, default=agora)
    ultimo_uso_em: Mapped[datetime] = mapped_column(DateTime, default=agora)
    expira_em: Mapped[datetime] = mapped_column(DateTime)

    usuario: Mapped[Usuario] = relationship()


class TentativaLogin(Base):
    __tablename__ = "tentativa_login"
    id: Mapped[int] = mapped_column(primary_key=True)
    identificador: Mapped[str] = mapped_column(String(120), index=True)
    origem: Mapped[str] = mapped_column(String(64), index=True)
    sucesso: Mapped[bool] = mapped_column(Boolean)
    criada_em: Mapped[datetime] = mapped_column(DateTime, default=agora, index=True)


# --------------------------------------------------------------------------
# Regras de triagem
# --------------------------------------------------------------------------
class Categoria(Base):
    __tablename__ = "categoria"
    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(60), unique=True)
    descricao: Mapped[str] = mapped_column(String(255), default="")
    departamento_id: Mapped[int] = mapped_column(ForeignKey("departamento.id", ondelete="RESTRICT"))
    procedimentos: Mapped[str] = mapped_column(Text, default="")  # um procedimento por linha
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)

    departamento: Mapped[Departamento] = relationship()
    palavras: Mapped[list["PalavraChave"]] = relationship(
        back_populates="categoria", cascade="all, delete-orphan", order_by="PalavraChave.termo")


class PalavraChave(Base):
    __tablename__ = "palavra_chave"
    __table_args__ = (UniqueConstraint("categoria_id", "termo"),
                      CheckConstraint("peso BETWEEN 1 AND 5", name="ck_peso"))
    id: Mapped[int] = mapped_column(primary_key=True)
    categoria_id: Mapped[int] = mapped_column(ForeignKey("categoria.id", ondelete="CASCADE"))
    termo: Mapped[str] = mapped_column(String(60))
    peso: Mapped[int] = mapped_column(Integer, default=1)

    categoria: Mapped[Categoria] = relationship(back_populates="palavras")


class TermoCriticidade(Base):
    """Termos que sugerem criticidade.
    tipo='nivel'   → o termo indica diretamente um nível (ex.: 'superaquecimento' → Alta)
    tipo='impacto' → o termo indica impacto coletivo e ELEVA a sugestão em um nível."""
    __tablename__ = "termo_criticidade"
    __table_args__ = (CheckConstraint(f"nivel IN ({_lista_sql(CRITICIDADES)})", name="ck_termo_nivel"),
                      CheckConstraint("tipo IN ('nivel', 'impacto')", name="ck_termo_tipo"),
                      UniqueConstraint("termo", "tipo"))
    id: Mapped[int] = mapped_column(primary_key=True)
    termo: Mapped[str] = mapped_column(String(60))
    nivel: Mapped[str] = mapped_column(String(10), default="Alta")
    tipo: Mapped[str] = mapped_column(String(10), default="nivel")


# --------------------------------------------------------------------------
# SLA e configurações
# --------------------------------------------------------------------------
class PoliticaSLA(Base):
    """Prazos em MINUTOS ÚTEIS (contados dentro do horário de atendimento)."""
    __tablename__ = "politica_sla"
    __table_args__ = (CheckConstraint(f"criticidade IN ({_lista_sql(CRITICIDADES)})", name="ck_sla_crit"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    criticidade: Mapped[str] = mapped_column(String(10), unique=True)
    primeiro_atendimento_min: Mapped[int] = mapped_column(Integer)
    resolucao_min: Mapped[int] = mapped_column(Integer)
    atualizacao_min: Mapped[int] = mapped_column(Integer)


class Configuracao(Base):
    """Configurações gerais em formato chave → valor (JSON)."""
    __tablename__ = "configuracao"
    chave: Mapped[str] = mapped_column(String(60), primary_key=True)
    valor: Mapped[str] = mapped_column(Text)
    atualizado_em: Mapped[datetime] = mapped_column(DateTime, default=agora, onupdate=agora)


# --------------------------------------------------------------------------
# Tickets
# --------------------------------------------------------------------------
class Ticket(Base):
    __tablename__ = "ticket"
    __table_args__ = (
        CheckConstraint(f"status IN ({_lista_sql(STATUS)})", name="ck_ticket_status"),
        CheckConstraint(f"criticidade IN ({_lista_sql(CRITICIDADES)})", name="ck_ticket_crit"),
        CheckConstraint(f"prioridade IN ({_lista_sql(CRITICIDADES)})", name="ck_ticket_prio"),
        CheckConstraint("avaliacao_nota IS NULL OR avaliacao_nota BETWEEN 1 AND 5", name="ck_ticket_nota"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    solicitante_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="RESTRICT"), index=True)
    departamento_id: Mapped[int] = mapped_column(ForeignKey("departamento.id", ondelete="RESTRICT"), index=True)
    categoria_id: Mapped[int] = mapped_column(ForeignKey("categoria.id", ondelete="RESTRICT"))
    categoria_informada_id: Mapped[int | None] = mapped_column(ForeignKey("categoria.id", ondelete="RESTRICT"))
    responsavel_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id", ondelete="RESTRICT"), index=True)

    titulo: Mapped[str] = mapped_column(String(120))
    descricao: Mapped[str] = mapped_column(Text)
    tipo_problema: Mapped[str] = mapped_column(String(20), default="incidente")  # incidente | solicitacao
    criticidade_informada: Mapped[str] = mapped_column(String(10))   # escolhida pelo colaborador (nunca muda)
    criticidade: Mapped[str] = mapped_column(String(10))             # atual (técnico pode ajustar)
    criticidade_sugerida: Mapped[str] = mapped_column(String(10))    # sugestão da triagem
    prioridade: Mapped[str] = mapped_column(String(10), index=True)  # usada no SLA e na fila
    status: Mapped[str] = mapped_column(String(30), default="Aberto", index=True)

    triagem_json: Mapped[str] = mapped_column(Text, default="{}")     # justificativa completa
    triagem_confianca: Mapped[str] = mapped_column(String(10), default="baixa")
    solucao: Mapped[str | None] = mapped_column(Text)

    criado_em: Mapped[datetime] = mapped_column(DateTime, default=agora, index=True)
    atualizado_em: Mapped[datetime] = mapped_column(DateTime, default=agora)
    primeiro_atendimento_em: Mapped[datetime | None] = mapped_column(DateTime)
    ultima_atualizacao_tecnico_em: Mapped[datetime | None] = mapped_column(DateTime)
    resolvido_em: Mapped[datetime | None] = mapped_column(DateTime)
    encerrado_em: Mapped[datetime | None] = mapped_column(DateTime)

    # SLA
    sla_primeiro_prazo: Mapped[datetime | None] = mapped_column(DateTime)
    sla_resolucao_prazo: Mapped[datetime | None] = mapped_column(DateTime)
    sla_pausado_desde: Mapped[datetime | None] = mapped_column(DateTime)
    sla_minutos_pausados: Mapped[int] = mapped_column(Integer, default=0)
    sla_primeiro_cumprido: Mapped[bool | None] = mapped_column(Boolean)
    sla_resolucao_cumprido: Mapped[bool | None] = mapped_column(Boolean)
    sla_atualizacao_violada: Mapped[bool] = mapped_column(Boolean, default=False)

    # Avaliação do atendimento pelo colaborador
    avaliacao_nota: Mapped[int | None] = mapped_column(Integer)
    avaliacao_comentario: Mapped[str | None] = mapped_column(Text)
    avaliado_em: Mapped[datetime | None] = mapped_column(DateTime)

    solicitante: Mapped[Usuario] = relationship(foreign_keys=[solicitante_id])
    responsavel: Mapped[Usuario | None] = relationship(foreign_keys=[responsavel_id])
    departamento: Mapped[Departamento] = relationship()
    categoria: Mapped[Categoria] = relationship(foreign_keys=[categoria_id])
    categoria_informada: Mapped[Categoria | None] = relationship(foreign_keys=[categoria_informada_id])

    @property
    def codigo(self) -> str:
        return f"IT-{self.id:05d}"


class Comentario(Base):
    """Conversa do ticket. interno=True → visível só para a equipe."""
    __tablename__ = "comentario"
    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("ticket.id", ondelete="RESTRICT"), index=True)
    autor_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="RESTRICT"))
    texto: Mapped[str] = mapped_column(Text)
    interno: Mapped[bool] = mapped_column(Boolean, default=False)
    criado_em: Mapped[datetime] = mapped_column(DateTime, default=agora)

    autor: Mapped[Usuario] = relationship()


class Historico(Base):
    """Trilha de auditoria do ticket. Somente inserção: gatilhos no banco
    impedem UPDATE e DELETE, e cada linha guarda o hash da anterior
    (encadeamento) para detectar adulterações feitas fora do sistema."""
    __tablename__ = "historico"
    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("ticket.id", ondelete="RESTRICT"), index=True)
    usuario_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id", ondelete="RESTRICT"))
    usuario_nome: Mapped[str] = mapped_column(String(100), default="Sistema")
    acao: Mapped[str] = mapped_column(String(60))
    status_anterior: Mapped[str | None] = mapped_column(String(30))
    status_novo: Mapped[str | None] = mapped_column(String(30))
    departamento_anterior: Mapped[str | None] = mapped_column(String(60))
    departamento_novo: Mapped[str | None] = mapped_column(String(60))
    responsavel_anterior: Mapped[str | None] = mapped_column(String(100))
    responsavel_novo: Mapped[str | None] = mapped_column(String(100))
    detalhe: Mapped[str] = mapped_column(Text, default="")
    publico: Mapped[bool] = mapped_column(Boolean, default=True)  # visível ao colaborador?
    criado_em: Mapped[datetime] = mapped_column(DateTime, default=agora)
    hash_anterior: Mapped[str] = mapped_column(String(64))
    hash: Mapped[str] = mapped_column(String(64))


class Auditoria(Base):
    """Eventos do sistema que não pertencem a um ticket (login, usuários,
    configurações, backup). Mesma proteção do histórico."""
    __tablename__ = "auditoria"
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id", ondelete="RESTRICT"))
    usuario_nome: Mapped[str] = mapped_column(String(100), default="Sistema")
    acao: Mapped[str] = mapped_column(String(60), index=True)
    entidade: Mapped[str] = mapped_column(String(40), default="")
    entidade_id: Mapped[str] = mapped_column(String(40), default="")
    detalhe: Mapped[str] = mapped_column(Text, default="")
    criado_em: Mapped[datetime] = mapped_column(DateTime, default=agora, index=True)
    hash_anterior: Mapped[str] = mapped_column(String(64))
    hash: Mapped[str] = mapped_column(String(64))


class Notificacao(Base):
    __tablename__ = "notificacao"
    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="CASCADE"), index=True)
    ticket_id: Mapped[int | None] = mapped_column(ForeignKey("ticket.id", ondelete="CASCADE"))
    tipo: Mapped[str] = mapped_column(String(30))
    titulo: Mapped[str] = mapped_column(String(150))
    mensagem: Mapped[str] = mapped_column(String(400), default="")
    lida: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    criada_em: Mapped[datetime] = mapped_column(DateTime, default=agora)


class Anexo(Base):
    __tablename__ = "anexo"
    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("ticket.id", ondelete="RESTRICT"), index=True)
    comentario_id: Mapped[int | None] = mapped_column(ForeignKey("comentario.id", ondelete="RESTRICT"))
    enviado_por_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="RESTRICT"))
    nome_original: Mapped[str] = mapped_column(String(150))      # já higienizado
    caminho_relativo: Mapped[str] = mapped_column(String(255))   # ex.: 2026/11/uuid.pdf
    tipo_mime: Mapped[str] = mapped_column(String(120))
    tamanho: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    interno: Mapped[bool] = mapped_column(Boolean, default=False)
    criado_em: Mapped[datetime] = mapped_column(DateTime, default=agora)

    enviado_por: Mapped[Usuario] = relationship()


class SlaAlerta(Base):
    """Evita gerar o mesmo alerta de SLA mais de uma vez."""
    __tablename__ = "sla_alerta"
    __table_args__ = (UniqueConstraint("ticket_id", "tipo", "nivel", "referencia"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("ticket.id", ondelete="CASCADE"))
    tipo: Mapped[str] = mapped_column(String(20))       # primeiro | resolucao | atualizacao
    nivel: Mapped[str] = mapped_column(String(20))      # proximo | atrasado
    referencia: Mapped[str] = mapped_column(String(30), default="")
    criado_em: Mapped[datetime] = mapped_column(DateTime, default=agora)


class IndicadorDiario(Base):
    """Fotografia diária dos indicadores, gravada pelo agendador.
    Mantém um histórico mesmo se as regras de SLA mudarem depois."""
    __tablename__ = "indicador_diario"
    __table_args__ = (UniqueConstraint("data", "departamento_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    data: Mapped[datetime] = mapped_column(Date)
    departamento_id: Mapped[int | None] = mapped_column(ForeignKey("departamento.id", ondelete="CASCADE"))
    abertos: Mapped[int] = mapped_column(Integer, default=0)
    resolvidos: Mapped[int] = mapped_column(Integer, default=0)
    pendentes_fim_dia: Mapped[int] = mapped_column(Integer, default=0)
    sla_cumpridos: Mapped[int] = mapped_column(Integer, default=0)
    sla_medidos: Mapped[int] = mapped_column(Integer, default=0)
    tempo_medio_resolucao_min: Mapped[int | None] = mapped_column(Integer)


class CorrecaoTriagem(Base):
    """Correções feitas pelos técnicos na classificação automática.
    Servem para ajustar as regras e, no futuro, treinar um modelo de IA."""
    __tablename__ = "correcao_triagem"
    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("ticket.id", ondelete="CASCADE"))
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id", ondelete="RESTRICT"))
    categoria_anterior: Mapped[str] = mapped_column(String(60))
    categoria_nova: Mapped[str] = mapped_column(String(60))
    departamento_anterior: Mapped[str] = mapped_column(String(60))
    departamento_novo: Mapped[str] = mapped_column(String(60))
    texto: Mapped[str] = mapped_column(Text)
    criado_em: Mapped[datetime] = mapped_column(DateTime, default=agora)
