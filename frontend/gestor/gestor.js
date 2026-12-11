/* =====================================================================
   InfraTicket 2.0 — gestor.js (Área do Gestor)
   Indicadores, relatórios, SLA, regras de triagem, departamentos,
   usuários, configurações, auditoria e backup.
   ===================================================================== */

const rotaTicket = id => `#/chamado/${id}`;
/* Recarrega a página atual do zero (sem acumular eventos) */
const recarregarPagina = () => window.dispatchEvent(new HashChangeEvent("hashchange"));
const DIAS = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"];

/* ======================= RELATÓRIOS ======================= */
async function paginaRelatorios(el) {
  const [tipos, deps, cats, tecs] = await Promise.all([API.get("/api/relatorios"), API.get("/api/departamentos"),
    API.get("/api/categorias"), API.get("/api/tecnicos")]);
  const descr = { tickets: "Lista completa dos tickets com status, responsável e avaliação.", departamentos: "Volume, atrasos e SLA por departamento.",
    responsaveis: "Tickets atribuídos, em aberto e resolvidos por técnico.", criticidade: "Volume, SLA e tempos por prioridade.",
    sla: "Prazos e cumprimento do SLA ticket a ticket.", produtividade: "Resolvidos, tempo médio, SLA e avaliação por técnico.",
    periodo: "Tickets abertos e resolvidos por dia (ou mês)." };
  el.innerHTML = `
    <div class="pagina-topo"><div><h2>Relatórios</h2><p>Exportação com dados reais do banco local, em PDF, Excel ou CSV.</p></div></div>
    <form class="barra-filtros" id="rFiltros" aria-label="Filtros dos relatórios">
      <div class="campo"><label for="rIni">De</label><input type="date" id="rIni" name="data_inicio" value="${UI.hojeISO(-29)}"></div>
      <div class="campo"><label for="rFim">Até</label><input type="date" id="rFim" name="data_fim" value="${UI.hojeISO(0)}"></div>
      <div class="campo"><label for="rDep">Departamento</label><select id="rDep" name="departamento_id">${UI.opcoes(deps.map(d => [d.id, d.nome]), "", "Todos")}</select></div>
      <div class="campo"><label for="rResp">Responsável</label><select id="rResp" name="responsavel_id">${UI.opcoes(tecs.map(t => [t.id, t.nome]), "", "Todos")}</select></div>
      <div class="campo"><label for="rCrit">Criticidade</label><select id="rCrit" name="criticidade">${UI.opcoes(["Baixa", "Média", "Alta", "Crítica"], "", "Todas")}</select></div>
      <div class="campo"><label for="rSt">Status</label><select id="rSt" name="status">${UI.opcoes(["Aberto", "Em atendimento", "Aguardando informações", "Resolvido", "Encerrado"], "", "Todos")}</select></div>
      <div class="campo"><label for="rCat">Categoria</label><select id="rCat" name="categoria_id">${UI.opcoes(cats.map(c => [c.id, c.nome]), "", "Todas")}</select></div>
    </form>
    <div class="grade-3">${tipos.map(t => `<section class="card">
      <h3 class="titulo-card">${UI.icone("file")} ${UI.esc(t.titulo)}</h3><p class="sub-card">${UI.esc(descr[t.tipo] || "")}</p>
      <div class="barra-acoes">${["pdf", "xlsx", "csv"].map(f => `<button class="btn btn-ghost btn-sm" data-tipo="${t.tipo}" data-formato="${f}">
        ${UI.icone("download")} ${f === "xlsx" ? "Excel" : f.toUpperCase()}</button>`).join("")}</div></section>`).join("")}</div>`;
  el.querySelector(".grade-3").addEventListener("click", async e => {
    const b = e.target.closest("[data-tipo]"); if (!b) return;
    const f = Object.fromEntries(new FormData(el.querySelector("#rFiltros")).entries());
    b.disabled = true;
    try {
      const nome = await API.baixar(`/api/relatorios/${b.dataset.tipo}` + API.qs({ ...f, formato: b.dataset.formato }));
      UI.toast(`Relatório gerado: ${nome}`);
    } catch (err) { UI.toast(err.message, "erro"); } finally { b.disabled = false; }
  });
}

/* ======================= SLA ======================= */
async function paginaSla(el) {
  const d = await API.get("/api/gestao/sla");
  const h = d.horario_atendimento;
  const linha = p => `<tr><td data-rotulo="Prioridade">${UI.crit(p.criticidade)}</td>
    ${["primeiro_atendimento_min", "resolucao_min", "atualizacao_min"].map(k => `<td data-rotulo="${k}">
      <label class="sr-only" for="${k}-${p.criticidade}">${k}</label>
      <input type="number" min="1" step="1" id="${k}-${p.criticidade}" data-crit="${p.criticidade}" data-campo="${k}" value="${p[k]}" style="max-width:110px">
      <span class="sub" data-fmt>${UI.minutos(p[k])}</span></td>`).join("")}</tr>`;
  el.innerHTML = `
    <div class="pagina-topo"><div><h2>SLA — acordos de nível de serviço</h2>
      <p>Prazos em <b>minutos úteis</b>, contados dentro do horário de atendimento. Alterações valem para tickets abertos a partir de agora.</p></div></div>
    <section class="card" style="margin-bottom:16px"><h3 class="titulo-card">${UI.icone("timer")} Prazos por prioridade</h3>
      <p class="sub-card">Primeiro atendimento: até a primeira ação da equipe. Resolução: pausa enquanto aguarda o solicitante. Atualização: intervalo máximo sem retorno da equipe.</p>
      <div class="tabela-wrap tabela-cards"><table class="tabela"><thead><tr><th>Prioridade</th><th>1º atendimento (min)</th><th>Resolução (min)</th><th>Atualização (min)</th></tr></thead>
        <tbody id="slaCorpo">${d.politicas.map(linha).join("")}</tbody></table></div>
      <div class="acoes-form" style="border:0;padding-top:12px;display:flex;justify-content:flex-end"><button class="btn btn-primary" id="salvarPol">${UI.icone("check")} Salvar prazos</button></div></section>
    <div class="grade-2">
      <section class="card"><h3 class="titulo-card">${UI.icone("clock")} Horário de atendimento</h3><p class="sub-card">Fora deste horário o relógio do SLA para.</p>
        <div class="linha-2"><div class="campo"><label for="hIni">Início</label><input type="time" id="hIni" value="${h.inicio}"></div>
          <div class="campo"><label for="hFim">Fim</label><input type="time" id="hFim" value="${h.fim === "24:00" ? "23:59" : h.fim}"></div></div>
        <fieldset class="campo"><legend class="rotulo">Dias úteis</legend><div class="chips">${DIAS.map((n, i) => `<label class="check"><input type="checkbox" data-dia="${i}" ${h.dias.includes(i) ? "checked" : ""}> ${n}</label>`).join("")}</div></fieldset>
        <label class="check"><input type="checkbox" id="c24" ${d.criticos_24x7 ? "checked" : ""}> Prioridade Crítica conta 24 h por dia, 7 dias por semana</label>
        <div class="campo" style="margin-top:14px"><label for="alerta">Alertar quando consumir (% do prazo)</label><input type="number" id="alerta" min="10" max="99" value="${d.sla_alerta_percentual}" style="max-width:120px"></div>
        <button class="btn btn-primary" id="salvarHor">${UI.icone("check")} Salvar horário</button></section>
      <section class="card"><h3 class="titulo-card">${UI.icone("history")} Feriados</h3><p class="sub-card">Datas sem expediente não contam no SLA.</p>
        <div style="display:flex;gap:8px;margin-bottom:12px"><label class="sr-only" for="novoFeriado">Data</label><input type="date" id="novoFeriado"><button class="btn btn-ghost" id="addFeriado">${UI.icone("plus")} Adicionar</button></div>
        <div class="chips" id="listaFeriados"></div></section>
    </div>`;
  let feriados = [...d.feriados].sort();
  const desenharFeriados = () => {
    el.querySelector("#listaFeriados").innerHTML = feriados.length ? feriados.map((f, i) => `<span class="tag">${f.split("-").reverse().join("/")}
      <button type="button" data-i="${i}" aria-label="Remover feriado ${f}" style="background:none;border:0;color:var(--muted)">${UI.icone("x")}</button></span>`).join("")
      : '<span class="muted small">Nenhum feriado cadastrado.</span>';
  };
  desenharFeriados();
  const salvarFeriados = async () => { await API.put("/api/gestao/configuracoes/feriados", { valor: feriados }); desenharFeriados(); UI.toast("Feriados atualizados."); };
  el.querySelector("#addFeriado").addEventListener("click", async () => {
    const v = el.querySelector("#novoFeriado").value; if (!v || feriados.includes(v)) return;
    feriados.push(v); feriados.sort(); await salvarFeriados().catch(e => UI.toast(e.message, "erro"));
  });
  el.querySelector("#listaFeriados").addEventListener("click", async e => {
    const b = e.target.closest("[data-i]"); if (!b) return; feriados.splice(+b.dataset.i, 1); await salvarFeriados().catch(er => UI.toast(er.message, "erro"));
  });
  el.querySelector("#slaCorpo").addEventListener("input", e => { if (e.target.dataset.campo) e.target.nextElementSibling.textContent = UI.minutos(+e.target.value || 0); });
  el.querySelector("#salvarPol").addEventListener("click", async () => {
    const pol = {};
    el.querySelectorAll("#slaCorpo input").forEach(i => { (pol[i.dataset.crit] = pol[i.dataset.crit] || { criticidade: i.dataset.crit })[i.dataset.campo] = parseInt(i.value, 10); });
    try { await API.put("/api/gestao/sla", Object.values(pol)); UI.toast("Prazos de SLA salvos."); } catch (e) { UI.toast(e.message, "erro"); }
  });
  el.querySelector("#salvarHor").addEventListener("click", async () => {
    const dias = [...el.querySelectorAll("[data-dia]:checked")].map(c => +c.dataset.dia);
    try {
      await API.put("/api/gestao/configuracoes/horario_atendimento", { valor: { inicio: el.querySelector("#hIni").value, fim: el.querySelector("#hFim").value, dias } });
      await API.put("/api/gestao/configuracoes/criticos_24x7", { valor: el.querySelector("#c24").checked });
      await API.put("/api/gestao/configuracoes/sla_alerta_percentual", { valor: parseInt(el.querySelector("#alerta").value, 10) });
      UI.toast("Horário de atendimento salvo.");
    } catch (e) { UI.toast(e.message, "erro"); }
  });
}

/* ======================= TRIAGEM ======================= */
async function paginaTriagem(el) {
  const [cats, termos, deps, correcoes] = await Promise.all([API.get("/api/gestao/categorias"), API.get("/api/gestao/termos-criticidade"),
    API.get("/api/departamentos"), API.get("/api/gestao/triagem/correcoes")]);
  el.innerHTML = `
    <div class="pagina-topo"><div><h2>Regras de triagem automática</h2>
      <p>Cada categoria pertence a um departamento e tem palavras-chave com peso de 1 a 5. No título a palavra vale o dobro.
        Edite as regras e teste o resultado antes de usar.</p></div>
      <button class="btn btn-primary" id="novaCat">${UI.icone("plus")} Nova categoria</button></div>
    <div class="grade-lateral">
      <div class="pilha">
        <section class="card"><h3 class="titulo-card">${UI.icone("tag")} Categorias → departamentos</h3>
          <div class="tabela-wrap tabela-cards"><table class="tabela tabela-compacta"><thead><tr><th>Categoria</th><th>Departamento</th><th>Palavras-chave</th><th></th></tr></thead>
          <tbody>${cats.map(c => `<tr class="${c.ativo ? "" : "finalizado"}"><td data-rotulo="Categoria"><strong>${UI.esc(c.nome)}</strong>${c.ativo ? "" : ' <span class="tag">inativa</span>'}</td>
            <td data-rotulo="Departamento">${UI.esc(c.departamento)}</td>
            <td data-rotulo="Palavras" class="small muted">${c.palavras.slice(0, 8).map(p => `${UI.esc(p.termo)}<sup>${p.peso}</sup>`).join(", ")}${c.palavras.length > 8 ? ` +${c.palavras.length - 8}` : ""}</td>
            <td><button class="btn btn-ghost btn-sm" data-cat="${c.id}">${UI.icone("edit")} Editar</button></td></tr>`).join("")}</tbody></table></div></section>
        <section class="card"><h3 class="titulo-card">${UI.icone("alert")} Termos de criticidade</h3>
          <p class="sub-card">"Nível" sugere a criticidade diretamente. "Impacto" (ex.: "todos", "setor inteiro") eleva a sugestão em um nível.</p>
          <form id="formTermo" class="barra-filtros" style="margin-bottom:12px">
            <div class="campo"><label for="tTermo">Termo</label><input id="tTermo" name="termo" maxlength="60" required></div>
            <div class="campo"><label for="tNivel">Nível</label><select id="tNivel" name="nivel">${UI.opcoes(["Baixa", "Média", "Alta", "Crítica"], "Alta")}</select></div>
            <div class="campo"><label for="tTipo">Tipo</label><select id="tTipo" name="tipo">${UI.opcoes([["nivel", "Nível"], ["impacto", "Impacto coletivo"]])}</select></div>
            <div class="acoes-filtro"><button class="btn btn-primary btn-sm" type="submit">${UI.icone("plus")} Adicionar</button></div></form>
          <div class="chips">${termos.map(t => `<span class="tag">${UI.esc(t.termo)} → ${t.tipo === "impacto" ? "+1 nível" : UI.esc(t.nivel)}
            <button type="button" data-termo="${t.id}" aria-label="Remover ${UI.esc(t.termo)}" style="background:none;border:0;color:var(--muted)">${UI.icone("x")}</button></span>`).join("")}</div></section>
      </div>
      <div class="pilha">
        <section class="card"><h3 class="titulo-card">${UI.icone("sparkle")} Testar triagem</h3><p class="sub-card">Simula a classificação sem criar ticket.</p>
          <div class="campo"><label for="tsTit">Título</label><input id="tsTit" maxlength="120"></div>
          <div class="campo"><label for="tsDesc">Descrição</label><textarea id="tsDesc" maxlength="5000"></textarea></div>
          <button class="btn btn-primary btn-sm" id="testar">${UI.icone("sparkle")} Classificar</button>
          <div id="resTeste" style="margin-top:14px"></div></section>
        <section class="card"><h3 class="titulo-card">${UI.icone("history")} Correções feitas pelos técnicos</h3>
          <p class="sub-card">Use para ajustar as palavras-chave. Também servem de base para uma futura IA.</p>
          ${correcoes.length ? `<ul class="justificativa">${correcoes.slice(0, 15).map(c => `<li><span><b>${UI.esc(c.codigo)}</b>: ${UI.esc(c.de)} → <b>${UI.esc(c.para)}</b>
            <span class="muted small">(${UI.esc(c.dep_de)} → ${UI.esc(c.dep_para)})</span></span></li>`).join("")}</ul>` : '<p class="muted small">Nenhuma correção registrada.</p>'}</section>
      </div>
    </div>`;
  const recarregar = recarregarPagina;
  const editar = c => UI.formularioModal({
    titulo: c ? `Editar categoria: ${c.nome}` : "Nova categoria", textoBotao: "Salvar regra",
    subtitulo: "Palavras-chave: uma por linha no formato termo:peso (peso de 1 a 5). Ex.: impressora:5",
    campos: `<div class="linha-2"><div class="campo"><label for="cNome">Nome</label><input id="cNome" name="nome" value="${UI.esc(c ? c.nome : "")}" required maxlength="60"></div>
      <div class="campo"><label for="cDep">Departamento</label><select id="cDep" name="dep">${UI.opcoes(deps.map(x => [x.id, x.nome]), c ? c.departamento_id : "")}</select></div></div>
      <div class="campo"><label for="cDesc">Descrição</label><input id="cDesc" name="descricao" maxlength="255" value="${UI.esc(c ? c.descricao : "")}"></div>
      <div class="campo"><label for="cPal">Palavras-chave</label><textarea id="cPal" name="palavras" rows="6">${c ? c.palavras.map(p => `${UI.esc(p.termo)}:${p.peso}`).join("\n") : ""}</textarea></div>
      <div class="campo"><label for="cProc">Procedimentos iniciais (um por linha)</label><textarea id="cProc" name="proc" rows="4" maxlength="3000">${UI.esc(c ? c.procedimentos : "")}</textarea></div>
      <label class="check"><input type="checkbox" name="ativo" ${!c || c.ativo ? "checked" : ""}> Categoria ativa</label>`,
    enviar: async v => {
      const palavras = v.palavras.split("\n").map(l => l.trim()).filter(Boolean).map(l => {
        const [termo, peso] = l.split(":"); const p = parseInt(peso || "1", 10);
        if (!termo || termo.trim().length < 2 || !(p >= 1 && p <= 5)) throw new Error(`Linha inválida: "${l}". Use termo:peso (1 a 5).`);
        return { termo: termo.trim(), peso: p };
      });
      const corpo = { nome: v.nome, descricao: v.descricao, departamento_id: +v.dep, procedimentos: v.proc, ativo: !!v.ativo, palavras };
      if (c) await API.put(`/api/gestao/categorias/${c.id}`, corpo); else await API.post("/api/gestao/categorias", corpo);
      UI.toast("Regra de triagem salva."); recarregar();
    }
  });
  el.querySelector("#novaCat").addEventListener("click", () => editar(null));
  el.addEventListener("click", async e => {
    const b = e.target.closest("[data-cat]"); if (b) editar(cats.find(c => c.id === +b.dataset.cat));
    const t = e.target.closest("[data-termo]");
    if (t && await UI.confirmar("Remover termo?", "A triagem deixará de considerar este termo.", "Remover", true)) {
      try { await API.del(`/api/gestao/termos-criticidade/${t.dataset.termo}`); recarregar(); } catch (er) { UI.toast(er.message, "erro"); }
    }
  });
  el.querySelector("#formTermo").addEventListener("submit", async e => {
    e.preventDefault();
    const v = Object.fromEntries(new FormData(e.target).entries());
    try { await API.post("/api/gestao/termos-criticidade", v); UI.toast("Termo adicionado."); recarregar(); } catch (er) { UI.toast(er.message, "erro"); }
  });
  el.querySelector("#testar").addEventListener("click", async () => {
    try {
      const r = await API.post("/api/triagem/previa", { titulo: el.querySelector("#tsTit").value, descricao: el.querySelector("#tsDesc").value, criticidade: "Baixa" });
      el.querySelector("#resTeste").innerHTML = Ticket.triagem(r) + `<p class="small" style="margin-top:10px">Criticidade sugerida: ${UI.crit(r.criticidade_sugerida)}</p>`;
    } catch (er) { UI.toast(er.message, "erro"); }
  });
}

/* ======================= DEPARTAMENTOS ======================= */
async function paginaDepartamentos(el) {
  const deps = await API.get("/api/gestao/departamentos");
  el.innerHTML = `<div class="pagina-topo"><div><h2>Departamentos</h2><p>Áreas que recebem tickets. Associe categorias a elas em “Regras de triagem”.</p></div>
      <button class="btn btn-primary" id="novoDep">${UI.icone("plus")} Novo departamento</button></div>
    <div class="tabela-wrap tabela-cards"><table class="tabela"><thead><tr><th>Departamento</th><th>Descrição</th><th class="num">Técnicos</th><th>Situação</th><th></th></tr></thead>
      <tbody>${deps.map(d => `<tr><td data-rotulo="Nome"><strong>${UI.esc(d.nome)}</strong></td><td data-rotulo="Descrição" class="small muted">${UI.esc(d.descricao)}</td>
        <td class="num" data-rotulo="Técnicos">${d.tecnicos}</td><td data-rotulo="Situação">${d.ativo ? '<span class="tag">Ativo</span>' : '<span class="tag">Inativo</span>'}</td>
        <td><button class="btn btn-ghost btn-sm" data-dep="${d.id}">${UI.icone("edit")} Editar</button></td></tr>`).join("")}</tbody></table></div>`;
  const editar = d => UI.formularioModal({
    titulo: d ? `Editar ${d.nome}` : "Novo departamento",
    campos: `<div class="campo"><label for="dNome">Nome</label><input id="dNome" name="nome" required maxlength="60" value="${UI.esc(d ? d.nome : "")}"></div>
      <div class="campo"><label for="dDesc">Descrição</label><input id="dDesc" name="descricao" maxlength="255" value="${UI.esc(d ? d.descricao : "")}"></div>
      <label class="check"><input type="checkbox" name="ativo" ${!d || d.ativo ? "checked" : ""}> Ativo</label>`,
    enviar: async v => {
      const corpo = { nome: v.nome, descricao: v.descricao, ativo: !!v.ativo };
      if (d) await API.put(`/api/gestao/departamentos/${d.id}`, corpo); else await API.post("/api/gestao/departamentos", corpo);
      UI.toast("Departamento salvo."); recarregarPagina();
    }
  });
  el.querySelector("#novoDep").addEventListener("click", () => editar(null));
  el.querySelector("tbody").addEventListener("click", e => { const b = e.target.closest("[data-dep]"); if (b) editar(deps.find(x => x.id === +b.dataset.dep)); });
}

/* ======================= USUÁRIOS ======================= */
const PERFIS = [["colaborador", "Colaborador"], ["tecnico", "Técnico"], ["gestor", "Gestor"]];
async function paginaUsuarios(el, _, eu) {
  const [lista, deps] = await Promise.all([API.get("/api/gestao/usuarios"), API.get("/api/departamentos")]);
  const demos = lista.filter(u => u.demo && u.ativo && u.id !== eu.id).length;
  el.innerHTML = `<div class="pagina-topo"><div><h2>Usuários</h2><p>Novos usuários recebem uma senha temporária e precisam trocá-la no primeiro acesso.</p></div>
      <button class="btn btn-primary" id="novoUsu">${UI.icone("plus")} Novo usuário</button></div>
    ${demos ? `<div class="destaque" style="border-color:rgba(234,179,8,.4);background:rgba(234,179,8,.07);margin-bottom:16px">
      <h3 style="color:#fde68a">${UI.icone("alert")} ${demos} conta(s) de demonstração ativa(s) com senha padrão</h3>
      <p class="small">Antes de usar o sistema com dados reais, desative as contas de demonstração.</p>
      <div class="barra-acoes" style="margin-top:10px"><button class="btn btn-danger btn-sm" id="desatDemo">Desativar contas de demonstração</button></div></div>` : ""}
    <div class="tabela-wrap tabela-cards"><table class="tabela"><thead><tr><th>Nome</th><th>Login</th><th>Perfil</th><th>Departamento</th><th>Último acesso</th><th>Situação</th><th></th></tr></thead>
      <tbody>${lista.map(u => `<tr class="${u.ativo ? "" : "finalizado"}"><td data-rotulo="Nome"><strong>${UI.esc(u.nome)}</strong><span class="sub">${UI.esc(u.email)}</span></td>
        <td data-rotulo="Login">${UI.esc(u.login)}</td><td data-rotulo="Perfil">${UI.esc(Object.fromEntries(PERFIS)[u.perfil])}</td>
        <td data-rotulo="Departamento">${UI.esc(u.departamento || "—")}</td><td data-rotulo="Último acesso">${UI.data(u.ultimo_login_em)}</td>
        <td data-rotulo="Situação">${u.ativo ? "Ativo" : "Inativo"}${u.demo ? ' <span class="tag">demo</span>' : ""}${u.trocar_senha ? ' <span class="tag">senha temporária</span>' : ""}</td>
        <td><div class="barra-acoes"><button class="btn btn-ghost btn-sm" data-ed="${u.id}" aria-label="Editar ${UI.esc(u.nome)}">${UI.icone("edit")}</button>
          <button class="btn btn-ghost btn-sm" data-senha="${u.id}" aria-label="Redefinir senha de ${UI.esc(u.nome)}">${UI.icone("key")}</button>
          ${u.id !== eu.id ? `<button class="btn btn-ghost btn-sm" data-anon="${u.id}" aria-label="Anonimizar ${UI.esc(u.nome)}">${UI.icone("trash")}</button>` : ""}</div></td></tr>`).join("")}</tbody></table></div>`;
  const recarregar = recarregarPagina;
  const mostrarSenha = (nome, senha) => UI.abrirModal(`<div class="modal-form"><h3>Senha temporária de ${UI.esc(nome)}</h3>
    <p class="sub-card">Entregue esta senha ao usuário. Ela será exibida <b>somente agora</b> e deverá ser trocada no primeiro acesso.</p>
    <p class="codigo" style="font-size:20px;text-align:center;padding:14px;border:1px dashed var(--line-2);border-radius:10px;user-select:all">${UI.esc(senha)}</p>
    <div class="modal-acoes"><button class="btn btn-primary" data-fechar>Anotei a senha</button></div></div>`);
  const camposDep = sel => `<div class="campo" id="campoDep"><label for="uDep">Departamento (técnicos)</label><select id="uDep" name="dep">${UI.opcoes(deps.map(d => [d.id, d.nome]), sel, "—")}</select></div>`;
  el.querySelector("#novoUsu").addEventListener("click", () => UI.formularioModal({
    titulo: "Novo usuário", textoBotao: "Criar usuário",
    campos: `<div class="campo"><label for="uNome">Nome completo</label><input id="uNome" name="nome" required maxlength="100"></div>
      <div class="linha-2"><div class="campo"><label for="uLogin">Login</label><input id="uLogin" name="login" required pattern="[a-z0-9._-]{3,50}" autocapitalize="none"></div>
      <div class="campo"><label for="uEmail">E-mail</label><input id="uEmail" name="email" type="email" required maxlength="120"></div></div>
      <div class="campo"><label for="uPerfil">Perfil</label><select id="uPerfil" name="perfil">${UI.opcoes(PERFIS)}</select></div>${camposDep("")}`,
    enviar: async v => {
      const r = await API.post("/api/gestao/usuarios", { nome: v.nome, login: v.login, email: v.email, perfil: v.perfil, departamento_id: v.dep ? +v.dep : null });
      recarregar(); mostrarSenha(v.nome, r.senha_temporaria);
    }
  }));
  const desat = el.querySelector("#desatDemo");
  if (desat) desat.addEventListener("click", async () => {
    if (!(await UI.confirmar("Desativar contas de demonstração?", "Todas as contas de demonstração (exceto a sua) deixarão de acessar o sistema.", "Desativar", true))) return;
    const r = await API.post("/api/gestao/demo/desativar"); UI.toast(`${r.desativadas} conta(s) desativada(s).`); recarregar();
  });
  el.querySelector("tbody").addEventListener("click", async e => {
    const ed = e.target.closest("[data-ed]"), se = e.target.closest("[data-senha]"), an = e.target.closest("[data-anon]");
    if (ed) {
      const u = lista.find(x => x.id === +ed.dataset.ed);
      UI.formularioModal({ titulo: `Editar ${u.nome}`,
        campos: `<div class="campo"><label for="eNome">Nome</label><input id="eNome" name="nome" required value="${UI.esc(u.nome)}"></div>
          <div class="campo"><label for="eEmail">E-mail</label><input id="eEmail" name="email" type="email" required value="${UI.esc(u.email)}"></div>
          <div class="campo"><label for="ePerfil">Perfil</label><select id="ePerfil" name="perfil">${UI.opcoes(PERFIS, u.perfil)}</select></div>${camposDep(u.departamento_id || "")}
          <label class="check"><input type="checkbox" name="ativo" ${u.ativo ? "checked" : ""}> Usuário ativo</label>`,
        enviar: async v => { await API.put(`/api/gestao/usuarios/${u.id}`, { nome: v.nome, email: v.email, perfil: v.perfil, departamento_id: v.dep ? +v.dep : null, ativo: !!v.ativo });
          UI.toast("Usuário atualizado."); recarregar(); } });
    }
    if (se) {
      const u = lista.find(x => x.id === +se.dataset.senha);
      if (!(await UI.confirmar(`Redefinir a senha de ${u.nome}?`, "Será gerada uma senha temporária e as sessões do usuário serão encerradas.", "Redefinir"))) return;
      try { const r = await API.post(`/api/gestao/usuarios/${u.id}/redefinir-senha`); recarregar(); mostrarSenha(u.nome, r.senha_temporaria); } catch (er) { UI.toast(er.message, "erro"); }
    }
    if (an) {
      const u = lista.find(x => x.id === +an.dataset.anon);
      if (!(await UI.confirmar(`Anonimizar ${u.nome}?`, "LGPD: nome, login e e-mail serão apagados e a conta desativada. Os tickets e o histórico são mantidos. Esta ação não pode ser desfeita.", "Anonimizar", true))) return;
      try { await API.post(`/api/gestao/usuarios/${u.id}/anonimizar`); UI.toast("Dados pessoais removidos."); recarregar(); } catch (er) { UI.toast(er.message, "erro"); }
    }
  });
}

/* ======================= CONFIGURAÇÕES ======================= */
async function paginaConfiguracoes(el) {
  const [cfg, sistema] = await Promise.all([API.get("/api/gestao/configuracoes"), API.get("/api/gestao/resumo-sistema")]);
  const editaveis = ["encerramento_automatico_dias", "anexo_tamanho_max_mb", "backup_automatico", "backup_retencao", "departamento_padrao", "triagem_bonus_categoria", "triagem_motor"];
  const rotulos = { encerramento_automatico_dias: "Encerramento automático (dias)", anexo_tamanho_max_mb: "Tamanho máximo do anexo (MB)",
    backup_automatico: "Backup automático diário", backup_retencao: "Backups automáticos mantidos", departamento_padrao: "Departamento padrão da triagem",
    triagem_bonus_categoria: "Bônus da categoria escolhida pelo usuário", triagem_motor: "Motor de triagem" };
  el.innerHTML = `<div class="pagina-topo"><div><h2>Configurações gerais</h2><p>SLA e horário de atendimento ficam na página SLA.</p></div></div>
    <div class="grade-lateral"><section class="card"><form id="formCfg">${cfg.filter(c => editaveis.includes(c.chave)).map(c => `
      <div class="campo"><label for="cfg-${c.chave}">${rotulos[c.chave]}</label>
        ${typeof c.valor === "boolean" ? `<label class="check"><input type="checkbox" id="cfg-${c.chave}" data-chave="${c.chave}" ${c.valor ? "checked" : ""}> Ativado</label>`
          : `<input id="cfg-${c.chave}" data-chave="${c.chave}" ${typeof c.valor === "number" ? 'type="number" min="0"' : 'type="text"'} value="${UI.esc(c.valor)}" style="max-width:260px">`}
        <div class="ajuda">${UI.esc(c.descricao)}</div></div>`).join("")}
      <button class="btn btn-primary" type="submit">${UI.icone("check")} Salvar configurações</button></form></section>
      <section class="card"><h3 class="titulo-card">${UI.icone("database")} Sistema</h3><dl class="info-lista">
        <div><dt>Versão</dt><dd>${UI.esc(sistema.versao)}</dd></div><div><dt>Pasta de dados</dt><dd class="small">${UI.esc(sistema.pasta_dados)}</dd></div>
        <div><dt>Banco de dados</dt><dd>${UI.tamanho(sistema.tamanho_banco)}</dd></div><div><dt>Anexos</dt><dd>${UI.tamanho(sistema.tamanho_anexos)}</dd></div>
        <div><dt>Tickets</dt><dd>${sistema.tickets}</dd></div><div><dt>Usuários ativos</dt><dd>${sistema.usuarios_ativos}</dd></div>
        <div><dt>Contas demo ativas</dt><dd>${sistema.contas_demo_ativas}</dd></div><div><dt>Sessões abertas</dt><dd>${sistema.sessoes_ativas}</dd></div></dl>
        <p class="small muted" style="margin-top:12px">A segurança do banco, dos anexos e dos backups também depende da proteção deste computador
          (senha do Windows, antivírus, criptografia de disco e acesso restrito à pasta de dados).</p></section></div>`;
  el.querySelector("#formCfg").addEventListener("submit", async e => {
    e.preventDefault();
    try {
      for (const inp of el.querySelectorAll("[data-chave]")) {
        const orig = cfg.find(c => c.chave === inp.dataset.chave).valor;
        const valor = inp.type === "checkbox" ? inp.checked : inp.type === "number" ? parseInt(inp.value, 10) : inp.value.trim();
        if (valor !== orig) await API.put(`/api/gestao/configuracoes/${inp.dataset.chave}`, { valor });
      }
      UI.toast("Configurações salvas.");
      recarregarPagina();
    } catch (er) { UI.toast(er.message, "erro"); }
  });
}

/* ======================= AUDITORIA ======================= */
async function paginaAuditoria(el, pagina = 1, filtro = "") {
  const r = await API.get("/api/gestao/auditoria" + API.qs({ pagina, acao: filtro }));
  el.innerHTML = `<div class="pagina-topo"><div><h2>Auditoria do sistema</h2>
      <p>Logins, usuários, regras, configurações, relatórios e backups. Os registros não podem ser alterados nem excluídos. O histórico de cada ticket fica no próprio ticket.</p></div>
      <button class="btn btn-ghost" id="verificar">${UI.icone("shieldCheck")} Verificar integridade</button></div>
    <div id="resIntegridade"></div>
    <div class="barra-filtros"><div class="campo"><label for="aFiltro">Filtrar por ação</label><input id="aFiltro" type="search" value="${UI.esc(filtro)}" placeholder="Ex.: Login, Backup, Usuário"></div></div>
    <div class="tabela-wrap tabela-cards"><table class="tabela tabela-compacta"><thead><tr><th>Data</th><th>Usuário</th><th>Ação</th><th>Detalhe</th></tr></thead>
      <tbody>${r.itens.map(a => `<tr><td data-rotulo="Data">${UI.data(a.criado_em)}</td><td data-rotulo="Usuário">${UI.esc(a.usuario)}</td>
        <td data-rotulo="Ação"><strong>${UI.esc(a.acao)}</strong></td><td data-rotulo="Detalhe" class="small muted">${UI.esc(a.detalhe)}</td></tr>`).join("")
        || '<tr><td colspan="4" class="muted">Nenhum registro.</td></tr>'}</tbody></table></div>
    <div class="barra-acoes" style="justify-content:space-between;margin-top:12px"><span class="small muted">${r.total} registro(s) · página ${pagina}</span>
      <div class="barra-acoes"><button class="btn btn-ghost btn-sm" id="ant" ${pagina <= 1 ? "disabled" : ""}>Anterior</button>
      <button class="btn btn-ghost btn-sm" id="prox" ${pagina * 50 >= r.total ? "disabled" : ""}>Próxima</button></div></div>`;
  UI.aplicarIcones(el);
  el.querySelector("#ant").addEventListener("click", () => paginaAuditoria(el, pagina - 1, filtro));
  el.querySelector("#prox").addEventListener("click", () => paginaAuditoria(el, pagina + 1, filtro));
  let espera;
  el.querySelector("#aFiltro").addEventListener("input", e => { clearTimeout(espera); espera = setTimeout(() => paginaAuditoria(el, 1, e.target.value.trim()).then(() => el.querySelector("#aFiltro").focus()), 400); });
  el.querySelector("#verificar").addEventListener("click", async () => {
    const v = await API.get("/api/gestao/auditoria/integridade");
    const item = (nome, x) => `<li><span>${UI.esc(nome)}: ${x.registros_verificados} registro(s) — ${x.integro ? "<b>íntegro</b>" : `<b style="color:#fca5a5">INCONSISTÊNCIA no registro ${x.primeiro_registro_inconsistente}</b>`}</span></li>`;
    const ok = v.historico.integro && v.auditoria.integro;
    el.querySelector("#resIntegridade").innerHTML = `<div class="destaque ${ok ? "destaque-resolvido" : ""}" style="margin-bottom:16px;${ok ? "" : "border-color:rgba(239,68,68,.5);background:rgba(239,68,68,.08)"}">
      <h3>${UI.icone(ok ? "shieldCheck" : "alert")} ${ok ? "Cadeia de auditoria íntegra" : "Foram encontradas alterações fora do sistema"}</h3>
      <ul class="justificativa">${item("Histórico dos tickets", v.historico)}${item("Auditoria do sistema", v.auditoria)}</ul></div>`;
  });
}

/* ======================= BACKUP ======================= */
async function paginaBackup(el) {
  const lista = await API.get("/api/gestao/backups");
  el.innerHTML = `<div class="pagina-topo"><div><h2>Backup e restauração</h2>
      <p>O backup reúne o banco de dados e todos os anexos em um único arquivo .zip, salvo na pasta <code>dados/backups</code>. Guarde cópias em outro local (pendrive, outro disco).</p></div>
      <button class="btn btn-primary" id="gerar">${UI.icone("database")} Gerar backup agora</button></div>
    <div class="grade-lateral">
      <section class="card" style="padding:0;overflow:hidden">${lista.length ? `<div class="tabela-wrap tabela-cards" style="border:0"><table class="tabela">
        <thead><tr><th>Arquivo</th><th>Tipo</th><th>Data</th><th class="num">Tickets</th><th class="num">Tamanho</th><th></th></tr></thead>
        <tbody>${lista.map(b => `<tr><td data-rotulo="Arquivo" class="small">${UI.esc(b.nome)}</td>
          <td data-rotulo="Tipo">${{ manual: "Manual", automatico: "Automático", "pre-restauracao": "Antes de restaurar" }[b.tipo] || UI.esc(b.tipo)}</td>
          <td data-rotulo="Data">${UI.data(b.criado_em)}</td><td class="num" data-rotulo="Tickets">${b.contagens ? b.contagens.ticket : "—"}</td>
          <td class="num" data-rotulo="Tamanho">${UI.tamanho(b.tamanho)}</td>
          <td><div class="barra-acoes"><button class="btn btn-ghost btn-sm" data-baixar="${UI.esc(b.nome)}">${UI.icone("download")} Baixar</button>
            <button class="btn btn-ghost btn-sm" data-restaurar="${UI.esc(b.nome)}">${UI.icone("history")} Restaurar</button></div></td></tr>`).join("")}</tbody></table></div>`
        : `<div class="vazio">${UI.icone("database")}<h3>Nenhum backup ainda</h3><p>Gere o primeiro backup agora.</p></div>`}</section>
      <section class="card"><h3 class="titulo-card">${UI.icone("upload")} Restaurar de um arquivo</h3>
        <p class="sub-card">Use um .zip gerado pelo InfraTicket (por exemplo, guardado em um pendrive).</p>
        <label class="sr-only" for="arqBackup">Arquivo de backup</label><input type="file" id="arqBackup" accept=".zip">
        <button class="btn btn-danger btn-sm" id="restArq" style="margin-top:10px">${UI.icone("history")} Restaurar arquivo</button>
        <ul class="justificativa small" style="margin-top:14px">
          <li><span>O arquivo é validado antes (estrutura, hash e integridade do banco).</span></li>
          <li><span>Um backup do estado atual é criado automaticamente antes da restauração.</span></li>
          <li><span>Depois da restauração, todos precisam fazer login novamente.</span></li></ul></section>
    </div>`;
  const recarregar = recarregarPagina;
  const posRestauracao = r => UI.abrirModal(`<div class="modal-form"><h3>Backup restaurado</h3><p class="sub-card">${UI.esc(r.mensagem)}</p>
    <p class="small muted">Backup de segurança criado: ${UI.esc(r.backup_de_seguranca)}</p>
    <div class="modal-acoes"><button class="btn btn-primary" id="irLogin">Ir para o login</button></div></div>`).el.querySelector("#irLogin")
    .addEventListener("click", () => { location.href = "/login/login.html"; });
  el.querySelector("#gerar").addEventListener("click", async e => {
    e.target.disabled = true;
    try { const r = await API.post("/api/gestao/backups"); UI.toast(`Backup gerado: ${r.nome}`); recarregar(); } catch (er) { UI.toast(er.message, "erro"); e.target.disabled = false; }
  });
  el.addEventListener("click", async e => {
    const bx = e.target.closest("[data-baixar]"), rs = e.target.closest("[data-restaurar]");
    if (bx) API.baixar(`/api/gestao/backups/${encodeURIComponent(bx.dataset.baixar)}`).catch(er => UI.toast(er.message, "erro"));
    if (rs) {
      UI.formularioModal({ titulo: "Restaurar backup?", perigo: true, textoBotao: "Restaurar",
        subtitulo: `Os dados atuais serão substituídos pelos de ${rs.dataset.restaurar}. Um backup de segurança será criado antes.`,
        campos: `<div class="campo"><label for="confRest">Para confirmar, digite RESTAURAR</label><input id="confRest" name="conf" autocomplete="off"></div>`,
        enviar: async v => { if (v.conf !== "RESTAURAR") throw new Error("Digite RESTAURAR para confirmar.");
          posRestauracao(await API.post(`/api/gestao/backups/${encodeURIComponent(rs.dataset.restaurar)}/restaurar`)); } });
    }
  });
  el.querySelector("#restArq").addEventListener("click", () => {
    const arq = el.querySelector("#arqBackup").files[0];
    if (!arq) { UI.toast("Escolha o arquivo .zip do backup.", "erro"); return; }
    UI.formularioModal({ titulo: "Restaurar a partir do arquivo?", perigo: true, textoBotao: "Restaurar",
      subtitulo: `Os dados atuais serão substituídos pelos de ${arq.name}. Um backup de segurança será criado antes.`,
      campos: `<div class="campo"><label for="confRest2">Para confirmar, digite RESTAURAR</label><input id="confRest2" name="conf" autocomplete="off"></div>`,
      enviar: async v => { if (v.conf !== "RESTAURAR") throw new Error("Digite RESTAURAR para confirmar.");
        const fd = new FormData(); fd.append("arquivo", arq); posRestauracao(await API.post("/api/gestao/backups/restaurar-arquivo", fd)); } });
  });
}

/* ======================= INICIALIZAÇÃO ======================= */
Layout.iniciar({
  perfil: "gestor", area: "Área do Gestor", inicial: "/dashboard", rotaTicket,
  menu: [
    { grupo: "Acompanhamento", itens: [
      { rota: "/dashboard", rotulo: "Indicadores", icone: "grid" },
      { rota: "/tickets", rotulo: "Todos os tickets", icone: "list" },
      { rota: "/relatorios", rotulo: "Relatórios", icone: "file" },
      { rota: "/notificacoes", rotulo: "Notificações", icone: "bell" }] },
    { grupo: "Configuração", itens: [
      { rota: "/sla", rotulo: "SLA e horários", icone: "timer" },
      { rota: "/triagem", rotulo: "Regras de triagem", icone: "sparkle" },
      { rota: "/departamentos", rotulo: "Departamentos", icone: "building" },
      { rota: "/usuarios", rotulo: "Usuários", icone: "users" },
      { rota: "/configuracoes", rotulo: "Configurações", icone: "settings" }] },
    { grupo: "Segurança", itens: [
      { rota: "/auditoria", rotulo: "Auditoria", icone: "clipboard" },
      { rota: "/backup", rotulo: "Backup", icone: "database" }] }],
  rotas: [
    { padrao: "/dashboard", titulo: "Indicadores gerais", render: (el, _, u) => Dashboard.render(el, u, { gestor: true, rotaFila: e => `#/tickets/${e}` }) },
    { padrao: "/tickets", titulo: "Todos os tickets", render: (el, _, u) => Fila.render(el, u, { gestor: true, rotaTicket }) },
    { padrao: "/tickets/:escopo", titulo: "Todos os tickets", menu: "/tickets", render: (el, p, u) => Fila.render(el, u, { gestor: true, escopo: p.escopo, rotaTicket }) },
    { padrao: "/chamado/:id", titulo: "Ticket", menu: "/tickets", render: (el, p, u) => Ticket.renderEquipe(el, p.id, u, { voltar: "Todos os tickets", rotaVoltar: "/tickets" }) },
    { padrao: "/relatorios", titulo: "Relatórios", render: paginaRelatorios },
    { padrao: "/sla", titulo: "SLA e horários", render: paginaSla },
    { padrao: "/triagem", titulo: "Regras de triagem", render: paginaTriagem },
    { padrao: "/departamentos", titulo: "Departamentos", render: paginaDepartamentos },
    { padrao: "/usuarios", titulo: "Usuários", render: paginaUsuarios },
    { padrao: "/configuracoes", titulo: "Configurações", render: paginaConfiguracoes },
    { padrao: "/auditoria", titulo: "Auditoria", render: el => paginaAuditoria(el) },
    { padrao: "/backup", titulo: "Backup e restauração", render: paginaBackup },
    { padrao: "/notificacoes", titulo: "Notificações", render: Layout.paginaNotificacoes }
  ]
});
