/* =====================================================================
   InfraTicket 2.0 — charts.js
   Gráficos em SVG puro (sem bibliotecas externas: funciona offline).
   • Barras horizontais: comparação entre categorias (uma cor só).
   • Linhas: evolução no período (2 séries, cores validadas para
     daltonismo, com legenda e rótulo direto no último ponto).
   • Medidor: percentual de SLA com ícone + texto (cor nunca sozinha).
   Todos têm dica (tooltip) ao passar o mouse ou focar com o teclado.
   ===================================================================== */

const Charts = (function () {
  const NS = "http://www.w3.org/2000/svg";
  let dica;

  function mostrarDica(evento, titulo, linhas) {
    if (!dica) { dica = document.createElement("div"); dica.className = "dica-grafico"; dica.setAttribute("role", "tooltip"); document.body.appendChild(dica); }
    dica.innerHTML = `<strong>${UI.esc(titulo)}</strong>` + linhas.map(([k, v]) => `<div><span>${UI.esc(k)}</span><b>${UI.esc(v)}</b></div>`).join("");
    dica.style.display = "block";
    const r = dica.getBoundingClientRect();
    let x = evento.clientX + 14, y = evento.clientY + 14;
    if (evento.clientX === undefined) { const b = evento.target.getBoundingClientRect(); x = b.right + 8; y = b.top; }
    if (x + r.width > innerWidth - 8) x = (evento.clientX || x) - r.width - 14;
    if (y + r.height > innerHeight - 8) y = innerHeight - r.height - 8;
    dica.style.left = x + "px"; dica.style.top = y + "px";
  }
  function esconderDica() { if (dica) dica.style.display = "none"; }

  /* Converte "var(--nome)" na cor real (atributos SVG não aceitam var() em todos os navegadores) */
  function resolver(cor) {
    const m = /^var\((--[\w-]+)\)$/.exec(cor || "");
    return m ? getComputedStyle(document.documentElement).getPropertyValue(m[1]).trim() || "#888" : cor;
  }

  function el(tag, attrs = {}, texto) {
    const e = document.createElementNS(NS, tag);
    Object.entries(attrs).forEach(([k, v]) => e.setAttribute(k, v));
    if (texto != null) e.textContent = texto;
    return e;
  }

  /* Barra com ponta arredondada só no lado do dado (4px), presa à base */
  function caminhoBarraH(x, y, w, h) {
    const r = Math.min(4, w / 2, h / 2);
    if (w <= 0) return "";
    return `M${x},${y} H${x + w - r} Q${x + w},${y} ${x + w},${y + r} V${y + h - r} Q${x + w},${y + h} ${x + w - r},${y + h} H${x} Z`;
  }

  /**
   * Barras horizontais.
   * dados: [{rotulo, valor, detalhe?: [[k, v], ...], cor?}]
   */
  function barras(container, dados, { formato = v => v, cor = "var(--serie-1)", vazio = "Sem dados no período." } = {}) {
    container.innerHTML = "";
    container.classList.add("grafico");
    if (!dados.length || dados.every(d => !d.valor)) { container.innerHTML = `<div class="vazio-grafico">${UI.esc(vazio)}</div>`; return; }
    const largura = Math.max(300, Math.min(700, container.clientWidth || 560)), altLinha = 30;
    const margemEsq = largura < 420 ? 118 : 150, margemDir = 48;
    const altura = dados.length * altLinha + 6;
    const max = Math.max(...dados.map(d => d.valor), 1);
    const svg = el("svg", { viewBox: `0 0 ${largura} ${altura}`, role: "img",
      "aria-label": dados.map(d => `${d.rotulo}: ${formato(d.valor)}`).join("; ") });
    const util = largura - margemEsq - margemDir;
    dados.forEach((d, i) => {
      const y = i * altLinha + 6, h = 16, w = Math.max(d.valor ? 3 : 0, (d.valor / max) * util);
      const maxCar = largura < 420 ? 17 : 22;
      const rot = d.rotulo.length > maxCar ? d.rotulo.slice(0, maxCar - 1) + "…" : d.rotulo;
      svg.appendChild(el("text", { x: margemEsq - 10, y: y + 12, "text-anchor": "end", class: "rotulo" }, rot));
      svg.appendChild(el("path", { d: caminhoBarraH(margemEsq, y, w, h), fill: resolver(d.cor || cor) }));
      svg.appendChild(el("text", { x: margemEsq + w + 6, y: y + 12, class: "valor-barra" }, formato(d.valor)));
      const alvo = el("rect", { x: 0, y: y - 6, width: largura, height: altLinha, fill: "transparent", class: "alvo", tabindex: 0,
        "aria-label": `${d.rotulo}: ${formato(d.valor)}` });
      const mostrar = ev => mostrarDica(ev, d.rotulo, [["Total", formato(d.valor)], ...(d.detalhe || [])]);
      alvo.addEventListener("mousemove", mostrar);
      alvo.addEventListener("focus", mostrar);
      alvo.addEventListener("mouseleave", esconderDica);
      alvo.addEventListener("blur", esconderDica);
      svg.appendChild(alvo);
    });
    container.appendChild(svg);
  }

  /**
   * Linhas no tempo.
   * rotulos: ["2026-11-01", ...]; series: [{nome, valores, cor}]
   */
  function linhas(container, rotulos, series, { formatoRotulo = r => r } = {}) {
    container.innerHTML = "";
    container.classList.add("grafico");
    if (!rotulos.length || series.every(s => s.valores.every(v => !v))) {
      container.innerHTML = `<div class="vazio-grafico">Nenhum ticket no período selecionado.</div>`; return;
    }
    const legenda = document.createElement("div");
    legenda.className = "legenda";
    legenda.innerHTML = series.map(s => `<span><i style="background:${s.cor}"></i>${UI.esc(s.nome)}</span>`).join("");
    container.appendChild(legenda);

    const L = Math.max(300, Math.min(760, container.clientWidth || 640)), A = 220, me = 34, md = 70, mt = 12, mb = 28;
    const max = Math.max(1, ...series.flatMap(s => s.valores));
    const passo = Math.max(1, Math.ceil(max / 4));
    const topo = passo * 4;
    const x = i => me + (rotulos.length === 1 ? (L - me - md) / 2 : (i * (L - me - md)) / (rotulos.length - 1));
    const y = v => mt + (A - mt - mb) * (1 - v / topo);
    const svg = el("svg", { viewBox: `0 0 ${L} ${A}`, role: "img",
      "aria-label": series.map(s => `${s.nome}: total ${s.valores.reduce((a, b) => a + b, 0)}`).join("; ") });

    const grade = el("g", { class: "grade" }), eixo = el("g", { class: "eixo" });
    for (let v = 0; v <= topo; v += passo) {
      grade.appendChild(el("line", { x1: me, x2: L - md, y1: y(v), y2: y(v) }));
      eixo.appendChild(el("text", { x: me - 6, y: y(v) + 4, "text-anchor": "end" }, v));
    }
    const pulo = Math.ceil(rotulos.length / (L < 420 ? 4 : 8));
    rotulos.forEach((r, i) => {
      if (i % pulo === 0 || i === rotulos.length - 1)
        eixo.appendChild(el("text", { x: x(i), y: A - 8, "text-anchor": "middle" }, formatoRotulo(r)));
    });
    svg.appendChild(grade); svg.appendChild(eixo);

    // Rótulo direto no último ponto; se dois rótulos ficarem colados, afasta um do outro
    const ult = rotulos.length - 1;
    const posRotulo = series.map(s => y(s.valores[ult]) + 4);
    for (let i = 1; i < posRotulo.length; i++) {
      if (Math.abs(posRotulo[i] - posRotulo[i - 1]) < 13) posRotulo[i] = posRotulo[i - 1] + (posRotulo[i] >= posRotulo[i - 1] ? 13 : -13);
    }
    series.forEach((s, n) => {
      const d = s.valores.map((v, i) => `${i ? "L" : "M"}${x(i)},${y(v)}`).join(" ");
      svg.appendChild(el("path", { d, fill: "none", stroke: resolver(s.cor), "stroke-width": 2, "stroke-linejoin": "round", "stroke-linecap": "round" }));
      svg.appendChild(el("circle", { cx: x(ult), cy: y(s.valores[ult]), r: 4, fill: resolver(s.cor), stroke: resolver("var(--panel)"), "stroke-width": 2 }));
      svg.appendChild(el("text", { x: x(ult) + 8, y: posRotulo[n], class: "rotulo" }, s.nome));
    });

    // Cursor vertical + dica com os valores do ponto
    const cursor = el("line", { y1: mt, y2: A - mb, stroke: resolver("var(--line-2)"), "stroke-width": 1, visibility: "hidden" });
    svg.appendChild(cursor);
    const area = el("rect", { x: me, y: mt, width: L - me - md, height: A - mt - mb, fill: "transparent", tabindex: 0,
      "aria-label": "Passe o mouse para ver os valores de cada data" });
    let atual = rotulos.length - 1;
    const mostrar = (ev, i) => {
      atual = i;
      cursor.setAttribute("x1", x(i)); cursor.setAttribute("x2", x(i)); cursor.setAttribute("visibility", "visible");
      mostrarDica(ev, formatoRotulo(rotulos[i]), series.map(s => [s.nome, s.valores[i]]));
    };
    area.addEventListener("mousemove", ev => {
      const b = svg.getBoundingClientRect();
      const px = ((ev.clientX - b.left) / b.width) * L;
      const i = Math.max(0, Math.min(rotulos.length - 1, Math.round(((px - me) / (L - me - md)) * (rotulos.length - 1))));
      mostrar(ev, i);
    });
    area.addEventListener("keydown", ev => {
      if (ev.key === "ArrowLeft") atual = Math.max(0, atual - 1);
      else if (ev.key === "ArrowRight") atual = Math.min(rotulos.length - 1, atual + 1);
      else return;
      ev.preventDefault(); mostrar({ target: area }, atual);
    });
    area.addEventListener("focus", () => mostrar({ target: area }, atual));
    const sair = () => { cursor.setAttribute("visibility", "hidden"); esconderDica(); };
    area.addEventListener("mouseleave", sair); area.addEventListener("blur", sair);
    svg.appendChild(area);
    container.appendChild(svg);
  }

  /* Medidor circular de percentual (SLA). Estado sempre com ícone + texto. */
  function medidor(container, pct, titulo, medidos) {
    container.innerHTML = "";
    if (pct == null) {
      container.innerHTML = `<div class="medidor"><div class="info"><strong>—</strong><span>${UI.esc(titulo)}</span>
        <div class="estado-sla">${UI.icone("info")} Ainda sem tickets medidos</div></div></div>`;
      return;
    }
    const estado = pct >= 90 ? ["bom", "checkCircle", "Meta atingida (≥ 90%)", "var(--good)"]
      : pct >= 70 ? ["atencao", "timer", "Atenção (70–89%)", "var(--warning)"]
      : ["ruim", "alert", "Abaixo do esperado (< 70%)", "var(--critical)"];
    const r = 30, c = 2 * Math.PI * r;
    container.innerHTML = `<div class="medidor">
      <svg viewBox="0 0 80 80" width="76" height="76" aria-hidden="true">
        <circle cx="40" cy="40" r="${r}" fill="none" stroke="${resolver("var(--line)")}" stroke-width="8"/>
        <circle cx="40" cy="40" r="${r}" fill="none" stroke="${resolver(estado[3])}" stroke-width="8" stroke-linecap="round"
          stroke-dasharray="${(pct / 100) * c} ${c}" transform="rotate(-90 40 40)"/>
      </svg>
      <div class="info"><strong>${pct}%</strong><span>${UI.esc(titulo)} · ${medidos} medido(s)</span>
        <div class="estado-sla ${estado[0]}">${UI.icone(estado[1])} ${estado[2]}</div></div></div>`;
  }

  return { barras, linhas, medidor };
})();
