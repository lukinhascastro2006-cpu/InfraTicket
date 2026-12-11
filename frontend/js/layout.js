/* =====================================================================
   InfraTicket 2.0 — layout.js
   Estrutura comum das três áreas: menu lateral, barra superior,
   notificações, menu do usuário e navegação entre páginas (#/rota).
   ===================================================================== */

const Layout = (function () {
  const AREAS = { colaborador: "/usuario/usuario.html", tecnico: "/administrador/admin.html", gestor: "/gestor/gestor.html" };
  const NOMES_PERFIL = { colaborador: "Colaborador", tecnico: "Técnico", gestor: "Gestor" };
  let cfg, usuario, ultimoIdNotificacao = null, timerNotificacoes = null;

  /* ---------- Inicialização ---------- */
  async function iniciar(opcoes) {
    cfg = opcoes;
    try {
      usuario = await API.get("/api/auth/eu");
    } catch (e) {
      if (e.status !== 401) document.body.innerHTML = `<div class="conteudo">${UI.vazio("alert", "Não foi possível abrir o sistema", e.message)}</div>`;
      return null;
    }
    if (usuario.trocar_senha) { location.href = "/login/login.html?trocar=1"; return null; }
    if (usuario.perfil !== cfg.perfil) { location.href = AREAS[usuario.perfil]; return null; }

    montarEstrutura();
    window.addEventListener("hashchange", navegar);
    await navegar();
    atualizarNotificacoes(true);
    timerNotificacoes = setInterval(() => atualizarNotificacoes(false), 20000);
    document.body.classList.remove("carregando");
    return usuario;
  }

  function montarEstrutura() {
    const iniciais = usuario.nome.split(" ").map(p => p[0]).slice(0, 2).join("");
    const subtitulo = usuario.perfil === "tecnico" ? usuario.departamento : NOMES_PERFIL[usuario.perfil];
    document.body.innerHTML = `
      <a href="#conteudo" class="pular">Pular para o conteúdo</a>
      <div class="app" id="app">
        <aside class="sidebar" aria-label="Menu principal">
          <a class="brand" href="#${cfg.inicial}"><img src="/assets/images/logo.svg" alt=""><span>InfraTicket</span></a>
          <nav id="menu">${cfg.menu.map(g => `
            ${g.grupo ? `<div class="menu-grupo">${UI.esc(g.grupo)}</div>` : ""}
            ${g.itens.map(i => `<a class="menu-item" href="#${i.rota}" data-rota="${i.rota}">${UI.icone(i.icone)}<span>${UI.esc(i.rotulo)}</span>
              ${i.contador ? `<span class="contador-menu hidden" id="cont-${i.contador}"></span>` : ""}</a>`).join("")}`).join("")}
          </nav>
          <div class="sidebar-rodape">${UI.esc(cfg.area)}<br>InfraTicket 2.0 · execução local</div>
        </aside>
        <div class="fundo-menu" id="fundoMenu"></div>
        <div class="principal">
          ${usuario.demo ? `<div class="faixa" role="note">${UI.icone("alert")}<span>Conta de demonstração com senha padrão. Altere sua senha antes de usar com dados reais.</span>
            <button class="btn btn-ghost btn-sm" id="faixaSenha">Alterar senha</button></div>` : ""}
          <header class="app-topbar">
            <button class="btn-menu" id="btnMenu" aria-label="Abrir menu">${UI.icone("menu")}</button>
            <h1 id="tituloPagina">InfraTicket</h1>
            <div class="topo-acoes">
              <button class="btn-sino" id="btnSino" aria-label="Notificações" aria-haspopup="true">${UI.icone("bell")}<span class="badge-num hidden" id="numNotif"></span></button>
              <button class="btn-usuario" id="btnUsuario" aria-label="Menu do usuário" aria-haspopup="true"><span class="avatar">${UI.esc(iniciais)}</span></button>
            </div>
          </header>
          <main class="conteudo" id="conteudo" tabindex="-1"></main>
        </div>
      </div>`;

    document.getElementById("btnMenu").addEventListener("click", () => document.getElementById("app").classList.toggle("menu-aberto"));
    document.getElementById("fundoMenu").addEventListener("click", fecharMenuMovel);
    document.getElementById("btnSino").addEventListener("click", e => { e.stopPropagation(); alternarPopover("notif"); });
    document.getElementById("btnUsuario").addEventListener("click", e => { e.stopPropagation(); alternarPopover("usuario", subtitulo); });
    const faixa = document.getElementById("faixaSenha");
    if (faixa) faixa.addEventListener("click", trocarSenha);
    document.addEventListener("click", e => {
      if (!e.target.closest(".popover")) fecharPopover();
      // Botão "Mais filtros" (celular): mostra/oculta os filtros secundários
      const bf = e.target.closest(".btn-filtros");
      if (bf) { const f = bf.closest("[data-recolhivel]"); const aberto = f.classList.toggle("aberto"); bf.setAttribute("aria-expanded", aberto); }
    });
    document.addEventListener("keydown", e => { if (e.key === "Escape") fecharPopover(); });
  }

  function fecharMenuMovel() { document.getElementById("app").classList.remove("menu-aberto"); }

  /* ---------- Navegação ---------- */
  function casar(padrao, caminho) {
    const a = padrao.split("/"), b = caminho.split("/");
    if (a.length !== b.length) return null;
    const p = {};
    for (let i = 0; i < a.length; i++) {
      if (a[i].startsWith(":")) p[a[i].slice(1)] = decodeURIComponent(b[i]);
      else if (a[i] !== b[i]) return null;
    }
    return p;
  }

  let navegacaoAtual = 0;
  async function navegar() {
    const minha = ++navegacaoAtual;
    const caminho = (location.hash.replace(/^#/, "") || cfg.inicial).split("?")[0];
    let rota, params;
    for (const r of cfg.rotas) { params = casar(r.padrao, caminho); if (params) { rota = r; break; } }
    if (!rota) { location.hash = "#" + cfg.inicial; return; }

    document.querySelectorAll(".menu-item").forEach(a => {
      const ativo = caminho === a.dataset.rota || (!!rota.menu && rota.menu === a.dataset.rota);
      a.classList.toggle("ativo", ativo);
      if (ativo) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
    });
    fecharMenuMovel();
    fecharPopover();
    definirTitulo(rota.titulo);
    // Troca o <main> por uma cópia vazia: remove eventos deixados pela página anterior
    const antigo = document.getElementById("conteudo");
    const el = antigo.cloneNode(false);
    antigo.replaceWith(el);
    el.innerHTML = UI.carregando();
    window.scrollTo(0, 0);
    try {
      await rota.render(el, params, usuario);
      UI.aplicarIcones(el);
    } catch (e) {
      if (minha === navegacaoAtual) el.innerHTML = UI.vazio("alert", "Não foi possível carregar esta página", e.message);
    }
    el.focus({ preventScroll: true });
  }

  function definirTitulo(t) {
    document.getElementById("tituloPagina").textContent = t;
    document.title = `${t} | InfraTicket`;
  }

  function contador(id, valor, alerta = false) {
    const el = document.getElementById("cont-" + id);
    if (!el) return;
    el.textContent = valor;
    el.classList.toggle("hidden", !valor);
    el.classList.toggle("alerta", alerta);
  }

  /* ---------- Popovers (notificações e menu do usuário) ---------- */
  function fecharPopover() {
    document.querySelectorAll(".topo-acoes .popover").forEach(p => p.remove());
  }

  async function alternarPopover(tipo, subtitulo) {
    const aberto = document.querySelector(`.popover[data-tipo="${tipo}"]`);
    fecharPopover();
    if (aberto) return;
    const p = document.createElement("div");
    p.className = "popover";
    p.dataset.tipo = tipo;
    document.querySelector(".topo-acoes").appendChild(p);
    if (tipo === "usuario") {
      p.innerHTML = `<div class="menu-usuario"><div class="dados"><strong>${UI.esc(usuario.nome)}</strong>${UI.esc(usuario.login)} · ${UI.esc(subtitulo || "")}</div>
        <button data-a="senha">${UI.icone("key")} Alterar senha</button>
        <button data-a="sair">${UI.icone("logout")} Sair</button></div>`;
      p.addEventListener("click", e => {
        const b = e.target.closest("button"); if (!b) return;
        fecharPopover();
        if (b.dataset.a === "senha") trocarSenha(); else sair();
      });
      return;
    }
    p.innerHTML = `<div class="popover-topo"><strong>Notificações</strong><button class="btn btn-ghost btn-sm" id="lerTodas">Marcar todas como lidas</button></div>
      <div class="popover-lista" id="listaNotif">${UI.carregando()}</div>`;
    p.querySelector("#lerTodas").addEventListener("click", async () => { await API.post("/api/notificacoes/ler-todas"); atualizarNotificacoes(false); alternarPopover("notif"); });
    try {
      const r = await API.get("/api/notificacoes");
      renderNotificacoes(p.querySelector("#listaNotif"), r.itens);
    } catch (e) { p.querySelector("#listaNotif").innerHTML = `<p class="muted small" style="padding:14px">${UI.esc(e.message)}</p>`; }
  }

  const ICONE_NOTIF = { novo_ticket: "inbox", atribuido: "hand", assumido: "hand", respondido: "message", sla_proximo: "timer",
    sla_atrasado: "alert", resolvido: "checkCircle", encerrado: "checkCircle", transferido: "swap", atualizado: "refresh" };

  function renderNotificacoes(el, itens) {
    if (!itens.length) { el.innerHTML = `<p class="muted small" style="padding:18px;text-align:center">Nenhuma notificação.</p>`; return; }
    el.innerHTML = itens.map(n => `<button class="notif t-${n.tipo} ${n.lida ? "" : "nao-lida"}" data-id="${n.id}" data-ticket="${n.ticket_id || ""}">
      ${UI.icone(ICONE_NOTIF[n.tipo] || "bell")}<div><strong>${UI.esc(n.titulo)}</strong><span>${UI.esc(n.mensagem)}</span><time>${UI.relativo(n.criada_em)}</time></div></button>`).join("");
    el.addEventListener("click", async e => {
      const b = e.target.closest(".notif"); if (!b) return;
      await API.post(`/api/notificacoes/${b.dataset.id}/lida`).catch(() => {});
      fecharPopover();
      atualizarNotificacoes(false);
      if (b.dataset.ticket && cfg.rotaTicket) location.hash = cfg.rotaTicket(b.dataset.ticket);
    });
  }

  async function atualizarNotificacoes(primeiraVez) {
    try {
      const r = await API.get("/api/notificacoes?apenas_nao_lidas=true");
      const num = document.getElementById("numNotif");
      if (!num) return;
      num.textContent = r.nao_lidas > 99 ? "99+" : r.nao_lidas;
      num.classList.toggle("hidden", !r.nao_lidas);
      document.getElementById("btnSino").setAttribute("aria-label", `Notificações (${r.nao_lidas} não lidas)`);
      const maisNova = r.itens[0];
      if (!primeiraVez && maisNova && ultimoIdNotificacao !== null && maisNova.id > ultimoIdNotificacao) {
        UI.toast(`${maisNova.titulo}`, maisNova.tipo === "sla_atrasado" ? "erro" : "info");
        if (cfg.aoNotificar) cfg.aoNotificar();
      }
      if (maisNova) ultimoIdNotificacao = Math.max(ultimoIdNotificacao || 0, maisNova.id);
      else if (ultimoIdNotificacao === null) ultimoIdNotificacao = 0;
    } catch (e) { /* silencioso: a próxima consulta tenta de novo */ }
  }

  /* ---------- Conta ---------- */
  function trocarSenha() {
    UI.formularioModal({
      titulo: "Alterar senha", subtitulo: "Mínimo de 8 caracteres, com letras e números.", textoBotao: "Alterar senha",
      campos: `<div class="campo"><label for="sAtual">Senha atual</label><input type="password" id="sAtual" name="atual" autocomplete="current-password" required></div>
        <div class="campo"><label for="sNova">Nova senha</label><input type="password" id="sNova" name="nova" autocomplete="new-password" minlength="8" required></div>
        <div class="campo"><label for="sConf">Confirme a nova senha</label><input type="password" id="sConf" name="conf" autocomplete="new-password" required></div>`,
      enviar: async d => {
        if (d.nova !== d.conf) throw new Error("A confirmação não confere com a nova senha.");
        await API.post("/api/auth/trocar-senha", { senha_atual: d.atual, nova_senha: d.nova });
        UI.toast("Senha alterada. Outras sessões abertas foram encerradas.");
        const faixa = document.querySelector(".faixa"); if (faixa) faixa.remove();
      }
    });
  }

  async function sair() {
    if (!(await UI.confirmar("Sair do InfraTicket?", "Sua sessão será encerrada neste navegador.", "Sair"))) return;
    clearInterval(timerNotificacoes);
    await API.post("/api/auth/logout").catch(() => {});
    location.href = "/login/login.html";
  }

  /* ---------- Página de notificações (usada nas três áreas) ---------- */
  async function paginaNotificacoes(el) {
    const r = await API.get("/api/notificacoes");
    el.innerHTML = `<div class="pagina-topo"><div><h2>Notificações</h2><p>Últimas 50 notificações.</p></div>
      <button class="btn btn-ghost" id="lerTodas">${UI.icone("check")} Marcar todas como lidas</button></div>
      <div class="card" style="padding:0;overflow:hidden" id="lista"></div>`;
    const lista = el.querySelector("#lista");
    lista.innerHTML = r.itens.length ? r.itens.map(n => `<button class="notif ${n.lida ? "" : "nao-lida"}" data-id="${n.id}" data-ticket="${n.ticket_id || ""}">
      ${UI.icone("bell")}<div><strong>${UI.esc(n.titulo)}</strong><span>${UI.esc(n.mensagem)}</span><time>${UI.data(n.criada_em)}</time></div></button>`).join("")
      : `<p class="muted" style="padding:20px;text-align:center">Nenhuma notificação.</p>`;
    lista.addEventListener("click", async e => {
      const b = e.target.closest(".notif"); if (!b) return;
      await API.post(`/api/notificacoes/${b.dataset.id}/lida`);
      atualizarNotificacoes(false);
      if (b.dataset.ticket) location.hash = cfg.rotaTicket(b.dataset.ticket);
    });
    el.querySelector("#lerTodas").addEventListener("click", async () => { await API.post("/api/notificacoes/ler-todas"); atualizarNotificacoes(false); paginaNotificacoes(el); });
  }


  return { iniciar, paginaNotificacoes, definirTitulo, contador, atualizarNotificacoes, get usuario() { return usuario; } };
})();
