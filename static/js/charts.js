/* Zero-Dependency Interactive Corporate SVG Charting Library for SEYSES 360 */
const Charts = {
  horizontalBars(items, { labelKey, valueKey, color = "#117894", suffix = "", maxVal = null, onClickAttr = "" }) {
    if (!items || !items.length) return `<div class="muted" style="padding:18px;text-align:center;">Sin datos para el filtro actual.</div>`;
    const max = maxVal || Math.max(...items.map(i => Number(i[valueKey]) || 0), 1);
    return `<div style="display:flex;flex-direction:column;gap:9px;">` + items.map((item, idx) => {
      const val = Number(item[valueKey]) || 0;
      const pct = Math.max(2, Math.min(100, (val / max) * 100));
      const barColor = typeof color === "function" ? color(item, idx) : color;
      const click = onClickAttr ? `data-chart-click="${esc(item[onClickAttr] || "")}" style="cursor:pointer;"` : "";
      return `
        <div ${click}>
          <div style="display:flex;justify-content:space-between;font-size:12px;margin-bottom:3px;">
            <span style="font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:72%;">${esc(item[labelKey])}</span>
            <span class="mono" style="font-weight:700;">${suffix === "PEN" ? fmtPEN(val) : `${val}${suffix}`}</span>
          </div>
          <div class="progress-track" style="height:10px;">
            <div class="progress-fill" style="width:${pct}%;background:${barColor};"></div>
          </div>
        </div>`;
    }).join("") + `</div>`;
  },

  donut(items, { labelKey, valueKey, colors }) {
    const total = (items || []).reduce((s, i) => s + (Number(i[valueKey]) || 0), 0);
    if (!total) return `<div class="muted" style="padding:18px;text-align:center;">Sin hallazgos abiertos.</div>`;
    let acc = 0;
    const r = 52, cx = 70, cy = 70, circ = 2 * Math.PI * r;
    const segs = items.map((item, idx) => {
      const val = Number(item[valueKey]) || 0;
      const frac = val / total;
      const dash = frac * circ;
      const offset = -acc * circ;
      acc += frac;
      return `<circle r="${r}" cx="${cx}" cy="${cy}" fill="transparent" stroke="${colors[idx % colors.length]}" stroke-width="20" stroke-dasharray="${dash} ${circ}" stroke-dashoffset="${offset}" transform="rotate(-90 ${cx} ${cy})"><title>${esc(item[labelKey])}: ${val}</title></circle>`;
    }).join("");
    const legend = items.map((item, idx) => `
      <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;font-size:12px;margin-bottom:5px;">
        <span style="display:flex;align-items:center;gap:6px;">
          <span style="width:10px;height:10px;border-radius:3px;background:${colors[idx % colors.length]};display:inline-block;"></span>
          ${esc(item[labelKey])}
        </span>
        <strong>${item[valueKey]}</strong>
      </div>`).join("");
    return `
      <div style="display:flex;align-items:center;gap:20px;flex-wrap:wrap;">
        <svg width="140" height="140" viewBox="0 0 140 140">
          ${segs}
          <text x="70" y="67" text-anchor="middle" font-size="20" font-weight="800" fill="currentColor">${total}</text>
          <text x="70" y="83" text-anchor="middle" font-size="10" fill="#64748B">abiertos</text>
        </svg>
        <div style="flex:1;min-width:140px;">${legend}</div>
      </div>`;
  },

  verticalComparison(items, { labelKey, series }) {
    if (!items || !items.length) return `<div class="muted" style="padding:18px;text-align:center;">Sin periodos registrados.</div>`;
    const w = 480, h = 185, padL = 36, padB = 28, padT = 16;
    const plotW = w - padL - 16, plotH = h - padT - padB;
    const maxV = Math.max(100, ...items.flatMap(it => series.map(s => Number(it[s.key]) || 0)));
    const groupW = plotW / items.length;
    const barW = Math.min(34, (groupW - 18) / series.length);

    let svg = `<svg viewBox="0 0 ${w} ${h}" style="width:100%;height:auto;max-height:200px;">`;
    [0, 25, 50, 75, 100].forEach(tick => {
      const y = padT + plotH - (tick / maxV) * plotH;
      svg += `<line x1="${padL}" y1="${y}" x2="${w - 10}" y2="${y}" stroke="currentColor" stroke-opacity="0.1"/>`;
      svg += `<text x="${padL - 5}" y="${y + 3}" text-anchor="end" font-size="9.5" fill="#64748B">${tick}%</text>`;
    });
    items.forEach((it, gi) => {
      const gx = padL + gi * groupW + (groupW - series.length * (barW + 4)) / 2;
      series.forEach((s, si) => {
        const val = Number(it[s.key]) || 0;
        const bh = (val / maxV) * plotH;
        const x = gx + si * (barW + 4);
        const y = padT + plotH - bh;
        svg += `<rect x="${x}" y="${y}" width="${barW}" height="${Math.max(bh, 2)}" rx="3" fill="${s.color}"><title>${esc(it[labelKey])} - ${esc(s.label)}: ${val}%</title></rect>`;
        svg += `<text x="${x + barW / 2}" y="${y - 3}" text-anchor="middle" font-size="9" font-weight="700" fill="currentColor">${val.toFixed(0)}%</text>`;
      });
      svg += `<text x="${padL + gi * groupW + groupW / 2}" y="${h - 8}" text-anchor="middle" font-size="10.5" font-weight="600" fill="currentColor">${esc(it[labelKey])}</text>`;
    });
    svg += `</svg>`;
    const legend = `<div style="display:flex;gap:14px;font-size:11.5px;margin-top:4px;justify-content:center;">` +
      series.map(s => `<span style="display:inline-flex;align-items:center;gap:5px;"><span style="width:10px;height:10px;border-radius:2px;background:${s.color};"></span>${esc(s.label)}</span>`).join("") + `</div>`;
    return svg + legend;
  },
};
