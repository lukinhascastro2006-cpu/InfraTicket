"""
Relatórios e exportações em CSV, Excel (.xlsx) e PDF.
Todos usam os mesmos dados reais do dashboard (services/indicadores.py).
"""
import csv
import io
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .. import config

SITUACAO = {"cumprido": "Cumprido", "violado": "Violado", "atrasado": "Atrasado", "proximo": "Próximo do vencimento",
            "no_prazo": "No prazo", "pausado": "Pausado", "nao_aplica": "—"}

TIPOS = {
    "tickets": "Relatório de tickets",
    "departamentos": "Relatório por departamento",
    "responsaveis": "Relatório por responsável",
    "criticidade": "Relatório de criticidade",
    "sla": "Relatório de SLA",
    "produtividade": "Relatório de produtividade",
    "periodo": "Relatório de tickets por período",
}


def _h(minutos):
    """Minutos → '2h 15min' (vazio quando não há medição)."""
    if minutos is None:
        return ""
    h, m = divmod(int(minutos), 60)
    return f"{h}h {m:02d}min" if h else f"{m}min"


def _p(valor):
    return "" if valor is None else f"{valor}%"


def _d(dt):
    return dt.strftime("%d/%m/%Y %H:%M") if dt else ""


def montar(tipo: str, dados: dict) -> tuple[list[str], list[list]]:
    """Devolve (colunas, linhas) do relatório pedido."""
    tickets, estados = dados["_tickets"], dados["_estados"]
    if tipo == "tickets":
        cols = ["Código", "Abertura", "Título", "Solicitante", "Departamento", "Categoria", "Criticidade",
                "Prioridade", "Status", "Responsável", "Resolvido em", "Avaliação"]
        linhas = [[t.codigo, _d(t.criado_em), t.titulo, t.solicitante.nome, t.departamento.nome, t.categoria.nome,
                   t.criticidade, t.prioridade, t.status, t.responsavel.nome if t.responsavel else "",
                   _d(t.resolvido_em), t.avaliacao_nota or ""] for t in tickets]
    elif tipo == "departamentos":
        cols = ["Departamento", "Total", "Ativos", "Resolvidos", "Atrasados", "SLA de resolução", "Tempo médio de resolução"]
        linhas = [[d["nome"], d["total"], d["ativos"], d["resolvidos"], d["atrasados"], _p(d["sla_resolucao_pct"]),
                   _h(d["tempo_medio_resolucao_min"])] for d in dados["por_departamento"]]
    elif tipo == "responsaveis":
        cols = ["Responsável", "Departamento", "Atribuídos", "Em aberto", "Resolvidos"]
        linhas = [[p["nome"], p["departamento"], p["atribuidos"], p["em_aberto"], p["resolvidos"]]
                  for p in dados["produtividade"]]
        sem = sum(1 for t in tickets if not t.responsavel_id)
        if sem:
            linhas.append(["(sem responsável)", "", sem, sum(1 for t in tickets if not t.responsavel_id
                                                              and t.status not in ("Resolvido", "Encerrado")), 0])
    elif tipo == "criticidade":
        cols = ["Prioridade", "Total", "Ativos", "SLA 1º atendimento", "SLA resolução",
                "Tempo médio 1º atendimento", "Tempo médio de resolução"]
        linhas = [[c["nome"], c["total"], c["ativos"], _p(c["sla_primeiro_pct"]), _p(c["sla_resolucao_pct"]),
                   _h(c["tempo_medio_atendimento_min"]), _h(c["tempo_medio_resolucao_min"])]
                  for c in dados["por_criticidade"]]
    elif tipo == "sla":
        cols = ["Código", "Prioridade", "Departamento", "Status", "Prazo 1º atendimento", "1º atendimento",
                "Prazo resolução", "Resolução", "Tempo até 1º atendimento", "Tempo de resolução"]
        linhas = []
        for t in tickets:
            e = estados[t.id]
            linhas.append([t.codigo, t.prioridade, t.departamento.nome, t.status, _d(t.sla_primeiro_prazo),
                           SITUACAO[e["primeiro"]["situacao"]], _d(t.sla_resolucao_prazo),
                           SITUACAO[e["resolucao"]["situacao"]], _h(dados["_min_primeiro"][t.id]),
                           _h(dados["_min_resolucao"][t.id])])
    elif tipo == "produtividade":
        cols = ["Técnico", "Departamento", "Resolvidos", "Em aberto", "Tempo médio de resolução",
                "SLA de resolução", "Avaliação média"]
        linhas = [[p["nome"], p["departamento"], p["resolvidos"], p["em_aberto"], _h(p["tempo_medio_resolucao_min"]),
                   _p(p["sla_resolucao_pct"]), p["avaliacao_media"] or ""] for p in dados["produtividade"]]
    elif tipo == "periodo":
        per = dados["por_periodo"]
        cols = ["Mês" if per["granularidade"] == "mes" else "Data", "Abertos", "Resolvidos"]
        def fmt(r):
            return r if per["granularidade"] == "mes" else datetime.fromisoformat(r).strftime("%d/%m/%Y")
        linhas = [[fmt(r), a, b] for r, a, b in zip(per["rotulos"], per["abertos"], per["resolvidos"])]
    else:
        raise KeyError(tipo)
    return cols, linhas


def _seguro_planilha(valor):
    """Evita 'CSV/Formula injection': texto iniciado por = + - @ vira texto puro."""
    if isinstance(valor, str) and valor[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + valor
    return valor


def para_csv(cols, linhas) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")  # ';' abre corretamente no Excel em português
    w.writerow(cols)
    for linha in linhas:
        w.writerow([_seguro_planilha(v) for v in linha])
    return buf.getvalue().encode("utf-8-sig")  # BOM: acentos corretos no Excel


def para_xlsx(titulo: str, filtros_txt: str, cols, linhas) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Relatório"
    ws["A1"] = f"InfraTicket — {titulo}"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = f"Gerado em {datetime.now():%d/%m/%Y %H:%M} · {filtros_txt}"
    ws["A2"].font = Font(italic=True, color="666666")
    ws.append([])
    ws.append(cols)
    cab = ws.max_row
    for c in ws[cab]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F4E9E")
        c.alignment = Alignment(vertical="center")
    for linha in linhas:
        ws.append([_seguro_planilha(v) for v in linha])
    for i, col in enumerate(cols, start=1):
        largura = max([len(str(col))] + [len(str(l[i - 1])) for l in linhas[:500]])
        ws.column_dimensions[get_column_letter(i)].width = min(max(10, largura + 2), 60)
    ws.freeze_panes = ws.cell(row=cab + 1, column=1)
    if linhas:
        ws.auto_filter.ref = f"A{cab}:{get_column_letter(len(cols))}{ws.max_row}"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def para_pdf(titulo: str, filtros_txt: str, cols, linhas) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=1.2 * cm, rightMargin=1.2 * cm,
                            topMargin=1.2 * cm, bottomMargin=1.2 * cm, title=titulo, author="InfraTicket")
    est = getSampleStyleSheet()
    celula = est["BodyText"].clone("celula", fontSize=7.5, leading=9)
    cabec = est["BodyText"].clone("cabec", fontSize=7.5, leading=9, textColor=colors.white, fontName="Helvetica-Bold")

    def esc(v):  # o Paragraph interpreta tags: escapa o texto
        return str(v).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    dados = [[Paragraph(esc(c), cabec) for c in cols]] + \
            [[Paragraph(esc(v), celula) for v in linha] for linha in linhas]
    if not linhas:
        dados.append([Paragraph("Nenhum registro encontrado para os filtros escolhidos.", celula)] + [""] * (len(cols) - 1))
    tabela = Table(dados, repeatRows=1, colWidths=[(27.3 * cm) / len(cols)] * len(cols))
    tabela.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F4E9E")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F1F4F9")]),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#C9D1DC")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))

    def rodape(canvas, d):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#666666"))
        canvas.drawString(1.2 * cm, 0.7 * cm, f"InfraTicket {config.VERSAO} · {titulo}")
        canvas.drawRightString(landscape(A4)[0] - 1.2 * cm, 0.7 * cm, f"Página {d.page}")
        canvas.restoreState()

    doc.build([Paragraph(f"InfraTicket — {esc(titulo)}", est["Title"]),
               Paragraph(f"Gerado em {datetime.now():%d/%m/%Y %H:%M} · {esc(filtros_txt)} · "
                         f"{len(linhas)} registro(s)", est["Normal"]),
               Spacer(1, 0.4 * cm), tabela], onFirstPage=rodape, onLaterPages=rodape)
    return buf.getvalue()
