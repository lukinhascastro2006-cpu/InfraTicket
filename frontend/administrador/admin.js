/* =====================================================================
   InfraTicket 2.0 — admin.js (Painel Técnico)
   Técnicos/administradores trabalham SOMENTE com os tickets do próprio
   departamento. O servidor garante isso em todas as consultas e ações.
   ===================================================================== */

const rotaTicket = id => `#/chamado/${id}`;

Layout.iniciar({
  perfil: "tecnico", area: "Painel Técnico", inicial: "/fila", rotaTicket,
  menu: [
    { grupo: "Atendimento", itens: [
      { rota: "/fila", rotulo: "Fila de atendimento", icone: "inbox", contador: "fila" },
      { rota: "/painel", rotulo: "Indicadores", icone: "chart" },
      { rota: "/notificacoes", rotulo: "Notificações", icone: "bell" }] }],
  rotas: [
    { padrao: "/fila", titulo: "Fila de atendimento", render: (el, _, u) => Fila.render(el, u, { rotaTicket }) },
    { padrao: "/fila/:escopo", titulo: "Fila de atendimento", menu: "/fila", render: (el, p, u) => Fila.render(el, u, { escopo: p.escopo, rotaTicket }) },
    { padrao: "/painel", titulo: "Indicadores do departamento", render: (el, _, u) => Dashboard.render(el, u, { rotaFila: e => `#/fila/${e}` }) },
    { padrao: "/chamado/:id", titulo: "Ticket", menu: "/fila", render: (el, p, u) => Ticket.renderEquipe(el, p.id, u, { voltar: "Fila de atendimento", rotaVoltar: "/fila" }) },
    { padrao: "/notificacoes", titulo: "Notificações", render: Layout.paginaNotificacoes }
  ],
  aoNotificar: () => {
    // Atualiza a fila automaticamente quando chega algo novo
    if (location.hash === "" || location.hash.startsWith("#/fila")) window.dispatchEvent(new HashChangeEvent("hashchange"));
  }
});
