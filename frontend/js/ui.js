/* =====================================================================
   InfraTicket 2.0 — ui.js
   Funções de interface reutilizadas em todas as telas: ícones, datas,
   selos, mensagens (toast), janelas de confirmação e formulários em modal.
   Toda informação vinda do servidor é ESCAPADA com UI.esc() antes de ir
   para o HTML (proteção contra XSS).
   ===================================================================== */

const UI = (function () {
  const ICONES = {
    ticket: '<path d="M3 8a2 2 0 0 0 2-2V5h14v1a2 2 0 0 0 0 4v4a2 2 0 0 0 0 4v1H5v-1a2 2 0 0 0-2-2v-2a2 2 0 0 0 0-4z"/><path d="M13 5v2M13 11v2M13 17v2"/>',
    plus: '<path d="M12 5v14M5 12h14"/>',
    list: '<path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/>',
    logout: '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><path d="M16 17l5-5-5-5M21 12H9"/>',
    user: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
    users: '<circle cx="9" cy="8" r="3.5"/><path d="M2 20a7 7 0 0 1 14 0"/><path d="M16 4.5a3.5 3.5 0 0 1 0 7M22 20a7 7 0 0 0-4-6.3"/>',
    shield: '<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/>',
    shieldCheck: '<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/><path d="M9 12l2 2 4-4"/>',
    inbox: '<path d="M22 12h-6l-2 3h-4l-2-3H2"/><path d="M5.5 5h13L22 12v6a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2v-6z"/>',
    clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    alert: '<path d="M12 3l10 18H2z"/><path d="M12 10v4M12 17h.01"/>',
    check: '<path d="M5 12l5 5L20 7"/>',
    checkCircle: '<circle cx="12" cy="12" r="9"/><path d="M8 12l3 3 5-6"/>',
    x: '<path d="M6 6l12 12M18 6L6 18"/>',
    clip: '<path d="M21 11l-8.5 8.5a5 5 0 0 1-7-7L14 4a3.5 3.5 0 0 1 5 5l-8.5 8.5a2 2 0 0 1-3-3L15 7"/>',
    filter: '<path d="M3 5h18l-7 8v6l-4-2v-4z"/>',
    message: '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>',
    send: '<path d="M22 2L11 13M22 2l-7 20-4-9-9-4z"/>',
    hand: '<path d="M8 13V5a1.5 1.5 0 0 1 3 0v6M11 11V4a1.5 1.5 0 0 1 3 0v7M14 11V5.5a1.5 1.5 0 0 1 3 0V14a7 7 0 0 1-7 7h-.5A6.5 6.5 0 0 1 4 16.5L3 13a1.5 1.5 0 0 1 2.6-1.4L8 14"/>',
    info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/>',
    search: '<circle cx="11" cy="11" r="7"/><path d="M21 21l-4.3-4.3"/>',
    image: '<rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="9" cy="9" r="2"/><path d="M21 15l-5-5L5 21"/>',
    file: '<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"/><path d="M14 3v6h6"/>',
    history: '<path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5M12 7v5l3 2"/>',
    sparkle: '<path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z"/><path d="M19 17l.7 2 2 .7-2 .7-.7 2-.7-2-2-.7 2-.7z"/>',
    refresh: '<path d="M21 12a9 9 0 0 1-15.5 6.2L3 16M3 12a9 9 0 0 1 15.5-6.2L21 8"/><path d="M21 3v5h-5M3 21v-5h5"/>',
    eye: '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
    chevron: '<path d="M9 6l6 6-6 6"/>',
    bell: '<path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.9 1.9 0 0 0 3.4 0"/>',
    star: '<path d="M12 2.5l2.9 6 6.6.9-4.8 4.6 1.2 6.5L12 17.4l-5.9 3.1 1.2-6.5L2.5 9.4l6.6-.9z" fill="currentColor"/>',
    chart: '<path d="M3 3v18h18"/><path d="M7 15l4-4 3 3 5-6"/>',
    grid: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
    settings: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
    database: '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5"/><path d="M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>',
    download: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="M7 10l5 5 5-5M12 15V3"/>',
    upload: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="M17 8l-5-5-5 5M12 3v12"/>',
    building: '<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M9 7h.01M15 7h.01M9 11h.01M15 11h.01M9 15h.01M15 15h.01M10 21v-3h4v3"/>',
    sliders: '<path d="M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M1 14h6M9 8h6M17 16h6"/>',
    clipboard: '<rect x="8" y="2" width="8" height="4" rx="1"/><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/><path d="M9 12h6M9 16h4"/>',
    menu: '<path d="M3 6h18M3 12h18M3 18h18"/>',
    lock: '<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
    dots: '<circle cx="5" cy="12" r="1.5" fill="currentColor"/><circle cx="12" cy="12" r="1.5" fill="currentColor"/><circle cx="19" cy="12" r="1.5" fill="currentColor"/>',
    timer: '<circle cx="12" cy="13" r="8"/><path d="M12 9v4l2 2M9 2h6"/>',
    swap: '<path d="M16 3l4 4-4 4M20 7H8M8 21l-4-4 4-4M4 17h12"/>',
    tag: '<path d="M20.6 13.4L13.4 20.6a2 2 0 0 1-2.8 0L3 13V3h10l7.6 7.6a2 2 0 0 1 0 2.8z"/><path d="M7.5 7.5h.01"/>',
    trash: '<path d="M3 6h18M8 6V4h8v2M6 6l1 15h10l1-15"/>',
    edit: '<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"/>',
    key: '<circle cx="7.5" cy="15.5" r="4.5"/><path d="M10.7 12.3L21 2M16 7l3 3M18 5l2 2"/>'
  };

  function icone(nome, classe) {
    return `<svg class="icon ${classe || ""}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" ` +
      `stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">${ICONES[nome] || ICONES.info}</svg>`;
  }

  /* Troca <i data-icon="nome"></i> pelo SVG */
  function aplicarIcones(raiz) {
    (raiz || document).querySelectorAll("i[data-icon]").forEach(el => { el.outerHTML = icone(el.dataset.icon, el.className); });
  }

  /* Escapa texto para HTML (proteção contra XSS) */
  function esc(v) {
    return String(v == null ? "" : v).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#039;" }[c]));
  }

  function slug(t) {
    return String(t || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "")
      .replace(/[^a-z0-9]+/g, "-").replace(/(^-|-$)/g, "");
  }

  function data(iso, comHora = true) {
    if (!iso) return "—";
    const o = { day: "2-digit", month: "2-digit", year: "numeric" };
    if (comHora) Object.assign(o, { hour: "2-digit", minute: "2-digit" });
    return new Date(iso).toLocaleString("pt-BR", o);
  }

  function relativo(iso) {
    if (!iso) return "";
    const min = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
    if (min < 1) return "agora";
    if (min < 60) return `há ${min} min`;
    const h = Math.floor(min / 60);
    if (h < 24) return `há ${h} h`;
    const d = Math.floor(h / 24);
    return `há ${d} dia${d > 1 ? "s" : ""}`;
  }

  /* 135 → "2h 15min" */
  function minutos(m) {
    if (m == null) return "—";
    const neg = m < 0; m = Math.abs(Math.round(m));
    const d = Math.floor(m / 1440), h = Math.floor((m % 1440) / 60), mm = m % 60;
    const txt = d ? `${d}d ${h}h` : h ? `${h}h ${String(mm).padStart(2, "0")}min` : `${mm}min`;
    return neg ? "-" + txt : txt;
  }

  function tamanho(bytes) {
    if (bytes < 1024) return bytes + " B";
    if (bytes < 1048576) return (bytes / 1024).toFixed(0) + " KB";
    return (bytes / 1048576).toFixed(1) + " MB";
  }

  function hojeISO(deslocamentoDias = 0) {
    const d = new Date(); d.setDate(d.getDate() + deslocamentoDias);
    const p = n => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
  }

  /* ---------- Selos ---------- */
  const crit = n => `<span class="badge-crit crit-${slug(n)}">${esc(n)}</span>`;
  const status = s => `<span class="badge-status st-${slug(s)}"><span class="dot"></span>${esc(s)}</span>`;
  const dep = d => `<span class="tag">${esc(d)}</span>`;

  const SLA_TXT = { atrasado: "Atrasado", violado: "Violado", proximo: "Vence em breve", no_prazo: "No prazo",
    cumprido: "Cumprido", pausado: "Pausado", nao_aplica: "—", ok: "Em dia" };
  const SLA_ICO = { atrasado: "alert", violado: "alert", proximo: "timer", no_prazo: "clock", cumprido: "checkCircle", pausado: "clock", ok: "checkCircle" };
  function sla(situacao, extra) {
    if (!situacao || situacao === "nao_aplica") return '<span class="muted small">—</span>';
    return `<span class="sla sla-${situacao}">${icone(SLA_ICO[situacao] || "clock")}${SLA_TXT[situacao] || esc(situacao)}${extra ? " · " + esc(extra) : ""}</span>`;
  }

  /* ---------- Toast ---------- */
  function toast(msg, tipo = "sucesso") {
    let area = document.getElementById("toasts");
    if (!area) {
      area = document.createElement("div");
      area.id = "toasts"; area.setAttribute("role", "status"); area.setAttribute("aria-live", "polite");
      document.body.appendChild(area);
    }
    const el = document.createElement("div");
    el.className = `toast toast-${tipo}`;
    el.innerHTML = icone({ sucesso: "checkCircle", erro: "alert", info: "info" }[tipo] || "info") + `<span>${esc(msg)}</span>`;
    area.appendChild(el);
    setTimeout(() => el.classList.add("saindo"), tipo === "erro" ? 6000 : 4000);
    setTimeout(() => el.remove(), tipo === "erro" ? 6400 : 4400);
  }

  /* ---------- Modais ---------- */
  function abrirModal(html, classe = "") {
    const anterior = document.activeElement;
    const fundo = document.createElement("div");
    fundo.className = "modal-fundo";
    fundo.innerHTML = `<div class="modal ${classe}" role="dialog" aria-modal="true">${html}</div>`;
    document.body.appendChild(fundo);
    const fechar = () => { fundo.remove(); document.removeEventListener("keydown", tecla); if (anterior && anterior.focus) anterior.focus(); };
    const tecla = e => { if (e.key === "Escape" && fundo === document.querySelector(".modal-fundo:last-of-type")) fechar(); };
    document.addEventListener("keydown", tecla);
    fundo.addEventListener("mousedown", e => { if (e.target === fundo) fechar(); });
    fundo.querySelectorAll("[data-fechar]").forEach(b => b.addEventListener("click", fechar));
    const foco = fundo.querySelector("input:not([type=hidden]), select, textarea, button.btn-primary");
    if (foco) setTimeout(() => foco.focus(), 30);
    aplicarIcones(fundo);
    return { el: fundo, fechar };
  }

  function confirmar(titulo, mensagem, textoBotao = "Confirmar", perigo = false) {
    return new Promise(resolve => {
      const m = abrirModal(`<div class="modal-pequeno"><h3>${esc(titulo)}</h3><p class="muted">${esc(mensagem)}</p>
        <div class="modal-acoes"><button type="button" class="btn btn-ghost" data-r="0">Cancelar</button>
        <button type="button" class="btn ${perigo ? "btn-danger" : "btn-primary"}" data-r="1">${esc(textoBotao)}</button></div></div>`, "modal-pequeno");
      let respondeu = false;
      m.el.addEventListener("click", e => {
        const b = e.target.closest("[data-r]");
        if (b) { respondeu = true; m.fechar(); resolve(b.dataset.r === "1"); }
      });
      new MutationObserver((_, obs) => { if (!document.body.contains(m.el)) { obs.disconnect(); if (!respondeu) resolve(false); } })
        .observe(document.body, { childList: true });
    });
  }

  /**
   * Formulário em modal. "campos" é HTML; "enviar(dados, form)" devolve uma
   * Promise. Erros do servidor aparecem dentro do modal.
   */
  function formularioModal({ titulo, subtitulo = "", campos, textoBotao = "Salvar", perigo = false, enviar }) {
    const m = abrirModal(`<form class="modal-form" novalidate>
        <h3>${esc(titulo)}</h3>${subtitulo ? `<p class="sub-card">${esc(subtitulo)}</p>` : ""}
        ${campos}
        <div class="alerta-erro hidden" role="alert"></div>
        <div class="modal-acoes"><button type="button" class="btn btn-ghost" data-fechar>Cancelar</button>
        <button type="submit" class="btn ${perigo ? "btn-danger" : "btn-primary"}">${esc(textoBotao)}</button></div></form>`);
    const form = m.el.querySelector("form");
    form.addEventListener("submit", async e => {
      e.preventDefault();
      const erro = form.querySelector(".alerta-erro");
      erro.classList.add("hidden");
      const botao = form.querySelector('button[type="submit"]');
      botao.disabled = true;
      try {
        const dados = Object.fromEntries(new FormData(form).entries());
        await enviar(dados, form);
        m.fechar();
      } catch (err) {
        erro.innerHTML = icone("alert") + `<span>${esc(err.message)}</span>`;
        erro.classList.remove("hidden");
      } finally { botao.disabled = false; }
    });
    return m;
  }

  /* Carregando / vazio */
  const carregando = (txt = "Carregando...") => `<div class="carregando-bloco">${esc(txt)}</div>`;
  const vazio = (ic, titulo, texto = "") => `<div class="card vazio">${icone(ic)}<h3>${esc(titulo)}</h3>${texto ? `<p>${esc(texto)}</p>` : ""}</div>`;

  /* Opções de <select> */
  function opcoes(lista, selecionado, rotuloVazio) {
    return (rotuloVazio != null ? `<option value="">${esc(rotuloVazio)}</option>` : "") +
      lista.map(o => { const [v, t] = Array.isArray(o) ? o : [o, o];
        return `<option value="${esc(v)}" ${String(v) === String(selecionado ?? "") ? "selected" : ""}>${esc(t)}</option>`; }).join("");
  }

  /* Validação de arquivos ANTES do envio (o servidor valida de novo) */
  const EXTENSOES = [".png", ".jpg", ".jpeg", ".gif", ".webp", ".pdf", ".txt", ".csv", ".log", ".docx", ".xlsx", ".pptx", ".odt", ".ods"];
  function validarArquivo(arquivo, limiteMb = 10) {
    const ext = "." + (arquivo.name.split(".").pop() || "").toLowerCase();
    if (!EXTENSOES.includes(ext)) return `"${arquivo.name}": tipo não permitido.`;
    if (arquivo.size > limiteMb * 1048576) return `"${arquivo.name}": maior que ${limiteMb} MB.`;
    if (!arquivo.size) return `"${arquivo.name}": arquivo vazio.`;
    return null;
  }

  return { icone, aplicarIcones, esc, slug, data, relativo, minutos, tamanho, hojeISO, crit, status, dep, sla, SLA_TXT,
    toast, abrirModal, confirmar, formularioModal, carregando, vazio, opcoes, validarArquivo, EXTENSOES };
})();
