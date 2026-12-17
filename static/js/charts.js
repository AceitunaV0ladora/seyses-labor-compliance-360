/* Zero-Dependency Interactive Corporate SVG Charting Library for SEYSES 360 */
const Charts = {
  horizontalBars(items, { labelKey, valueKey, color = "#117894", suffix = "", maxVal = null, onClickAttr = "", pctKey = "" }) {
    if (!items || !items.length) return `<div class="muted" style="padding:18px;text-align:center;">Sin datos para el filtro actual.</div>`;
    const max = maxVal || Math.max(...items.map(i => Number(i[valueKey]) || 0), 1);
    return `<div style="display:flex;flex-direction:column;gap:9px;">` + items.map((item, idx) => {
      const val = Number(item[valueKey]) || 0;
      const pct = Math.max(2, Math.min(100, (val / max) * 100));
      const barColor = typeof color === "function" ? color(item, idx) : color;
      const click = onClickAttr ? `data-chart-click="${esc(item[onClickAttr] || "")}" style="cursor:pointer;"` : "";
      const valText = suffix === "PEN" ? fmtPEN(val) : `${val}${suffix}`;
      const pctText = pctKey && item[pctKey] !== undefined && item[pctKey] !== null
        ? ` <span class="muted" style="font-weight:600;">(${Number(item[pctKey]).toFixed(1)}%)</span>`
        : "";
      return `
        <div ${click}>
          <div style="display:flex;justify-content:space-between;gap:8px;font-size:12px;margin-bottom:3px;">
            <span style="font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:60%;">${esc(item[labelKey])}</span>
            <span class="mono" style="font-weight:700;white-space:nowrap;">${valText}${pctText}</span>
          </div>
          <div class="progress-track" style="height:10px;">
            <div class="progress-fill" style="width:${pct}%;background:${barColor};"></div>
          </div>
        </div>`;
    }).join("") + `</div>`;
  },

  donut(items, { labelKey, valueKey, colors, labelMap = null, tooltipMap = null, onClickAttr = "" }) {
    const total = (items || []).reduce((s, i) => s + (Number(i[valueKey]) || 0), 0);
    if (!total) return `<div class="muted" style="padding:18px;text-align:center;">Sin hallazgos abiertos.</div>`;
    let acc = 0;
    const r = 52, cx = 70, cy = 70, circ = 2 * Math.PI * r;
    const segs = items.map((item, idx) => {
      const rawKey = String(item[labelKey] || "");
      const dispLbl = (labelMap && labelMap[rawKey]) || rawKey;
      const val = Number(item[valueKey]) || 0;
      const frac = val / total;
      const dash = frac * circ;
      const offset = -acc * circ;
      acc += frac;
      const tip = (tooltipMap && tooltipMap[rawKey]) ? `${dispLbl}: ${val} hallazgo(s)\n${tooltipMap[rawKey]}` : `${dispLbl}: ${val}`;
      const clickAttr = onClickAttr ? `data-donut-click="${esc(rawKey)}" style="cursor:pointer;"` : "";
      return `<circle ${clickAttr} r="${r}" cx="${cx}" cy="${cy}" fill="transparent" stroke="${colors[idx % colors.length]}" stroke-width="20" stroke-dasharray="${dash} ${circ}" stroke-dashoffset="${offset}" transform="rotate(-90 ${cx} ${cy})"><title>${esc(tip)}</title></circle>`;
    }).join("");
    const legend = items.map((item, idx) => {
      const rawKey = String(item[labelKey] || "");
      const dispLbl = (labelMap && labelMap[rawKey]) || rawKey;
      const tip = (tooltipMap && tooltipMap[rawKey]) ? `${tooltipMap[rawKey]} (Clic para ver hallazgos)` : `${dispLbl}: ${item[valueKey]}`;
      const clickAttr = onClickAttr ? `data-donut-click="${esc(rawKey)}"` : "";
      return `
      <div ${clickAttr} title="${esc(tip)}" style="display:flex;align-items:center;justify-content:space-between;gap:10px;font-size:12px;margin-bottom:5px;padding:3px 6px;border-radius:3px;${onClickAttr ? "cursor:pointer;" : ""}" onmouseover="this.style.background='var(--surface-alt)'" onmouseout="this.style.background='transparent'">
        <span style="display:flex;align-items:center;gap:6px;">
          <span style="width:10px;height:10px;border-radius:3px;background:${colors[idx % colors.length]};display:inline-block;"></span>
          <strong>${esc(dispLbl)}</strong>
        </span>
        <strong class="mono">${item[valueKey]}</strong>
      </div>`;
    }).join("");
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

  multiCompanyDotChart(history, { metricKey = "accumulated_pending", selectedIds = null } = {}) {
    const periods = (history && history.periods) || [];
    const allCompanies = (history && history.companies) || [];
    if (!periods.length || !allCompanies.length) {
      return `<div class="muted" style="padding:20px;text-align:center;">Sin datos históricos para graficar.</div>`;
    }
    const palette = ["#117894", "#D97706", "#C53030", "#2B7A4B", "#6366F1", "#0891B2", "#9333EA", "#BE123C"];
    const companies = allCompanies.map((c, idx) => ({ ...c, _color: palette[idx % palette.length] }));
    const active = selectedIds && selectedIds.length
      ? companies.filter(c => selectedIds.includes(c.contractor_id))
      : companies;

    if (!active.length) {
      return `<div class="muted" style="padding:20px;text-align:center;">Selecciona al menos una empresa contratista arriba para visualizar sus puntos históricos.</div>`;
    }

    const w = 720, h = 235, padL = 74, padR = 26, padT = 22, padB = 34;
    const plotW = w - padL - padR;
    const plotH = h - padT - padB;
    const rawMax = Math.max(
      100,
      ...active.flatMap(c => (c.points || []).map(pt => Number(pt[metricKey]) || 0))
    );
    const maxV = Math.ceil(rawMax * 1.12 / 100) * 100;
    const xPos = (idx) => periods.length === 1 ? padL + plotW / 2 : padL + (idx / (periods.length - 1)) * plotW;
    const yPos = (val) => padT + plotH - (Math.max(0, val) / maxV) * plotH;

    const monthShort = { "01": "Ene", "02": "Feb", "03": "Mar", "04": "Abr", "05": "May", "06": "Jun", "07": "Jul", "08": "Ago", "09": "Sep", "10": "Oct", "11": "Nov", "12": "Dic" };
    const fmtPer = (p) => {
      const parts = String(p).split("-");
      return parts.length === 2 ? `${monthShort[parts[1]] || parts[1]} ${parts[0].slice(2)}` : p;
    };

    let svg = `<svg viewBox="0 0 ${w} ${h}" style="width:100%;height:auto;max-height:260px;display:block;">`;
    // Horizontal grid lines + Y-axis labels
    const ticks = 4;
    for (let t = 0; t <= ticks; t++) {
      const val = (maxV / ticks) * t;
      const y = yPos(val);
      svg += `<line x1="${padL}" y1="${y}" x2="${w - padR}" y2="${y}" stroke="currentColor" stroke-opacity="0.11" />`;
      svg += `<text x="${padL - 8}" y="${y + 3}" text-anchor="end" font-size="10" fill="#64748B" font-family="Consolas,monospace">S/ ${val >= 1000 ? (val / 1000).toFixed(1) + "k" : val.toFixed(0)}</text>`;
    }
    // Vertical guides + X-axis period labels
    periods.forEach((per, idx) => {
      const x = xPos(idx);
      svg += `<line x1="${x}" y1="${padT}" x2="${x}" y2="${padT + plotH}" stroke="currentColor" stroke-opacity="0.06" stroke-dasharray="3 3" />`;
      svg += `<text x="${x}" y="${h - 10}" text-anchor="middle" font-size="11" font-weight="700" fill="currentColor">${esc(fmtPer(per))}</text>`;
    });

    // Connecting lines + prominent scatter dots for each active company
    active.forEach((comp) => {
      const pts = (comp.points || []).map((pt, idx) => ({
        x: xPos(idx),
        y: yPos(Number(pt[metricKey]) || 0),
        val: Number(pt[metricKey]) || 0,
        raw: pt,
      }));
      if (pts.length > 1) {
        const dPath = pts.map((p, i) => `${i === 0 ? "M" : "L"}${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");
        svg += `<path d="${dPath}" fill="none" stroke="${comp._color}" stroke-width="2.2" stroke-opacity="0.65" stroke-dasharray="4 3" />`;
      }
      pts.forEach((p) => {
        const r = p.raw;
        const tip = `${comp.name} (${r.period_code})\nSaldo Pend. Acumulado: ${fmtPEN(r.accumulated_pending)}\nConfirmado del mes: ${fmtPEN(r.confirmed)}\nRegularizado del mes: ${fmtPEN(r.regularized)}\nHallazgos abiertos: ${r.open_findings}`;
        svg += `<circle cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="6" fill="${comp._color}" stroke="#FFFFFF" stroke-width="2" style="cursor:pointer;"><title>${esc(tip)}</title></circle>`;
        if (p.val > 0) {
          svg += `<text x="${p.x.toFixed(1)}" y="${(p.y - 10).toFixed(1)}" text-anchor="middle" font-size="9.5" font-weight="700" fill="${comp._color}" font-family="Consolas,monospace">${p.val >= 1000 ? "S/" + (p.val / 1000).toFixed(1) + "k" : "S/" + p.val.toFixed(0)}</text>`;
        }
      });
    });
    svg += `</svg>`;

    const legend = `<div style="display:flex;gap:14px;flex-wrap:wrap;justify-content:center;margin-top:6px;font-size:11.5px;">` +
      active.map(c => {
        const last = (c.points && c.points.length) ? c.points[c.points.length - 1] : null;
        const lastVal = last ? fmtPEN(last[metricKey] || 0) : "S/ 0.00";
        return `<span style="display:inline-flex;align-items:center;gap:6px;"><span style="width:10px;height:10px;border-radius:50%;background:${c._color};display:inline-block;"></span><strong>${esc(c.name)}</strong> <span class="mono muted">(${lastVal})</span></span>`;
      }).join("") + `</div>`;
    return svg + legend;
  },
};
