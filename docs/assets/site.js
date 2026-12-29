/* The ledger site. Reads data/site.json (written by `bubble analyze`) and draws the
   ring, the path chart, the two-month book, rates and fear, and the ledger receipt.
   No libraries. Every number shown is a ratio of two levels in that file. */

(() => {
  "use strict";

  const SVG = "http://www.w3.org/2000/svg";
  const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const MINUS = "\u2212";
  const COLORS = {
    paper: "#eef2ea",
    sheet: "#f6f8f3",
    ruling: "#c5d3c0",
    ink: "#1c2433",
    blue: "#23439a",
    red: "#b42318",
    graphite: "#5b6470",
  };
  const SLEEVES = {
    circle: "the circle",
    capacity: "capacity",
    fabrication: "fabrication",
    named: "named",
  };
  // Benchmarks offered for comparison, in the order of the checkboxes.
  const COMPARE = [
    { ticker: "SPY", label: "S&P 500", dash: "", on: true },
    { ticker: "QQQ", label: "Nasdaq-100", dash: "7 4", on: false },
    { ticker: "SMH", label: "Semiconductors", dash: "", opacity: 0.75, on: true },
    { ticker: "IWM", label: "Small caps", dash: "2 3", on: false },
    { ticker: "AGG", label: "US bonds", dash: "12 4", on: false },
  ];

  const state = {
    data: null,
    period: "all",
    selected: null,
    compare: new Set(COMPARE.filter((c) => c.on).map((c) => c.ticker)),
    sort: { key: null, dir: "descending" },
    cursor: null,
    lane: null,
  };

  /* Formatting */

  function parseDay(iso) {
    const [y, m, d] = iso.split("-").map(Number);
    return { y, m, d };
  }
  function fmtDate(iso) {
    const { y, m, d } = parseDay(iso);
    return `${d} ${MONTHS[m - 1]} ${y}`;
  }
  function fmtShort(iso) {
    const { m, d } = parseDay(iso);
    return `${d} ${MONTHS[m - 1]}`;
  }
  function sign(value) {
    return value < 0 ? MINUS : "+";
  }
  function pct(value, digits = 1) {
    if (value == null || !isFinite(value)) return "\u2013";
    const text = Math.abs(value * 100).toFixed(digits);
    if (Number(text) === 0) return `${(0).toFixed(digits)}%`;
    return `${sign(value)}${text}%`;
  }
  function plainPct(value, digits = 1) {
    if (value == null || !isFinite(value)) return "\u2013";
    return `${(value * 100).toFixed(digits)}%`;
  }
  function money(value) {
    return `$${value.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  }
  function count(value) {
    return value.toLocaleString("en-US");
  }
  function tone(value) {
    if (value == null || !isFinite(value) || Math.abs(value) < 5e-5) return "";
    return value > 0 ? "gain" : "loss";
  }
  function stampTime(stamp) {
    const [h, m] = stamp.split(":").map(Number);
    const hour = ((h + 11) % 12) + 1;
    return `${hour}:${String(m).padStart(2, "0")} ${h < 12 ? "am" : "pm"}`;
  }
  function snapshotWhen(id) {
    // 20261218T151515Z
    const iso = `${id.slice(0, 4)}-${id.slice(4, 6)}-${id.slice(6, 8)}`;
    return `${fmtDate(iso)}, ${id.slice(9, 11)}:${id.slice(11, 13)} UTC`;
  }

  /* DOM helpers */

  function el(tag, attrs = {}, children = []) {
    const node = document.createElement(tag);
    for (const [key, value] of Object.entries(attrs)) {
      if (value == null || value === false) continue;
      if (key === "text") node.textContent = value;
      else if (key === "class") node.className = value;
      else node.setAttribute(key, value === true ? "" : value);
    }
    for (const child of [].concat(children)) {
      if (child == null) continue;
      node.append(child instanceof Node ? child : document.createTextNode(child));
    }
    return node;
  }
  function svg(tag, attrs = {}, children = []) {
    const node = document.createElementNS(SVG, tag);
    for (const [key, value] of Object.entries(attrs)) {
      if (value == null || value === false) continue;
      if (key === "text") node.textContent = value;
      else node.setAttribute(key, value);
    }
    for (const child of [].concat(children)) if (child) node.append(child);
    return node;
  }
  function clear(node) {
    while (node.firstChild) node.firstChild.remove();
  }
  function figure(text, cls = "") {
    return el("span", { class: `figure ${cls}`.trim(), text });
  }

  /* Periods and returns */

  function periods(data) {
    return [
      { key: "day", label: "Day", sessions: 1 },
      { key: "week", label: "Week", sessions: 5 },
      { key: "month", label: "Month", sessions: 21 },
      { key: "quarter", label: "3 months", sessions: 63 },
      { key: "year", label: "Year", sessions: 252 },
      { key: "all", label: `Since ${fmtDate(data.meta.anchor)}`, sessions: null },
    ];
  }
  function startIndex(data, key) {
    const period = periods(data).find((p) => p.key === key);
    const last = data.sessions.length - 1;
    if (!period.sessions) return 0;
    return Math.max(0, last - period.sessions);
  }
  // Return of an aligned series from `from` to its last value. A series that starts
  // after `from` is measured from its own first value.
  function periodReturn(levels, from) {
    let start = null;
    for (let i = from; i < levels.length; i += 1) {
      if (levels[i] != null) {
        start = i;
        break;
      }
    }
    let end = null;
    for (let i = levels.length - 1; i >= 0; i -= 1) {
      if (levels[i] != null) {
        end = i;
        break;
      }
    }
    if (start == null || end == null || end <= start) return { ret: null, start };
    return { ret: levels[end] / levels[start] - 1, start };
  }
  function seriesFor(data, ticker) {
    if (ticker === "INDEX") return { ticker, name: data.meta.index_name, levels: data.index };
    return (
      data.names.find((n) => n.ticker === ticker) || data.benchmarks.find((b) => b.ticker === ticker) || null
    );
  }

  /* Colour: mix paper toward ink by the size of the move. */

  function hex(color) {
    const n = parseInt(color.slice(1), 16);
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  }
  function mix(a, b, t) {
    const [ar, ag, ab] = hex(a);
    const [br, bg, bb] = hex(b);
    const c = (x, y) => Math.round(x + (y - x) * t);
    return `rgb(${c(ar, br)} ${c(ag, bg)} ${c(ab, bb)})`;
  }
  function inkFor(value, cap) {
    if (value == null) return { fill: COLORS.sheet, stroke: COLORS.ruling };
    const t = Math.min(1, Math.abs(value) / cap);
    const ink = value >= 0 ? COLORS.blue : COLORS.red;
    return { fill: mix(COLORS.paper, ink, 0.1 + 0.9 * Math.sqrt(t)), stroke: ink };
  }

  /* Headline */

  function renderLede(data) {
    const last = data.index[data.index.length - 1];
    const spy = seriesFor(data, "SPY");
    const spyRet = periodReturn(spy.levels, 0).ret;
    const h1 = document.getElementById("headline");
    clear(h1);
    h1.append(
      `$100 put into the ${data.meta.index_name} on ${fmtDate(data.meta.anchor)} was worth `,
      figure(money(last)),
      ` at the close on ${fmtDate(data.meta.last)}.`,
    );
    const deck = document.getElementById("deck");
    clear(deck);
    deck.append(
      "The same $100 in the S&P 500 was worth ",
      figure(money(100 * (1 + spyRet))),
      ".",
    );
  }

  /* Period control */

  function renderPeriods(data) {
    const field = document.getElementById("periods");
    for (const period of periods(data)) {
      const input = el("input", {
        type: "radio",
        name: "period",
        value: period.key,
        checked: period.key === state.period,
      });
      input.addEventListener("change", () => {
        state.period = period.key;
        state.cursor = null;
        renderRing(data, false);
        renderChart(data);
      });
      field.append(el("label", {}, [input, el("span", { text: period.label })]));
    }
  }

  /* The ring */

  function renderRing(data, first) {
    const ring = document.getElementById("ring");
    clear(ring);
    // On a narrow screen the 640-unit drawing is shown at about half size, so its
    // type is set larger in drawing units to stay readable.
    const shown = ring.clientWidth || 640;
    const compact = shown < 480;
    ring.setAttribute("viewBox", compact ? "10 44 620 556" : "24 60 592 542");
    const px = (n) => (n * 620) / shown; // n screen pixels, in drawing units
    const size = compact
      ? { ticker: Math.max(26, px(12.5)), step: 0, label: Math.max(25, px(12.5)), compare: Math.max(24, px(12)) }
      : { ticker: 16, value: 15, step: 18, label: 17, compare: 16 };
    const cx = 320;
    const cy = 320;
    const radius = 206;
    const from = startIndex(data, state.period);
    const names = data.names.filter((n) => !n.in_index_until);
    const returns = names.map((n) => periodReturn(n.levels, from).ret);
    const cap = Math.max(1e-6, ...returns.filter((r) => r != null).map(Math.abs));

    // Slots round the circle: one per name, and a gap between sleeves.
    const GAP = 0.85;
    const slots = [];
    let position = 0;
    names.forEach((n, i) => {
      if (i > 0 && n.sleeve !== names[i - 1].sleeve) position += GAP;
      slots.push(position);
      position += 1;
    });
    const total = position + GAP;
    const angleOf = (slot) => -Math.PI / 2 + ((slot + 0.5 + GAP / 2) / total) * Math.PI * 2;
    const at = (angle, r) => [cx + Math.cos(angle) * r, cy + Math.sin(angle) * r];

    ring.append(svg("circle", { class: "track", cx, cy, r: radius }));

    // Sleeve arcs, inside the track, each named along its arc.
    const sleeves = [];
    names.forEach((n, i) => {
      const lastSleeve = sleeves[sleeves.length - 1];
      if (!lastSleeve || lastSleeve.key !== n.sleeve) sleeves.push({ key: n.sleeve, first: i, last: i });
      else lastSleeve.last = i;
    });
    const arcRadius = radius - 40;
    sleeves.forEach((sleeve, s) => {
      // A one-name sleeve is its own gap on the ring, and needs no arc.
      if (sleeve.first === sleeve.last) return;
      const a0 = angleOf(slots[sleeve.first]) - 0.32 / total * Math.PI * 2;
      const a1 = angleOf(slots[sleeve.last]) + 0.32 / total * Math.PI * 2;
      const mid = (a0 + a1) / 2;
      const lower = Math.sin(mid) > 0.25;
      const [x0, y0] = at(a0, arcRadius);
      const [x1, y1] = at(a1, arcRadius);
      const large = a1 - a0 > Math.PI ? 1 : 0;
      ring.append(
        svg("path", { class: "sleeve-arc", d: `M${x0},${y0} A${arcRadius},${arcRadius} 0 ${large} 1 ${x1},${y1}` }),
      );
      // Text runs along a slightly smaller arc, reversed on the lower half so it reads upright.
      const type = compact ? Math.max(22, px(12)) : 14;
      const tr = lower ? arcRadius - 7 : arcRadius - 5 - type * 0.75;
      // The text path runs past the arc at both ends, so a long name on a short arc is not cut.
      const slack = Math.min(0.3, (Math.PI * 1.9 - (a1 - a0)) / 2);
      const [tx0, ty0] = at(lower ? a1 + slack : a0 - slack, tr);
      const [tx1, ty1] = at(lower ? a0 - slack : a1 + slack, tr);
      const wide = a1 - a0 + 2 * slack > Math.PI ? 1 : 0;
      const id = `sleeve-${s}`;
      ring.append(
        svg("path", {
          id,
          d: `M${tx0},${ty0} A${tr},${tr} 0 ${wide} ${lower ? 0 : 1} ${tx1},${ty1}`,
          fill: "none",
        }),
      );
      const text = svg("text", { class: "sleeve-name", "font-size": type });
      text.append(svg("textPath", { href: `#${id}`, startOffset: "50%", "text-anchor": "middle", text: SLEEVES[sleeve.key] || sleeve.key }));
      ring.append(text);
    });

    // Centre: the index over the period beside the S&P 500, or a picked company beside the index.
    const index = periodReturn(data.index, from).ret;
    const spy = periodReturn(seriesFor(data, "SPY").levels, from).ret;
    const picked = state.selected ? data.names.find((n) => n.ticker === state.selected) : null;
    const centre = picked
      ? { value: periodReturn(picked.levels, from).ret, label: picked.name, compare: `Index ${pct(index)}` }
      : { value: index, label: data.meta.index_name, compare: `S&P 500 ${pct(spy)}` };
    ring.append(
      svg("text", { class: `centre-value ${tone(centre.value)}`, x: cx, y: cy + 8, "text-anchor": "middle", text: pct(centre.value) }),
      svg("text", { class: "centre-label", x: cx, y: cy + 40, "text-anchor": "middle", "font-size": size.label, text: centre.label }),
      svg("text", { class: "centre-compare", x: cx, y: cy + 44 + size.compare, "text-anchor": "middle", "font-size": size.compare, text: centre.compare }),
    );

    if (first) ring.classList.add("inking");
    names.forEach((n, i) => {
      const angle = angleOf(slots[i]);
      const [x, y] = at(angle, radius);
      const value = returns[i];
      const ink = inkFor(value, cap);
      const listedLate = value != null && periodReturn(n.levels, from).start > from;
      const label = `${n.name}, ${value == null ? "no prints in this period" : pct(value)}${listedLate ? ", from its first close" : ""}`;
      const node = svg("g", {
        class: "node",
        role: "button",
        tabindex: 0,
        "aria-pressed": String(state.selected === n.ticker),
        "aria-label": label,
        "data-ticker": n.ticker,
        style: `--i:${i}`,
      });
      node.append(
        svg("circle", { class: "hit", cx: x, cy: y, r: 28 }),
        svg("circle", { class: "halo", cx: x, cy: y, r: 21 }),
        svg("circle", { class: "dot", cx: x, cy: y, r: 15, fill: ink.fill, stroke: ink.stroke }),
      );
      const cos = Math.cos(angle);
      const anchor = cos > 0.12 ? "start" : cos < -0.12 ? "end" : "middle";
      const [lx, ly] = at(angle, radius + 30);
      const vertical = Math.sin(angle);
      const lines = compact ? 1 : 2;
      const block = size.ticker + size.step * (lines - 1);
      const baseY =
        anchor === "middle"
          ? vertical < 0
            ? ly - block + size.ticker * 0.75
            : ly + size.ticker * 0.75
          : ly - block / 2 + size.ticker * 0.72 + vertical * 6;
      node.append(
        svg("text", {
          class: "ticker",
          x: lx,
          y: baseY,
          "text-anchor": anchor,
          "font-size": size.ticker,
          text: compact && listedLate ? `${n.ticker}*` : n.ticker,
        }),
      );
      if (!compact) {
        node.append(
          svg("text", {
            class: `value ${tone(value)}`,
            x: lx,
            y: baseY + size.step,
            "text-anchor": anchor,
            "font-size": size.value,
            text: value == null ? "\u2013" : `${pct(value)}${listedLate ? "*" : ""}`,
          }),
        );
      }
      const pick = () => select(n.ticker);
      node.addEventListener("click", pick);
      node.addEventListener("keydown", (event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          pick();
        }
      });
      ring.append(node);
    });
    if (first) setTimeout(() => ring.classList.remove("inking"), 1400);

    const late = names.some((n, i) => returns[i] != null && periodReturn(n.levels, from).start > from);
    const caption = document.getElementById("ring-caption");
    caption.textContent =
      "Each mark is one company, inked blue for a gain and red for a loss, darker for a larger move. " +
      (compact ? "Tap one to read its return and follow its path below." : "Pick one to follow its path below.") +
      (late ? " An asterisk marks a company that listed inside the period, measured from its first close." : "");
  }

  function select(ticker) {
    const data = state.data;
    state.selected = state.selected === ticker ? null : ticker;
    const focused = document.activeElement && document.activeElement.closest && document.activeElement.closest("#ring .node");
    renderRing(data, false);
    if (focused) document.querySelector(`#ring .node[data-ticker="${ticker}"]`)?.focus();
    for (const row of document.querySelectorAll("#book tr.pickable")) markRow(row);
    renderChart(data);
  }

  /* The path chart */

  function renderCompare() {
    const field = document.getElementById("compare");
    for (const c of COMPARE) {
      const input = el("input", { type: "checkbox", value: c.ticker, checked: state.compare.has(c.ticker) });
      input.addEventListener("change", () => {
        if (input.checked) state.compare.add(c.ticker);
        else state.compare.delete(c.ticker);
        renderChart(state.data);
      });
      field.append(el("label", {}, [input, el("span", { text: `${c.label} (${c.ticker})` })]));
    }
  }

  // Lines for the chart: [{key, label, levels (rebased to 100), style}], plus x labels.
  function chartLines(data) {
    const lines = [];
    const wanted = [
      { ticker: "INDEX", label: "Index", cls: "index", color: COLORS.blue, width: 2.5, dash: "" },
      ...(state.selected
        ? [{ ticker: state.selected, label: state.selected, cls: "name", color: COLORS.ink, width: 1.75, dash: "" }]
        : []),
      ...COMPARE.filter((c) => state.compare.has(c.ticker)).map((c) => ({
        ticker: c.ticker,
        label: c.ticker,
        cls: "bench",
        color: COLORS.graphite,
        width: 1.4,
        dash: c.dash,
        opacity: c.opacity,
      })),
    ];
    if (state.period === "day" && data.day) {
      const day = data.day;
      const xs = ["prior close", ...day.stamps];
      for (const w of wanted) {
        const moves = w.ticker === "INDEX" ? day.index : day.series[w.ticker];
        if (!moves) continue;
        lines.push({ ...w, values: [100, ...moves.map((m) => 100 * (1 + m))] });
      }
      return {
        lines,
        xs,
        when: (i) => (i === 0 ? `Close before ${fmtDate(day.session)}` : `${fmtDate(day.session)}, ${stampTime(xs[i])} bar`),
        log: false,
        ticks: (n) => {
          const out = [];
          xs.forEach((stamp, i) => {
            if (i > 0 && stamp.endsWith(":00")) out.push({ i, text: stampTime(stamp).replace(":00", "") });
          });
          return out;
        },
      };
    }
    const from = startIndex(data, state.period);
    const xs = data.sessions.slice(from);
    for (const w of wanted) {
      const series = seriesFor(data, w.ticker);
      if (!series) continue;
      const slice = series.levels.slice(from);
      const first = slice.find((v) => v != null);
      if (first == null) continue;
      lines.push({ ...w, values: slice.map((v) => (v == null ? null : (v / first) * 100)) });
    }
    return {
      lines,
      xs,
      when: (i) => `Close on ${fmtDate(xs[i])}`,
      log: state.period === "all",
      ticks: () => dateTicks(xs),
    };
  }

  function dateTicks(xs) {
    const out = [];
    const span = xs.length;
    let lastKey = null;
    xs.forEach((iso, i) => {
      const { y, m, d } = parseDay(iso);
      let key;
      let text;
      if (span > 300) {
        key = y;
        text = String(y);
      } else if (span > 70) {
        key = `${y}-${Math.floor((m - 1) / 3)}`;
        text = m === 1 ? `${MONTHS[m - 1]} ${y}` : MONTHS[m - 1];
        if ((m - 1) % 3 !== 0) key = lastKey;
      } else if (span > 12) {
        key = `${y}-${m}`;
        text = MONTHS[m - 1];
      } else {
        key = iso;
        text = `${d} ${MONTHS[m - 1]}`;
      }
      if (key !== lastKey && (i > 0 || span <= 12)) out.push({ i, text });
      lastKey = key;
    });
    return out;
  }

  // Drop axis labels that would sit closer than `gap` pixels to the last one kept.
  function spaced(ticks, x, gap) {
    const out = [];
    for (const t of ticks) {
      if (!out.length || x(t.i) - x(out[out.length - 1].i) >= gap) out.push(t);
    }
    return out;
  }

  function niceTicks(min, max, log) {
    if (log) {
      const out = [];
      const steps = [1, 2, 5];
      for (let p = Math.floor(Math.log10(min)) - 1; p <= Math.ceil(Math.log10(max)); p += 1) {
        for (const s of steps) {
          const v = s * 10 ** p;
          if (v >= min && v <= max) out.push(v);
        }
      }
      return out;
    }
    const range = max - min || 1;
    const raw = range / 5;
    const mag = 10 ** Math.floor(Math.log10(raw));
    const step = [1, 2, 2.5, 5, 10].map((s) => s * mag).find((s) => s >= raw);
    const out = [];
    for (let v = Math.ceil(min / step) * step; v <= max + 1e-9; v += step) out.push(Number(v.toFixed(6)));
    return out;
  }

  function renderChart(data) {
    const chart = document.getElementById("chart");
    const width = Math.max(200, chart.clientWidth || chart.parentNode.clientWidth);
    const narrow = width < 560;
    const height = narrow ? 300 : 420;
    const { lines, xs, when, log, ticks } = chartLines(data);
    const endText = (line) => {
      // On the narrowest phones the line carries its name only; the figures are in the readout.
      if (width < 300) return line.label;
      const v = [...line.values].reverse().find((value) => value != null);
      return `${line.label} ${pct(v / 100 - 1, narrow ? 0 : 1)}`;
    };
    const longest = Math.max(0, ...lines.map((line) => endText(line).length));
    const margin = { top: 12, right: 14 + longest * 7.2, bottom: 30, left: 44 };
    chart.setAttribute("viewBox", `0 0 ${width} ${height}`);
    chart.setAttribute("height", height);
    clear(chart);

    const values = lines.flatMap((l) => l.values.filter((v) => v != null));
    let min = Math.min(100, ...values);
    let max = Math.max(100, ...values);
    if (log) {
      min /= 1.06;
      max *= 1.06;
    } else {
      const pad = (max - min) * 0.06 || 1;
      min -= pad;
      max += pad;
    }
    const innerW = width - margin.left - margin.right;
    const innerH = height - margin.top - margin.bottom;
    const x = (i) => margin.left + (xs.length <= 1 ? 0 : (i / (xs.length - 1)) * innerW);
    const y = log
      ? (v) => margin.top + (1 - (Math.log(v) - Math.log(min)) / (Math.log(max) - Math.log(min))) * innerH
      : (v) => margin.top + (1 - (v - min) / (max - min)) * innerH;

    const grid = svg("g", { class: "grid" });
    for (const v of niceTicks(min, max, log)) {
      grid.append(
        svg("line", { x1: margin.left, x2: width - margin.right, y1: y(v), y2: y(v), class: v === 100 ? "base" : "" }),
        svg("text", { x: margin.left - 8, y: y(v) + 5, "text-anchor": "end", text: count(Math.round(v * 100) / 100) }),
      );
    }
    for (const t of spaced(ticks(), x, 56)) {
      grid.append(svg("text", { x: x(t.i), y: height - 8, "text-anchor": "middle", text: t.text }));
    }
    chart.append(grid);

    const paths = svg("g");
    // Benchmarks under the selected name, both under the index.
    const order = [...lines].sort((a, b) => rank(a) - rank(b));
    for (const line of order) {
      let d = "";
      let pen = false;
      line.values.forEach((v, i) => {
        if (v == null) {
          pen = false;
          return;
        }
        d += `${pen ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`;
        pen = true;
      });
      paths.append(
        svg("path", {
          class: "series",
          d,
          stroke: line.color,
          "stroke-width": line.width,
          "stroke-dasharray": line.dash || null,
          "stroke-opacity": line.opacity || null,
        }),
      );
    }
    chart.append(paths);

    // Each line is named at its end; labels are pushed apart so they do not overlap.
    const ends = lines
      .map((line) => {
        const lastIndex = line.values.length - 1 - [...line.values].reverse().findIndex((v) => v != null);
        const v = line.values[lastIndex];
        return { line, y: y(v), v, x: x(lastIndex) };
      })
      .sort((a, b) => a.y - b.y);
    for (let i = 1; i < ends.length; i += 1) {
      if (ends[i].y - ends[i - 1].y < 16) ends[i].y = ends[i - 1].y + 16;
    }
    for (const end of ends) {
      chart.append(
        svg("text", {
          class: `end-label ${end.line.cls}`,
          x: width - margin.right + 6,
          y: end.y + 5,
          text: endText(end.line),
        }),
      );
    }

    const cursor = svg("g", { class: "cursor" });
    chart.append(cursor);

    const showAt = (i) => {
      clear(cursor);
      const cx = x(i);
      cursor.append(svg("line", { x1: cx, x2: cx, y1: margin.top, y2: height - margin.bottom }));
      for (const line of lines) {
        const v = line.values[i];
        if (v == null) continue;
        cursor.append(svg("circle", { cx, cy: y(v), r: 3.5, fill: line.color }));
      }
      renderReadout(lines, i, when(i));
    };
    const last = xs.length - 1;
    const index = state.cursor == null ? last : Math.min(state.cursor, last);
    renderReadout(lines, index, when(index));
    if (state.cursor != null) showAt(index);

    const toIndex = (event) => {
      const box = chart.getBoundingClientRect();
      const px = ((event.clientX - box.left) / box.width) * width;
      return Math.max(0, Math.min(last, Math.round(((px - margin.left) / innerW) * last)));
    };
    chart.onpointermove = (event) => {
      state.cursor = toIndex(event);
      showAt(state.cursor);
    };
    chart.onpointerleave = () => {
      state.cursor = null;
      clear(cursor);
      renderReadout(lines, last, when(last));
    };
    chart.onkeydown = (event) => {
      const step = event.shiftKey ? 10 : 1;
      let i = state.cursor == null ? last : state.cursor;
      if (event.key === "ArrowLeft") i = Math.max(0, i - step);
      else if (event.key === "ArrowRight") i = Math.min(last, i + step);
      else if (event.key === "Home") i = 0;
      else if (event.key === "End") i = last;
      else if (event.key === "Escape") {
        state.cursor = null;
        clear(cursor);
        renderReadout(lines, last, when(last));
        return;
      } else return;
      event.preventDefault();
      state.cursor = i;
      showAt(i);
      document.getElementById("chart-said").textContent = [...document.getElementById("readout").children]
        .map((node) => node.textContent)
        .join(", ");
    };

    const note = document.getElementById("path-note");
    const p = periods(data).find((q) => q.key === state.period);
    note.textContent =
      state.period === "day" && data.day
        ? `The last session, ${fmtDate(data.day.session)}, bar by bar: each line is that 15-minute bar\u2019s close against the previous session\u2019s close. The index line weights each company as the index did that day.`
        : state.period === "all"
          ? `From ${fmtDate(data.meta.anchor)}, each line set to 100. Log scale, so equal heights are equal percentage moves.`
          : `The last ${p.sessions === 1 ? "session" : `${p.sessions} sessions`}, each line set to 100 at the start.` +
            (state.selected ? "" : " Pick a company in the ring or the table to add its line.");
    chart.setAttribute(
      "aria-label",
      `The index against the market. ${lines.map((l) => `${l.label} ${pct(l.values[l.values.length - 1] / 100 - 1)}`).join(", ")}.`,
    );
  }

  function rank(line) {
    return line.cls === "bench" ? 0 : line.cls === "name" ? 1 : 2;
  }

  function renderReadout(lines, i, when) {
    const box = document.getElementById("readout");
    clear(box);
    box.append(el("span", { class: "when", text: when }));
    for (const line of lines) {
      const v = line.values[i];
      const change = v == null ? null : v / 100 - 1;
      const name = line.ticker === "INDEX" ? state.data.meta.index_name : seriesFor(state.data, line.ticker)?.name || line.label;
      box.append(
        el("span", { class: "item" }, [
          el("b", { text: name }),
          " ",
          el("span", { class: tone(change), text: pct(change) }),
        ]),
      );
    }
  }

  /* The two-month book */

  const COLUMNS = [
    { key: "ret", label: "Return", fmt: (r) => pct(r.ret), toned: true },
    { key: "path", label: "Path", sortable: false },
    { key: "vol", label: "Volatility", fmt: (r) => plainPct(r.vol, 0) },
    { key: "max_drawdown", label: "Deepest fall", fmt: (r) => pct(r.max_drawdown) },
    { key: "best", label: "Best session", fmt: (r) => r.best, day: true },
    { key: "worst", label: "Worst session", fmt: (r) => r.worst, day: true },
    { key: "intraday_range", label: "Day range", fmt: (r) => plainPct(r.intraday_range) },
  ];

  function renderBook(data) {
    const recent = data.recent;
    document.getElementById("recent-title").textContent =
      recent.months === 2 ? "The last two months" : `The last ${recent.months} months`;
    document.getElementById("recent-note").textContent =
      `From the close on ${fmtDate(recent.base)} to the close on ${fmtDate(recent.last)}: ${recent.sessions} sessions. ` +
      "A company that listed inside the window is measured from its first close. Pick a company to add its line to the chart above.";
    const table = document.getElementById("book");
    for (const old of table.querySelectorAll("thead, tbody")) old.remove();

    const head = el("thead");
    const headRow = el("tr", {}, [el("th", { scope: "col", text: "Series" })]);
    for (const column of COLUMNS) {
      const th = el("th", { scope: "col" });
      if (column.sortable === false) th.textContent = column.label;
      else {
        if (state.sort.key === column.key) th.setAttribute("aria-sort", state.sort.dir);
        const button = el("button", { type: "button", text: column.label, "data-sort": column.key });
        button.addEventListener("click", () => {
          if (state.sort.key === column.key) state.sort.dir = state.sort.dir === "descending" ? "ascending" : "descending";
          else state.sort = { key: column.key, dir: "descending" };
          renderBook(data);
          // The header is rebuilt, so put the keyboard back where it was.
          document.querySelector(`#book [data-sort="${column.key}"]`).focus();
        });
        th.append(button);
      }
      headRow.append(th);
    }
    head.append(headRow);
    table.append(head);

    const from = data.sessions.indexOf(recent.base);
    const groups = [
      { label: null, rows: recent.rows.filter((r) => r.kind === "index") },
      { label: "Companies", rows: recent.rows.filter((r) => r.kind === "constituent") },
      { label: "Benchmarks", rows: recent.rows.filter((r) => r.kind === "benchmark") },
    ];
    for (const group of groups) {
      const body = el("tbody");
      if (group.label) {
        body.append(el("tr", { class: "group" }, [el("th", { scope: "rowgroup", colspan: COLUMNS.length + 1, text: group.label })]));
      }
      const rows = [...group.rows];
      if (state.sort.key) {
        const keyOf = (r) => {
          const v = r[state.sort.key];
          return Array.isArray(v) ? v[1] : v;
        };
        rows.sort((a, b) => {
          const av = keyOf(a);
          const bv = keyOf(b);
          if (av == null) return 1;
          if (bv == null) return -1;
          return state.sort.dir === "descending" ? bv - av : av - bv;
        });
      }
      for (const row of rows) body.append(bookRow(data, row, from));
      table.append(body);
    }
  }

  function bookRow(data, row, from) {
    const isName = row.kind === "constituent";
    const tr = el("tr", {
      class: [isName ? "pickable" : "", row.kind === "index" ? "index-row" : ""].join(" ").trim() || null,
      "data-ticker": row.ticker,
    });
    const label = row.kind === "index" ? data.meta.index_name : row.name;
    const left = isName && seriesFor(data, row.ticker).in_index_until;
    tr.append(
      el("th", { scope: "row" }, [
        isName
          ? el("button", { type: "button", class: "ticker", text: row.ticker, "aria-label": `${row.ticker}, ${label}${left ? `, left the index on ${fmtDate(left)}` : ""}` })
          : el("span", { class: "ticker", text: row.kind === "index" ? "Index" : row.ticker }),
        row.kind === "index" ? null : el("span", { class: "name", text: label }),
        left ? el("span", { class: "left", text: `left ${fmtDate(left)}` }) : null,
      ]),
    );
    const series = seriesFor(data, row.ticker);
    for (const column of COLUMNS) {
      const td = el("td");
      if (column.key === "path") {
        td.append(spark(series ? series.levels.slice(from) : [], row.ret));
      } else if (column.day) {
        const value = column.fmt(row);
        if (value) {
          td.append(el("span", { class: tone(value[1]), text: pct(value[1]) }), el("span", { class: "when", text: fmtShort(value[0]) }));
        } else td.append(el("span", { class: "none", text: "\u2013" }));
      } else {
        const text = column.fmt(row);
        td.append(el("span", { class: column.toned ? tone(row[column.key]) : text === "\u2013" ? "none" : "", text }));
      }
      tr.append(td);
    }
    if (isName) {
      // The button is the control; a click anywhere else on the row does the same.
      tr.addEventListener("click", (event) => {
        if (!event.target.closest("a")) select(row.ticker);
      });
      markRow(tr);
    }
    return tr;
  }

  // The chart a pick changes is a long way up the page, so the picked row links to it.
  function markRow(tr) {
    const picked = tr.dataset.ticker === state.selected;
    tr.classList.toggle("picked", picked);
    tr.querySelector("button.ticker").setAttribute("aria-pressed", String(picked));
    tr.querySelector(".see")?.remove();
    if (picked) tr.querySelector("th").append(el("a", { class: "see", href: "#path", text: "See its path" }));
  }

  function spark(levels, ret) {
    const w = 120;
    const h = 26;
    const node = svg("svg", { class: "spark", width: w, height: h, viewBox: `0 0 ${w} ${h}`, "aria-hidden": "true" });
    const values = levels.filter((v) => v != null);
    if (values.length < 2) return node;
    const min = Math.min(...values);
    const max = Math.max(...values);
    const first = values[0];
    const y = (v) => 2 + (1 - (v - min) / (max - min || 1)) * (h - 4);
    const step = w / (levels.length - 1);
    let d = "";
    let pen = false;
    levels.forEach((v, i) => {
      if (v == null) {
        pen = false;
        return;
      }
      d += `${pen ? "L" : "M"}${(i * step).toFixed(1)},${y(v).toFixed(1)}`;
      pen = true;
    });
    node.append(
      svg("line", { x1: 0, x2: w, y1: y(first), y2: y(first), stroke: COLORS.ruling, "stroke-dasharray": "2 2" }),
      svg("path", { d, fill: "none", stroke: ret < 0 ? COLORS.red : COLORS.blue, "stroke-width": 1.4 }),
    );
    return node;
  }

  /* Rates and fear */

  function smallChart(node, sessions, values, opts) {
    const width = Math.max(200, node.clientWidth || node.parentNode.clientWidth - 48);
    const height = 220;
    node.setAttribute("viewBox", `0 0 ${width} ${height}`);
    node.setAttribute("height", height);
    clear(node);
    const present = values.filter((v) => v != null);
    const min = opts.min ?? Math.min(...present) - 0.2;
    const max = opts.max ?? Math.max(...present) + 0.2;
    const marks = (opts.ticks || niceTicks(min, max, false)).map((v) => ({ v, text: opts.tickFmt ? opts.tickFmt(v) : String(v) }));
    const longest = Math.max(...marks.map((m) => m.text.length));
    const margin = { top: 10, right: opts.right || 12, bottom: 26, left: 10 + longest * 7.5 };
    const innerW = width - margin.left - margin.right;
    const innerH = height - margin.top - margin.bottom;
    const x = (i) => margin.left + (i / (sessions.length - 1)) * innerW;
    const y = (v) => margin.top + (1 - (v - min) / (max - min)) * innerH;
    const grid = svg("g", { class: "grid" });
    if (opts.bands) {
      for (const band of opts.bands) {
        grid.append(
          svg("rect", {
            x: margin.left,
            width: innerW,
            y: y(band.to),
            height: y(band.from) - y(band.to),
            fill: band.fill,
          }),
          svg("text", {
            class: "band",
            x: width - margin.right + 6,
            y: (y(band.to) + y(band.from)) / 2 + 4,
            text: band.label,
            fill: band.ink,
          }),
        );
      }
    }
    for (const { v, text } of marks) {
      grid.append(
        svg("line", { x1: margin.left, x2: width - margin.right, y1: y(v), y2: y(v) }),
        svg("text", { x: margin.left - 6, y: y(v) + 5, "text-anchor": "end", text }),
      );
    }
    for (const t of spaced(dateTicks(sessions), x, 48)) {
      grid.append(svg("text", { x: x(t.i), y: height - 6, "text-anchor": "middle", text: t.text }));
    }
    node.append(grid);
    let d = "";
    let pen = false;
    values.forEach((v, i) => {
      if (v == null) return; // a missing day (a bond-market holiday) is bridged
      d += `${pen ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`;
      pen = true;
    });
    node.append(svg("path", { class: "series", d, stroke: opts.color, "stroke-width": 1.5 }));
    const lastIndex = values.length - 1 - [...values].reverse().findIndex((v) => v != null);
    node.append(svg("circle", { cx: x(lastIndex), cy: y(values[lastIndex]), r: 3.5, fill: opts.color }));
  }

  function renderRates(data) {
    const dgs10 = data.rates.dgs10;
    const change = data.rates.changes.find((c) => c.series === "DGS10");
    const meta = data.meta;
    const note = document.getElementById("rates-note");
    clear(note);
    if (change) {
      note.append(
        `From ${change.from.toFixed(2)}% on ${fmtDate(change.start)} to ${change.to.toFixed(2)}% on ${fmtDate(change.end)}, `,
        el("b", { text: `${change.change_bp >= 0 ? "+" : MINUS}${Math.abs(Math.round(change.change_bp))} basis points` }),
        ". ",
      );
    }
    if (meta.corr_10y != null) {
      const c = meta.corr_10y;
      const how =
        Math.abs(c) < 0.1
          ? "shows almost no link with it day to day, on average"
          : c > 0
            ? "tended to rise on days the yield rose"
            : "tended to fall on days the yield rose";
      note.append(
        `The index ${how}: the correlation of its daily return with the daily change in the yield was ${c.toFixed(2).replace("-", MINUS)} over ${count(meta.corr_10y_n)} sessions. This does not measure the slower pull of rates on what companies are worth.`,
      );
    }
    smallChart(document.getElementById("yield-chart"), data.sessions, dgs10, {
      color: COLORS.ink,
      tickFmt: (v) => `${v}%`,
    });

    const curve = document.getElementById("curve");
    clear(curve);
    const tenors = { DGS3MO: "3-month bill", DGS2: "2-year note", DGS10: "10-year note", DGS30: "30-year bond" };
    const changes = data.rates.changes;
    if (changes.length) {
      curve.append(
        el("caption", { class: "visually-hidden", text: `Treasury par yields on ${fmtDate(changes[0].start)} and ${fmtDate(changes[0].end)}` }),
        el("thead", {}, [
          el("tr", {}, [
            el("th", { scope: "col", text: "Treasury" }),
            el("th", { scope: "col", text: fmtDate(changes[0].start) }),
            el("th", { scope: "col", text: fmtDate(changes[0].end) }),
            el("th", { scope: "col", text: "Change" }),
          ]),
        ]),
        el(
          "tbody",
          {},
          changes.map((c) =>
            el("tr", {}, [
              el("td", { text: tenors[c.series] || c.series }),
              el("td", { text: `${c.from.toFixed(2)}%` }),
              el("td", { text: `${c.to.toFixed(2)}%` }),
              el("td", { text: `${c.change_bp >= 0 ? "+" : MINUS}${Math.abs(Math.round(c.change_bp))} bp` }),
            ]),
          ),
        ),
      );
    }

    const fear = data.fear;
    const fearNote = document.getElementById("fear-note");
    clear(fearNote);
    if (fear.last) {
      fearNote.append(
        `CNN\u2019s 0 to 100 gauge of market mood. On ${fmtDate(fear.last.session)} it read `,
        el("b", { text: `${fear.last.score.toFixed(1)}, ${fear.last.rating}` }),
        ".",
      );
    }
    smallChart(document.getElementById("fear-chart"), data.sessions, fear.score, {
      color: COLORS.ink,
      min: 0,
      max: 100,
      ticks: [0, 25, 50, 75, 100],
      right: 88,
      bands: [
        { from: 0, to: 25, fill: tint(COLORS.red, 0.14), ink: COLORS.red, label: "extreme fear" },
        { from: 25, to: 45, fill: tint(COLORS.red, 0.06), ink: COLORS.red, label: "fear" },
        { from: 45, to: 55, fill: "transparent", ink: COLORS.graphite, label: "neutral" },
        { from: 55, to: 75, fill: tint(COLORS.blue, 0.06), ink: COLORS.blue, label: "greed" },
        { from: 75, to: 100, fill: tint(COLORS.blue, 0.13), ink: COLORS.blue, label: "extreme greed" },
      ],
    });

    const table = document.getElementById("followed");
    clear(table);
    const order = ["extreme fear", "fear", "neutral", "greed", "extreme greed", "any day"];
    const rows = [...fear.buckets].sort((a, b) => order.indexOf(a.rating) - order.indexOf(b.rating));
    table.append(
      el("caption", {
        class: "visually-hidden",
        text: `Average index return over the ${fear.horizon} sessions after a day in each mood`,
      }),
      el("thead", {}, [
        el("tr", {}, [
          el("th", { scope: "col", text: "On a day of" }),
          el("th", { scope: "col", text: "Days" }),
          el("th", { scope: "col", text: `Index, next ${fear.horizon} sessions` }),
        ]),
      ]),
      el(
        "tbody",
        {},
        rows.map((r) =>
          el("tr", { class: r.rating === "any day" ? "total" : null }, [
            el("td", { text: r.rating }),
            el("td", { text: count(r.sessions) }),
            el("td", {}, [el("span", { class: tone(r.mean_forward_return), text: pct(r.mean_forward_return, 2) })]),
          ]),
        ),
      ),
    );
    const standsOut = rows.filter((r) => r.t != null && Math.abs(r.t) > fear.stands_out).map((r) => r.rating);
    document.getElementById("followed-note").textContent =
      `The last row is the average after any rated day. ` +
      (standsOut.length
        ? `Beyond what chance would usually give, ${listWords(standsOut)} differ${standsOut.length === 1 ? "s" : ""} from the other days.`
        : `No mood differs from the other days by more than chance could give, once the overlap between the ${fear.horizon}-session windows and the five comparisons are allowed for.`);
  }

  /* Bubble tests */

  // Index of the session on or after an ISO date (sessions are sorted ISO strings).
  function sessionAt(sessions, iso) {
    let lo = 0;
    let hi = sessions.length - 1;
    if (iso > sessions[hi]) return hi;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (sessions[mid] < iso) lo = mid + 1;
      else hi = mid;
    }
    return lo;
  }
  function tint(color, a) {
    const [r, g, b] = hex(color);
    return `rgb(${r} ${g} ${b} / ${a})`;
  }
  function episodeText(e) {
    const span = `${fmtDate(e.start)} to ${e.ongoing ? "now" : fmtDate(e.end)}`;
    return `${span} (${e.sessions} sessions, ${pct(e.ret)})`;
  }
  function listWords(items) {
    if (items.length <= 1) return items.join("");
    return `${items.slice(0, -1).join("; ")} and ${items[items.length - 1]}`;
  }

  const WORDS = ["no times", "once", "twice", "three times", "four times", "five times", "six times"];

  // The index's own episodes, entered on the ruled lines.
  function renderEpisodes(data, own) {
    const table = document.getElementById("explosive-episodes");
    clear(table);
    table.hidden = !own.length;
    if (!own.length) return;
    table.append(
      el("caption", { class: "visually-hidden", text: `Episodes of the ${data.meta.index_name}` }),
      el("thead", {}, [
        el("tr", {}, ["From", "To", "Sessions", "Return"].map((text) => el("th", { scope: "col", text }))),
      ]),
      el(
        "tbody",
        {},
        own.map((e) =>
          el("tr", {}, [
            el("td", { text: fmtDate(e.start) }),
            el("td", { text: e.ongoing ? "now" : fmtDate(e.end) }),
            el("td", { text: count(e.sessions) }),
            el("td", {}, [el("span", { class: tone(e.ret), text: pct(e.ret) })]),
          ]),
        ),
      ),
    );
  }

  function renderExplosiveLede(data) {
    const ex = data.explosive;
    const meta = data.meta;
    const node = document.getElementById("explosive-lede");
    clear(node);
    const index = ex.rows.find((r) => r.ticker === "INDEX");
    const own = ex.episodes.filter((e) => e.ticker === "INDEX");
    const rising = own.filter((e) => e.direction === "rising");
    const falling = own.filter((e) => e.direction === "falling");
    renderEpisodes(data, own);
    node.append(
      `A bubble, in the sense of Phillips, Shi and Yu, is a stretch where prices grow faster than a random walk could carry them. At each session the test fits every window of at least ${ex.window} sessions that ends there and keeps the most explosive. `,
    );
    if (!index || !index.tested) {
      node.append(`The ${meta.index_name} does not yet have enough sessions to test.`);
      return;
    }
    const share = (p) => `${Math.round(p * 100)}%`;
    // The whole history first: it is the one test that is not repeated every day.
    if (ex.index_p != null) {
      const plain = index.passes ? "above" : "below";
      node.append(
        el("b", {
          text:
            ex.index_p < 0.05 && index.passes
              ? `Over its whole history, the ${meta.index_name} did grow faster than chance would explain. `
              : `Over its whole history, the ${meta.index_name} does not clearly pass. `,
        }),
        `Its highest reading, ${index.gsadf.toFixed(2)}, is ${plain} the ${index.gsadf_cv.toFixed(2)} that 95% of plain random walks stay under. Of walks given the index\u2019s own calm and stormy spells, ${share(ex.index_p)} reach it. `,
      );
    }
    if (rising.length) {
      node.append(
        `Day by day, it crossed the 95% line and stayed above it for at least ${ex.min_sessions} sessions ${WORDS[rising.length] || `${rising.length} times`}. `,
      );
      if (ex.one_episode != null) {
        node.append(
          `That is weak evidence, because the line is tested again every day: ${share(ex.one_episode)} of random walks this long show at least one such episode` +
            (own.length > 1 && index.chance != null ? `, and ${share(index.chance)} show at least ${["", "one", "two", "three", "four", "five", "six"][own.length] || own.length}. ` : ". "),
        );
      }
    } else {
      node.append(`Day by day, it has not crossed the 95% line for ${ex.min_sessions} sessions running. `);
    }
    if (falling.length) node.append(`It also ran through ${falling.length} accelerating fall${falling.length === 1 ? "" : "s"}. `);
    const now = index.now;
    node.append(
      now === "rising"
        ? `It is in a rising episode now.`
        : now === "falling"
          ? `It is in an accelerating fall now.`
          : `On ${fmtDate(meta.last)} it is in no episode.`,
    );
  }

  function renderExplosiveChart(data) {
    const ex = data.explosive;
    const node = document.getElementById("explosive-chart");
    const sessions = data.sessions;
    const width = Math.max(200, node.clientWidth || node.parentNode.clientWidth);
    const narrow = width < 560;
    const top = narrow ? 190 : 250;
    const gap = 34;
    const bottom = narrow ? 130 : 160;
    const margin = { top: 22, right: narrow ? 54 : 74, bottom: 30, left: 44 };
    const height = margin.top + top + gap + bottom + margin.bottom;
    node.setAttribute("viewBox", `0 0 ${width} ${height}`);
    node.setAttribute("height", height);
    clear(node);
    const innerW = width - margin.left - margin.right;
    const x = (i) => margin.left + (i / (sessions.length - 1)) * innerW;

    // Top pane: the index on a log scale.
    const levels = data.index;
    const lmin = Math.min(...levels) / 1.06;
    const lmax = Math.max(...levels) * 1.06;
    const y1 = (v) => margin.top + (1 - (Math.log(v) - Math.log(lmin)) / (Math.log(lmax) - Math.log(lmin))) * top;
    // Bottom pane: the statistic against its critical value.
    const b0 = margin.top + top + gap;
    const stats = ex.index_stat.concat(ex.index_cv).filter((v) => v != null);
    const smin = Math.min(...stats) - 0.2;
    const smax = Math.max(...stats) + 0.2;
    const y2 = (v) => b0 + (1 - (v - smin) / (smax - smin)) * bottom;

    const shade = svg("g", {});
    for (const e of ex.episodes.filter((e) => e.ticker === "INDEX")) {
      const a = x(sessionAt(sessions, e.start));
      const b = x(sessionAt(sessions, e.end));
      const fill = e.direction === "falling" ? tint(COLORS.red, 0.12) : tint(COLORS.blue, 0.12);
      for (const [y0, h] of [
        [margin.top, top],
        [b0, bottom],
      ]) {
        shade.append(
          svg("rect", { x: a, y: y0, width: Math.max(2, b - a), height: h, fill }, [
            svg("title", { text: `${e.direction === "falling" ? "Accelerating fall" : "Rising episode"}: ${episodeText(e)}` }),
          ]),
        );
      }
    }
    node.append(shade);

    const grid = svg("g", { class: "grid" });
    for (const v of niceTicks(lmin, lmax, true)) {
      grid.append(
        svg("line", { x1: margin.left, x2: width - margin.right, y1: y1(v), y2: y1(v) }),
        svg("text", { x: margin.left - 6, y: y1(v) + 5, "text-anchor": "end", text: count(v) }),
      );
    }
    for (const v of niceTicks(smin, smax, false)) {
      grid.append(
        svg("line", { x1: margin.left, x2: width - margin.right, y1: y2(v), y2: y2(v) }),
        svg("text", { x: margin.left - 6, y: y2(v) + 5, "text-anchor": "end", text: String(v).replace("-", MINUS) }),
      );
    }
    for (const t of spaced(dateTicks(sessions), x, 48)) {
      grid.append(svg("text", { x: x(t.i), y: height - 6, "text-anchor": "middle", text: t.text }));
    }
    grid.append(
      svg("text", { class: "pane-label", x: margin.left, y: margin.top - 8, text: `${data.meta.index_name}, log scale` }),
      svg("text", { class: "pane-label", x: margin.left, y: b0 - 8, text: "Test statistic (BSADF)" }),
    );
    node.append(grid);

    const line = (values, y) => {
      let d = "";
      let pen = false;
      values.forEach((v, i) => {
        if (v == null) {
          pen = false;
          return;
        }
        d += `${pen ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`;
        pen = true;
      });
      return d;
    };
    node.append(
      svg("path", { class: "series", d: line(levels, y1), stroke: COLORS.blue, "stroke-width": 2 }),
      svg("path", { class: "series", d: line(ex.index_cv, y2), stroke: COLORS.graphite, "stroke-width": 1.5, "stroke-dasharray": "6 4" }),
      svg("path", { class: "series", d: line(ex.index_stat, y2), stroke: COLORS.ink, "stroke-width": 1.5 }),
    );
    const last = sessions.length - 1;
    const end = (text, y, fill) =>
      svg("text", { class: "end-label", x: x(last) + 6, y: y + 4, fill, text });
    const stat = ex.index_stat[last];
    const cv = ex.index_cv[last];
    const labels = [];
    if (stat != null) labels.push({ y: y2(stat), text: "statistic", fill: COLORS.ink });
    if (cv != null) labels.push({ y: y2(cv), text: "95% line", fill: COLORS.graphite });
    if (labels.length === 2 && Math.abs(labels[0].y - labels[1].y) < 16) {
      const mid = (labels[0].y + labels[1].y) / 2;
      const up = labels[0].y < labels[1].y ? 0 : 1;
      labels[up].y = mid - 8;
      labels[1 - up].y = mid + 8;
    }
    for (const l of labels) node.append(end(l.text, l.y, l.fill));
    node.append(end(count(Math.round(levels[last])), y1(levels[last]), COLORS.blue));
  }

  function renderLanes(data) {
    const ex = data.explosive;
    const node = document.getElementById("lanes");
    const sessions = data.sessions;
    const width = Math.max(200, node.clientWidth || node.parentNode.clientWidth);
    const narrow = width < 560;
    const row = narrow ? 26 : 24;
    const margin = { top: 6, right: 12, bottom: 30, left: narrow ? 52 : 62 };
    const rows = ex.rows;
    const height = margin.top + rows.length * row + 10 + margin.bottom;
    node.setAttribute("viewBox", `0 0 ${width} ${height}`);
    node.setAttribute("height", height);
    clear(node);
    const innerW = width - margin.left - margin.right;
    const x = (i) => margin.left + (i / (sessions.length - 1)) * innerW;
    const grid = svg("g", { class: "grid" });
    for (const t of spaced(dateTicks(sessions), x, 48)) {
      grid.append(
        svg("line", { x1: x(t.i), x2: x(t.i), y1: margin.top, y2: height - margin.bottom + 4 }),
        svg("text", { x: x(t.i), y: height - 6, "text-anchor": "middle", text: t.text }),
      );
    }
    node.append(grid);

    let offset = margin.top;
    rows.forEach((r, k) => {
      // A small gap sets the index apart from the names, and the names from the benchmarks.
      if (k > 0 && r.kind !== rows[k - 1].kind) offset += 5;
      const yMid = offset + row / 2;
      offset += row;
      const own = ex.episodes.filter((e) => e.ticker === r.ticker);
      const lane = svg("g", { class: "lane" });
      const labelClass = `lane-label${r.kind === "index" ? " index" : ""}${r.tested ? "" : " short"}`;
      lane.append(
        svg("text", {
          class: labelClass,
          x: margin.left - 8,
          y: yMid + 5,
          "text-anchor": "end",
          text: r.kind === "index" ? "Index" : r.ticker,
        }),
      );
      if (!r.tested) {
        lane.append(
          svg("text", { class: "lane-label short", x: margin.left + 4, y: yMid + 5, text: "too few sessions to test", "paint-order": "stroke", stroke: COLORS.sheet, "stroke-width": 6 }),
        );
      } else {
        const from = x(sessionAt(sessions, r.first) + ex.window);
        lane.append(
          svg("line", {
            x1: Math.min(from, x(sessions.length - 1)),
            x2: x(sessions.length - 1),
            y1: yMid,
            y2: yMid,
            stroke: COLORS.ruling,
            "stroke-width": 1,
          }),
        );
        for (const e of own) {
          const a = x(sessionAt(sessions, e.start));
          const b = x(sessionAt(sessions, e.end));
          lane.append(
            svg("rect", {
              x: a,
              y: yMid - row * 0.3,
              width: Math.max(3, b - a),
              height: row * 0.6,
              fill: tint(e.direction === "falling" ? COLORS.red : COLORS.blue, r.passes ? 1 : 0.18),
              stroke: e.direction === "falling" ? COLORS.red : COLORS.blue,
              "stroke-width": 1,
            }, [svg("title", { text: `${r.ticker === "INDEX" ? data.meta.index_name : r.name}: ${e.direction === "falling" ? "accelerating fall" : "rising"}, ${episodeText(e)}` })]),
          );
        }
      }
      if (r.tested) {
        const label = `${r.kind === "index" ? data.meta.index_name : r.name}: ${own.length} episode${own.length === 1 ? "" : "s"}, whole history ${r.passes ? "above" : "below"} its 95% line`;
        lane.setAttribute("tabindex", "0");
        lane.setAttribute("role", "button");
        lane.setAttribute("aria-label", label);
        lane.setAttribute("aria-pressed", state.lane === r.ticker ? "true" : "false");
        lane.classList.add("pickable");
        const pick = () => {
          state.lane = state.lane === r.ticker ? null : r.ticker;
          renderLanes(data);
          const again = node.querySelector(`[data-ticker="${r.ticker}"]`);
          if (again) again.focus();
        };
        lane.dataset.ticker = r.ticker;
        lane.addEventListener("click", pick);
        lane.addEventListener("keydown", (event) => {
          if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            pick();
          }
        });
        // A transparent hit area so the whole row answers a tap, not only its marks.
        lane.prepend(svg("rect", { x: 0, y: yMid - row / 2, width, height: row, fill: "transparent" }));
      }
      node.append(lane);
    });
    renderLanesNote(data);
  }

  function renderLanesNote(data) {
    const ex = data.explosive;
    const note = document.getElementById("lanes-note");
    clear(note);
    const pick = state.lane && ex.rows.find((r) => r.ticker === state.lane);
    if (!pick) {
      const rising = ex.episodes.filter((e) => e.direction === "rising").length;
      const falling = ex.episodes.length - rising;
      const names = ex.rows.filter((r) => r.kind === "constituent");
      const tested = names.filter((r) => r.tested).length;
      note.append(
        `The same test on each of the ${tested} names with enough history and on three market benchmarks: `,
        el("b", { class: "gain", text: `${rising} rising episode${rising === 1 ? "" : "s"}` }),
        " in blue, ",
        el("b", { class: "loss", text: `${falling} accelerating fall${falling === 1 ? "" : "s"}` }),
        ` in red. Solid marks belong to the ${ex.rows.filter((r) => r.passes).length} series, of ${ex.rows.filter((r) => r.tested).length}, whose highest reading beats 95% of plain random walks. Outlined marks belong to the rest, which the test cannot tell from chance over their whole history. A name\u2019s line starts once it has a full window. Choose a row for its episodes.`,
      );
      return;
    }
    const own = ex.episodes.filter((e) => e.ticker === pick.ticker);
    const who = pick.kind === "index" ? data.meta.index_name : `${pick.name} (${pick.ticker})`;
    note.append(el("b", { text: who }), ": ");
    if (!own.length) note.append("no episode so far. ");
    else note.append(listWords(own.map((e) => `${e.direction === "falling" ? "a fall" : "a rise"} ${episodeText(e)}`)), ". ");
    note.append(
      `Its highest reading${pick.passes && pick.peak_direction === "falling" ? ", reached in a fall," : ""} is ${pick.gsadf.toFixed(2).replace("-", MINUS)}, ${pick.passes ? "above" : "below"} the ${pick.gsadf_cv.toFixed(2)} that 95% of plain random walks stay under.`,
      pick.chance == null ? "" : ` ${Math.round(pick.chance * 100)}% of random walks this long show at least ${own.length} episode${own.length === 1 ? "" : "s"}.`,
    );
  }

  function renderStretch(data) {
    const ex = data.explosive;
    const breadthNow = [...ex.breadth].reverse().find((v) => v != null);
    const stretchNow = [...ex.index_stretch].reverse().find((v) => v != null);
    const breadthNote = document.getElementById("breadth-note");
    clear(breadthNote);
    breadthNote.append(
      `The share of the index\u2019s names trading above their own ${ex.stretch_sessions}-session average. On ${fmtDate(data.meta.last)}: `,
      el("b", { text: plainPct(breadthNow, 0) }),
      ".",
    );
    smallChart(document.getElementById("breadth-chart"), data.sessions, ex.breadth, {
      color: COLORS.ink,
      min: 0,
      max: 1,
      ticks: [0, 0.25, 0.5, 0.75, 1],
      tickFmt: (v) => `${Math.round(v * 100)}%`,
    });
    const stretchNote = document.getElementById("stretch-note");
    clear(stretchNote);
    stretchNote.append(
      `How far the index sits from its own ${ex.stretch_sessions}-session average. On ${fmtDate(data.meta.last)}: `,
      el("b", { class: tone(stretchNow), text: pct(stretchNow) }),
      ".",
    );
    const present = ex.index_stretch.filter((v) => v != null);
    smallChart(document.getElementById("stretch-chart"), data.sessions, ex.index_stretch, {
      color: COLORS.blue,
      min: Math.min(0, ...present) - 0.05,
      max: Math.max(0, ...present) + 0.05,
      tickFmt: (v) => (v === 0 ? "0" : `${v > 0 ? "+" : MINUS}${Math.round(Math.abs(v) * 100)}%`),
    });
    const key = document.getElementById("explosive-key");
    clear(key);
    key.append(
      `Critical values come from ${count(ex.reps)} simulated random walks, so the 95% line rises with the number of windows searched. A marginal episode can come or go with the simulation. An episode is not a forecast, and the test says nothing about when a run ends. The `,
      el("a", { href: "https://github.com/Exios66/bubble-tracker/blob/main/docs/methodology.md", text: "methodology" }),
      " gives the method and its limits.",
    );
  }

  function renderExplosive(data) {
    if (!data.explosive) {
      document.getElementById("explosive").hidden = true;
      return;
    }
    renderExplosiveLede(data);
    renderExplosiveChart(data);
    renderLanes(data);
    renderStretch(data);
  }

  /* The ledger receipt */

  function renderKept(data) {
    const meta = data.meta;
    const pulls = document.getElementById("pulls");
    clear(pulls);
    // Newest first, and only the latest few: the list grows by one every trading day.
    const all = meta.snapshots.map((id, i) => ({ id, i })).reverse();
    all.slice(0, 6).forEach(({ id, i }) => {
      pulls.append(
        el("li", {}, [el("span", { class: "n", text: `${i + 1}.` }), el("span", { class: "when", text: snapshotWhen(id) })]),
      );
    });
    if (all.length > 6) {
      pulls.append(
        el("li", { class: "earlier" }, [
          el("a", {
            href: "https://github.com/Exios66/bubble-tracker/tree/main/data/snapshots",
            text: `${count(all.length - 6)} earlier ${all.length === 7 ? "pull" : "pulls"}`,
          }),
        ]),
      );
    }
    const rows = {
      "bars.csv": [meta.counts.bars, "daily bars"],
      "returns.csv": [meta.counts.returns, "daily returns"],
      "dividends.csv": [meta.counts.dividends, "dividends"],
      "intraday.csv": [meta.counts.intraday, "15-minute bars"],
      "yields.csv": [meta.counts.yields, "yield points"],
      "fear.csv": [meta.counts.fear, "Fear & Greed days"],
      "fear_components.csv": [meta.counts.components, "component readings"],
      "revisions.csv": [meta.revisions, "revisions"],
    };
    const hashes = document.getElementById("hashes");
    clear(hashes);
    for (const [file, digest] of Object.entries(meta.files)) {
      const rowsOf = rows[file];
      hashes.append(
        el("div", {}, [
          el("dt", {}, [file, rowsOf ? el("div", { class: "rows", text: `${count(rowsOf[0])} ${rowsOf[1]}` }) : null]),
          el("dd", { text: digest, title: `SHA-256 of ${file}` }),
        ]),
      );
    }
    const by = Object.entries(meta.revisions_by_field);
    const revisions = document.getElementById("revisions-note");
    if (meta.revisions === 0) revisions.textContent = "No sealed value has been restated so far.";
    else {
      const kinds = by.map(([key, n]) => describeRevision(key, n));
      const list = kinds.length > 1 ? `${kinds.slice(0, -1).join(", ")} and ${kinds[kinds.length - 1]}` : kinds[0];
      const untouched = by.every(([key]) => key.endsWith(" volume") || /^(fear|component) /.test(key));
      revisions.textContent =
        `So far a later pull has disagreed with ${count(meta.revisions)} sealed ${meta.revisions === 1 ? "value" : "values"}: ${list}.` +
        (untouched ? " No price, return or yield has been restated." : "");
    }
    document.getElementById("build-note").textContent =
      `Sealed through ${fmtDate(meta.last)}. Last pull ${snapshotWhen(meta.snapshot_id)}. The ledger is refreshed after each US market close.`;
  }
  function describeRevision(key, n) {
    const [kind, field] = key.split(" ");
    const known = {
      "bar volume": "daily volume",
      "intraday volume": "15-minute volume",
      "fear score": "Fear & Greed score",
      "component value": "Fear & Greed component reading",
    };
    const what = known[key] || (kind === "return" ? "daily return" : `${{ bar: "daily", intraday: "15-minute" }[kind] || kind} ${field}`);
    const small = ["", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"];
    return `${small[n] || count(n)} ${what}${n === 1 ? "" : "s"}`;
  }

  /* The ruling. Prose is set on a 28px line; a chart or table can be any height, so
     each one is followed by enough space to bring the next line back onto the ruling. */

  function keepToTheLine() {
    const LINE = 28;
    const settle = (node) => {
      const height = node.getBoundingClientRect().height;
      node.style.marginBottom = `${Math.ceil((height + 20) / LINE) * LINE - height}px`;
    };
    const watch = new ResizeObserver((entries) => entries.forEach((entry) => settle(entry.target)));
    for (const node of document.querySelectorAll(".ruled .section > :is(.panel, .pair, .table-wrap)")) watch.observe(node);
  }

  /* Start */

  async function start() {
    let data;
    try {
      const response = await fetch("data/site.json", { cache: "no-cache" });
      if (!response.ok) throw new Error(`data/site.json answered ${response.status}`);
      data = await response.json();
    } catch (error) {
      document.documentElement.classList.add("no-data");
      const lede = document.querySelector(".lede > div");
      lede.append(
        el("p", {
          class: "noscript",
          text: `The figures could not be loaded (${error.message}). Reload the page; if it persists, the same numbers are in the repository's results folder.`,
        }),
      );
      return;
    }
    state.data = data;
    renderLede(data);
    renderPeriods(data);
    renderCompare();
    renderRing(data, true);
    renderChart(data);
    renderExplosive(data);
    renderBook(data);
    renderRates(data);
    renderKept(data);
    keepToTheLine();

    let pending = null;
    const redraw = () => {
      pending = null;
      renderRing(data, false);
      renderChart(data);
      if (data.explosive) {
        renderExplosiveChart(data);
        renderLanes(data);
        renderStretch(data);
      }
      renderRates(data);
    };
    let lastWidth = window.innerWidth;
    window.addEventListener("resize", () => {
      if (window.innerWidth === lastWidth || pending) return;
      lastWidth = window.innerWidth;
      pending = requestAnimationFrame(redraw);
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();
