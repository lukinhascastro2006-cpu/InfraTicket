"""
Módulo de SLA (Service Level Agreement).

Três prazos por ticket, configuráveis por prioridade (tabela politica_sla):
  • Primeiro atendimento — da abertura até a primeira ação da equipe.
  • Resolução            — da abertura até "Resolvido" (pausa em "Aguardando informações").
  • Atualização          — intervalo máximo sem atualização da equipe enquanto
                           o ticket está "Em atendimento".

Os prazos contam apenas MINUTOS ÚTEIS: dentro do horário de atendimento,
nos dias úteis e fora dos feriados configurados.
"""
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import PoliticaSLA, Ticket, agora
from . import configuracoes

LIMITE_DIAS = 3660  # proteção contra laço infinito (≈10 anos)


def _hhmm(texto: str) -> int:
    h, m = texto.split(":")
    return int(h) * 60 + int(m)


@dataclass
class Calendario:
    inicio_min: int          # minutos desde a meia-noite (ex.: 480 = 08:00)
    fim_min: int             # ex.: 1080 = 18:00 ; 1440 = 24:00
    dias: set[int]           # 0 = segunda … 6 = domingo
    feriados: set[date]

    def _janela(self, dia: date):
        """Início e fim do expediente no dia, ou None se não houver expediente."""
        if dia.weekday() not in self.dias or dia in self.feriados:
            return None
        base = datetime.combine(dia, datetime.min.time())
        return base + timedelta(minutes=self.inicio_min), base + timedelta(minutes=self.fim_min)

    def adicionar(self, inicio: datetime, minutos: int) -> datetime:
        """Soma 'minutos' úteis a partir de 'inicio'."""
        t, restante = inicio, max(0, int(minutos))
        for _ in range(LIMITE_DIAS):
            janela = self._janela(t.date())
            proximo_dia = datetime.combine(t.date() + timedelta(days=1), datetime.min.time())
            if janela is None or t >= janela[1]:
                t = proximo_dia
                continue
            if t < janela[0]:
                t = janela[0]
            disponivel = (janela[1] - t).total_seconds() / 60
            if restante <= disponivel:
                return t + timedelta(minutes=restante)
            restante -= disponivel
            t = proximo_dia
        raise ValueError("Calendário sem dias úteis configurados.")

    def minutos_entre(self, inicio: datetime, fim: datetime) -> int:
        """Minutos úteis entre dois instantes."""
        if fim <= inicio:
            return 0
        total, dia = 0.0, inicio.date()
        for _ in range(LIMITE_DIAS):
            if dia > fim.date():
                break
            janela = self._janela(dia)
            if janela:
                a, b = max(inicio, janela[0]), min(fim, janela[1])
                if b > a:
                    total += (b - a).total_seconds() / 60
            dia += timedelta(days=1)
        return int(total)


def calendario(db: Session, prioridade: str | None = None) -> Calendario:
    if prioridade == "Crítica" and configuracoes.obter(db, "criticos_24x7"):
        return Calendario(0, 1440, set(range(7)), set())
    h = configuracoes.obter(db, "horario_atendimento")
    feriados = set()
    for f in configuracoes.obter(db, "feriados"):
        try:
            feriados.add(date.fromisoformat(f))
        except ValueError:
            pass
    return Calendario(_hhmm(h["inicio"]), _hhmm(h["fim"]), set(h["dias"]), feriados)


def politica(db: Session, prioridade: str) -> PoliticaSLA:
    return db.scalar(select(PoliticaSLA).where(PoliticaSLA.criticidade == prioridade))


# --------------------------------------------------------------------------
# Atualização dos prazos gravados no ticket
# --------------------------------------------------------------------------
def recalcular_prazos(db: Session, t: Ticket) -> None:
    """Chamado na abertura e sempre que a prioridade muda ou o SLA é retomado."""
    p, cal = politica(db, t.prioridade), calendario(db, t.prioridade)
    t.sla_primeiro_prazo = cal.adicionar(t.criado_em, p.primeiro_atendimento_min)
    t.sla_resolucao_prazo = cal.adicionar(t.criado_em, p.resolucao_min + (t.sla_minutos_pausados or 0))


def registrar_primeiro_atendimento(db: Session, t: Ticket, instante: datetime) -> None:
    t.ultima_atualizacao_tecnico_em = instante
    if t.primeiro_atendimento_em is None:
        t.primeiro_atendimento_em = instante
        t.sla_primeiro_cumprido = instante <= t.sla_primeiro_prazo


def pausar(t: Ticket, instante: datetime) -> None:
    if t.sla_pausado_desde is None:
        t.sla_pausado_desde = instante


def retomar(db: Session, t: Ticket, instante: datetime) -> None:
    if t.sla_pausado_desde is not None:
        cal = calendario(db, t.prioridade)
        t.sla_minutos_pausados = (t.sla_minutos_pausados or 0) + cal.minutos_entre(t.sla_pausado_desde, instante)
        t.sla_pausado_desde = None
        recalcular_prazos(db, t)


def registrar_resolucao(db: Session, t: Ticket, instante: datetime) -> None:
    retomar(db, t, instante)
    t.sla_resolucao_cumprido = instante <= t.sla_resolucao_prazo
    if t.primeiro_atendimento_em is None:
        registrar_primeiro_atendimento(db, t, instante)


# --------------------------------------------------------------------------
# Situação atual (usada na fila, nos alertas e nos indicadores)
# --------------------------------------------------------------------------
def _situacao(cal: Calendario, inicio: datetime, prazo: datetime, instante: datetime, limite_pct: int) -> dict:
    total = max(1, cal.minutos_entre(inicio, prazo))
    usado = cal.minutos_entre(inicio, instante)
    pct = round(100 * usado / total)
    if instante > prazo:
        situacao = "atrasado"
    elif pct >= limite_pct:
        situacao = "proximo"
    else:
        situacao = "no_prazo"
    return {"prazo": prazo, "situacao": situacao, "percentual": min(pct, 999),
            "restante_min": cal.minutos_entre(instante, prazo) if instante < prazo else
            -cal.minutos_entre(prazo, instante)}


def contexto(db: Session) -> dict:
    """Carrega calendários e políticas uma única vez (para listas de tickets)."""
    from ..models import CRITICIDADES
    return {"limite": configuracoes.obter(db, "sla_alerta_percentual"),
            "cal": {c: calendario(db, c) for c in CRITICIDADES},
            "pol": {c: politica(db, c) for c in CRITICIDADES}}


def estado(db: Session, t: Ticket, instante: datetime | None = None, ctx: dict | None = None) -> dict:
    """Situação dos três prazos do ticket."""
    instante = instante or agora()
    ctx = ctx or contexto(db)
    limite_pct = ctx["limite"]
    cal = ctx["cal"][t.prioridade]
    p = ctx["pol"][t.prioridade]

    # Primeiro atendimento
    if t.primeiro_atendimento_em:
        primeiro = {"prazo": t.sla_primeiro_prazo, "situacao": "cumprido" if t.sla_primeiro_cumprido else "violado",
                    "percentual": None, "restante_min": None}
    else:
        primeiro = _situacao(cal, t.criado_em, t.sla_primeiro_prazo, instante, limite_pct)

    # Resolução
    if t.status in ("Resolvido", "Encerrado"):
        resolucao = {"prazo": t.sla_resolucao_prazo,
                     "situacao": "cumprido" if t.sla_resolucao_cumprido else "violado",
                     "percentual": None, "restante_min": None}
    elif t.sla_pausado_desde:
        resolucao = {"prazo": None, "situacao": "pausado", "percentual": None, "restante_min": None}
    else:
        resolucao = _situacao(cal, t.criado_em, t.sla_resolucao_prazo, instante, limite_pct)

    # Atualização (apenas em atendimento)
    atualizacao = {"prazo": None, "situacao": "nao_aplica", "percentual": None, "restante_min": None}
    if t.status == "Em atendimento" and t.ultima_atualizacao_tecnico_em:
        prazo = cal.adicionar(t.ultima_atualizacao_tecnico_em, p.atualizacao_min)
        atualizacao = _situacao(cal, t.ultima_atualizacao_tecnico_em, prazo, instante, limite_pct)

    return {"primeiro": primeiro, "resolucao": resolucao, "atualizacao": atualizacao,
            "pior": _pior(primeiro, resolucao, atualizacao)}


_ORDEM = {"atrasado": 3, "violado": 3, "proximo": 2, "no_prazo": 1, "pausado": 0, "cumprido": 0, "nao_aplica": 0}


def _pior(*estados) -> str:
    """Situação mais grave entre os prazos AINDA EM ANDAMENTO (para a fila)."""
    ativos = [e["situacao"] for e in estados if e["situacao"] in ("atrasado", "proximo", "no_prazo")]
    if not ativos:
        return "ok"
    return max(ativos, key=lambda s: _ORDEM[s])
