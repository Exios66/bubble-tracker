/* AI Build-out Ledger. Reads data/site.json (written by `bubble analyze`) and draws the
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
    { ticker: "SMH", label: "Semiconductors", dash: "", opacity: 0.5, on: true },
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
      `$100 spread evenly across the AI financing circle on ${fmtDate(data.meta.anchor)} was worth `,
      figure(money(last)),
      ` at the close on ${fmtDate(data.meta.last)}.`,
    );
    const deck = document.getElementById("deck");
    clear(deck);
    deck.append(
      "Re-spread evenly at every month\u2019s end. The same $100 in the S&P 500 was worth ",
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
    const compact = (ring.clientWidth || 640) < 480;
    const size = compact
      ? { ticker: 26, step: 0, label: 25, compare: 24 }
      : { ticker: 16, value: 15, step: 18, label: 17, compare: 16 };
    const cx = 320;
    const cy = 320;
    const radius = 206;
    const from = startIndex(data, state.period);
    const names = data.names;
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
      const tr = lower ? arcRadius - 8 : arcRadius - 12;
      const [tx0, ty0] = at(lower ? a1 : a0, tr);
      const [tx1, ty1] = at(lower ? a0 : a1, tr);
      const id = `sleeve-${s}`;
      ring.append(
        svg("path", {
          id,
          d: `M${tx0},${ty0} A${tr},${tr} 0 ${large} ${lower ? 0 : 1} ${tx1},${ty1}`,
          fill: "none",
        }),
      );
      const text = svg("text", { class: "sleeve-name", dy: lower ? "0.9em" : "0", "font-size": compact ? 22 : 14 });
      text.append(svg("textPath", { href: `#${id}`, startOffset: "50%", "text-anchor": "middle", text: SLEEVES[sleeve.key] || sleeve.key }));
      ring.append(text);
    });

    // Centre: the index over the period beside the S&P 500, or a picked company beside the index.
    const index = periodReturn(data.index, from).ret;
    const spy = periodReturn(seriesFor(data, "SPY").levels, from).ret;
    const picked = state.selected ? names.find((n) => n.ticker === state.selected) : null;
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
        svg("circle", { class: "halo", cx: x, cy: y, r: 21 }),
        svg("circle", { class: "dot", cx: x, cy: y, r: 15, fill: ink.fill, stroke: ink.stroke }),
      );
      const cos = Math.cos(angle);
      const anchor = cos > 0.12 ? "start" : cos < -0.12 ? "end" : "middle";
      const [lx, ly] = at(angle, radius + 28);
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
    for (const row of document.querySelectorAll("#book tr.pickable")) {
      row.setAttribute("aria-selected", String(row.dataset.ticker === state.selected));
    }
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
    const width = Math.max(320, chart.clientWidth || chart.parentNode.clientWidth);
    const narrow = width < 560;
    const height = narrow ? 300 : 420;
    const { lines, xs, when, log, ticks } = chartLines(data);
    const endText = (line) => {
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
    };

    const note = document.getElementById("path-note");
    const p = periods(data).find((q) => q.key === state.period);
    note.textContent =
      state.period === "day"
        ? `The last session, ${fmtDate(data.day.session)}, bar by bar: each line is that 15-minute bar\u2019s close against the previous session\u2019s close. The index line weights each company as the index did that day.`
        : state.period === "all"
          ? `From ${fmtDate(data.meta.anchor)}, each line set to 100. Log scale, so equal heights are equal percentage moves.`
          : `The last ${p.sessions} sessions, each line set to 100 at the start.` +
            (state.selected ? "" : " Pick a company in the ring or the table to add its line.");
    chart.setAttribute(
      "aria-label",
      `Chart. ${lines.map((l) => `${l.label} ${pct(l.values[l.values.length - 1] / 100 - 1)}`).join(", ")}.`,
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
      "A company that listed inside the window is measured from its first close. Pick a row to add its line to the chart above.";
    const table = document.getElementById("book");
    for (const old of table.querySelectorAll("thead, tbody")) old.remove();

    const head = el("thead");
    const headRow = el("tr", {}, [el("th", { scope: "col", text: "Series" })]);
    for (const column of COLUMNS) {
      const th = el("th", { scope: "col" });
      if (column.sortable === false) th.textContent = column.label;
      else {
        if (state.sort.key === column.key) th.setAttribute("aria-sort", state.sort.dir);
        const button = el("button", { type: "button", text: column.label });
        button.addEventListener("click", () => {
          if (state.sort.key === column.key) state.sort.dir = state.sort.dir === "descending" ? "ascending" : "descending";
          else state.sort = { key: column.key, dir: "descending" };
          renderBook(data);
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
      "aria-selected": isName ? String(state.selected === row.ticker) : null,
    });
    const label = row.kind === "index" ? data.meta.index_name : row.name;
    tr.append(
      el("th", { scope: "row" }, [
        el("span", { class: "ticker", text: row.kind === "index" ? "Index" : row.ticker }),
        row.kind === "index" ? null : el("span", { class: "name", text: label }),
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
      tr.tabIndex = 0;
      tr.addEventListener("click", () => select(row.ticker));
      tr.addEventListener("keydown", (event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          select(row.ticker);
        }
      });
    }
    return tr;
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
    const width = Math.max(280, node.clientWidth || node.parentNode.clientWidth - 48);
    const height = 220;
    const margin = { top: 10, right: opts.right || 12, bottom: 26, left: 36 };
    node.setAttribute("viewBox", `0 0 ${width} ${height}`);
    node.setAttribute("height", height);
    clear(node);
    const innerW = width - margin.left - margin.right;
    const innerH = height - margin.top - margin.bottom;
    const present = values.filter((v) => v != null);
    const min = opts.min ?? Math.min(...present) - 0.2;
    const max = opts.max ?? Math.max(...present) + 0.2;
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
    for (const v of opts.ticks || niceTicks(min, max, false)) {
      grid.append(
        svg("line", { x1: margin.left, x2: width - margin.right, y1: y(v), y2: y(v) }),
        svg("text", { x: margin.left - 6, y: y(v) + 5, "text-anchor": "end", text: opts.tickFmt ? opts.tickFmt(v) : String(v) }),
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
      note.append(
        `The index barely moved with it: the correlation of its daily return with the daily change in the yield was ${meta.corr_10y.toFixed(2).replace("-", MINUS)} over ${count(meta.corr_10y_n)} sessions.`,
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
    const tint = (color, a) => {
      const [r, g, b] = hex(color);
      return `rgb(${r} ${g} ${b} / ${a})`;
    };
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
    const order = ["extreme fear", "fear", "neutral", "greed", "extreme greed"];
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
          el("tr", {}, [
            el("td", { text: r.rating }),
            el("td", { text: count(r.sessions) }),
            el("td", {}, [el("span", { class: tone(r.mean_forward_return), text: pct(r.mean_forward_return, 2) })]),
          ]),
        ),
      ),
    );
  }

  /* The ledger receipt */

  function renderKept(data) {
    const meta = data.meta;
    const pulls = document.getElementById("pulls");
    clear(pulls);
    meta.snapshots.forEach((id, i) => {
      pulls.append(
        el("li", {}, [el("span", { class: "n", text: `${i + 1}.` }), el("span", { class: "when", text: snapshotWhen(id) })]),
      );
    });
    const rows = {
      "bars.csv": [meta.counts.bars, "daily bars"],
      "returns.csv": [meta.counts.returns, "daily returns"],
      "intraday.csv": [meta.counts.intraday, "15-minute bars"],
      "yields.csv": [meta.counts.yields, "yield points"],
      "fear.csv": [meta.counts.fear, "Fear & Greed days"],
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
      const kinds = by.map(([key, n]) => `${count(n)} ${describeRevision(key)}`).join(", ");
      revisions.textContent =
        `So far ${count(meta.revisions)} sealed ${meta.revisions === 1 ? "value has" : "values have"} been restated by a later pull: ${kinds}.` +
        (by.every(([key]) => key.endsWith("volume")) ? " No price, return, yield or Fear & Greed reading has been." : "");
    }
    document.getElementById("build-note").textContent =
      `Sealed through ${fmtDate(meta.last)}. Last pull ${snapshotWhen(meta.snapshot_id)}. The ledger is refreshed after each US market close.`;
  }
  function describeRevision(key) {
    const [kind, field] = key.split(" ");
    if (kind === "return") return "daily return restatements";
    const what = { bar: "daily", intraday: "15-minute", yield: "yield", fear: "Fear & Greed" }[kind] || kind;
    return `${what} ${field} restatements`;
  }

  /* Start */

  async function start() {
    let data;
    try {
      const response = await fetch("data/site.json", { cache: "no-cache" });
      if (!response.ok) throw new Error(`data/site.json answered ${response.status}`);
      data = await response.json();
    } catch (error) {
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
    renderBook(data);
    renderRates(data);
    renderKept(data);

    let pending = null;
    const redraw = () => {
      pending = null;
      renderRing(data, false);
      renderChart(data);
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
