/* =====================================================================
   InfraTicket 2.0 — api.js
   Comunicação com o backend local (FastAPI).
   • A sessão fica num cookie HttpOnly: o JavaScript nunca vê o token.
   • Toda requisição que altera dados envia o cabeçalho X-InfraTicket,
     exigido pelo servidor como proteção contra CSRF.
   ===================================================================== */

class ErroApi extends Error {
  constructor(mensagem, status) { super(mensagem); this.status = status; }
}

const API = (function () {
  async function req(metodo, url, corpo, opcoes = {}) {
    const init = { method: metodo, credentials: "same-origin", headers: {} };
    if (metodo !== "GET") init.headers["X-InfraTicket"] = "1";
    if (corpo instanceof FormData) init.body = corpo;
    else if (corpo !== undefined) { init.headers["Content-Type"] = "application/json"; init.body = JSON.stringify(corpo); }

    let r;
    try {
      r = await fetch(url, init);
    } catch (e) {
      throw new ErroApi("Sem comunicação com o servidor do InfraTicket. Verifique se a janela do sistema (iniciar.bat) está aberta.", 0);
    }
    if (r.status === 401 && !opcoes.semRedirecionar) {
      window.location.href = "/login/login.html?expirou=1";
      throw new ErroApi("Sessão expirada.", 401);
    }
    if (!r.ok) {
      let msg = `Erro ${r.status}.`;
      try { const j = await r.json(); if (j && j.detail) msg = typeof j.detail === "string" ? j.detail : "Dados inválidos."; } catch (e) { /* sem corpo */ }
      if (r.status === 403 && msg.includes("senha temporária")) window.location.href = "/login/login.html?trocar=1";
      throw new ErroApi(msg, r.status);
    }
    if (opcoes.resposta) return r;
    const tipo = r.headers.get("content-type") || "";
    return tipo.includes("application/json") ? r.json() : r.text();
  }

  /* Monta "?a=1&b=2" ignorando valores vazios */
  function qs(obj) {
    const p = new URLSearchParams();
    Object.entries(obj || {}).forEach(([k, v]) => { if (v !== "" && v != null) p.append(k, v); });
    const s = p.toString();
    return s ? "?" + s : "";
  }

  /* Baixa um arquivo gerado pelo servidor (relatórios, backups) */
  async function baixar(url) {
    const r = await req("GET", url, undefined, { resposta: true });
    const disp = r.headers.get("content-disposition") || "";
    const m = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(disp);
    const nome = m ? decodeURIComponent(m[1]) : "arquivo";
    const blob = await r.blob();
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = nome;
    document.body.appendChild(link);
    link.click();
    setTimeout(() => { URL.revokeObjectURL(link.href); link.remove(); }, 1000);
    return nome;
  }

  return {
    get: (u, o) => req("GET", u, undefined, o),
    post: (u, c, o) => req("POST", u, c === undefined ? {} : c, o),
    put: (u, c, o) => req("PUT", u, c, o),
    del: (u, o) => req("DELETE", u, undefined, o),
    qs, baixar
  };
})();
