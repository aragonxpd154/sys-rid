/* SYS-RID 2.0 — comportamento da interface (sem dependências além de Chart.js/Leaflet) */
(function () {
  "use strict";
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => Array.from(el.querySelectorAll(s));
  const SR = (window.SR = window.SR || {});

  /* ---------- tema ---------- */
  const root = document.documentElement;
  function setTheme(t) {
    root.dataset.theme = t;
    try { localStorage.setItem("sysrid-theme", t); } catch (e) {}
    $$("[data-theme-icon]").forEach((u) => u.setAttribute("href", t === "light" ? "#i-moon" : "#i-sun"));
    SR.redrawCharts && SR.redrawCharts();
  }
  $$("[data-toggle-theme]").forEach((b) => b.addEventListener("click", () => setTheme(root.dataset.theme === "light" ? "dark" : "light")));
  setTheme(root.dataset.theme || "dark");

  /* ---------- relógio ---------- */
  const clock = $("[data-clock]");
  if (clock) {
    const tick = () => {
      const d = new Date();
      clock.textContent = d.toLocaleDateString("pt-BR", { weekday: "short", day: "2-digit", month: "2-digit" }) +
        " · " + d.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
    };
    tick(); setInterval(tick, 1000);
  }

  /* ---------- sidebar mobile / dropdown ---------- */
  const sb = $(".sidebar");
  $$("[data-menu]").forEach((b) => b.addEventListener("click", (e) => { e.stopPropagation(); sb && sb.classList.toggle("open"); }));
  document.addEventListener("click", (e) => {
    if (sb && sb.classList.contains("open") && !sb.contains(e.target)) sb.classList.remove("open");
    $$(".dropdown.open").forEach((d) => { if (!d.parentElement.contains(e.target)) d.classList.remove("open"); });
  });
  $$("[data-dropdown]").forEach((el) => el.addEventListener("click", (e) => {
    if (e.target.closest(".dropdown")) return;
    $(".dropdown", el).classList.toggle("open");
  }));

  /* ---------- flashes ---------- */
  $$(".flash").forEach((f) => {
    const close = () => f.remove();
    $(".x", f) && $(".x", f).addEventListener("click", close);
    if (!f.classList.contains("erro")) setTimeout(close, 6000);
  });

  /* ---------- confirmação ---------- */
  document.addEventListener("submit", (e) => {
    const msg = e.target.getAttribute("data-confirm");
    if (msg && !window.confirm(msg)) e.preventDefault();
  });

  /* ---------- linhas clicáveis ---------- */
  document.addEventListener("click", (e) => {
    const tr = e.target.closest("tr[data-href]");
    if (!tr || e.target.closest("a,button,form,input,select")) return;
    if (e.ctrlKey || e.metaKey) window.open(tr.dataset.href, "_blank"); else location.href = tr.dataset.href;
  });

  /* ---------- atalho "/" para busca ---------- */
  document.addEventListener("keydown", (e) => {
    if (e.key === "/" && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)) {
      const s = $(".search input"); if (s) { e.preventDefault(); s.focus(); }
    }
  });

  /* ---------- diálogos ---------- */
  $$("[data-open]").forEach((b) => b.addEventListener("click", () => { const d = $(b.dataset.open); d && d.showModal(); }));
  $$("dialog [data-close]").forEach((b) => b.addEventListener("click", () => b.closest("dialog").close()));

  /* ---------- filtro de equipamentos pelo abrigo selecionado ---------- */
  $$("select[data-abrigo-select]").forEach((ab) => {
    const eq = $(ab.dataset.abrigoSelect);
    if (!eq) return;
    const opts = $$("option", eq).map((o) => ({ el: o, abrigo: o.dataset.abrigo }));
    const apply = () => {
      const v = ab.value;
      opts.forEach(({ el, abrigo }) => {
        const show = !el.value || !v || abrigo === v;
        el.hidden = !show; el.disabled = !show;
      });
      const cur = eq.selectedOptions[0];
      if (cur && cur.disabled) eq.value = "";
    };
    ab.addEventListener("change", apply); apply();
  });

  /* ---------- OS já concluída (registro de demanda executada) ---------- */
  const jc = $("#ja_concluida");
  if (jc) {
    const box = $("#bloco-conclusao");
    const upd = () => { box.hidden = !jc.checked; };
    jc.addEventListener("change", upd); upd();
  }

  /* ---------- copiar ---------- */
  $$("[data-copy]").forEach((b) => b.addEventListener("click", () => {
    navigator.clipboard.writeText($(b.dataset.copy).textContent.trim());
    b.textContent = "Copiado!";
  }));

  /* ================= gráficos (Chart.js) ================= */
  const charts = [];
  const css = (v) => getComputedStyle(root).getPropertyValue(v).trim();
  function baseOptions(o) {
    const muted = css("--muted"), grid = css("--grid"), text = css("--text"), surface = css("--surface"), border = css("--border-strong");
    const horizontal = !!o.horizontal;
    const valueAxis = { beginAtZero: true, stacked: !!o.stacked, grid: { color: grid, drawTicks: false }, border: { display: false },
      ticks: { color: muted, padding: 8, precision: 0, font: { family: "Inter", size: 11 } } };
    const catAxis = { stacked: !!o.stacked, grid: { display: false }, border: { color: css("--axis") },
      ticks: { color: muted, padding: 6, font: { family: "Inter", size: 11 }, autoSkip: false,
        callback: function (v) { const l = this.getLabelForValue(v); return l.length > 18 ? l.slice(0, 17) + "…" : l; } } };
    return {
      responsive: true, maintainAspectRatio: false, animation: { duration: 300 },
      indexAxis: horizontal ? "y" : "x",
      interaction: { mode: "index", intersect: false },
      plugins: {
        legend: { display: false },
        tooltip: { backgroundColor: surface, titleColor: text, bodyColor: text, borderColor: border, borderWidth: 1,
          padding: 10, cornerRadius: 8, boxPadding: 4, usePointStyle: true,
          titleFont: { family: "Inter", weight: "600" }, bodyFont: { family: "Inter" },
          filter: (i) => i.raw !== 0 || !o.stacked,
          callbacks: o.money ? { label: (c) => ` ${c.dataset.label}: R$ ${Number(c.raw).toLocaleString("pt-BR", { minimumFractionDigits: 2 })}` } : {} },
      },
      scales: horizontal ? { x: valueAxis, y: catAxis } : { x: catAxis, y: valueAxis },
    };
  }
  function build(entry) {
    const { canvas, data, opts } = entry;
    const surface = css("--surface");
    const datasets = data.series.map((s) => ({
      label: s.label, data: s.data,
      backgroundColor: css(s.color || "--s1"), hoverBackgroundColor: css(s.color || "--s1"),
      borderColor: surface, borderWidth: opts.stacked ? { top: 2, bottom: 0, left: 0, right: 0 } : 0,
      borderRadius: opts.stacked ? 0 : 4, borderSkipped: false,
      maxBarThickness: opts.horizontal ? 18 : 34, categoryPercentage: .72, barPercentage: .9,
    }));
    if (opts.stacked && datasets.length) {
      // cantos arredondados apenas no topo da pilha
      datasets[datasets.length - 1].borderRadius = { topLeft: 4, topRight: 4, bottomLeft: 0, bottomRight: 0 };
    } else if (!opts.stacked) {
      datasets.forEach((d) => { d.borderRadius = 4; d.borderSkipped = "start"; });
    }
    if (entry.chart) entry.chart.destroy();
    entry.chart = new Chart(canvas, { type: "bar", data: { labels: data.labels, datasets }, options: baseOptions(opts) });
  }
  SR.bar = function (canvas, data, opts = {}) {
    if (!window.Chart || !canvas) return;
    const entry = { canvas, data, opts };
    charts.push(entry); build(entry);
  };
  SR.redrawCharts = () => {
    charts.forEach(build);
    (SR._geoLayers || []).forEach(([l, st]) => l.setStyle(st()));
  };

  /* ================= mapa (Leaflet) ================= */
  SR.map = function (el, pontos, cfg) {
    if (!window.L || !el) return;
    const centro = (cfg.centro || "-20.32,-40.55").split(",").map(Number);
    const m = L.map(el, { zoomControl: true, scrollWheelZoom: false, attributionControl: true }).setView(centro, 9);
    m.attributionControl.setPrefix('<a href="https://leafletjs.com" target="_blank" rel="noopener">Leaflet</a>');
    // Base offline: limites municipais do ES (funciona sem internet)
    let offline = !cfg.tiles, geoLyr = null;
    const geoStyle = () => ({ color: offline ? css("--border-strong") : "rgba(57,135,229,.45)", weight: offline ? 1 : .8,
      fillColor: css("--surface-3"), fillOpacity: offline ? .55 : 0 });
    fetch(cfg.geo || "/static/geo/es-municipios.geojson").then((r) => r.json()).then((gj) => {
      const lyr = L.geoJSON(gj, { style: geoStyle, interactive: true,
        onEachFeature: (f, l) => l.bindTooltip(f.properties.nome, { sticky: true, className: "mun-tip" }) });
      lyr.addTo(m); lyr.bringToBack(); geoLyr = lyr;
      m.attributionControl.addAttribution("Limites: IBGE");
      SR._geoLayers = (SR._geoLayers || []).concat([[lyr, geoStyle]]);
    }).catch(() => {});
    if (cfg.tiles) {
      let falhas = 0;
      const tiles = L.tileLayer(cfg.tiles, { maxZoom: 18, attribution: "© OpenStreetMap" }).addTo(m);
      tiles.on("tileerror", () => {
        if (++falhas === 4) {
          m.removeLayer(tiles); offline = true; geoLyr && geoLyr.setStyle(geoStyle());
          const n = document.createElement("div"); n.className = "map-off";
          n.textContent = "Modo offline — mapa base de municípios (IBGE)";
          el.appendChild(n);
        }
      });
    }
    const estados = { ok: "Sem OS em aberto", atencao: "OS em aberto", alerta: "OS de prioridade alta", critico: "OS crítica em aberto", off: "Desativado" };
    const bounds = [];
    pontos.forEach((p) => {
      const icon = L.divIcon({ className: "", html: `<div class="pin ${p.estado}"></div>`, iconSize: [16, 16], iconAnchor: [8, 8] });
      const mk = L.marker([p.lat, p.lng], { icon, title: p.nome }).addTo(m);
      mk.bindPopup(`<b>${p.nome}</b><br><span style="color:var(--muted)">${p.tipo}${p.cidade ? " · " + p.cidade : ""}</span>` +
        `<div style="margin-top:6px">${estados[p.estado]}${p.abertas ? ` (${p.abertas})` : ""} · ${p.equipamentos} equip.</div>` +
        `<div style="margin-top:8px"><a href="/abrigos/${p.id}">Abrir abrigo →</a></div>`);
      if (cfg.label) mk.bindTooltip(p.nome, { permanent: false, direction: "top", offset: [0, -8] });
      bounds.push([p.lat, p.lng]);
    });
    if (bounds.length > 1) m.fitBounds(bounds, { padding: [30, 30], maxZoom: 11 });
    else if (bounds.length === 1) m.setView(bounds[0], 11);
    el.addEventListener("click", () => m.scrollWheelZoom.enable(), { once: true });
    return m;
  };
})();
