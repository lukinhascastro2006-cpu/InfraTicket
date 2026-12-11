/* =====================================================================
   InfraTicket 2.0 — dashboard.js
   Dashboard de indicadores (técnico: só o próprio departamento;
   gestor: todos, com filtro por departamento). Todos os números vêm
   do banco SQLite através de /api/dashboard.
   ===================================================================== */

const Dashboard = (function () {
  const COR_STATUS = { "Aberto": "var(--st-aberto)", "Em atendimento": "var(--st-atendimento)", "Aguardando informações": "var(--st-aguardando)",
    "Resolvido": "var(--st-resolvido)", "Encerrado": "var(--st-encerrado)" };
  const COR_CRIT = { "Baixa": "var(--crit-baixa)", "Média": "var(--crit-media)", "Alta": "var(--crit-alta)", "Crítica": "var(--crit-critica)" };
  const filtros = { data_inicio: UI.hojeISO(-29), data_fim: UI.hojeISO(0), departamento_id: "", responsavel_id: "", criticidade: "", status: "", categoria_id: "" };

  async function render(el, usuario, { gestor = false, rotaFila } = {}) {
    const [deps, cats, tecs] = await Promise.all([
      gestor ? API.get("/api/departamentos") : Promise.resolve([]),
      API.get("/api/categorias"),
      API.get("/api/tecnicos")]);
    el.innerHTML = `
      <div class="pagina-topo"><div><h2>${gestor ? "Indicadores gerais" : "Painel do departamento"}</h2>
        <p>${gestor ? "Visão de todos os departamentos." : `Indicadores de ${UI.esc(usuario.departamento)}.`} Dados reais do banco local.</p></div>
        <button class="btn btn-ghost btn-sm" id="dbAtualizar">${UI.icone("refresh")} Atualizar</button></div>
      <form class="barra-filtros" id="dbFiltros" aria-label="Filtros do dashboard" data-recolhivel>
        <button type="button" class="btn btn-ghost btn-sm btn-filtros" aria-expanded="false">${UI.icone("filter")} Mais filtros</button>
        <div class="campo sempre"><label for="dbPer">Período</label><select id="dbPer">${UI.opcoes([["7", "Últimos 7 dias"], ["30", "Últimos 30 dias"], ["90", "Últimos 90 dias"], ["365", "Últimos 12 meses"], ["livre", "Personalizado"]], "30")}</select></div>
        <div class="campo"><label for="dbIni">De</label><input type="date" id="dbIni" name="data_inicio" value="${filtros.data_inicio}"></div>
        <div class="campo"><label for="dbFim">Até</label><input type="date" id="dbFim" name="data_fim" value="${filtros.data_fim}"></div>
        ${gestor ? `<div class="campo"><label for="dbDep">Departamento</label><select id="dbDep" name="departamento_id">${UI.opcoes(deps.map(d => [d.id, d.nome]), filtros.departamento_id, "Todos")}</select></div>` : ""}
        <div class="campo"><label for="dbResp">Responsável</label><select id="dbResp" name="responsavel_id">${UI.opcoes(tecs.map(t => [t.id, t.nome]), filtros.responsavel_id, "Todos")}</select></div>
        <div class="campo"><label for="dbCrit">Criticidade</label><select id="dbCrit" name="criticidade">${UI.opcoes(["Baixa", "Média", "Alta", "Crítica"], filtros.criticidade, "Todas")}</select></div>
        <div class="campo"><label for="dbSt">Status</label><select id="dbSt" name="status">${UI.opcoes(["Aberto", "Em atendimento", "Aguardando informações", "Resolvido", "Encerrado"], filtros.status, "Todos")}</select></div>
        <div class="campo"><label for="dbCat">Categoria</label><select id="dbCat" name="categoria_id">${UI.opcoes(cats.map(c => [c.id, c.nome]), filtros.categoria_id, "Todas")}</select></div>
      </form>
      <div id="dbCorpo">${UI.carregando()}</div>`;

    const form = el.querySelector("#dbFiltros");
    const carregar = async () => {
      Object.keys(filtros).forEach(k => { if (form.elements[k]) filtros[k] = form.elements[k].value; });
      const corpo = el.querySelector("#dbCorpo");
      try {
        const d = await API.get("/api/dashboard" + API.qs(filtros));
        corpo.innerHTML = corpoHtml(d, gestor);
        desenharGraficos(corpo, d, gestor);
        UI.aplicarIcones(corpo);
        corpo.querySelectorAll("[data-ir]").forEach(b => b.addEventListener("click", () => { if (rotaFila) location.hash = rotaFila(b.dataset.ir); }));
      } catch (e) { corpo.innerHTML = UI.vazio("alert", "Não foi possível calcular os indicadores", e.message); }
    };
    el.querySelector("#dbPer").addEventListener("change", e => {
      if (e.target.value === "livre") { form.data_inicio.focus(); return; }
      form.data_inicio.value = UI.hojeISO(-(+e.target.value - 1)); form.data_fim.value = UI.hojeISO(0); carregar();
    });
    form.addEventListener("change", e => { if (e.target.id !== "dbPer") { if (e.target.type === "date") el.querySelector("#dbPer").value = "livre"; carregar(); } });
    el.querySelector("#dbAtualizar").addEventListener("click", carregar);
    await carregar();
  }

  function kpi(rot, valor, icone, cor, sub = "", alerta = false, ir = "") {
    const tag = ir ? "button" : "div";
    return `<${tag} class="kpi ${alerta ? "alerta" : ""}" style="--cor:${cor}" ${ir ? `data-ir="${ir}" type="button"` : ""}>
      <span class="rot">${UI.icone(icone)} ${rot}</span><span class="valor">${valor}</span><span class="sub">${sub}</span></${tag}>`;
  }

  function corpoHtml(d, gestor) {
    const k = d.kpis;
    const pct = v => v == null ? "—" : `${v}<small>%</small>`;
    return `
      <div class="kpis">
        ${kpi("Total de tickets", k.total, "inbox", "var(--brand)", "no período")}
        ${kpi("Abertos", k.abertos, "ticket", "var(--st-aberto)", `${k.nao_atribuidos} sem responsável`, false, "nao_atribuidos")}
        ${kpi("Em atendimento", k.em_atendimento, "hand", "var(--st-atendimento)", `${k.aguardando} aguardando informações`)}
        ${kpi("Resolvidos", k.resolvidos, "checkCircle", "var(--st-resolvido)", "aguardando confirmação")}
        ${kpi("Encerrados", k.encerrados, "check", "var(--st-encerrado)", k.avaliacao_media ? `avaliação média ${k.avaliacao_media}/5` : "sem avaliações")}
        ${kpi("Críticos", k.criticos, "alert", "var(--crit-critica)", `${k.criticos_ativos} em aberto`, k.criticos_ativos > 0)}
        ${kpi("Atrasados (SLA)", k.atrasados, "timer", "var(--critical)", `${k.proximos_vencimento} vencendo em breve`, k.atrasados > 0, "atencao")}
        ${kpi("Tempo médio de atendimento", UI.minutos(k.tempo_medio_atendimento_min), "clock", "var(--serie-1)", "até o 1º atendimento (horas úteis)")}
        ${kpi("Tempo médio de resolução", UI.minutos(k.tempo_medio_resolucao_min), "clock", "var(--serie-2)", "horas úteis, sem pausas")}
        ${kpi("SLA cumprido", pct(k.sla_resolucao_pct), "shieldCheck", "var(--good)", "de resolução")}
      </div>
      ${d.atencao.length ? `<section class="card" style="margin-bottom:16px"><h3 class="titulo-card">${UI.icone("alert")} Precisam de atenção agora</h3>
        <p class="sub-card">Tickets com SLA atrasado ou perto de vencer.</p>
        ${Ticket.tabela(d.atencao.slice(0, 8), { departamento: gestor })}</section>` : ""}
      <div class="grade-2" style="margin-bottom:16px">
        <section class="card"><h3 class="titulo-card">${UI.icone("chart")} Tickets por período</h3><p class="sub-card">Abertos × resolvidos</p><div id="gPeriodo"></div></section>
        <section class="card"><h3 class="titulo-card">${UI.icone("shieldCheck")} Cumprimento de SLA</h3><p class="sub-card">Tickets com prazo já medido</p>
          <div class="grade-2" style="gap:12px"><div id="gSla1"></div><div id="gSla2"></div></div>
          <h4 class="small muted" style="margin:16px 0 8px">Tickets por criticidade (prioridade)</h4><div id="gCrit"></div></section>
      </div>
      <div class="grade-2" style="margin-bottom:16px">
        ${gestor ? `<section class="card"><h3 class="titulo-card">${UI.icone("building")} Tickets por departamento</h3><div id="gDep"></div></section>`
                 : `<section class="card"><h3 class="titulo-card">${UI.icone("list")} Tickets por status</h3><div id="gStatus"></div></section>`}
        <section class="card"><h3 class="titulo-card">${UI.icone("tag")} Tickets por categoria</h3><div id="gCat"></div></section>
      </div>
      <section class="card"><h3 class="titulo-card">${UI.icone("users")} Produtividade dos técnicos</h3>
        <p class="sub-card">Tickets sob responsabilidade de cada técnico no período.</p>
        ${d.produtividade.length ? `<div class="tabela-wrap tabela-cards"><table class="tabela tabela-compacta"><thead><tr>
          <th>Técnico</th>${gestor ? "<th>Departamento</th>" : ""}<th class="num">Atribuídos</th><th class="num">Em aberto</th><th class="num">Resolvidos</th>
          <th class="num">Tempo médio de resolução</th><th class="num">SLA</th><th class="num">Avaliação</th></tr></thead><tbody>
          ${d.produtividade.map(p => `<tr><td data-rotulo="Técnico"><strong>${UI.esc(p.nome)}</strong></td>${gestor ? `<td data-rotulo="Departamento">${UI.esc(p.departamento)}</td>` : ""}
            <td class="num" data-rotulo="Atribuídos">${p.atribuidos}</td><td class="num" data-rotulo="Em aberto">${p.em_aberto}</td>
            <td class="num" data-rotulo="Resolvidos">${p.resolvidos}</td><td class="num" data-rotulo="Tempo médio">${UI.minutos(p.tempo_medio_resolucao_min)}</td>
            <td class="num" data-rotulo="SLA">${p.sla_resolucao_pct == null ? "—" : p.sla_resolucao_pct + "%"}</td>
            <td class="num" data-rotulo="Avaliação">${p.avaliacao_media == null ? "—" : p.avaliacao_media + "/5"}</td></tr>`).join("")}
          </tbody></table></div>` : `<p class="muted small">Nenhum técnico cadastrado.</p>`}</section>`;
  }

  function desenharGraficos(c, d, gestor) {
    const per = d.por_periodo;
    const fmt = r => per.granularidade === "mes" ? r.slice(5) + "/" + r.slice(2, 4) : r.slice(8, 10) + "/" + r.slice(5, 7);
    Charts.linhas(c.querySelector("#gPeriodo"), per.rotulos, [
      { nome: "Abertos", valores: per.abertos, cor: "var(--serie-1)" },
      { nome: "Resolvidos", valores: per.resolvidos, cor: "var(--serie-2)" }], { formatoRotulo: fmt });
    const k = d.kpis;
    Charts.medidor(c.querySelector("#gSla1"), k.sla_primeiro_pct, "1º atendimento", k.sla_primeiro_medidos);
    Charts.medidor(c.querySelector("#gSla2"), k.sla_resolucao_pct, "Resolução", k.sla_resolucao_medidos);
    Charts.barras(c.querySelector("#gCrit"), d.por_criticidade.map(x => ({ rotulo: x.nome, valor: x.total, cor: COR_CRIT[x.nome],
      detalhe: [["Em aberto", x.ativos], ["SLA resolução", x.sla_resolucao_pct == null ? "—" : x.sla_resolucao_pct + "%"]] })));
    if (gestor) {
      Charts.barras(c.querySelector("#gDep"), d.por_departamento.map(x => ({ rotulo: x.nome, valor: x.total,
        detalhe: [["Em aberto", x.ativos], ["Atrasados", x.atrasados], ["SLA resolução", x.sla_resolucao_pct == null ? "—" : x.sla_resolucao_pct + "%"],
          ["Tempo médio", UI.minutos(x.tempo_medio_resolucao_min)]] })));
    } else {
      Charts.barras(c.querySelector("#gStatus"), d.por_status.map(x => ({ rotulo: x.nome, valor: x.total, cor: COR_STATUS[x.nome] })));
    }
    Charts.barras(c.querySelector("#gCat"), d.por_categoria.slice(0, 8).map(x => ({ rotulo: x.nome, valor: x.total })));
  }

  return { render };
})();
