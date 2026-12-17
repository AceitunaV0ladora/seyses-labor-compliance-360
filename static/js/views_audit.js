/* Payroll Audit Workpaper (19 cols), REQ-15 Liquidations, 19 Cross-Checks, Findings, Contingencies & Remediations */
const ViewsAudit = {
  async payrollAudit(container) {
    const f = App.getFilters();
    const onlyDiff = App.viewParams.only_differences ? "1" : "";
    const [wpRes, perRes] = await Promise.all([
      API.get("/api/payroll-workpapers", { ...f, only_differences: onlyDiff }),
      API.get("/api/periods", f),
    ]);
    const isSeyses = ["SUPERADMIN", "COORDINATOR", "AUDITOR"].includes(App.user.role);
    const periods = perRes.periods || [];

    container.innerHTML = `
      <div class="page-header">
        <div>
          <h2>Auditoría y Recálculo de Nómina – Papel de Trabajo (19 Columnas)</h2>
          <p>Motor determinístico en aritmética Decimal (PEN). No compensa automáticamente pagos en exceso ni asume pago cero sin acreditación.</p>
        </div>
        <div class="actions-row">
          <button class="btn ${onlyDiff ? "btn-primary" : "btn-outline"}" onclick="App.navigate('payroll_audit', {only_differences: ${!onlyDiff}})">
            ${onlyDiff ? "Mostrando Solo Diferencias" : "Filtrar Solo Diferencias"}
          </button>
          ${isSeyses && periods.length ? `
            <select id="run-audit-period" style="padding:6px 10px;border-radius:7px;border:1px solid var(--border);background:var(--surface);color:var(--text);">
              ${periods.map(p => `<option value="${p.id}">${esc(p.contractor_name)} (${esc(p.period_code)})</option>`).join("")}
            </select>
            <button class="btn btn-teal" onclick="ViewsAudit.runPayrollAudit()">Ejecutar Motor Determinístico</button>
          ` : ""}
        </div>
      </div>

      <div class="card">
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Empresa</th><th>Proyecto</th><th>Periodo</th><th>DNI</th><th>Trabajador</th>
                <th>Régimen</th><th>Concepto</th><th>Base Cálculo</th><th>Cant.</th><th>Tasa</th>
                <th class="text-right">Declarado</th><th class="text-right">Recalculado</th>
                <th class="text-right">Pagado Acreditado</th><th class="text-right">Dif. Cálculo</th>
                <th class="text-right">Dif. Pago</th><th>Evidencia</th><th>Resultado</th><th>Criticidad</th><th>Observación</th>
              </tr>
            </thead>
            <tbody>
              ${wpRes.workpapers.map(w => `
                <tr>
                  <td>${esc(w.contractor_name)}</td>
                  <td>${esc(w.project_name)}</td>
                  <td>${esc(w.period_code)}</td>
                  <td class="mono">${esc(w.worker_dni)}</td>
                  <td><a href="#" onclick="ViewsAdmin.openWorkerDossier('${w.worker_id}');return false;"><strong>${esc(w.worker_name)}</strong></a></td>
                  <td>${esc(w.labor_regime)}</td>
                  <td><strong>${esc(w.concept_name)}</strong><br><span class="badge badge-gray" style="font-size:10px;">${esc(w.category)}</span></td>
                  <td class="mono">${fmtPEN(w.calculation_base)}</td>
                  <td>${esc(w.quantity)}</td>
                  <td>${esc(w.rate)}</td>
                  <td class="text-right mono">${fmtPEN(w.declared_amount)}</td>
                  <td class="text-right mono"><strong>${fmtPEN(w.recalculated_amount)}</strong></td>
                  <td class="text-right mono">${w.paid_accredited_amount !== null ? fmtPEN(w.paid_accredited_amount) : '<span class="badge badge-amber">Pend. acreditación</span>'}</td>
                  <td class="text-right mono" style="color:${Number(w.calc_difference) > 0.5 ? "var(--red)" : "inherit"};"><strong>${fmtPEN(w.calc_difference)}</strong></td>
                  <td class="text-right mono">${w.pay_difference !== null ? fmtPEN(w.pay_difference) : '<span class="muted">Pendiente</span>'}</td>
                  <td style="font-size:11px;">${esc(w.evidence_ref)}</td>
                  <td>${badgeStatus(w.result)}</td>
                  <td>${badgeCriticality(w.criticality)}</td>
                  <td style="max-width:240px;font-size:11.5px;">${esc(w.observation)}</td>
                </tr>`).join("")}
            </tbody>
          </table>
        </div>
      </div>
    `;
  },

  async runPayrollAudit() {
    const pid = document.getElementById("run-audit-period").value;
    try {
      const r = await API.post("/api/payroll-audit/run", { period_id: pid });
      showToast(`Auditoría ejecutada: ${r.workers_audited} trabajadores, ${r.non_conform_rows} diferencias (S/ ${r.total_positive_difference}).`);
      App.refresh();
    } catch (e) { showToast(e.message, true); }
  },

  async liquidations(container) {
    const res = await API.get("/api/liquidations", App.getFilters());
    container.innerHTML = `
      <div class="page-header">
        <div>
          <h2>Módulo Especializado de Liquidación de Beneficios Sociales (REQ-15)</h2>
          <p>Comparativo entre hoja de liquidación presentada y recálculo determinístico SEYSES (CTS trunca, gratificación trunca, bonificación extraordinaria, vacaciones truncas y cruce con Baja T-Registro REQ-16)</p>
        </div>
      </div>
      ${res.liquidations.length ? res.liquidations.map(l => `
        <div class="card">
          <div class="card-header">
            <div>
              <h3 class="card-title">${esc(l.worker_name)} (DNI: ${esc(l.worker_dni)}) – ${esc(l.contractor_name)}</h3>
              <span class="muted">Ingreso: ${fmtDatePE(l.hire_date)} · Cese: ${fmtDatePE(l.termination_date)} (${esc(l.termination_reason)}) · Régimen: ${esc(l.labor_regime)} · Rem. Computable: ${fmtPEN(l.computable_remuneration)}</span>
            </div>
            <div class="actions-row">
              ${badgeStatus(l.status)}
              ${l.baja_date_mismatch ? `<span class="badge badge-red">Desfase Baja T-Registro (${fmtDatePE(l.baja_t_registro_date)})</span>` : `<span class="badge badge-green">Baja T-Registro Consistente</span>`}
              ${l.payment_accredited ? `<span class="badge badge-green">Pago Acreditado</span>` : `<span class="badge badge-amber">Pago No Acreditado</span>`}
            </div>
          </div>
          <div class="table-wrap">
            <table>
              <thead><tr><th>Concepto de Liquidación</th><th class="text-right">Presentado (Contratista)</th><th class="text-right">Recálculo SEYSES</th><th class="text-right">Diferencia</th></tr></thead>
              <tbody>
                <tr><td>Remuneración Pendiente</td><td class="text-right mono">${fmtPEN(l.pending_remuneration_declared)}</td><td class="text-right mono">${fmtPEN(l.pending_remuneration_recalc)}</td><td class="text-right mono">${fmtPEN(Number(l.pending_remuneration_recalc) - Number(l.pending_remuneration_declared))}</td></tr>
                <tr><td>CTS Trunca (incl. 1/6 Gratificación)</td><td class="text-right mono">${fmtPEN(l.cts_trunca_declared)}</td><td class="text-right mono">${fmtPEN(l.cts_trunca_recalc)}</td><td class="text-right mono"><strong>${fmtPEN(Number(l.cts_trunca_recalc) - Number(l.cts_trunca_declared))}</strong></td></tr>
                <tr><td>Gratificación Trunca</td><td class="text-right mono">${fmtPEN(l.grati_trunca_declared)}</td><td class="text-right mono">${fmtPEN(l.grati_trunca_recalc)}</td><td class="text-right mono"><strong>${fmtPEN(Number(l.grati_trunca_recalc) - Number(l.grati_trunca_declared))}</strong></td></tr>
                <tr><td>Bonificación Extraordinaria (9% Ley 30334)</td><td class="text-right mono">${fmtPEN(l.bonif_extra_declared)}</td><td class="text-right mono">${fmtPEN(l.bonif_extra_recalc)}</td><td class="text-right mono"><strong>${fmtPEN(Number(l.bonif_extra_recalc) - Number(l.bonif_extra_declared))}</strong></td></tr>
                <tr><td>Vacaciones Truncas</td><td class="text-right mono">${fmtPEN(l.vac_truncas_declared)}</td><td class="text-right mono">${fmtPEN(l.vac_truncas_recalc)}</td><td class="text-right mono" style="color:var(--red);"><strong>${fmtPEN(Number(l.vac_truncas_recalc) - Number(l.vac_truncas_declared))}</strong></td></tr>
                <tr style="background:var(--surface-alt);"><td><strong>IMPORTE NETO TOTAL</strong></td><td class="text-right mono"><strong>${fmtPEN(l.net_declared)}</strong></td><td class="text-right mono"><strong>${fmtPEN(l.net_recalc)}</strong></td><td class="text-right mono" style="color:var(--red);"><strong>${fmtPEN(l.economic_difference)}</strong></td></tr>
              </tbody>
            </table>
          </div>
          <p class="muted" style="margin-top:10px;"><strong>Notas del auditor:</strong> ${esc(l.auditor_notes)}</p>
        </div>`).join("") : '<div class="card"><p class="muted">No se registran liquidaciones de beneficios sociales en el filtro actual.</p></div>'}
    `;
  },

  async crossChecks(container) {
    const f = App.getFilters();
    const [ccRes, perRes] = await Promise.all([API.get("/api/cross-checks", f), API.get("/api/periods", f)]);
    const isSeyses = ["SUPERADMIN", "COORDINATOR", "AUDITOR"].includes(App.user.role);
    const periods = perRes.periods || [];
    container.innerHTML = `
      <div class="page-header">
        <div>
          <h2>Motor de Cruce de Información (19 Cruces Inter-Requisitos)</h2>
          <p>Cruces automáticos ejecutados exclusivamente entre los 17 requisitos documentarios autorizados (REQ-01 a REQ-17)</p>
        </div>
        <div class="actions-row">
          ${isSeyses && periods.length ? `
            <select id="run-cc-period" style="padding:6px 10px;border-radius:7px;border:1px solid var(--border);background:var(--surface);color:var(--text);">
              ${periods.map(p => `<option value="${p.id}">${esc(p.contractor_name)} (${esc(p.period_code)})</option>`).join("")}
            </select>
            <button class="btn btn-teal" onclick="ViewsAudit.runCrossChecks()">Ejecutar 19 Cruces</button>
          ` : ""}
        </div>
      </div>
      <div class="card">
        <div class="table-wrap">
          <table>
            <thead><tr><th>Código</th><th>Contratista</th><th>Periodo</th><th>Origen → Contraste</th><th>Finalidad</th><th>Campo Evaluado</th><th>Valor Origen</th><th>Valor Contraste</th><th>Diferencia</th><th>Resultado</th><th>Evidencia</th></tr></thead>
            <tbody>
              ${ccRes.cross_checks.map(c => `
                <tr>
                  <td class="mono"><strong>${esc(c.check_code)}</strong></td>
                  <td>${esc(c.contractor_name)}</td>
                  <td>${esc(c.period_code)}</td>
                  <td class="mono"><span class="badge badge-navy">${esc(c.source_req_code)}</span> → <span class="badge badge-blue">${esc(c.target_req_code)}</span></td>
                  <td>${esc(c.purpose)}</td>
                  <td>${esc(c.evaluated_field)}</td>
                  <td>${esc(c.source_value)}</td>
                  <td>${esc(c.target_value)}</td>
                  <td><strong>${esc(c.difference)}</strong></td>
                  <td>${badgeStatus(c.result)}</td>
                  <td style="font-size:11.5px;">${esc(c.evidence_ref)}</td>
                </tr>`).join("")}
            </tbody>
          </table>
        </div>
      </div>
    `;
  },

  async runCrossChecks() {
    const pid = document.getElementById("run-cc-period").value;
    try {
      const r = await API.post("/api/cross-checks/run", { period_id: pid });
      showToast(`19 cruces ejecutados: ${r.non_conform} discrepancia(s) detectada(s).`);
      App.refresh();
    } catch (e) { showToast(e.message, true); }
  },

  async findings(container) {
    const f = { ...App.getFilters(), ...App.viewParams };
    const res = await API.get("/api/findings", f);
    const isSeyses = ["SUPERADMIN", "COORDINATOR", "AUDITOR"].includes(App.user.role);
    const isContractor = ["CONTRACTOR_ADMIN", "CONTRACTOR_USER"].includes(App.user.role);
    const activeDemo = f.demo_tag || "";
    const activeFilters = [];
    if (f.requirement_code) activeFilters.push(`Requisito: ${f.requirement_code}`);
    if (f.criticality) activeFilters.push(`Criticidad: ${f.criticality === "MEDIO" ? "MODERADO" : f.criticality}`);
    if (f.only_open === "1") activeFilters.push("Solo abiertos");
    const activeFilterBanner = activeFilters.length ? `
      <div class="alert-banner alert-info" style="justify-content:space-between;flex-wrap:wrap;">
        <span>Filtro activo desde el Dashboard: <strong>${esc(activeFilters.join(" · "))}</strong></span>
        <button class="btn btn-outline btn-sm" onclick="App.navigate('findings', {})">Quitar filtro y ver todos</button>
      </div>` : "";

    container.innerHTML = `
      <div class="page-header">
        <div>
          <h2>Módulo de Observaciones y Hallazgos (${res.findings.length})</h2>
          <p>Haz clic en cualquier fila para ver el detalle completo · Confirmada: <strong>${fmtPEN(res.contingencies.contingency_confirmed)}</strong> · Regularizado: <strong style="color:var(--green);">${fmtPEN(res.contingencies.contingency_regularized)}</strong> · Pendiente: <strong style="color:var(--red);">${fmtPEN(res.contingencies.contingency_pending)}</strong></p>
        </div>
        <div class="actions-row">
          <button class="btn btn-outline" onclick="ViewsAudit.openRiskMethodologyModal()">📘 Metodología Riesgo (P × I)</button>
          ${isSeyses || App.user.role === "CLIENT_VIEWER" ? `<button class="btn btn-outline" onclick="App.navigate('email_alerts')">✉ Alertas y Correos</button>` : ""}
          ${isSeyses ? `<button class="btn btn-primary" onclick="ViewsAudit.openNewFindingModal()">+ Registrar Hallazgo</button>` : ""}
        </div>
      </div>

      ${activeFilterBanner}

      <div class="demo-strip">
        ${[
          ["", "Todos los Hallazgos"],
          ["INGRESO", "Ingresos Pendientes"],
          ["DESCUENTO", "Descuentos Excesivos (AFP/ONP)"],
          ["REGULARIZADO", "Regularizados / Cerrados"],
        ].map(([tag, label]) => `<button class="demo-chip ${activeDemo === tag ? "active" : ""}" onclick="App.navigate('findings', ${tag ? `{demo_tag:'${tag}'}` : "{}"})">${label}</button>`).join("")}
      </div>

      <div class="card">
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Código</th><th>Contratista / Periodo</th><th>Req.</th><th>Trabajador</th>
                <th>Concepto y Descripción</th><th>Riesgo (P × I)</th>
                <th class="text-right">Confirmada</th><th class="text-right">Regularizado</th>
                <th class="text-right">Pendiente</th><th>Límite</th><th>Estado</th><th>Acciones</th>
              </tr>
            </thead>
            <tbody>
              ${res.findings.length ? res.findings.map(fi => {
                const pVal = fi.probability || 2;
                const iVal = fi.impact || 2;
                const scVal = fi.risk_score || (pVal * iVal);
                const regNum = Number(fi.regularized_amount || 0);
                const pendNum = Number(fi.contingency_pending || 0);
                const rowTipBody = `${fi.labor_concept} (${fi.contractor_name} · ${fi.period_code}) — P=${pVal} × I=${iVal} = ${scVal}. ${CRITICALITY_HELP[fi.criticality] || ""}`;
                return `
                <tr style="cursor:pointer;" data-tip-title="${esc(fi.code)} — ${esc(fi.worker_name || "General")}" data-tip-body="${esc(rowTipBody)}" data-tip-color="${CRITICALITY_COLOR[fi.criticality] || "#117894"}" data-tip-hint="Clic para abrir el detalle completo del hallazgo" onclick="ViewsAudit.openFindingDetailDrawer('${fi.id}')">
                  <td class="mono">
                    <strong>${esc(fi.code)}</strong>
                    ${fi.is_recidivist ? `<div><span class="badge badge-red" style="font-size:10px;">REINCIDENCIA</span></div>` : ""}
                  </td>
                  <td><strong>${esc(fi.contractor_name)}</strong><br><span class="muted">${esc(fi.period_code)}</span></td>
                  <td class="mono"><strong>${esc(fi.requirement_code)}</strong></td>
                  <td onclick="event.stopPropagation();">${fi.worker_name ? `<a href="#" onclick="ViewsAdmin.openWorkerDossier('${fi.worker_id}');return false;">${esc(fi.worker_name)}</a><br><span class="muted mono">${esc(fi.worker_dni || "")}</span>` : '<span class="muted">General</span>'}</td>
                  <td style="max-width:290px;">
                    <strong>${esc(fi.labor_concept)}</strong>
                    <div style="font-size:12px;">${esc(fi.description)}</div>
                    <div class="muted" style="font-size:11px;">Base: ${esc(fi.legal_basis)}</div>
                  </td>
                  <td>
                    ${badgeCriticality(fi.criticality)}
                    <div class="mono muted" style="font-size:11px;margin-top:3px;">P=${pVal} × I=${iVal} = <strong>${scVal}</strong></div>
                  </td>
                  <td class="text-right mono">${fmtPEN(fi.contingency_confirmed)}</td>
                  <td class="text-right mono" style="color:${regNum > 0 ? "var(--green)" : "inherit"};">${regNum > 0 ? `<strong>${fmtPEN(regNum)}</strong>` : fmtPEN(0)}</td>
                  <td class="text-right mono" style="color:${pendNum > 0 ? "var(--red)" : "var(--green)"};"><strong>${fmtPEN(pendNum)}</strong></td>
                  <td>${fmtDatePE(fi.remediation_due_date)}</td>
                  <td>${badgeStatus(fi.status)}</td>
                  <td onclick="event.stopPropagation();">
                    <div class="actions-row">
                      <button class="btn btn-outline btn-sm" onclick="ViewsAudit.openFindingDetailDrawer('${fi.id}')" title="Ver ficha completa del hallazgo">Detalle</button>
                      ${isSeyses && fi.status !== "CERRADO" ? `
                        <button class="btn btn-outline btn-sm" onclick="ViewsAudit.sendFindingEmailAlert('${fi.id}', '${esc(fi.code)}')" title="Enviar alerta por correo según criticidad">✉ Alerta</button>
                        <button class="btn btn-outline btn-sm" onclick="ViewsAudit.openEvaluateRiskModal('${fi.id}', '${esc(fi.code)}', ${pVal}, ${iVal})">P×I</button>
                        <button class="btn btn-outline btn-sm" onclick="ViewsAudit.quickUpdateFinding('${fi.id}', 'NOTIFICADO')">Notificar</button>
                        <button class="btn btn-teal btn-sm" onclick="ViewsAudit.quickUpdateFinding('${fi.id}', 'CERRADO')">Cerrar</button>
                      ` : ""}
                      ${(isContractor || isSeyses) && fi.status !== "CERRADO" ? `
                        <button class="btn btn-primary btn-sm" onclick="ViewsAudit.openSubmitRemediationModal('${fi.id}', '${esc(fi.code)}', '${fi.contingency_pending}')">Subsanar</button>
                      ` : ""}
                    </div>
                  </td>
                </tr>`;
              }).join("") : `<tr><td colspan="12" class="muted" style="text-align:center;padding:20px;">No se registran hallazgos para el filtro seleccionado.</td></tr>`}
            </tbody>
          </table>
        </div>
      </div>
    `;
  },

  async openFindingDetailDrawer(findingId) {
    if (!findingId) return;
    try {
      const res = await API.get("/api/findings", { finding_id: findingId });
      const fi = (res.findings || [])[0];
      if (!fi) {
        showToast("No se encontró el detalle de este hallazgo.", true);
        return;
      }
      const isSeyses = ["SUPERADMIN", "COORDINATOR", "AUDITOR"].includes(App.user.role);
      const isContractor = ["CONTRACTOR_ADMIN", "CONTRACTOR_USER"].includes(App.user.role);
      const pVal = fi.probability || 2;
      const iVal = fi.impact || 2;
      const scVal = fi.risk_score || (pVal * iVal);
      App.openDrawer(`Detalle del Hallazgo — ${fi.code}`, `
        <div class="card" style="padding:14px;">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:8px;">
            <div>${badgeCriticality(fi.criticality)} ${badgeStatus(fi.status)}</div>
            <span class="mono muted">P=${pVal} × I=${iVal} = <strong>${scVal}</strong></span>
          </div>
          <h4 style="margin:4px 0 6px;">${esc(fi.labor_concept)} (${esc(fi.requirement_code)})</h4>
          <p style="margin:0 0 10px;font-size:13px;">${esc(fi.description)}</p>
          <div class="muted" style="font-size:12px;">
            <div><strong>Contratista:</strong> ${esc(fi.contractor_name)} · <strong>Periodo:</strong> ${esc(fi.period_code)}</div>
            <div><strong>Trabajador:</strong> ${esc(fi.worker_name || "General")} ${fi.worker_dni ? `(${esc(fi.worker_dni)})` : ""}</div>
            <div><strong>Base Normativa:</strong> ${esc(fi.legal_basis)}</div>
            <div><strong>Fecha Límite Subsanación:</strong> ${fmtDatePE(fi.remediation_due_date)} ${fi.closed_at ? `· <strong>Cerrado el:</strong> ${fmtDatePE(fi.closed_at)}` : ""}</div>
          </div>
        </div>

        <div class="card" style="padding:14px;">
          <h4 style="margin:0 0 8px;">Cuadre Económico (PEN S/)</h4>
          <table>
            <tr><td>Importe Declarado</td><td class="text-right mono">${fmtPEN(fi.declared_amount)}</td></tr>
            <tr><td>Importe Recalculado SEYSES</td><td class="text-right mono"><strong>${fmtPEN(fi.recalculated_amount)}</strong></td></tr>
            <tr><td><strong>Contingencia Confirmada</strong></td><td class="text-right mono"><strong>${fmtPEN(fi.contingency_confirmed)}</strong></td></tr>
            <tr><td>Importe Regularizado Acreditado</td><td class="text-right mono" style="color:var(--green);"><strong>${fmtPEN(fi.regularized_amount)}</strong></td></tr>
            <tr><td><strong>Saldo Pendiente (Confirmada − Regularizado)</strong></td><td class="text-right mono" style="color:${Number(fi.contingency_pending) > 0 ? "var(--red)" : "var(--green)"};"><strong>${fmtPEN(fi.contingency_pending)}</strong></td></tr>
          </table>
        </div>

        <div class="alert-banner alert-info" style="flex-direction:column;align-items:flex-start;gap:4px;">
          <strong>Acción de Supervisión (${esc(fi.criticality === "MEDIO" ? "MODERADO" : fi.criticality)}):</strong>
          <span>${esc(fi.supervision_action || CRITICALITY_HELP[fi.criticality] || "")}</span>
        </div>

        <div class="actions-row" style="margin-top:12px;">
          ${isSeyses && fi.status !== "CERRADO" ? `
            <button class="btn btn-outline btn-sm" onclick="ViewsAudit.sendFindingEmailAlert('${fi.id}', '${esc(fi.code)}')">✉ Enviar Alerta Correo</button>
            <button class="btn btn-outline btn-sm" onclick="App.closeDrawer();ViewsAudit.openEvaluateRiskModal('${fi.id}', '${esc(fi.code)}', ${pVal}, ${iVal})">Reevaluar P×I</button>
            <button class="btn btn-teal btn-sm" onclick="App.closeDrawer();ViewsAudit.quickUpdateFinding('${fi.id}', 'CERRADO')">Cerrar Hallazgo</button>
          ` : ""}
          ${(isContractor || isSeyses) && fi.status !== "CERRADO" ? `
            <button class="btn btn-primary btn-sm" onclick="App.closeDrawer();ViewsAudit.openSubmitRemediationModal('${fi.id}', '${esc(fi.code)}', '${fi.contingency_pending}')">Presentar Subsanación</button>
          ` : ""}
        </div>
      `);
    } catch (e) {
      showToast(e.message || "Error al abrir el detalle del hallazgo.", true);
    }
  },

  async quickUpdateFinding(id, status) {
    try {
      const r = await API.put(`/api/findings/${id}`, { status });
      const ea = r.email_alert;
      if (ea) {
        const toTxt = (ea.to || []).join(", ");
        const ccTxt = (ea.cc && ea.cc.length) ? ` (CC: ${ea.cc.join(", ")})` : "";
        showToast(`Hallazgo actualizado a ${status}. Alerta ${ea.delivery_status} → Para: ${toTxt}${ccTxt}`);
      } else {
        showToast(`Hallazgo actualizado a ${status}.`);
      }
      App.refresh();
    } catch (e) { showToast(e.message, true); }
  },

  async sendFindingEmailAlert(fid, code) {
    try {
      showToast(`Enviando alerta por correo para ${code}...`);
      const res = await API.post(`/api/alerts/findings/${fid}/send`, {});
      const ent = res.entry;
      const st = res.delivery_status;
      if (st === "ERROR") {
        showToast(`Error enviando correo (${res.provider}): ${res.error}`, true);
      } else {
        showToast(`Alerta ${st} → Para: ${ent.to_emails}${ent.cc_emails ? " | CC: " + ent.cc_emails : ""}`);
      }
      ViewsAdmin.openEmailPreviewModal(ent);
    } catch (e) {
      showToast(e.message || "Error al enviar alerta por correo.", true);
    }
  },

  calcRiskClient(p, i) {
    const score = Number(p) * Number(i);
    if (score >= 16) return { score, code: "CRITICO", label: "Crítico", action: "Escalar inmediatamente a Statkraft y realizar seguimiento prioritario hasta acreditar la subsanación." };
    if (score >= 10) return { score, code: "ALTO", label: "Alto", action: "Notificar el incumplimiento, solicitar un plan correctivo y realizar seguimiento prioritario." };
    if (score >= 5) return { score, code: "MEDIO", label: "Moderado", action: "Solicitar evidencia de subsanación y verificar su cumplimiento." };
    return { score, code: "BAJO", label: "Bajo", action: "Solicitar corrección ordinaria." };
  },

  renderRiskHeatmap5x5(matrix5x5) {
    if (!matrix5x5 || !matrix5x5.length) return "";
    const impCols = [
      { n: 1, full: "Insignificante", short: "Insignif." },
      { n: 2, full: "Menor", short: "Menor" },
      { n: 3, full: "Moderado", short: "Moderado" },
      { n: 4, full: "Significativo", short: "Signific." },
      { n: 5, full: "Grave", short: "Grave" },
    ];
    return `
      <div class="risk-hm-wrap">
        <table class="risk-hm-table">
          <colgroup>
            <col class="risk-hm-col-lbl" />
            <col class="risk-hm-col-cell" />
            <col class="risk-hm-col-cell" />
            <col class="risk-hm-col-cell" />
            <col class="risk-hm-col-cell" />
            <col class="risk-hm-col-cell" />
          </colgroup>
          <thead>
            <tr>
              <th class="risk-hm-corner">Prob. \\ Imp.</th>
              ${impCols.map(c => `
                <th title="Impacto ${c.n}: ${c.full}">
                  <span class="hm-hd-num">${c.n}</span>
                  <span class="hm-hd-full">${c.full}</span>
                  <span class="hm-hd-short">${c.short}</span>
                </th>`).join("")}
            </tr>
          </thead>
          <tbody>
            ${matrix5x5.map(row => `
              <tr>
                <td class="risk-hm-rowlbl" title="Probabilidad ${row.probability}: ${esc(row.probability_label)}">
                  <span class="hm-row-num">${row.probability}</span>
                  <span class="hm-row-txt">${esc(row.probability_label)}</span>
                </td>
                ${row.cells.map(cell => `
                  <td class="risk-hm-cell hm-${cell.criticality}"
                      title="P=${cell.probability} × I=${cell.impact} = ${cell.score} (${cell.risk_label}) · ${cell.open_count} hallazgo(s) abierto(s) · Pendiente: ${fmtPEN(cell.contingency_pending)}"
                      onclick="App.navigate('findings', {criticality:'${cell.criticality}'})">
                    <div class="risk-hm-score">${cell.score}</div>
                    <div class="risk-hm-cnt">${cell.open_count > 0 ? cell.open_count : "·"}</div>
                  </td>`).join("")}
              </tr>`).join("")}
          </tbody>
        </table>
      </div>
      <div class="risk-hm-legend">
        <span class="badge hm-BAJO">Bajo (1–4)</span>
        <span class="badge hm-MEDIO">Moderado (5–9)</span>
        <span class="badge hm-ALTO">Alto (10–15)</span>
        <span class="badge hm-CRITICO">Crítico (16–25)</span>
      </div>
    `;
  },

  async openRiskMethodologyModal() {
    const m = await API.get("/api/risk-methodology");
    const c1 = m.reference_cases[0];
    const c2 = m.reference_cases[1];
    App.openModal("Método de Evaluación de Riesgo Laboral (P × I)", `
      <p style="margin-top:0;font-size:12.5px;">${esc(m.purpose)}</p>
      <div class="alert-banner alert-info" style="font-size:12.5px;">
        <strong>Fórmula oficial:</strong> <code>${esc(m.formula)}</code> (escala 1 al 5 en ambas variables → puntaje de 1 a 25).
      </div>

      <h4 style="margin:12px 0 4px;">1. Evaluación de la Probabilidad (P)</h4>
      <p class="muted" style="font-size:12px;margin-top:0;">${esc(m.probability_note)}</p>
      <div class="table-wrap">
        <table>
          <thead><tr><th>Valor</th><th>Probabilidad</th><th>Criterio de evaluación</th><th>Ejemplo laboral 1</th><th>Ejemplo laboral 2</th></tr></thead>
          <tbody>
            ${m.probability_scale.map(r => `
              <tr>
                <td class="mono"><strong>${r.value}</strong></td>
                <td><strong>${esc(r.level)}</strong></td>
                <td>${esc(r.criterion)}</td>
                <td style="font-size:11.5px;">${esc(r.example_1)}</td>
                <td style="font-size:11.5px;">${esc(r.example_2)}</td>
              </tr>`).join("")}
          </tbody>
        </table>
      </div>

      <h4 style="margin:14px 0 4px;">2. Evaluación del Impacto (I)</h4>
      <p class="muted" style="font-size:12px;margin-top:0;">${esc(m.impact_note)}</p>
      <div class="table-wrap">
        <table>
          <thead><tr><th>Valor</th><th>Impacto</th><th>Criterio de evaluación</th><th>Ejemplo laboral 1</th><th>Ejemplo laboral 2</th></tr></thead>
          <tbody>
            ${m.impact_scale.map(r => `
              <tr>
                <td class="mono"><strong>${r.value}</strong></td>
                <td><strong>${esc(r.level)}</strong></td>
                <td>${esc(r.criterion)}</td>
                <td style="font-size:11.5px;">${esc(r.example_1)}</td>
                <td style="font-size:11.5px;">${esc(r.example_2)}</td>
              </tr>`).join("")}
          </tbody>
        </table>
      </div>

      <h4 style="margin:14px 0 6px;">3. Matriz de Evaluación y Acciones de Supervisión</h4>
      <div class="table-wrap">
        <table>
          <thead><tr><th>Nivel</th><th>Puntaje (P × I)</th><th>Acción de supervisión laboral</th></tr></thead>
          <tbody>
            ${m.risk_levels.map(rl => `
              <tr>
                <td>${badgeCriticality(rl.code)}</td>
                <td class="mono"><strong>${esc(rl.range_text)}</strong></td>
                <td>${esc(rl.action)}</td>
              </tr>`).join("")}
          </tbody>
        </table>
      </div>

      <h4 style="margin:14px 0 6px;">4. Casos de Referencia</h4>
      <div class="risk-pi-preview">
        <strong>${esc(c1.title)}</strong> — ${esc(c1.summary)}<br>
        <span class="mono">P=${c1.probability}</span> (${esc(c1.probability_reason)}) × <span class="mono">I=${c1.impact}</span> (${esc(c1.impact_reason)}) = <strong>${c1.score} (${esc(c1.level_label)})</strong>.<br>
        <strong>Acción:</strong> ${esc(c1.action)}
      </div>
      <div class="risk-pi-preview">
        <strong>${esc(c2.title)}</strong> — ${esc(c2.summary)}<br>
        <span class="mono">P=${c2.probability}</span> (${esc(c2.probability_reason)}) × <span class="mono">I=${c2.impact}</span> (${esc(c2.impact_reason)}) = <strong>${c2.score} (${esc(c2.level_label)})</strong> (5 trabajadores, diferencia total S/ 371.00).<br>
        <strong>Acción:</strong> ${esc(c2.action)}
      </div>
    `);
  },

  openEvaluateRiskModal(fid, code, curP, curI) {
    const pOpts = [
      [1, "1 – Muy baja: Caso aislado, sin antecedentes y con controles eficaces"],
      [2, "2 – Baja: Incidencia ocasional, con controles mayormente eficaces"],
      [3, "3 – Media: Deficiencia en el proceso con posibilidad de extensión"],
      [4, "4 – Alta: Incumplimiento recurrente o que afecta a varios trabajadores"],
      [5, "5 – Muy alta: Deficiencia sistémica o ausencia generalizada de controles"],
    ];
    const iOpts = [
      [1, "1 – Insignificante: Incidencia formal sin afectación acreditada de derechos"],
      [2, "2 – Menor: Deficiencia documental o afectación limitada"],
      [3, "3 – Moderado: Afectación económica individual"],
      [4, "4 – Significativo: Afectación económica significativa o colectiva"],
      [5, "5 – Grave: Vulneración grave o falta de cobertura obligatoria (ej. SCTR)"],
    ];
    App.openModal(`Evaluar Riesgo (P × I) – ${code}`, `
      <form id="eval-risk-form">
        <div class="form-group">
          <label>Probabilidad (P) – Posibilidad de recurrencia o extensión</label>
          <select name="probability" id="eval-p">${pOpts.map(([v, l]) => `<option value="${v}" ${v === curP ? "selected" : ""}>${esc(l)}</option>`).join("")}</select>
        </div>
        <div class="form-group">
          <label>Impacto (I) – Gravedad de las consecuencias</label>
          <select name="impact" id="eval-i">${iOpts.map(([v, l]) => `<option value="${v}" ${v === curI ? "selected" : ""}>${esc(l)}</option>`).join("")}</select>
        </div>
        <div id="eval-pi-preview" class="risk-pi-preview"></div>
        <div class="form-group"><label>Sustento técnico de evaluación</label><input name="reason" placeholder="Ej. Incidencia ocasional con afectación individual" /></div>
        <button type="submit" class="btn btn-teal btn-block">Guardar Evaluación P × I</button>
      </form>
    `);
    const updatePrev = () => {
      const p = document.getElementById("eval-p").value;
      const i = document.getElementById("eval-i").value;
      const r = ViewsAudit.calcRiskClient(p, i);
      document.getElementById("eval-pi-preview").innerHTML = `
        <strong>Resultado: P=${p} × I=${i} = ${r.score}</strong> → ${badgeCriticality(r.code)}<br>
        <span class="muted">Acción de supervisión:</span> ${esc(r.action)}
      `;
    };
    document.getElementById("eval-p").onchange = updatePrev;
    document.getElementById("eval-i").onchange = updatePrev;
    updatePrev();
    document.getElementById("eval-risk-form").onsubmit = async (ev) => {
      ev.preventDefault();
      const fd = Object.fromEntries(new FormData(ev.target).entries());
      fd.probability = Number(fd.probability);
      fd.impact = Number(fd.impact);
      try {
        await API.put(`/api/findings/${fid}`, fd);
        showToast("Evaluación de riesgo P × I actualizada.");
        App.closeModal();
        App.refresh();
      } catch (e) { showToast(e.message, true); }
    };
  },

  async openNewFindingModal() {
    const perRes = await API.get("/api/periods", App.getFilters());
    const catRes = await API.get("/api/requirements/catalog");
    App.openModal("Registrar Observación / Hallazgo Laboral (P × I)", `
      <form id="new-finding-form">
        <div class="form-grid-2">
          <div class="form-group">
            <label>Periodo / Contratista</label>
            <select name="period_id" required>
              ${perRes.periods.map(p => `<option value="${p.id}">${esc(p.contractor_name)} (${esc(p.period_code)})</option>`).join("")}
            </select>
          </div>
          <div class="form-group">
            <label>Requisito Relacionado (REQ-01..17)</label>
            <select name="requirement_code" required>
              ${catRes.requirements.map(r => `<option value="${r.code}">${esc(r.code)} – ${esc(r.name)}</option>`).join("")}
            </select>
          </div>
        </div>
        <div class="form-group">
          <label>Tipo de Observación</label>
          <select name="finding_type">
            <option value="DIFERENCIA_REMUNERATIVA">Diferencia remunerativa</option>
            <option value="DIFERENCIA_PREVISIONAL">Diferencia previsional</option>
            <option value="DIFERENCIA_BENEFICIOS_SOCIALES">Diferencia beneficios sociales</option>
            <option value="FALTA_COBERTURA_ACREDITADA">Falta de cobertura acreditada</option>
            <option value="PAGO_NO_ACREDITADO">Pago no acreditado</option>
            <option value="PAGO_INCOMPLETO">Pago incompleto</option>
            <option value="DOCUMENTO_VENCIDO">Documento vencido</option>
            <option value="TRABAJADOR_OMITIDO">Trabajador omitido</option>
            <option value="INCONSISTENCIA_CONTRACTUAL">Inconsistencia contractual</option>
          </select>
        </div>
        <div class="form-grid-2">
          <div class="form-group">
            <label>Probabilidad (P: 1–5)</label>
            <select name="probability" id="nf-p">
              <option value="1">1 – Muy baja (caso aislado)</option>
              <option value="2" selected>2 – Baja (ocasional)</option>
              <option value="3">3 – Media (deficiencia proceso)</option>
              <option value="4">4 – Alta (recurrente / varios)</option>
              <option value="5">5 – Muy alta (sistémica)</option>
            </select>
          </div>
          <div class="form-group">
            <label>Impacto (I: 1–5)</label>
            <select name="impact" id="nf-i">
              <option value="1">1 – Insignificante (formal)</option>
              <option value="2">2 – Menor (documental)</option>
              <option value="3" selected>3 – Moderado (afect. individual)</option>
              <option value="4">4 – Significativo (colectiva)</option>
              <option value="5">5 – Grave (derechos / SCTR)</option>
            </select>
          </div>
        </div>
        <div id="nf-pi-preview" class="risk-pi-preview"></div>
        <div class="form-group"><label>Concepto Laboral</label><input name="labor_concept" required placeholder="Ej. Horas extras 25%/35% no abonadas" /></div>
        <div class="form-group"><label>Descripción Técnica</label><textarea name="description" rows="3" required></textarea></div>
        <div class="form-grid-2">
          <div class="form-group"><label>Base Normativa</label><input name="legal_basis" value="D.S. N.° 007-2002-TR" /></div>
          <div class="form-group"><label>Fecha Límite Subsanación</label><input type="date" name="remediation_due_date" value="2027-03-31" /></div>
        </div>
        <div class="form-grid-2">
          <div class="form-group"><label>Contingencia Potencial (PEN)</label><input type="number" step="0.01" name="contingency_potential" value="0.00" /></div>
          <div class="form-group"><label>Contingencia Confirmada (PEN)</label><input type="number" step="0.01" name="contingency_confirmed" value="0.00" /></div>
        </div>
        <button type="submit" class="btn btn-primary btn-block">Guardar y Notificar Hallazgo</button>
      </form>
    `);
    const updateNewPrev = () => {
      const p = document.getElementById("nf-p").value;
      const i = document.getElementById("nf-i").value;
      const r = ViewsAudit.calcRiskClient(p, i);
      document.getElementById("nf-pi-preview").innerHTML = `
        <strong>Nivel calculado: P=${p} × I=${i} = ${r.score}</strong> → ${badgeCriticality(r.code)}<br>
        <span class="muted">Acción:</span> ${esc(r.action)}
      `;
    };
    document.getElementById("nf-p").onchange = updateNewPrev;
    document.getElementById("nf-i").onchange = updateNewPrev;
    updateNewPrev();
    document.getElementById("new-finding-form").onsubmit = async (ev) => {
      ev.preventDefault();
      const fd = Object.fromEntries(new FormData(ev.target).entries());
      fd.probability = Number(fd.probability);
      fd.impact = Number(fd.impact);
      fd.status = "NOTIFICADO";
      try {
        await API.post("/api/findings", fd);
        showToast("Hallazgo registrado con evaluación P × I y notificado al contratista.");
        App.closeModal();
        App.refresh();
      } catch (e) { showToast(e.message, true); }
    };
  },

  async contingencies(container) {
    const d = await API.get("/api/contingencies", App.getFilters());
    const s = d.summary;
    container.innerHTML = `
      <div class="page-header">
        <div>
          <h2>Módulo de Contingencias Económicas (PEN – Soles)</h2>
          <p>Deduplicación automática por <code>obligation_uid</code> para evitar doble conteo entre Boleta, PLAME y PDT 601. Separado de multas administrativas SUNAFIL.</p>
        </div>
      </div>
      <div class="kpi-grid" style="grid-template-columns:repeat(auto-fit,minmax(195px,1fr));">
        <div class="kpi-card"><div class="kpi-label">Planilla Bruta Evaluada</div><div class="kpi-value">${fmtPEN(s.gross_payroll_total)}</div><div class="kpi-sub">Base remunerativa total del periodo</div></div>
        <div class="kpi-card amber"><div class="kpi-label">Contingencia Confirmada</div><div class="kpi-value">${fmtPEN(s.contingency_confirmed)}</div><div class="kpi-sub">${s.unique_obligations_count} obligaciones económicas únicas</div></div>
        <div class="kpi-card green"><div class="kpi-label">Importe Regularizado</div><div class="kpi-value">${fmtPEN(s.contingency_regularized)}</div><div class="kpi-sub">Acreditado y validado por SEYSES</div></div>
        <div class="kpi-card red"><div class="kpi-label">Contingencia Pendiente</div><div class="kpi-value">${fmtPEN(s.contingency_pending)}</div><div class="kpi-sub">Confirmada − Regularizada</div></div>
        <div class="kpi-card ${s.economic_risk_level === "CRITICO" ? "red" : s.economic_risk_level === "ALTO" ? "amber" : "blue"}"
             data-tip-title="Riesgo Económico (% s/ Planilla Bruta)"
             data-tip-body="Saldo pendiente (${fmtPEN(s.contingency_pending)}) ÷ Planilla bruta (${fmtPEN(s.gross_payroll_total)}) × 100. Mide exposición financiera, separado del % de cumplimiento laboral y documental."
             data-tip-color="#C53030">
          <div class="kpi-label">Riesgo Económico (% Planilla)</div>
          <div class="kpi-value">${esc(s.economic_risk_display || "Sin planilla")}</div>
          <div class="kpi-sub">Exposición sobre planilla bruta (≠ Cumplimiento)</div>
        </div>
      </div>
      <div class="card">
        <div class="card-header"><h3 class="card-title">Resumen Económico Laboral por Empresa Contratista</h3></div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Contratista</th><th>Oblig. Únicas</th><th class="text-right">Planilla Bruta</th><th class="text-right">Confirmada</th><th class="text-right">Regularizada</th><th class="text-right">Pendiente</th><th class="text-right">% Riesgo Econ.</th></tr></thead>
            <tbody>
              ${d.by_contractor.map(c => {
                const rCls = c.economic_risk_level === "CRITICO" ? "badge-red" : c.economic_risk_level === "ALTO" ? "badge-amber" : c.economic_risk_level === "MODERADO" ? "badge-blue" : "badge-green";
                return `
                <tr>
                  <td><strong>${esc(c.contractor_name)}</strong></td>
                  <td>${c.unique_obligations_count}</td>
                  <td class="text-right mono">${fmtPEN(c.gross_payroll_total)}</td>
                  <td class="text-right mono">${fmtPEN(c.contingency_confirmed)}</td>
                  <td class="text-right mono" style="color:var(--green);">${fmtPEN(c.contingency_regularized)}</td>
                  <td class="text-right mono" style="color:var(--red);"><strong>${fmtPEN(c.contingency_pending)}</strong></td>
                  <td class="text-right mono"><span class="badge ${rCls}">${esc(c.economic_risk_display || "—")}</span></td>
                </tr>`;
              }).join("")}
            </tbody>
          </table>
        </div>
      </div>
      <div class="card">
        <div class="card-header"><h3 class="card-title">Detalle por Obligación Única (<code>obligation_uid</code>)</h3><span class="muted" style="font-size:11.5px;">Clic en una fila para ver detalle</span></div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Código</th><th>ID Obligación Única</th><th>Empresa</th><th>Req.</th><th>Concepto</th><th>Criticidad</th><th class="text-right">Confirmada</th><th class="text-right">Regularizada</th><th class="text-right">Pendiente</th><th>Estado</th></tr></thead>
            <tbody>
              ${d.items.map(i => `
                <tr style="cursor:pointer;" onclick="ViewsAudit.openFindingDetailDrawer('${i.id}')">
                  <td class="mono">${esc(i.code)}</td>
                  <td class="mono" style="font-size:11px;">${esc(i.obligation_uid)}</td>
                  <td>${esc(i.contractor_name)}</td>
                  <td class="mono">${esc(i.requirement_code)}</td>
                  <td>${esc(i.labor_concept)}</td>
                  <td>${badgeCriticality(i.criticality)}</td>
                  <td class="text-right mono">${fmtPEN(i.contingency_confirmed)}</td>
                  <td class="text-right mono">${fmtPEN(i.regularized_amount)}</td>
                  <td class="text-right mono"><strong>${fmtPEN(i.contingency_pending)}</strong></td>
                  <td>${badgeStatus(i.status)}</td>
                </tr>`).join("")}
            </tbody>
          </table>
        </div>
      </div>
    `;
  },

  async remediations(container) {
    const res = await API.get("/api/remediations", App.getFilters());
    const isSeyses = ["SUPERADMIN", "COORDINATOR", "AUDITOR"].includes(App.user.role);
    container.innerHTML = `
      <div class="page-header">
        <div>
          <h2>Gestión de Subsanaciones y Reevaluación</h2>
          <p>Una subsanación presentada nunca cierra automáticamente un hallazgo: requiere revisión técnica, comparación de versiones y validación de SEYSES.</p>
        </div>
        <div class="actions-row">
          <button class="btn btn-outline" onclick="App.navigate('findings')">Ir a Hallazgos Abiertos</button>
        </div>
      </div>
      <div class="card">
        <div class="table-wrap">
          <table>
            <thead><tr><th>Hallazgo</th><th>Contratista / Periodo</th><th>Concepto</th><th>Fecha Pres.</th><th>Fecha Subsanación</th><th>Descargo del Contratista</th><th class="text-right">Monto Acreditado</th><th>Reevaluación SEYSES</th><th>Acción</th></tr></thead>
            <tbody>
              ${res.remediations.length ? res.remediations.map(r => {
                const isApproved = ["APROBADA", "APROBADA_PARCIAL"].includes(r.review_status);
                const subDateRaw = r.reviewed_at || r.finding_closed_at;
                const subDateHtml = isApproved && subDateRaw
                  ? `<strong style="color:var(--green);">${fmtDatePE(subDateRaw)}</strong>`
                  : (r.review_status === "PENDIENTE_REEVALUACION"
                      ? `<span class="badge badge-amber">Pendiente</span>`
                      : `<span class="muted">No subsanado</span>${r.reviewed_at ? `<div class="muted" style="font-size:10.5px;">Rev: ${fmtDatePE(r.reviewed_at)}</div>` : ""}`);
                return `
                <tr>
                  <td class="mono"><strong>${esc(r.finding_code)}</strong><br><span class="muted">${esc(r.requirement_code)}</span></td>
                  <td>${esc(r.contractor_name)}<br><span class="muted">${esc(r.period_code)}</span></td>
                  <td>${esc(r.labor_concept)} ${badgeCriticality(r.criticality)}</td>
                  <td>${fmtDatePE(r.submitted_at)}</td>
                  <td>${subDateHtml}</td>
                  <td style="max-width:240px;">${esc(r.contractor_comment)}</td>
                  <td class="text-right mono">Reclamado: ${fmtPEN(r.claimed_regularized_amount)}<br><strong>Aprobado: ${fmtPEN(r.approved_regularized_amount)}</strong></td>
                  <td>${badgeStatus(r.review_status)}<div class="muted" style="font-size:11px;">${esc(r.reviewer_comment || "")}</div></td>
                  <td>
                    ${isSeyses && r.review_status === "PENDIENTE_REEVALUACION"
                      ? `<button class="btn btn-teal btn-sm" onclick="ViewsAudit.openReviewRemediationModal('${r.id}', '${esc(r.finding_code)}', '${r.claimed_regularized_amount}')">Reevaluar</button>`
                      : '<span class="muted">Procesada</span>'}
                  </td>
                </tr>`;
              }).join("") : '<tr><td colspan="9" class="muted" style="text-align:center;padding:18px;">Sin subsanaciones registradas en este filtro.</td></tr>'}
            </tbody>
          </table>
        </div>
      </div>
    `;
  },

  openSubmitRemediationModal(findingId, findingCode, pendingAmount) {
    App.openModal(`Presentar Subsanación – ${findingCode}`, `
      <form id="submit-rem-form">
        <div class="alert-banner alert-info">La presentación enviará el caso a <strong>Reevaluación SEYSES</strong> sin cerrar automáticamente la observación ni borrar versiones documentales previas.</div>
        <div class="form-group"><label>Sustento / Comentario del Contratista</label><textarea name="contractor_comment" rows="3" required placeholder="Detalle la corrección efectuada y número de operación bancaria..."></textarea></div>
        <div class="form-group"><label>Importe Regularizado con Comprobante (PEN)</label><input type="number" step="0.01" name="claimed_regularized_amount" value="${pendingAmount || "0.00"}" /></div>
        <button type="submit" class="btn btn-primary btn-block">Presentar Subsanación y Solicitar Reevaluación</button>
      </form>
    `);
    document.getElementById("submit-rem-form").onsubmit = async (ev) => {
      ev.preventDefault();
      const fd = Object.fromEntries(new FormData(ev.target).entries());
      fd.finding_id = findingId;
      try {
        await API.post("/api/remediations", fd);
        showToast("Subsanación presentada. Pendiente de reevaluación por SEYSES.");
        App.closeModal();
        App.refresh();
      } catch (e) { showToast(e.message, true); }
    };
  },

  openReviewRemediationModal(remId, findingCode, claimedAmt) {
    App.openModal(`Reevaluación Técnica SEYSES – ${findingCode}`, `
      <form id="review-rem-form">
        <div class="form-group">
          <label>Resultado de Reevaluación</label>
          <select name="review_status" required>
            <option value="APROBADA">Aprobar Subsanación y Cerrar Hallazgo</option>
            <option value="APROBADA_PARCIAL">Aprobar Regularización Parcial (Mantener Abierto)</option>
            <option value="RECHAZADA">Rechazar Subsanación (Devolver a Contratista)</option>
            <option value="ESCALADA">Escalar Caso al Coordinador / Cliente</option>
          </select>
        </div>
        <div class="form-group"><label>Importe Regularizado Acreditado (PEN)</label><input type="number" step="0.01" name="approved_regularized_amount" value="${claimedAmt || "0.00"}" /></div>
        <div class="muted" style="font-size:11.5px;margin-bottom:10px;">La fecha de subsanación se registrará automáticamente con la fecha y hora actual del servidor al guardar la aprobación.</div>
        <div class="form-group"><label>Comentario Técnico del Auditor</label><textarea name="reviewer_comment" rows="3" required placeholder="Resultado de comparación de versiones y validación de pago..."></textarea></div>
        <button type="submit" class="btn btn-teal btn-block">Registrar Decisión y Recalcular Dashboard</button>
      </form>
    `);
    document.getElementById("review-rem-form").onsubmit = async (ev) => {
      ev.preventDefault();
      const fd = Object.fromEntries(new FormData(ev.target).entries());
      try {
        await API.put(`/api/remediations/${remId}/review`, fd);
        showToast("Reevaluación registrada. Indicadores y contingencias actualizados.");
        App.closeModal();
        App.refresh();
      } catch (e) { showToast(e.message, true); }
    };
  },
};
