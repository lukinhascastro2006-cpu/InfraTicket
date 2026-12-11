/* =====================================================================
   InfraTicket 2.0 — usuario.js (Área do Colaborador)
   Abrir tickets, acompanhar os PRÓPRIOS chamados, conversar com a
   equipe, anexar arquivos e avaliar o atendimento.
   ===================================================================== */

const CRITICIDADES = [
  ["Baixa", "Problema simples, sem impacto significativo no trabalho."],
  ["Média", "Problema que dificulta algumas atividades."],
  ["Alta", "Problema que impede uma atividade importante."],
  ["Crítica", "Paralisação ou impacto operacional grave."]
];
const rotaTicket = id => `#/chamado/${id}`;

/* ======================= ABRIR CHAMADO ======================= */
async function paginaNovo(el, _, usuario) {
  const categorias = await API.get("/api/categorias");
  el.innerHTML = `
    <div class="pagina-topo"><div><h2>Abrir chamado</h2>
      <p>Descreva o problema. O InfraTicket classifica o chamado e envia para a equipe responsável.</p></div></div>
    <div class="grade-lateral">
      <form class="card" id="formTicket" novalidate>
        <div class="linha-2">
          <div class="campo"><label for="fNome">Solicitante</label><input type="text" id="fNome" value="${UI.esc(usuario.nome)}" readonly></div>
          <div class="campo"><label for="fEmail">E-mail</label><input type="email" id="fEmail" value="${UI.esc(usuario.email)}" readonly></div>
        </div>
        <fieldset class="campo"><legend class="rotulo">Tipo</legend>
          <div class="tipos">
            <label class="tipo-opcao"><input type="radio" name="tipo" value="incidente" checked><span><strong>Algo não funciona</strong>Incidente, falha ou defeito</span></label>
            <label class="tipo-opcao"><input type="radio" name="tipo" value="solicitacao"><span><strong>Preciso de algo</strong>Instalação, acesso ou serviço</span></label>
          </div></fieldset>
        <div class="campo"><label for="fTitulo">Título <span class="obrigatorio">*</span></label>
          <input type="text" id="fTitulo" maxlength="120" required aria-describedby="eTitulo" placeholder="Ex.: Notebook desligando sozinho">
          <p class="erro-campo hidden" id="eTitulo"></p></div>
        <div class="campo"><label for="fDesc">Descrição detalhada <span class="obrigatorio">*</span></label>
          <textarea id="fDesc" rows="6" maxlength="5000" required aria-describedby="eDesc aDesc"
            placeholder="O que aconteceu? Desde quando? Qual equipamento ou sistema? Quantas pessoas são afetadas?"></textarea>
          <div class="ajuda" id="aDesc"><span id="contDesc">0</span>/5000 · Não informe senhas nem dados pessoais sensíveis.</div>
          <p class="erro-campo hidden" id="eDesc"></p></div>
        <div class="campo"><label for="fCat">Categoria</label>
          <select id="fCat">${UI.opcoes(categorias.map(c => [c.id, c.nome]), "", "Não sei — identificar automaticamente (recomendado)")}</select></div>
        <fieldset class="campo"><legend class="rotulo">Criticidade <span class="obrigatorio">*</span></legend>
          <div class="opcoes-crit" id="opcoesCrit">${CRITICIDADES.map(([id, desc]) => `
            <label class="crit-opcao c-${UI.slug(id)}" data-nivel="${id}"><input type="radio" name="crit" value="${id}">
              <span class="caixa"><strong>${id}</strong><small>${desc}</small></span></label>`).join("")}</div>
          <p class="erro-campo hidden" id="eCrit"></p></fieldset>
        <div class="campo"><span class="rotulo">Anexos (opcional)</span>
          <label class="zona-anexo" id="zonaAnexo">${UI.icone("upload")}
            <span><strong>Anexar prints, fotos ou documentos</strong><small>PNG, JPG, PDF, TXT, DOCX, XLSX… até 10 MB cada</small></span>
            <input type="file" id="fArquivos" multiple class="sr-only" accept="${UI.EXTENSOES.join(",")}"></label>
          <div class="arquivos-escolhidos" id="listaArquivos"></div></div>
        <div class="acoes-form">
          <button type="reset" class="btn btn-ghost">Limpar</button>
          <button type="submit" class="btn btn-primary" id="btnEnviar">${UI.icone("send")} Enviar chamado</button>
        </div>
      </form>
      <aside class="pilha lateral-fixa">
        <section class="card previa" aria-live="polite"><h3 class="titulo-card">${UI.icone("sparkle")} Prévia da triagem</h3>
          <p class="sub-card">Atualizada enquanto você digita.</p>
          <div id="previa"><p class="muted small">Digite o título e a descrição para ver para onde o chamado será enviado.</p></div>
        </section>
      </aside>
    </div>`;

  const form = el.querySelector("#formTicket");
  let arquivos = [];
  const desenharArquivos = () => {
    el.querySelector("#listaArquivos").innerHTML = arquivos.map((a, i) => `<span class="tag">${UI.icone("file")} ${UI.esc(a.name)} (${UI.tamanho(a.size)})
      <button type="button" data-i="${i}" aria-label="Remover ${UI.esc(a.name)}">${UI.icone("x")}</button></span>`).join("");
  };
  const adicionar = lista => {
    for (const a of lista) { const e = UI.validarArquivo(a); if (e) UI.toast(e, "erro"); else arquivos.push(a); }
    desenharArquivos();
  };
  el.querySelector("#fArquivos").addEventListener("change", e => { adicionar(e.target.files); e.target.value = ""; });
  el.querySelector("#listaArquivos").addEventListener("click", e => { const b = e.target.closest("[data-i]"); if (b) { arquivos.splice(+b.dataset.i, 1); desenharArquivos(); } });
  const zona = el.querySelector("#zonaAnexo");
  ["dragenter", "dragover"].forEach(ev => zona.addEventListener(ev, e => { e.preventDefault(); zona.classList.add("arrastando"); }));
  ["dragleave", "drop"].forEach(ev => zona.addEventListener(ev, e => { e.preventDefault(); zona.classList.remove("arrastando"); }));
  zona.addEventListener("drop", e => adicionar(e.dataTransfer.files));

  /* ----- Prévia da triagem (consulta o servidor, sem gravar nada) ----- */
  let espera;
  const criticidade = () => (form.querySelector('input[name="crit"]:checked') || {}).value;
  async function atualizarPrevia() {
    const titulo = form.fTitulo.value.trim(), descricao = form.fDesc.value.trim();
    el.querySelector("#contDesc").textContent = form.fDesc.value.length;
    if ((titulo + descricao).length < 6) return;
    try {
      const r = await API.post("/api/triagem/previa", { titulo, descricao, categoria_id: form.fCat.value ? +form.fCat.value : null,
        criticidade: criticidade() || "Baixa", tipo_problema: form.tipo.value });
      el.querySelectorAll(".crit-opcao").forEach(o => o.classList.toggle("sugerida", o.dataset.nivel === r.criticidade_sugerida));
      const escolhida = criticidade();
      el.querySelector("#previa").innerHTML = `<dl>
          <div><dt>Categoria</dt><dd>${UI.esc(r.categoria)}</dd></div>
          <div><dt>Departamento</dt><dd>${UI.dep(r.departamento)}</dd></div>
          <div><dt>Criticidade sugerida</dt><dd>${UI.crit(r.criticidade_sugerida)}</dd></div>
          <div><dt>Prioridade</dt><dd>${escolhida ? UI.crit(r.prioridade) : '<span class="muted small">escolha a criticidade</span>'}</dd></div>
          <div><dt>Confiança</dt><dd><span class="confianca ${r.confianca}">${r.confianca === "media" ? "média" : r.confianca}</span></dd></div></dl>
        <details><summary class="small muted">Por que este direcionamento?</summary><ul class="justificativa" style="margin-top:8px">${r.justificativa.map(j => `<li>${UI.esc(j)}</li>`).join("")}</ul></details>
        ${escolhida && escolhida !== r.criticidade_sugerida ? `<p class="aviso-sugestao">Você escolheu <b>${UI.esc(escolhida)}</b> e o sistema sugere <b>${UI.esc(r.criticidade_sugerida)}</b>.
          Sua escolha é mantida; a prioridade de atendimento considera o maior dos dois.</p>` : ""}
        ${r.procedimentos.length ? `<h4 class="small" style="margin:14px 0 6px">Enquanto isso, tente:</h4>${Ticket.procedimentos(r.procedimentos)}` : ""}`;
    } catch (e) { /* prévia é opcional */ }
  }
  const agendar = () => { clearTimeout(espera); espera = setTimeout(atualizarPrevia, 350); };
  ["input", "change"].forEach(ev => form.addEventListener(ev, e => {
    if (e.target.type !== "file") agendar();
    const campo = e.target.closest(".campo");
    if (campo) { campo.classList.remove("invalido"); campo.querySelectorAll(".erro-campo").forEach(p => p.classList.add("hidden")); }
  }));
  form.addEventListener("reset", () => { arquivos = []; setTimeout(() => { desenharArquivos(); el.querySelector("#previa").innerHTML = '<p class="muted small">Digite o título e a descrição.</p>'; }); });

  /* ----- Envio ----- */
  const marcar = (id, msg) => { const p = el.querySelector(id); p.textContent = msg; p.classList.remove("hidden"); p.closest(".campo").classList.add("invalido"); };
  form.addEventListener("submit", async e => {
    e.preventDefault();
    let ok = true;
    if (form.fTitulo.value.trim().length < 5) { marcar("#eTitulo", "Informe um título com pelo menos 5 caracteres."); ok = false; }
    if (form.fDesc.value.trim().length < 15) { marcar("#eDesc", "Descreva o problema com pelo menos 15 caracteres."); ok = false; }
    if (!criticidade()) { marcar("#eCrit", "Selecione a criticidade."); ok = false; }
    if (!ok) { el.querySelector(".invalido input, .invalido textarea, .invalido input[type=radio]").focus(); return; }
    if (criticidade() === "Crítica" && !(await UI.confirmar("Confirmar criticidade CRÍTICA?",
      "Use 'Crítica' somente quando houver paralisação ou impacto operacional grave.", "Sim, é crítico"))) return;

    const botao = el.querySelector("#btnEnviar");
    botao.disabled = true;
    try {
      const t = await API.post("/api/tickets", { titulo: form.fTitulo.value, descricao: form.fDesc.value,
        categoria_id: form.fCat.value ? +form.fCat.value : null, criticidade: criticidade(), tipo_problema: form.tipo.value });
      let falhaAnexo = null;
      try { await Ticket.enviarArquivos(t.id, arquivos); } catch (err) { falhaAnexo = err.message; }
      UI.abrirModal(`<div class="modal-form" style="text-align:center">
        <div style="width:54px;height:54px;border-radius:50%;display:grid;place-items:center;margin:0 auto 10px;background:rgba(34,197,94,.12);color:#4ade80">${UI.icone("check")}</div>
        <h3>Chamado ${UI.esc(t.codigo)} registrado</h3>
        <p class="sub-card">Encaminhado para <b>${UI.esc(t.departamento)}</b> com prioridade <b>${UI.esc(t.prioridade)}</b>.
          Primeiro atendimento previsto até ${UI.data(t.sla.primeiro.prazo)}.</p>
        ${falhaAnexo ? `<p class="aviso-sugestao">Um anexo não foi enviado: ${UI.esc(falhaAnexo)} Você pode anexá-lo na conversa do chamado.</p>` : ""}
        <div class="modal-acoes" style="justify-content:center"><button class="btn btn-primary" data-fechar id="verNovo">Acompanhar chamado</button></div></div>`)
        .el.querySelector("#verNovo").addEventListener("click", () => { location.hash = rotaTicket(t.id); });
      atualizarContador();
    } catch (err) {
      UI.toast(err.message, "erro");
    } finally { botao.disabled = false; }
  });
}

/* ======================= MEUS CHAMADOS ======================= */
let filtroStatus = "Todos";
async function paginaChamados(el) {
  el.innerHTML = `<div class="pagina-topo"><div><h2>Meus chamados</h2><p>Somente os chamados abertos por você.</p></div>
      <a class="btn btn-primary" href="#/novo">${UI.icone("plus")} Abrir chamado</a></div>
    <div class="barra-lista"><div class="chips" id="chips"></div>
      <label class="sr-only" for="busca">Buscar</label><input type="search" id="busca" placeholder="Buscar por número ou título"></div>
    <div id="lista">${UI.carregando()}</div>`;
  const todos = await API.get("/api/tickets");
  const desenhar = () => {
    const termo = el.querySelector("#busca").value.trim().toLowerCase();
    const sts = ["Todos", "Aberto", "Em atendimento", "Aguardando informações", "Resolvido", "Encerrado"];
    el.querySelector("#chips").innerHTML = sts.map(s => `<button class="chip ${filtroStatus === s ? "ativo" : ""}" data-s="${s}" aria-pressed="${filtroStatus === s}">
      ${s}<b>${s === "Todos" ? todos.length : todos.filter(t => t.status === s).length}</b></button>`).join("");
    const lista = todos.filter(t => (filtroStatus === "Todos" || t.status === filtroStatus) &&
      (!termo || t.titulo.toLowerCase().includes(termo) || t.codigo.toLowerCase().includes(termo)));
    el.querySelector("#lista").innerHTML = !todos.length
      ? UI.vazio("inbox", "Você ainda não abriu chamados", "Quando precisar da TI, use “Abrir chamado”.")
      : !lista.length ? UI.vazio("filter", "Nenhum chamado com esse filtro")
      : Ticket.tabela(lista, { solicitante: false, departamento: true, responsavel: false, sla: false });
  };
  el.querySelector("#chips").addEventListener("click", e => { const b = e.target.closest("[data-s]"); if (b) { filtroStatus = b.dataset.s; desenhar(); } });
  el.querySelector("#busca").addEventListener("input", desenhar);
  Ticket.ligarTabela(el.querySelector("#lista"), rotaTicket);
  desenhar();
}

/* ======================= DETALHE ======================= */
async function paginaDetalhe(el, { id }, usuario) {
  const d = await API.get(`/api/tickets/${id}`);
  const p = d.permissoes;
  const recarregar = async () => { await paginaDetalhe(el, { id }, usuario); UI.aplicarIcones(el); };
  Layout.definirTitulo(`${d.codigo} · ${d.titulo}`);

  let destaque = "";
  if (d.status === "Aguardando informações") {
    destaque = `<div class="destaque destaque-aguardando"><h3>${UI.icone("message")} A equipe precisa de informações</h3>
      <p class="small">Leia a última mensagem da equipe e responda na conversa abaixo. O atendimento continua assim que você responder.</p></div>`;
  }
  if (d.status === "Resolvido") {
    destaque = `<div class="destaque destaque-resolvido"><h3>${UI.icone("checkCircle")} Seu chamado foi resolvido</h3>
      <p class="texto-ticket">${UI.esc(d.solucao || "")}</p>
      <div class="barra-acoes"><button class="btn btn-success" id="btnConfirmar">${UI.icone("check")} Confirmar solução e avaliar</button>
        <button class="btn btn-ghost" id="btnPersiste">${UI.icone("alert")} O problema continua</button></div></div>`;
  } else if (p.avaliar) {
    destaque = `<div class="destaque destaque-resolvido"><h3>${UI.icone("star")} Como foi o atendimento?</h3>
      <p class="small">Este chamado foi encerrado. Sua avaliação ajuda a equipe a melhorar.</p>
      <div class="barra-acoes"><button class="btn btn-success" id="btnConfirmar">${UI.icone("star")} Avaliar atendimento</button></div></div>`;
  } else if (d.status === "Encerrado" && d.solucao) {
    destaque = `<div class="solucao"><h4>${UI.icone("checkCircle")} Solução registrada</h4><p>${UI.esc(d.solucao)}</p>
      ${d.avaliacao ? `<p class="small muted" style="margin-top:6px">Sua avaliação: ${d.avaliacao.nota}/5</p>` : ""}</div>`;
  }

  el.innerHTML = `
    <a class="link-voltar" href="#/chamados">${UI.icone("chevron")} Meus chamados</a>
    <div class="ticket-topo"><div><span class="codigo">${d.codigo}</span><h2>${UI.esc(d.titulo)}</h2>
      <div class="ticket-badges">${UI.status(d.status)} ${UI.crit(d.criticidade_informada)} ${UI.dep(d.departamento)}</div></div></div>
    <div class="grade-lateral">
      <div class="pilha">
        ${destaque}
        <section class="card"><h3 class="titulo-card">${UI.icone("message")} Conversa com a equipe</h3>
          <p class="sub-card">Responda dúvidas da equipe e envie arquivos por aqui.</p>
          ${Ticket.conversa(d, usuario)}
          ${p.comentar ? Ticket.compositor({ placeholder: "Escreva para a equipe técnica..." }) : `<p class="muted small">Chamado encerrado: a conversa está fechada.</p>`}</section>
        <section class="card"><h3 class="titulo-card">${UI.icone("info")} Descrição</h3><p class="texto-ticket">${UI.esc(d.descricao)}</p></section>
        <section class="card"><h3 class="titulo-card">${UI.icone("history")} Acompanhamento</h3>${Ticket.historico(d.historico)}</section>
      </div>
      <div class="pilha">
        <section class="card"><h3 class="titulo-card">${UI.icone("ticket")} Resumo</h3>
          <dl class="info-lista">
            <div><dt>Abertura</dt><dd>${UI.data(d.criado_em)}</dd></div>
            <div><dt>Categoria</dt><dd>${UI.esc(d.categoria)}</dd></div>
            <div><dt>Departamento</dt><dd>${UI.esc(d.departamento)}</dd></div>
            <div><dt>Responsável</dt><dd>${UI.esc(d.responsavel || "Aguardando atribuição")}</dd></div>
            <div><dt>Sua criticidade</dt><dd>${UI.crit(d.criticidade_informada)}</dd></div>
            <div><dt>Prioridade de atendimento</dt><dd>${UI.crit(d.prioridade)}</dd></div>
          </dl></section>
        <section class="card"><h3 class="titulo-card">${UI.icone("timer")} Prazos</h3><p class="sub-card">Contados em horário de atendimento.</p>${Ticket.painelSla(d.sla)}</section>
        ${d.procedimentos.length && !Ticket.FINALIZADOS.includes(d.status) ? `<section class="card"><h3 class="titulo-card">${UI.icone("sparkle")} Enquanto isso, tente</h3>${Ticket.procedimentos(d.procedimentos)}</section>` : ""}
        <section class="card"><h3 class="titulo-card">${UI.icone("clip")} Anexos</h3>${Ticket.anexos(d.anexos)}</section>
      </div>
    </div>`;

  Ticket.ligarCompositor(el, id, recarregar);
  const confirmar = el.querySelector("#btnConfirmar");
  if (confirmar) confirmar.addEventListener("click", () => modalAvaliacao(d, recarregar));
  const persiste = el.querySelector("#btnPersiste");
  if (persiste) persiste.addEventListener("click", () => UI.formularioModal({
    titulo: "O problema continua", subtitulo: "O chamado volta para a equipe com a sua explicação.", textoBotao: "Reabrir chamado",
    campos: `<div class="campo"><label for="mPers">O que ainda não está funcionando? <span class="obrigatorio">*</span></label>
      <textarea id="mPers" name="comentario" minlength="3" maxlength="1000" required></textarea></div>`,
    enviar: async v => { await API.post(`/api/tickets/${id}/avaliacao`, { confirmar: false, comentario: v.comentario }); UI.toast("Chamado reaberto."); recarregar(); }
  }));
}

function modalAvaliacao(d, recarregar) {
  const m = UI.formularioModal({
    titulo: d.status === "Resolvido" ? "Confirmar solução e avaliar" : "Avaliar atendimento",
    subtitulo: d.status === "Resolvido" ? "Ao confirmar, o chamado será encerrado." : "",
    textoBotao: "Enviar avaliação",
    campos: `<fieldset class="campo"><legend class="rotulo">Nota <span class="obrigatorio">*</span></legend>
        <div class="estrelas" role="radiogroup" aria-label="Nota de 1 a 5">${[1, 2, 3, 4, 5].map(n =>
          `<button type="button" role="radio" aria-checked="false" aria-label="${n} de 5" data-n="${n}">${UI.icone("star")}</button>`).join("")}</div>
        <input type="hidden" name="nota"></fieldset>
      <div class="campo"><label for="mAvComent">Comentário (opcional)</label><textarea id="mAvComent" name="comentario" maxlength="1000"></textarea></div>`,
    enviar: async v => {
      if (!v.nota) throw new Error("Escolha uma nota de 1 a 5.");
      await API.post(`/api/tickets/${d.id}/avaliacao`, { confirmar: true, nota: +v.nota, comentario: v.comentario || null });
      UI.toast("Obrigado pela avaliação!");
      recarregar();
    }
  });
  const estrelas = m.el.querySelector(".estrelas");
  estrelas.addEventListener("click", e => {
    const b = e.target.closest("[data-n]"); if (!b) return;
    m.el.querySelector('input[name="nota"]').value = b.dataset.n;
    estrelas.querySelectorAll("button").forEach(x => { const on = +x.dataset.n <= +b.dataset.n; x.classList.toggle("on", on); x.setAttribute("aria-checked", x === b); });
  });
}

async function atualizarContador() {
  try {
    const lista = await API.get("/api/tickets");
    const aguardando = lista.filter(t => t.status === "Aguardando informações" || t.status === "Resolvido").length;
    Layout.contador("meus", aguardando, aguardando > 0);
  } catch (e) { /* ignorado */ }
}

/* ======================= INICIALIZAÇÃO ======================= */
Layout.iniciar({
  perfil: "colaborador", area: "Área do Colaborador", inicial: "/novo", rotaTicket,
  menu: [{ grupo: "Chamados", itens: [
    { rota: "/novo", rotulo: "Abrir chamado", icone: "plus" },
    { rota: "/chamados", rotulo: "Meus chamados", icone: "list", contador: "meus" },
    { rota: "/notificacoes", rotulo: "Notificações", icone: "bell" }] }],
  rotas: [
    { padrao: "/novo", titulo: "Abrir chamado", render: paginaNovo },
    { padrao: "/chamados", titulo: "Meus chamados", render: paginaChamados },
    { padrao: "/chamado/:id", titulo: "Chamado", menu: "/chamados", render: paginaDetalhe },
    { padrao: "/notificacoes", titulo: "Notificações", render: Layout.paginaNotificacoes }
  ],
  aoNotificar: () => {
    atualizarContador();
    // Atualiza o chamado aberto, a não ser que o usuário esteja escrevendo
    const texto = document.getElementById("txtMsg");
    if (location.hash.startsWith("#/chamado/") && !(texto && texto.value.trim()) && !document.querySelector(".modal-fundo"))
      window.dispatchEvent(new HashChangeEvent("hashchange"));
  }
}).then(u => { if (u) atualizarContador(); });
