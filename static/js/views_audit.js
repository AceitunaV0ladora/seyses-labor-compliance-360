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

    container.innerHTML = `
      <div class="page-header">
        <div>
          <h2>Módulo de Observaciones y Hallazgos (${res.findings.length})</h2>
          <p>Gestión de hallazgos documentales, técnicos y económicos · Contingencia pendiente deduplicada: <strong>${fmtPEN(res.contingencies.contingency_pending)}</strong></p>
        </div>
        <div class="actions-row">
          ${isSeyses ? `<button class="btn btn-primary" onclick="ViewsAudit.openNewFindingModal()">+ Registrar Hallazgo</button>` : ""}
        </div>
      </div>

      <div class="demo-strip">
        ${[
          ["", "Todos los Hallazgos"],
          ["INGRESO", "Ingresos Pendientes"],
          ["DESCUENTO", "Descuentos Excesivos (AFP/ONP)"],
          ["DIFERENCIA_INVERSA", "Diferencias Inversas"],
          ["REGULARIZADO", "Regularizados / Cerrados"],
        ].map(([tag, label]) => `<button class="demo-chip ${activeDemo === tag ? "active" : ""}" onclick="App.navigate('findings', ${tag ? `{demo_tag:'${tag}'}` : "{}"})">${label}</button>`).join("")}
      </div>

      <div class="card">
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Código / Demo</th><th>Contratista / Periodo</th><th>Req.</th><th>Trabajador</th>
                <th>Tipo y Descripción</th><th>Criticidad</th><th class="text-right">Diferencia</th>
                <th class="text-right">Cont. Pendiente</th><th>Límite</th><th>Estado</th><th>Acciones</th>
              </tr>
            </thead>
            <tbody>
              ${res.findings.map(fi => `
                <tr>
                  <td class="mono">
                    <strong>${esc(fi.code)}</strong>
                    ${fi.demo_tag ? `<div><span class="badge badge-navy" style="font-size:10px;">${esc(fi.demo_tag)}</span></div>` : ""}
                    ${fi.is_recidivist ? `<div><span class="badge badge-red" style="font-size:10px;">REINCIDENCIA</span></div>` : ""}
                  </td>
                  <td><strong>${esc(fi.contractor_name)}</strong><br><span class="muted">${esc(fi.period_code)}</span></td>
                  <td class="mono"><strong>${esc(fi.requirement_code)}</strong></td>
                  <td>${fi.worker_name ? `<a href="#" onclick="ViewsAdmin.openWorkerDossier('${fi.worker_id}');return false;">${esc(fi.worker_name)}</a><br><span class="muted mono">${esc(fi.worker_dni || "")}</span>` : '<span class="muted">General</span>'}</td>
                  <td style="max-width:300px;">
                    <strong>${esc(fi.labor_concept)}</strong> <span class="muted" style="font-size:11px;">(${esc(fi.finding_type)})</span>
                    <div style="font-size:12px;">${esc(fi.description)}</div>
                    <div class="muted" style="font-size:11px;">Base: ${esc(fi.legal_basis)}</div>
                  </td>
                  <td>${badgeCriticality(fi.criticality)}</td>
                  <td class="text-right mono">${fmtPEN(fi.difference_amount)}</td>
                  <td class="text-right mono"><strong>${fmtPEN(fi.contingency_pending)}</strong></td>
                  <td>${fmtDatePE(fi.remediation_due_date)}</td>
                  <td>${badgeStatus(fi.status)}</td>
                  <td>
                    <div class="actions-row">
                      ${isSeyses && fi.status !== "CERRADO" ? `
                        <button class="btn btn-outline btn-sm" onclick="ViewsAudit.quickUpdateFinding('${fi.id}', 'NOTIFICADO')">Notificar</button>
                        <button class="btn btn-teal btn-sm" onclick="ViewsAudit.quickUpdateFinding('${fi.id}', 'CERRADO')">Cerrar</button>
                      ` : ""}
                      ${(isContractor || isSeyses) && fi.status !== "CERRADO" ? `
                        <button class="btn btn-primary btn-sm" onclick="ViewsAudit.openSubmitRemediationModal('${fi.id}', '${esc(fi.code)}', '${fi.contingency_pending}')">Subsanar</button>
                      ` : ""}
                    </div>
                  </td>
                </tr>`).join("")}
            </tbody>
          </table>
        </div>
      </div>
    `;
  },

  async quickUpdateFinding(id, status) {
    try {
      await API.put(`/api/findings/${id}`, { status });
      showToast(`Hallazgo actualizado a ${status}.`);
      App.refresh();
    } catch (e) { showToast(e.message, true); }
  },

  async openNewFindingModal() {
    const perRes = await API.get("/api/periods", App.getFilters());
    const catRes = await API.get("/api/requirements/catalog");
    App.openModal("Registrar Observación / Hallazgo Laboral", `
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
        <div class="form-grid-2">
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
          <div class="form-group">
            <label>Criticidad</label>
            <select name="criticality">
              <option value="CRITICO">CRÍTICO</option>
              <option value="ALTO" selected>ALTO</option>
              <option value="MEDIO">MEDIO</option>
              <option value="BAJO">BAJO</option>
            </select>
          </div>
        </div>
        <div class="form-group"><label>Concepto Laboral</label><input name="labor_concept" required placeholder="Ej. Horas extras 25%/35% no abonadas" /></div>
        <div class="form-group"><label>Descripción Técnica</label><textarea name="description" rows="3" required></textarea></div>
        <div class="form-grid-2">
          <div class="form-group"><label>Base Normativa</label><input name="legal_basis" value="D.S. N.° 007-2002-TR" /></div>
          <div class="form-group"><label>Fecha Límite Subsanación</label><input type="date" name="remediation_due_date" value="2027-03-25" /></div>
        </div>
        <div class="form-grid-2">
          <div class="form-group"><label>Contingencia Potencial (PEN)</label><input type="number" step="0.01" name="contingency_potential" value="0.00" /></div>
          <div class="form-group"><label>Contingencia Confirmada (PEN)</label><input type="number" step="0.01" name="contingency_confirmed" value="0.00" /></div>
        </div>
        <button type="submit" class="btn btn-primary btn-block">Guardar y Notificar Hallazgo</button>
      </form>
    `);
    document.getElementById("new-finding-form").onsubmit = async (ev) => {
      ev.preventDefault();
      const fd = Object.fromEntries(new FormData(ev.target).entries());
      fd.status = "NOTIFICADO";
      try {
        await API.post("/api/findings", fd);
        showToast("Hallazgo registrado y notificado al contratista.");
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
      <div class="kpi-grid">
        <div class="kpi-card blue"><div class="kpi-label">Contingencia Potencial</div><div class="kpi-value">${fmtPEN(s.contingency_potential)}</div><div class="kpi-sub">Pendiente de confirmación técnica</div></div>
        <div class="kpi-card amber"><div class="kpi-label">Contingencia Confirmada</div><div class="kpi-value">${fmtPEN(s.contingency_confirmed)}</div><div class="kpi-sub">${s.unique_obligations_count} obligaciones económicas únicas</div></div>
        <div class="kpi-card green"><div class="kpi-label">Importe Regularizado</div><div class="kpi-value">${fmtPEN(s.contingency_regularized)}</div><div class="kpi-sub">Acreditado y validado por SEYSES</div></div>
        <div class="kpi-card red"><div class="kpi-label">Contingencia Pendiente</div><div class="kpi-value">${fmtPEN(s.contingency_pending)}</div><div class="kpi-sub">Confirmada − Regularizada</div></div>
      </div>
      <div class="card">
        <div class="card-header"><h3 class="card-title">Resumen Deduplicado por Empresa Contratista</h3></div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Contratista</th><th>Oblig. Únicas</th><th class="text-right">Potencial</th><th class="text-right">Confirmada</th><th class="text-right">Regularizada</th><th class="text-right">Pendiente</th></tr></thead>
            <tbody>
              ${d.by_contractor.map(c => `
                <tr>
                  <td><strong>${esc(c.contractor_name)}</strong></td>
                  <td>${c.unique_obligations_count}</td>
                  <td class="text-right mono">${fmtPEN(c.contingency_potential)}</td>
                  <td class="text-right mono">${fmtPEN(c.contingency_confirmed)}</td>
                  <td class="text-right mono" style="color:var(--green);">${fmtPEN(c.contingency_regularized)}</td>
                  <td class="text-right mono" style="color:var(--red);"><strong>${fmtPEN(c.contingency_pending)}</strong></td>
                </tr>`).join("")}
            </tbody>
          </table>
        </div>
      </div>
      <div class="card">
        <div class="card-header"><h3 class="card-title">Detalle por Obligación Única (<code>obligation_uid</code>)</h3></div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Código</th><th>ID Obligación Única</th><th>Empresa</th><th>Req.</th><th>Concepto</th><th>Criticidad</th><th class="text-right">Confirmada</th><th class="text-right">Regularizada</th><th class="text-right">Pendiente</th><th>Estado</th></tr></thead>
            <tbody>
              ${d.items.map(i => `
                <tr>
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
            <thead><tr><th>Hallazgo</th><th>Contratista / Periodo</th><th>Concepto</th><th>Fecha Pres.</th><th>Descargo del Contratista</th><th class="text-right">Monto Acreditado</th><th>Reevaluación SEYSES</th><th>Acción</th></tr></thead>
            <tbody>
              ${res.remediations.length ? res.remediations.map(r => `
                <tr>
                  <td class="mono"><strong>${esc(r.finding_code)}</strong><br><span class="muted">${esc(r.requirement_code)}</span></td>
                  <td>${esc(r.contractor_name)}<br><span class="muted">${esc(r.period_code)}</span></td>
                  <td>${esc(r.labor_concept)} ${badgeCriticality(r.criticality)}</td>
                  <td>${fmtDatePE(r.submitted_at)}</td>
                  <td style="max-width:260px;">${esc(r.contractor_comment)}</td>
                  <td class="text-right mono">Reclamado: ${fmtPEN(r.claimed_regularized_amount)}<br><strong>Aprobado: ${fmtPEN(r.approved_regularized_amount)}</strong></td>
                  <td>${badgeStatus(r.review_status)}<div class="muted" style="font-size:11px;">${esc(r.reviewer_comment || "")}</div></td>
                  <td>
                    ${isSeyses && r.review_status === "PENDIENTE_REEVALUACION"
                      ? `<button class="btn btn-teal btn-sm" onclick="ViewsAudit.openReviewRemediationModal('${r.id}', '${esc(r.finding_code)}', '${r.claimed_regularized_amount}')">Reevaluar</button>`
                      : '<span class="muted">Procesada</span>'}
                  </td>
                </tr>`).join("") : '<tr><td colspan="8" class="muted" style="text-align:center;padding:18px;">Sin subsanaciones registradas en este filtro.</td></tr>'}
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
