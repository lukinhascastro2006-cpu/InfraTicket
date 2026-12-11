/* =====================================================================
   InfraTicket 2.0 — login.js
   A autenticação acontece no SERVIDOR: aqui só enviamos usuário e senha.
   Nenhuma senha ou lista de usuários fica no JavaScript.
   ===================================================================== */

const AREAS = { colaborador: "/usuario/usuario.html", tecnico: "/administrador/admin.html", gestor: "/gestor/gestor.html" };
const $ = s => document.querySelector(s);
const params = new URLSearchParams(location.search);

function erro(alvo, msg) {
  const el = $(alvo);
  if (!msg) { el.classList.add("hidden"); return; }
  el.innerHTML = UI.icone("alert") + `<span>${UI.esc(msg)}</span>`;
  el.classList.remove("hidden");
}

function aviso(msg) {
  const el = $("#aviso");
  el.innerHTML = UI.icone("info") + `<span>${UI.esc(msg)}</span>`;
  el.classList.remove("hidden");
}

function mostrarTroca() {
  $("#cardLogin").classList.add("hidden");
  $("#cardTroca").classList.remove("hidden");
  $("#tAtual").focus();
}

/* Já logado? Vai direto para a área (ou para a troca de senha) */
(async function verificarSessao() {
  try {
    const u = await API.get("/api/auth/eu", { semRedirecionar: true });
    if (u.trocar_senha) mostrarTroca();
    else location.replace(AREAS[u.perfil]);
  } catch (e) {
    if (params.get("expirou")) aviso("Sua sessão expirou. Entre novamente.");
    $("#identificador").focus();
  }
})();

/* Mostrar/ocultar senha */
document.querySelectorAll(".btn-olho").forEach(b => b.addEventListener("click", () => {
  const campo = document.getElementById(b.dataset.alvo);
  campo.type = campo.type === "password" ? "text" : "password";
  b.setAttribute("aria-label", campo.type === "password" ? "Mostrar senha" : "Ocultar senha");
}));

/* Login */
$("#formLogin").addEventListener("submit", async e => {
  e.preventDefault();
  erro("#erroLogin", null);
  const identificador = $("#identificador").value.trim();
  const senha = $("#senha").value;
  if (!identificador || !senha) { erro("#erroLogin", "Informe o usuário (ou e-mail) e a senha."); return; }
  const botao = e.submitter || $(".btn-entrar");
  botao.disabled = true;
  try {
    const r = await API.post("/api/auth/login", { identificador, senha }, { semRedirecionar: true });
    if (r.usuario.trocar_senha) { $("#tAtual").value = senha; mostrarTroca(); $("#tNova").focus(); return; }
    location.href = AREAS[r.usuario.perfil];
  } catch (err) {
    erro("#erroLogin", err.message);
    $("#senha").value = "";
    $("#senha").focus();
  } finally {
    botao.disabled = false;
  }
});

/* Troca obrigatória de senha */
$("#formTroca").addEventListener("submit", async e => {
  e.preventDefault();
  erro("#erroTroca", null);
  const atual = $("#tAtual").value, nova = $("#tNova").value;
  if (nova !== $("#tConf").value) { erro("#erroTroca", "A confirmação não confere com a nova senha."); return; }
  if (nova.length < 8 || !/[A-Za-z]/.test(nova) || !/\d/.test(nova)) { erro("#erroTroca", "A senha precisa ter 8 caracteres ou mais, com letras e números."); return; }
  try {
    await API.post("/api/auth/trocar-senha", { senha_atual: atual, nova_senha: nova }, { semRedirecionar: true });
    const u = await API.get("/api/auth/eu", { semRedirecionar: true });
    location.href = AREAS[u.perfil];
  } catch (err) {
    erro("#erroTroca", err.status === 401 ? "Sua sessão expirou. Recarregue a página e entre novamente." : err.message);
  }
});

/* Recuperação de senha (ambiente local, sem e-mail) */
$("#btnEsqueci").addEventListener("click", () => UI.abrirModal(`<div class="modal-form">
  <h3>Recuperar acesso</h3>
  <p class="sub-card">O InfraTicket funciona localmente e não envia e-mails.</p>
  <ol class="procedimentos">
    <li>Peça ao <b>gestor</b> do sistema para redefinir sua senha em <i>Usuários</i>. Ele receberá uma senha temporária para entregar a você.</li>
    <li>Entre com a senha temporária: o sistema vai pedir que você crie uma nova senha.</li>
    <li>Se o próprio gestor perdeu o acesso, execute <b>redefinir_senha.bat</b> no computador onde o InfraTicket está instalado.</li>
  </ol>
  <div class="modal-acoes"><button class="btn btn-primary" data-fechar>Entendi</button></div></div>`));

/* Aviso de privacidade (LGPD) */
$("#btnPrivacidade").addEventListener("click", () => UI.abrirModal(`<div class="modal-form">
  <h3>Privacidade e proteção de dados</h3>
  <p class="sub-card">Princípios da LGPD aplicados ao InfraTicket.</p>
  <ul class="justificativa">
    <li><span><b>Finalidade:</b> os dados são usados apenas para registrar e atender chamados de TI.</span></li>
    <li><span><b>Necessidade:</b> guardamos somente nome, login, e-mail corporativo e o conteúdo dos chamados.</span></li>
    <li><span><b>Segurança:</b> senhas com hash Argon2id, sessões protegidas e controle de acesso por perfil e departamento.</span></li>
    <li><span><b>Transparência:</b> todas as alterações dos chamados ficam registradas no histórico.</span></li>
    <li><span><b>Armazenamento local:</b> os dados ficam somente neste computador. A proteção também depende da segurança da máquina (senha do Windows, antivírus, criptografia de disco).</span></li>
    <li><span><b>Eliminação:</b> o gestor pode anonimizar os dados pessoais de um usuário desligado.</span></li>
  </ul>
  <p class="small muted">Não escreva senhas, documentos pessoais ou dados bancários nos chamados.</p>
  <div class="modal-acoes"><button class="btn btn-primary" data-fechar>Fechar</button></div></div>`));

UI.aplicarIcones();
