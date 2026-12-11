"""
Indicadores do dashboard e dados dos relatórios — calculados direto do SQLite.
Nenhum número é fixo ou fictício: tudo vem dos tickets cadastrados.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..models import (CRITICIDADES, STATUS, STATUS_FINALIZADOS, Departamento, IndicadorDiario, Ticket,
                      Usuario, agora)
from . import sla


@dataclass
class Filtros:
    data_inicio: date | None = None
    data_fim: date | None = None
    departamento_id: int | None = None
    responsavel_id: int | None = None
    criticidade: str | None = None
    status: str | None = None
    categoria_id: int | None = None


def aplicar_escopo(u: Usuario, f: Filtros) -> Filtros:
    """Técnico só enxerga o próprio departamento, mesmo que peça outro."""
    if u.perfil == "tecnico":
        f.departamento_id = u.departamento_id
    return f


def buscar(db: Session, f: Filtros) -> list[Ticket]:
    q = select(Ticket).options(selectinload(Ticket.departamento), selectinload(Ticket.categoria),
                               selectinload(Ticket.responsavel), selectinload(Ticket.solicitante))
    if f.data_inicio:
        q = q.where(Ticket.criado_em >= datetime.combine(f.data_inicio, datetime.min.time()))
    if f.data_fim:
        q = q.where(Ticket.criado_em < datetime.combine(f.data_fim + timedelta(days=1), datetime.min.time()))
    if f.departamento_id:
        q = q.where(Ticket.departamento_id == f.departamento_id)
    if f.responsavel_id:
        q = q.where(Ticket.responsavel_id == f.responsavel_id)
    if f.criticidade:
        q = q.where(Ticket.criticidade == f.criticidade)
    if f.status:
        q = q.where(Ticket.status == f.status)
    if f.categoria_id:
        q = q.where(Ticket.categoria_id == f.categoria_id)
    return list(db.scalars(q.order_by(Ticket.criado_em)))


def _media(valores):
    valores = [v for v in valores if v is not None]
    return round(sum(valores) / len(valores)) if valores else None


def _pct(cumpridos, total):
    return round(100 * cumpridos / total, 1) if total else None


def calcular(db: Session, f: Filtros) -> dict:
    tickets = buscar(db, f)
    ctx = sla.contexto(db)
    instante = agora()
    estados = {t.id: sla.estado(db, t, instante, ctx) for t in tickets}

    def minutos_primeiro(t):
        if not t.primeiro_atendimento_em:
            return None
        return ctx["cal"][t.prioridade].minutos_entre(t.criado_em, t.primeiro_atendimento_em)

    def minutos_resolucao(t):
        if not t.resolvido_em:
            return None
        bruto = ctx["cal"][t.prioridade].minutos_entre(t.criado_em, t.resolvido_em)
        return max(0, bruto - (t.sla_minutos_pausados or 0))

    status = Counter(t.status for t in tickets)
    ativos = [t for t in tickets if t.status not in STATUS_FINALIZADOS]
    atrasados = [t for t in ativos if estados[t.id]["pior"] == "atrasado"]
    proximos = [t for t in ativos if estados[t.id]["pior"] == "proximo"]
    p_medidos = [t for t in tickets if t.sla_primeiro_cumprido is not None]
    r_medidos = [t for t in tickets if t.sla_resolucao_cumprido is not None]
    notas = [t.avaliacao_nota for t in tickets if t.avaliacao_nota]

    kpis = {
        "total": len(tickets),
        "abertos": status["Aberto"], "em_atendimento": status["Em atendimento"],
        "aguardando": status["Aguardando informações"], "resolvidos": status["Resolvido"],
        "encerrados": status["Encerrado"],
        "criticos": sum(1 for t in tickets if t.prioridade == "Crítica"),
        "criticos_ativos": sum(1 for t in ativos if t.prioridade == "Crítica"),
        "atrasados": len(atrasados), "proximos_vencimento": len(proximos),
        "nao_atribuidos": sum(1 for t in ativos if not t.responsavel_id),
        "tempo_medio_atendimento_min": _media(minutos_primeiro(t) for t in tickets),
        "tempo_medio_resolucao_min": _media(minutos_resolucao(t) for t in tickets),
        "sla_primeiro_pct": _pct(sum(1 for t in p_medidos if t.sla_primeiro_cumprido), len(p_medidos)),
        "sla_resolucao_pct": _pct(sum(1 for t in r_medidos if t.sla_resolucao_cumprido), len(r_medidos)),
        "sla_primeiro_medidos": len(p_medidos), "sla_resolucao_medidos": len(r_medidos),
        "avaliacao_media": round(sum(notas) / len(notas), 2) if notas else None,
        "avaliacoes": len(notas),
    }

    # Por departamento
    por_dep = defaultdict(list)
    for t in tickets:
        por_dep[t.departamento.nome].append(t)
    departamentos = []
    for nome, lista in sorted(por_dep.items(), key=lambda x: -len(x[1])):
        r = [t for t in lista if t.sla_resolucao_cumprido is not None]
        departamentos.append({
            "nome": nome, "total": len(lista),
            "ativos": sum(1 for t in lista if t.status not in STATUS_FINALIZADOS),
            "resolvidos": sum(1 for t in lista if t.status in STATUS_FINALIZADOS),
            "atrasados": sum(1 for t in lista if t in atrasados),
            "sla_resolucao_pct": _pct(sum(1 for t in r if t.sla_resolucao_cumprido), len(r)),
            "tempo_medio_resolucao_min": _media(minutos_resolucao(t) for t in lista)})

    # Por categoria / status / criticidade
    categorias = [{"nome": n, "total": q} for n, q in Counter(t.categoria.nome for t in tickets).most_common()]
    por_status = [{"nome": s, "total": status[s]} for s in STATUS]
    por_crit = []
    for c in CRITICIDADES:
        lista = [t for t in tickets if t.prioridade == c]
        p = [t for t in lista if t.sla_primeiro_cumprido is not None]
        r = [t for t in lista if t.sla_resolucao_cumprido is not None]
        por_crit.append({"nome": c, "total": len(lista),
                         "ativos": sum(1 for t in lista if t.status not in STATUS_FINALIZADOS),
                         "sla_primeiro_pct": _pct(sum(1 for t in p if t.sla_primeiro_cumprido), len(p)),
                         "sla_resolucao_pct": _pct(sum(1 for t in r if t.sla_resolucao_cumprido), len(r)),
                         "tempo_medio_atendimento_min": _media(minutos_primeiro(t) for t in lista),
                         "tempo_medio_resolucao_min": _media(minutos_resolucao(t) for t in lista)})

    # Produtividade dos técnicos
    q_tec = select(Usuario).where(Usuario.perfil == "tecnico").options(selectinload(Usuario.departamento))
    if f.departamento_id:
        q_tec = q_tec.where(Usuario.departamento_id == f.departamento_id)
    if f.responsavel_id:
        q_tec = q_tec.where(Usuario.id == f.responsavel_id)
    produtividade = []
    for tec in db.scalars(q_tec.order_by(Usuario.nome)):
        lista = [t for t in tickets if t.responsavel_id == tec.id]
        resolvidos = [t for t in lista if t.resolvido_em]
        r = [t for t in lista if t.sla_resolucao_cumprido is not None]
        notas_t = [t.avaliacao_nota for t in lista if t.avaliacao_nota]
        if not lista and not tec.ativo:
            continue
        produtividade.append({
            "id": tec.id, "nome": tec.nome, "departamento": tec.departamento.nome if tec.departamento else "",
            "atribuidos": len(lista), "em_aberto": sum(1 for t in lista if t.status not in STATUS_FINALIZADOS),
            "resolvidos": len(resolvidos),
            "tempo_medio_resolucao_min": _media(minutos_resolucao(t) for t in resolvidos),
            "sla_resolucao_pct": _pct(sum(1 for t in r if t.sla_resolucao_cumprido), len(r)),
            "avaliacao_media": round(sum(notas_t) / len(notas_t), 2) if notas_t else None})
    produtividade.sort(key=lambda p: (-p["resolvidos"], p["nome"]))

    # Por período (dia a dia; agrupa por mês se o intervalo for longo)
    inicio = f.data_inicio or (min((t.criado_em.date() for t in tickets), default=instante.date()))
    fim = f.data_fim or instante.date()
    if (fim - inicio).days > 92:
        chave = lambda d: d.strftime("%Y-%m")  # noqa: E731
        rotulos = sorted({chave(inicio + timedelta(days=i)) for i in range((fim - inicio).days + 1)})
        granularidade = "mes"
    else:
        chave = lambda d: d.isoformat()  # noqa: E731
        rotulos = [(inicio + timedelta(days=i)).isoformat() for i in range((fim - inicio).days + 1)]
        granularidade = "dia"
    abertos_p = Counter(chave(t.criado_em.date()) for t in tickets)
    resolvidos_p = Counter(chave(t.resolvido_em.date()) for t in tickets if t.resolvido_em)
    periodo = {"granularidade": granularidade, "rotulos": rotulos,
               "abertos": [abertos_p.get(r, 0) for r in rotulos],
               "resolvidos": [resolvidos_p.get(r, 0) for r in rotulos]}

    from .tickets import resumo
    lista_atrasados = sorted(atrasados + proximos, key=lambda t: (estados[t.id]["pior"] != "atrasado",
                                                                  -CRITICIDADES.index(t.prioridade), t.criado_em))
    return {
        "gerado_em": instante.isoformat(), "kpis": kpis, "por_departamento": departamentos,
        "por_categoria": categorias, "por_status": por_status, "por_criticidade": por_crit,
        "produtividade": produtividade, "por_periodo": periodo,
        "atencao": [resumo(t, estados[t.id]) for t in lista_atrasados[:25]],
        "_tickets": tickets, "_estados": estados,
        "_min_primeiro": {t.id: minutos_primeiro(t) for t in tickets},
        "_min_resolucao": {t.id: minutos_resolucao(t) for t in tickets},
    }


def gravar_fotografia_diaria(db: Session, dia: date) -> None:
    """Salva os indicadores do dia em indicador_diario (histórico)."""
    if db.scalar(select(IndicadorDiario).where(IndicadorDiario.data == dia).limit(1)):
        return
    fim_dia = datetime.combine(dia + timedelta(days=1), datetime.min.time())
    deps = list(db.scalars(select(Departamento)))
    for dep in [None] + deps:
        q = select(Ticket).where(Ticket.criado_em < fim_dia)
        if dep:
            q = q.where(Ticket.departamento_id == dep.id)
        tickets = list(db.scalars(q))
        do_dia = [t for t in tickets if t.criado_em.date() == dia]
        resolvidos = [t for t in tickets if t.resolvido_em and t.resolvido_em.date() == dia]
        medidos = [t for t in resolvidos if t.sla_resolucao_cumprido is not None]
        tempos = [int((t.resolvido_em - t.criado_em).total_seconds() // 60) for t in resolvidos]
        db.add(IndicadorDiario(
            data=dia, departamento_id=dep.id if dep else None, abertos=len(do_dia), resolvidos=len(resolvidos),
            pendentes_fim_dia=sum(1 for t in tickets if not t.resolvido_em or t.resolvido_em >= fim_dia),
            sla_cumpridos=sum(1 for t in medidos if t.sla_resolucao_cumprido), sla_medidos=len(medidos),
            tempo_medio_resolucao_min=_media(tempos)))
