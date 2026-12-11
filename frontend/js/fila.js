/* =====================================================================
   InfraTicket 2.0 — fila.js
   Fila de atendimento com abas, filtros e pesquisa.
   Técnico: tickets do próprio departamento (garantido pelo servidor).
   Gestor:  todos os tickets, com filtro por departamento (somente leitura).
   ===================================================================== */

const Fila = (function () {
  const estado = { escopo: null, status: "Pendentes", criticidade: "", categoria_id: "", departamento_id: "", responsavel_id: "",
    data_inicio: "", data_fim: "", busca: "" };

  async function render(el, usuario, { gestor = false, escopo, rotaTicket }) {
    if (escopo) estado.escopo = escopo;
    if (!estado.escopo) estado.escopo = gestor ? "todos" : "nao_atribuidos";
    const [cats, deps, tecs] = await Promise.all([API.get("/api/categorias"),
      gestor ? API.get("/api/departamentos") : Promise.resolve([]), API.get("/api/tecnicos")]);
    const abas = gestor
      ? [["todos", "Todos", "list"], ["nao_atribuidos", "Sem responsável", "inbox"], ["atencao", "SLA em risco", "alert"]]
      : [["nao_atribuidos", "Não atribuídos", "inbox"], ["meus", "Meus tickets", "hand"], ["todos", "Todo o departamento", "list"], ["atencao", "SLA em risco", "alert"]];

    el.innerHTML = `
      <div class="pagina-topo"><div><h2>${gestor ? "Todos os tickets" : "Fila de atendimento"}</h2>
        <p>${gestor ? "Acompanhamento de todos os departamentos (somente leitura)." : `Tickets direcionados para ${UI.esc(usuario.departamento)}. Ordenados por SLA e prioridade.`}</p></div></div>
      <div class="abas-fila" role="tablist">${abas.map(([id, rot, ic]) => `<button class="aba-fila ${estado.escopo === id ? "ativa" : ""}" role="tab"
        aria-selected="${estado.escopo === id}" data-escopo="${id}">${UI.icone(ic)} ${rot} <span class="contador" id="c-${id}">…</span></button>`).join("")}</div>
      <form class="barra-filtros" id="fFiltros" aria-label="Filtros da fila" data-recolhivel>
        <button type="button" class="btn btn-ghost btn-sm btn-filtros" aria-expanded="false">${UI.icone("filter")} Mais filtros</button>
        <div class="campo sempre" style="flex:2 1 200px"><label for="fBusca">Pesquisar</label><input type="search" id="fBusca" name="busca" value="${UI.esc(estado.busca)}" placeholder="Nº, título, descrição ou solicitante"></div>
        <div class="campo"><label for="fSt">Status</label><select id="fSt" name="status">${UI.opcoes([["Pendentes", "Pendentes"], "Aberto", "Em atendimento", "Aguardando informações", "Resolvido", "Encerrado"], estado.status, "Todos")}</select></div>
        <div class="campo"><label for="fCr">Prioridade</label><select id="fCr" name="criticidade">${UI.opcoes(["Crítica", "Alta", "Média", "Baixa"], estado.criticidade, "Todas")}</select></div>
        <div class="campo"><label for="fCa">Categoria</label><select id="fCa" name="categoria_id">${UI.opcoes(cats.map(c => [c.id, c.nome]), estado.categoria_id, "Todas")}</select></div>
        ${gestor ? `<div class="campo"><label for="fDe">Departamento</label><select id="fDe" name="departamento_id">${UI.opcoes(deps.map(d => [d.id, d.nome]), estado.departamento_id, "Todos")}</select></div>` : ""}
        <div class="campo"><label for="fRe">Responsável</label><select id="fRe" name="responsavel_id">${UI.opcoes(tecs.map(t => [t.id, t.nome]), estado.responsavel_id, "Todos")}</select></div>
        <div class="campo"><label for="fIni">Abertura de</label><input type="date" id="fIni" name="data_inicio" value="${estado.data_inicio}"></div>
        <div class="campo"><label for="fFim">até</label><input type="date" id="fFim" name="data_fim" value="${estado.data_fim}"></div>
        <div class="acoes-filtro"><button type="button" class="btn btn-ghost btn-sm" id="fLimpar">${UI.icone("x")} Limpar</button></div>
      </form>
      <p class="small muted" id="fResumo" aria-live="polite"></p>
      <div id="fLista">${UI.carregando()}</div>`;

    const form = el.querySelector("#fFiltros");
    let espera;
    const carregar = async () => {
      Object.keys(estado).forEach(k => { if (form.elements[k]) estado[k] = form.elements[k].value; });
      const base = { status: estado.status, criticidade: estado.criticidade, categoria_id: estado.categoria_id,
        departamento_id: estado.departamento_id, responsavel_id: estado.responsavel_id, data_inicio: estado.data_inicio,
        data_fim: estado.data_fim, busca: estado.busca };
      const lista = el.querySelector("#fLista");
      try {
        const itens = await API.get("/api/tickets" + API.qs({ ...base, escopo: estado.escopo }));
        el.querySelector("#fResumo").textContent = `${itens.length} ticket(s) encontrado(s).`;
        lista.innerHTML = itens.length ? Ticket.tabela(itens, { departamento: gestor })
          : UI.vazio(estado.escopo === "atencao" ? "shieldCheck" : "inbox",
            estado.escopo === "atencao" ? "Nenhum ticket com SLA em risco" : "Nenhum ticket encontrado", "Ajuste os filtros ou troque de aba.");
        UI.aplicarIcones(lista);
        // Contadores das abas (sem os filtros, só pendentes)
        abas.forEach(async ([id]) => {
          const c = await API.get("/api/tickets" + API.qs({ escopo: id, status: "Pendentes", departamento_id: estado.departamento_id }));
          const span = el.querySelector("#c-" + id); if (span) span.textContent = c.length;
          if (id === "nao_atribuidos" && !gestor) Layout.contador("fila", c.length, c.length > 0);
        });
      } catch (e) { lista.innerHTML = UI.vazio("alert", "Erro ao carregar a fila", e.message); }
    };
    el.querySelector(".abas-fila").addEventListener("click", e => {
      const b = e.target.closest("[data-escopo]"); if (!b) return;
      estado.escopo = b.dataset.escopo;
      el.querySelectorAll(".aba-fila").forEach(x => { x.classList.toggle("ativa", x === b); x.setAttribute("aria-selected", x === b); });
      carregar();
    });
    form.addEventListener("change", e => { if (e.target.name !== "busca") carregar(); });
    form.busca.addEventListener("input", () => { clearTimeout(espera); espera = setTimeout(carregar, 350); });
    form.addEventListener("submit", e => { e.preventDefault(); carregar(); });
    el.querySelector("#fLimpar").addEventListener("click", () => {
      form.reset(); form.status.value = "Pendentes";
      ["criticidade", "categoria_id", "responsavel_id", "data_inicio", "data_fim", "busca"].forEach(k => form.elements[k].value = "");
      if (form.departamento_id) form.departamento_id.value = "";
      carregar();
    });
    Ticket.ligarTabela(el.querySelector("#fLista"), rotaTicket);
    await carregar();
  }

  return { render, estado };
})();
