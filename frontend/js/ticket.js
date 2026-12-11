/* =====================================================================
   InfraTicket 2.0 — ticket.js
   Componentes do ticket compartilhados pelas três áreas (lista, SLA,
   conversa, anexos, histórico, triagem) e a tela de detalhe da EQUIPE
   (técnico e gestor). O que cada perfil pode fazer vem do servidor em
   "permissoes" — e o servidor confere de novo a cada ação.
   ===================================================================== */

const Ticket = (function () {
  const FINALIZADOS = ["Resolvido", "Encerrado"];

  /* ---------- Lista ---------- */
  function tabela(lista, { solicitante = true, departamento = false, responsavel = true, sla = true } = {}) {
    return `<div class="tabela-wrap tabela-cards"><table class="tabela">
      <thead><tr><th>Nº</th>${solicitante ? "<th>Solicitante</th>" : ""}<th>Título</th><th>Categoria</th>
        ${departamento ? "<th>Departamento</th>" : ""}<th>Prioridade</th><th>Abertura</th><th>Status</th>
        ${sla ? "<th>SLA</th>" : ""}${responsavel ? "<th>Responsável</th>" : ""}</tr></thead>
      <tbody>${lista.map(t => {
        const fin = FINALIZADOS.includes(t.status);
        return `<tr class="clicavel ${fin ? "finalizado" : "p-" + UI.slug(t.prioridade)}" data-id="${t.id}" tabindex="0">
          <td data-rotulo="Nº"><span class="codigo">${t.codigo}</span></td>
          ${solicitante ? `<td data-rotulo="Solicitante">${UI.esc(t.solicitante)}</td>` : ""}
          <td class="titulo-celula"><span>${UI.esc(t.titulo)}</span></td>
          <td data-rotulo="Categoria">${UI.esc(t.categoria)}</td>
          ${departamento ? `<td data-rotulo="Departamento">${UI.esc(t.departamento)}</td>` : ""}
          <td data-rotulo="Prioridade">${UI.crit(t.prioridade)}</td>
          <td data-rotulo="Abertura"><span>${UI.data(t.criado_em)}<span class="sub">${UI.relativo(t.criado_em)}</span></span></td>
          <td data-rotulo="Status">${UI.status(t.status)}</td>
          ${sla ? `<td data-rotulo="SLA">${fin ? UI.sla(t.sla.resolucao.situacao) : UI.sla(t.sla.pior)}</td>` : ""}
          ${responsavel ? `<td data-rotulo="Responsável">${t.responsavel ? UI.esc(t.responsavel) : '<span class="muted">—</span>'}</td>` : ""}
        </tr>`; }).join("")}</tbody></table></div>`;
  }

  /* Clique ou Enter numa linha abre o ticket */
  function ligarTabela(container, rota) {
    container.addEventListener("click", e => { const tr = e.target.closest("tr[data-id]"); if (tr) location.hash = rota(tr.dataset.id); });
    container.addEventListener("keydown", e => {
      const tr = e.target.closest("tr[data-id]");
      if (tr && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); location.hash = rota(tr.dataset.id); }
    });
  }

  /* ---------- SLA ---------- */
  function painelSla(sla) {
    const linha = (nome, s) => {
      if (s.situacao === "nao_aplica") return "";
      const prazo = s.prazo ? `Prazo: ${UI.data(s.prazo)}` : s.situacao === "pausado" ? "Pausado enquanto aguarda o solicitante" : "";
      const restante = s.restante_min != null ? (s.restante_min >= 0 ? `restam ${UI.minutos(s.restante_min)} úteis` : `atrasado ${UI.minutos(-s.restante_min)}`) : "";
      const pct = s.percentual != null ? Math.min(100, s.percentual) : null;
      return `<div class="sla-linha"><div class="topo"><span>${nome}</span>${UI.sla(s.situacao)}</div>
        ${pct != null ? `<div class="barra-progresso ${s.situacao}" role="progressbar" aria-valuenow="${pct}" aria-valuemin="0" aria-valuemax="100" aria-label="${nome}: ${pct}% do prazo consumido"><span style="width:${pct}%"></span></div>` : ""}
        <small>${UI.esc([prazo, restante].filter(Boolean).join(" · "))}</small></div>`;
    };
    return `<div class="sla-linhas">${linha("Primeiro atendimento", sla.primeiro)}${linha("Resolução", sla.resolucao)}${linha("Atualização", sla.atualizacao)}</div>`;
  }

  /* ---------- Conversa ---------- */
  function conversa(d, usuario) {
    if (!d.comentarios.length) return `<p class="muted small">Nenhuma mensagem ainda.</p>`;
    return `<div class="conversa">${d.comentarios.map(c => `
      <div class="msg ${c.interno ? "interna" : ""} ${c.autor === usuario.nome ? "minha" : ""}">
        <div class="autor"><strong>${UI.esc(c.autor)}</strong><span>${c.perfil === "colaborador" ? "Solicitante" : "Equipe técnica"}</span>
          ${c.interno ? `<span class="tag">Nota interna</span>` : ""}<span>${UI.data(c.criado_em)}</span></div>
        <p>${UI.esc(c.texto)}</p></div>`).join("")}</div>`;
  }

  function compositor({ interno = false, placeholder = "Escreva uma mensagem..." } = {}) {
    return `<form class="compositor" novalidate>
      <label class="sr-only" for="txtMsg">Mensagem</label>
      <textarea id="txtMsg" name="texto" maxlength="5000" placeholder="${UI.esc(placeholder)}"></textarea>
      <div class="arquivos-escolhidos"></div>
      <div class="compositor-rodape">
        <div style="display:flex;gap:12px;align-items:center;flex-wrap:wrap">
          <label class="btn btn-ghost btn-sm">${UI.icone("clip")} Anexar<input type="file" multiple class="sr-only" accept="${UI.EXTENSOES.join(",")}"></label>
          ${interno ? `<label class="check"><input type="checkbox" name="interno"> Nota interna (não visível ao solicitante)</label>` : ""}
        </div>
        <button type="submit" class="btn btn-primary btn-sm">${UI.icone("send")} Enviar</button>
      </div></form>`;
  }

  /** Liga o formulário de mensagem: envia texto e/ou anexos. */
  function ligarCompositor(raiz, ticketId, aoConcluir) {
    const form = raiz.querySelector(".compositor");
    if (!form) return;
    let arquivos = [];
    const lista = form.querySelector(".arquivos-escolhidos");
    const desenhar = () => {
      lista.innerHTML = arquivos.map((a, i) => `<span class="tag">${UI.icone("file")} ${UI.esc(a.name)} (${UI.tamanho(a.size)})
        <button type="button" data-i="${i}" aria-label="Remover ${UI.esc(a.name)}">${UI.icone("x")}</button></span>`).join("");
    };
    form.querySelector('input[type="file"]').addEventListener("change", e => {
      for (const a of e.target.files) {
        const erro = UI.validarArquivo(a);
        if (erro) UI.toast(erro, "erro"); else arquivos.push(a);
      }
      e.target.value = "";
      desenhar();
    });
    lista.addEventListener("click", e => { const b = e.target.closest("button[data-i]"); if (b) { arquivos.splice(+b.dataset.i, 1); desenhar(); } });
    form.addEventListener("submit", async e => {
      e.preventDefault();
      const texto = form.texto.value.trim();
      const interno = form.interno ? form.interno.checked : false;
      if (!texto && !arquivos.length) { UI.toast("Escreva uma mensagem ou anexe um arquivo.", "erro"); return; }
      const botao = form.querySelector('button[type="submit"]');
      botao.disabled = true;
      try {
        if (texto) await API.post(`/api/tickets/${ticketId}/comentarios`, { texto, interno });
        await enviarArquivos(ticketId, arquivos, interno);
        UI.toast(arquivos.length && !texto ? "Arquivo(s) anexado(s)." : "Mensagem enviada.");
        aoConcluir();
      } catch (err) {
        UI.toast(err.message, "erro");
        botao.disabled = false;
      }
    });
  }

  async function enviarArquivos(ticketId, arquivos, interno = false) {
    for (const a of arquivos) {
      const fd = new FormData();
      fd.append("arquivo", a);
      fd.append("interno", interno ? "true" : "false");
      await API.post(`/api/tickets/${ticketId}/anexos`, fd);
    }
  }

  /* ---------- Anexos ---------- */
  function anexos(lista) {
    if (!lista.length) return `<p class="muted small">Nenhum anexo.</p>`;
    return `<div class="lista-anexos">${lista.map(a => `
      <a class="anexo-item" href="/api/anexos/${a.id}" download="${UI.esc(a.nome)}" rel="noopener">
        ${a.imagem ? `<img src="/api/anexos/${a.id}?inline=true" alt="" loading="lazy">` : UI.icone("file")}
        <span class="nome">${UI.esc(a.nome)}<br><small>${UI.tamanho(a.tamanho)} · ${UI.esc(a.enviado_por)} · ${UI.data(a.criado_em)}</small></span>
        ${a.interno ? '<span class="tag">Interno</span>' : ""}${UI.icone("download")}</a>`).join("")}</div>`;
  }

  /* ---------- Histórico (antes → depois) ---------- */
  function historico(lista) {
    const mud = (rot, par) => par && (par[0] || par[1]) && par[0] !== par[1]
      ? `<span class="mudanca">${rot}: <b>${UI.esc(par[0] || "—")}</b> → <b>${UI.esc(par[1] || "—")}</b></span>` : "";
    return `<ol class="timeline">${lista.slice().reverse().map(h => `
      <li class="${h.usuario === "Sistema" ? "tl-sistema" : "tl-admin"}"><div class="tl-ponto"></div><div class="tl-corpo">
        <div class="tl-topo"><strong>${UI.esc(h.acao)}</strong><time>${UI.data(h.criado_em)}</time></div>
        <div class="tl-autor">${UI.esc(h.usuario)}</div>
        ${mud("Status", h.status)} ${mud("Departamento", h.departamento)} ${mud("Responsável", h.responsavel)}
        ${h.detalhe ? `<p>${UI.esc(h.detalhe)}</p>` : ""}</div></li>`).join("")}</ol>`;
  }

  /* ---------- Triagem automática ---------- */
  function triagem(tr) {
    if (!tr || !tr.categoria) return `<p class="muted small">Sem dados de triagem.</p>`;
    const max = Math.max(1, ...(tr.ranking || []).map(r => r.pontos));
    return `<div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:10px">
        <strong>${UI.esc(tr.categoria)}</strong> → ${UI.dep(tr.departamento)}
        <span class="confianca ${tr.confianca}">Confiança ${tr.confianca === "media" ? "média" : tr.confianca}</span>
        <span class="muted small">motor: ${UI.esc(tr.motor)}</span></div>
      <ul class="justificativa">${tr.justificativa.map(j => `<li>${UI.esc(j)}</li>`).join("")}</ul>
      ${(tr.ranking || []).length > 1 ? `<div class="ranking"><span class="rotulo small muted">Pontuação das categorias</span>
        ${tr.ranking.map(r => `<div><span>${UI.esc(r.categoria)} <span class="muted small">(${UI.esc(r.departamento)})</span></span><b>${r.pontos}</b>
          <div class="barra-progresso" style="grid-column:1/-1"><span style="width:${(r.pontos / max) * 100}%"></span></div></div>`).join("")}</div>` : ""}`;
  }

  function procedimentos(lista) {
    if (!lista || !lista.length) return "";
    return `<ol class="procedimentos">${lista.map(p => `<li>${UI.esc(p)}</li>`).join("")}</ol>`;
  }

  /* ================================================================
     Detalhe para a EQUIPE (técnico / gestor)
     ================================================================ */
  async function renderEquipe(el, id, usuario, { voltar, rotaVoltar }) {
    const d = await API.get(`/api/tickets/${id}`);
    const p = d.permissoes;
    const recarregar = async () => { await renderEquipe(el, id, usuario, { voltar, rotaVoltar }); UI.aplicarIcones(el); };
    Layout.definirTitulo(`${d.codigo} · ${d.titulo}`);

    const acoes = [];
    if (p.assumir) acoes.push(`<button class="btn btn-primary" data-acao="assumir">${UI.icone("hand")} ${d.responsavel ? "Assumir (transferir para mim)" : "Assumir ticket"}</button>`);
    if (p.resolver) acoes.push(`<button class="btn btn-success" data-acao="resolver">${UI.icone("checkCircle")} Resolver</button>`);
    if (p.alterar_status) acoes.push(`<button class="btn btn-ghost" data-acao="status">${UI.icone("refresh")} Alterar status</button>`);
    if (p.gerenciar) acoes.push(`<div class="menu-mais"><button class="btn btn-ghost" data-acao="mais" aria-haspopup="true">${UI.icone("dots")} Mais ações</button></div>`);
    const dica = p.gerenciar && !p.resolver && d.status !== "Resolvido"
      ? `<p class="dica small muted" style="margin-top:8px">${UI.icone("info")} É preciso assumir o ticket antes de alterar o status ou resolvê-lo.</p>` : "";

    el.innerHTML = `
      <a class="link-voltar" href="#${rotaVoltar}">${UI.icone("chevron")} ${UI.esc(voltar)}</a>
      <div class="ticket-topo">
        <div><span class="codigo">${d.codigo}</span><h2>${UI.esc(d.titulo)}</h2>
          <div class="ticket-badges">${UI.status(d.status)} <span class="prioridade-tag">Prioridade</span> ${UI.crit(d.prioridade)}
            ${UI.dep(d.departamento)} ${UI.sla(FINALIZADOS.includes(d.status) ? d.sla.resolucao.situacao : d.sla.pior)}</div></div>
        <div><div class="barra-acoes">${acoes.join("")}</div>${dica}</div>
      </div>
      <div class="grade-lateral">
        <div class="pilha">
          ${d.solucao ? `<div class="solucao"><h4>${UI.icone("checkCircle")} Solução aplicada</h4><p>${UI.esc(d.solucao)}</p>
            <p class="small muted" style="margin-top:6px">${UI.data(d.resolvido_em)}</p></div>` : ""}
          ${d.avaliacao ? `<div class="card"><h3 class="titulo-card">${UI.icone("star")} Avaliação do solicitante: ${d.avaliacao.nota}/5</h3>
            ${d.avaliacao.comentario ? `<p class="texto-ticket">${UI.esc(d.avaliacao.comentario)}</p>` : ""}</div>` : ""}
          <section class="card"><h3 class="titulo-card">${UI.icone("info")} Descrição</h3>
            <p class="sub-card">${d.tipo_problema === "solicitacao" ? "Solicitação de serviço" : "Incidente"} · aberto em ${UI.data(d.criado_em)}</p>
            <p class="texto-ticket">${UI.esc(d.descricao)}</p></section>
          <section class="card"><h3 class="titulo-card">${UI.icone("message")} Conversa com o solicitante</h3>
            <p class="sub-card">Mensagens normais são vistas pelo solicitante; notas internas, apenas pela equipe.</p>
            ${conversa(d, usuario)}
            ${p.comentar ? compositor({ interno: true, placeholder: "Responder ao solicitante ou registrar uma nota..." }) : ""}</section>
          <section class="card"><h3 class="titulo-card">${UI.icone("history")} Histórico e auditoria</h3>${historico(d.historico)}</section>
        </div>
        <div class="pilha">
          <section class="card"><h3 class="titulo-card">${UI.icone("timer")} SLA</h3><p class="sub-card">Prazos em horas úteis.</p>${painelSla(d.sla)}</section>
          <section class="card"><h3 class="titulo-card">${UI.icone("user")} Dados do chamado</h3>
            <dl class="info-lista">
              <div><dt>Solicitante</dt><dd>${UI.esc(d.solicitante)}</dd></div>
              <div><dt>E-mail</dt><dd>${UI.esc(d.solicitante_email || "—")}</dd></div>
              <div><dt>Responsável</dt><dd>${UI.esc(d.responsavel || "—")}</dd></div>
              <div><dt>Categoria</dt><dd>${UI.esc(d.categoria)}</dd></div>
              <div><dt>Categoria escolhida pelo usuário</dt><dd>${UI.esc(d.categoria_informada || "Automática")}</dd></div>
              <div><dt>Criticidade informada</dt><dd>${UI.crit(d.criticidade_informada)}</dd></div>
              <div><dt>Criticidade sugerida</dt><dd>${UI.crit(d.criticidade_sugerida)}</dd></div>
              <div><dt>Criticidade atual</dt><dd>${UI.crit(d.criticidade)}</dd></div>
            </dl></section>
          <section class="card"><h3 class="titulo-card">${UI.icone("sparkle")} Triagem automática</h3>
            <p class="sub-card">Por que o ticket veio para este departamento.</p>${triagem(d.triagem)}
            ${d.procedimentos.length ? `<h4 class="small muted" style="margin:14px 0 6px">Procedimentos iniciais sugeridos</h4>${procedimentos(d.procedimentos)}` : ""}</section>
          <section class="card"><h3 class="titulo-card">${UI.icone("clip")} Anexos</h3>${anexos(d.anexos)}</section>
        </div>
      </div>`;

    ligarCompositor(el, id, recarregar);
    const executar = async (promessa, msg) => {
      try { const r = await promessa; UI.toast(r && r.mensagem ? r.mensagem : msg); Layout.atualizarNotificacoes(false);
        if (r && r.saiu_da_fila !== undefined || (r && r.ok && r.mensagem)) { location.hash = "#" + rotaVoltar; return; }
        await recarregar();
      } catch (e) { throw e; } // o modal (ou quem chamou) mostra o erro
    };

    el.querySelector(".barra-acoes").addEventListener("click", async e => {
      const b = e.target.closest("[data-acao]"); if (!b) return;
      const acao = b.dataset.acao;
      if (acao === "assumir") {
        if (d.responsavel && !(await UI.confirmar("Assumir este ticket?", `Ele está com ${d.responsavel}. A responsabilidade será transferida para você.`, "Assumir"))) return;
        executar(API.post(`/api/tickets/${id}/assumir`), "Você assumiu o ticket.").catch(err => UI.toast(err.message, "erro"));
      }
      if (acao === "resolver") modalResolver(id, executar);
      if (acao === "status") modalStatus(d, executar);
      if (acao === "mais") menuMais(b, d, executar);
    });
  }

  function modalResolver(id, executar) {
    UI.formularioModal({
      titulo: "Resolver ticket", subtitulo: "A solução fica visível para o solicitante, que poderá confirmar e avaliar o atendimento.",
      textoBotao: "Registrar solução",
      campos: `<div class="campo"><label for="mSol">Solução aplicada <span class="obrigatorio">*</span></label>
        <textarea id="mSol" name="solucao" minlength="10" maxlength="5000" required placeholder="O que foi feito para resolver o problema?"></textarea></div>`,
      enviar: d => executar(API.post(`/api/tickets/${id}/resolver`, { solucao: d.solucao }), "Ticket resolvido.")
    });
  }

  function modalStatus(t, executar) {
    let lista = ["Em atendimento", "Aguardando informações", "Aberto"].filter(s => s !== t.status);
    if (t.status === "Resolvido") lista = ["Encerrado", "Em atendimento"];
    const rotulo = s => s === "Aberto" ? "Aberto (devolver para a fila)" : s === "Em atendimento" && t.status === "Resolvido" ? "Em atendimento (reabrir)" : s;
    UI.formularioModal({
      titulo: "Alterar status", subtitulo: `Status atual: ${t.status}. Para concluir o atendimento, use "Resolver".`,
      campos: `<div class="campo"><label for="mSt">Novo status</label><select id="mSt" name="status">${UI.opcoes(lista.map(s => [s, rotulo(s)]))}</select></div>
        <div class="campo"><label for="mCom">Comentário</label><textarea id="mCom" name="comentario" maxlength="2000"
          placeholder="Obrigatório para 'Aguardando informações': diga o que o solicitante deve enviar."></textarea></div>`,
      enviar: d => executar(API.post(`/api/tickets/${t.id}/status`, { status: d.status, comentario: d.comentario || null }), `Status alterado para "${d.status}".`)
    });
  }

  function menuMais(botao, t, executar) {
    const caixa = botao.parentElement;
    const existente = caixa.querySelector(".popover");
    if (existente) { existente.remove(); return; }
    const p = document.createElement("div");
    p.className = "popover menu-usuario";
    p.innerHTML = `<button data-m="atribuir">${UI.icone("users")} Alterar responsável</button>
      <button data-m="criticidade">${UI.icone("alert")} Atualizar criticidade</button>
      <button data-m="classificacao">${UI.icone("tag")} Corrigir classificação</button>
      <button data-m="departamento">${UI.icone("swap")} Transferir departamento</button>`;
    caixa.appendChild(p);
    const fechar = ev => { if (!caixa.contains(ev.target)) { p.remove(); document.removeEventListener("click", fechar); } };
    setTimeout(() => document.addEventListener("click", fechar));
    p.addEventListener("click", async e => {
      const b = e.target.closest("[data-m]"); if (!b) return;
      p.remove();
      const m = b.dataset.m;
      if (m === "atribuir") {
        const tecs = (await API.get("/api/tecnicos")).filter(x => x.id !== t.responsavel_id);
        if (!tecs.length) { UI.toast("Não há outro técnico ativo neste departamento.", "info"); return; }
        UI.formularioModal({ titulo: "Alterar responsável", subtitulo: "O técnico escolhido será notificado.",
          campos: `<div class="campo"><label for="mResp">Técnico</label><select id="mResp" name="resp">${UI.opcoes(tecs.map(x => [x.id, x.nome]))}</select></div>`,
          enviar: d => executar(API.post(`/api/tickets/${t.id}/atribuir`, { responsavel_id: +d.resp }), "Responsável alterado.") });
      }
      if (m === "criticidade") {
        UI.formularioModal({ titulo: "Atualizar criticidade", subtitulo: "A prioridade e os prazos de SLA serão recalculados.",
          campos: `<div class="campo"><label for="mCrit">Nova criticidade</label><select id="mCrit" name="crit">${UI.opcoes(["Baixa", "Média", "Alta", "Crítica"], t.criticidade)}</select></div>
            <div class="campo"><label for="mMot">Motivo <span class="obrigatorio">*</span></label><textarea id="mMot" name="motivo" minlength="5" maxlength="500" required></textarea></div>`,
          enviar: d => executar(API.post(`/api/tickets/${t.id}/criticidade`, { criticidade: d.crit, motivo: d.motivo }), "Criticidade atualizada.") });
      }
      if (m === "classificacao") {
        const cats = await API.get("/api/categorias");
        UI.formularioModal({ titulo: "Corrigir classificação",
          subtitulo: "Se a nova categoria pertencer a outro departamento, o ticket será encaminhado para ele. A correção é registrada para melhorar a triagem.",
          campos: `<div class="campo"><label for="mCat">Categoria correta</label><select id="mCat" name="cat">${UI.opcoes(cats.map(c => [c.id, `${c.nome} → ${c.departamento}`]), t.categoria_id)}</select></div>
            <div class="campo"><label for="mMot2">Motivo <span class="obrigatorio">*</span></label><textarea id="mMot2" name="motivo" minlength="5" maxlength="500" required></textarea></div>`,
          enviar: d => executar(API.post(`/api/tickets/${t.id}/classificacao`, { categoria_id: +d.cat, motivo: d.motivo }), "Classificação corrigida.") });
      }
      if (m === "departamento") {
        const deps = (await API.get("/api/departamentos")).filter(x => x.id !== t.departamento_id);
        UI.formularioModal({ titulo: "Transferir departamento", subtitulo: "O ticket volta para a fila do novo departamento, sem responsável.",
          campos: `<div class="campo"><label for="mDep">Novo departamento</label><select id="mDep" name="dep">${UI.opcoes(deps.map(x => [x.id, x.nome]))}</select></div>
            <div class="campo"><label for="mMot3">Motivo <span class="obrigatorio">*</span></label><textarea id="mMot3" name="motivo" minlength="5" maxlength="500" required></textarea></div>`,
          enviar: d => executar(API.post(`/api/tickets/${t.id}/departamento`, { departamento_id: +d.dep, motivo: d.motivo }), "Ticket transferido.") });
      }
    });
  }

  return { tabela, ligarTabela, painelSla, conversa, compositor, ligarCompositor, enviarArquivos, anexos, historico, triagem,
    procedimentos, renderEquipe, FINALIZADOS };
})();
