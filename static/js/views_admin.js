/* Documents & OCR, Internal Validation Matrix, Accreditation, Reports (PDF/XLSX), Admin, Normative & Security */
const ViewsAdmin = {
  async documents(container) {
    const res = await API.get("/api/documents", App.getFilters());
    const isSeyses = ["SUPERADMIN", "COORDINATOR", "AUDITOR"].includes(App.user.role);
    container.innerHTML = `
      <div class="page-header">
        <div>
          <h2>Gestión Documental Versionada y Extracción OCR Local</h2>
          <p>Preservación inmutable de versiones, detección automática de duplicados SHA-256, validación MARSH y URLs de descarga firmadas temporales</p>
        </div>
      </div>
      <div class="card">
        <div class="table-wrap">
          <table>
            <thead><tr><th>Requisito</th><th>Contratista / Periodo</th><th>Archivo y Versión</th><th>Hash / Alertas</th><th>Vencimiento</th><th>Estado</th><th>Acciones</th></tr></thead>
            <tbody>
              ${res.documents.map(d => `
                <tr>
                  <td class="mono"><strong>${esc(d.requirement_code)}</strong><br><span class="muted" style="font-size:11px;">${esc(d.component_code || "General")}</span></td>
                  <td>${esc(d.contractor_name)}<br><span class="muted">${esc(d.period_code)}</span></td>
                  <td>
                    <strong>${esc(d.original_filename)}</strong> <span class="badge badge-navy">v${d.version_number}</span>
                    ${d.is_current_version ? '<span class="badge badge-green">Vigente</span>' : '<span class="badge badge-gray">Histórica</span>'}
                    <div class="muted" style="font-size:11px;">${esc(d.uploader_comment || "")}</div>
                  </td>
                  <td>
                    <span class="mono" style="font-size:10.5px;">${esc(d.sha256_hash.slice(0, 12))}...</span>
                    ${d.is_duplicate_hash ? '<div><span class="badge badge-amber">Duplicado SHA-256</span></div>' : ""}
                    ${d.is_marsh_evidence ? `<div><span class="badge ${d.marsh_validated ? "badge-green" : "badge-amber"}">${d.marsh_validated ? "MARSH Validado" : "MARSH Pendiente"}</span></div>` : ""}
                  </td>
                  <td>${fmtDatePE(d.doc_expiry_date)}</td>
                  <td>${badgeStatus(d.review_status)}</td>
                  <td>
                    <div class="actions-row">
                      <button class="btn btn-outline btn-sm" onclick="ViewsAdmin.downloadSigned('${d.id}')">Descargar</button>
                      <button class="btn btn-outline btn-sm" onclick="ViewsAdmin.openOcrDrawer('${d.id}')">OCR (${d.extractions_count})</button>
                      ${isSeyses && d.is_marsh_evidence && !d.marsh_validated ? `<button class="btn btn-teal btn-sm" onclick="ViewsAdmin.validateMarsh('${d.id}')">Validar MARSH</button>` : ""}
                    </div>
                  </td>
                </tr>`).join("")}
            </tbody>
          </table>
        </div>
      </div>
    `;
  },

  async downloadSigned(docId) {
    try {
      const r = await API.get(`/api/documents/${docId}/download-url`);
      window.open(r.download_url, "_blank");
      showToast("URL temporal firmada generada y descarga auditada.");
    } catch (e) { showToast(e.message, true); }
  },

  async validateMarsh(docId) {
    try {
      await API.put(`/api/documents/${docId}/review`, { review_status: "APROBADO", marsh_validated: true, reason: "Validación contractual de evidencia MARSH" });
      showToast("Evidencia MARSH validada contractualmente.");
      App.refresh();
    } catch (e) { showToast(e.message, true); }
  },

  async openOcrDrawer(docId) {
    const res = await API.get(`/api/documents/${docId}/extractions`);
    const isSeyses = ["SUPERADMIN", "COORDINATOR", "AUDITOR"].includes(App.user.role);
    App.openDrawer(`Extracción Documental / OCR – ${res.document.original_filename}`, `
      <div class="alert-banner alert-info">Procesamiento 100% local (Ley N.º 29733). La IA asiste en la extracción pero nunca determina incumplimientos legales sin validación humana.</div>
      <div class="table-wrap">
        <table>
          <thead><tr><th>Origen (Pág/Celda)</th><th>Campo</th><th>Valor Normalizado</th><th>Confianza</th><th>Estado</th><th>Acción</th></tr></thead>
          <tbody>
            ${res.extractions.map(ex => `
              <tr>
                <td style="font-size:11.5px;">${esc(ex.source_location)}</td>
                <td><strong>${esc(ex.field_name)}</strong></td>
                <td class="mono">${esc(ex.normalized_value)}</td>
                <td>${Math.round(ex.confidence * 100)}%</td>
                <td>${badgeStatus(ex.review_status)}</td>
                <td>${isSeyses && ex.review_status !== "VERIFICADO" ? `<button class="btn btn-teal btn-sm" onclick="ViewsAdmin.verifyExtraction('${ex.id}', '${docId}')">Verificar</button>` : "—"}</td>
              </tr>`).join("")}
          </tbody>
        </table>
      </div>
    `);
  },

  async verifyExtraction(exId, docId) {
    await API.put(`/api/extractions/${exId}/verify`, { review_status: "VERIFICADO" });
    showToast("Dato extraído verificado por auditor.");
    ViewsAdmin.openOcrDrawer(docId);
  },

  openUploadModal(prId, reqCode, isRemediation) {
    App.openModal(`${isRemediation ? "Adjuntar Subsanación" : "Cargar Documento(s)"} – ${reqCode}`, `
      <form id="upload-doc-form">
        <div class="alert-banner alert-info">Formatos seguros: PDF, XLSX, CSV, PNG/JPG, TXT, ZIP (máx. 25 MB). Nunca elimina versiones previas.</div>
        <div class="form-group"><label>Seleccionar archivo(s) (individual o masivo)</label><input type="file" name="files" multiple required /></div>
        <div class="form-grid-2">
          <div class="form-group"><label>Componente Interno (Opcional)</label><input name="component_code" placeholder="Ej. R1, SCTR_SALUD, CARTA_DEPOSITO" /></div>
          <div class="form-group"><label>Fecha de Vencimiento (si aplica)</label><input type="date" name="doc_expiry_date" /></div>
        </div>
        <div class="form-group"><label><input type="checkbox" name="is_marsh_evidence" style="width:auto;margin-right:6px;" /> Evidencia alternativa MARSH (sujeta a validación contractual)</label></div>
        <div class="form-group"><label>Comentarios</label><textarea name="comment" rows="2" placeholder="Observaciones de la carga..."></textarea></div>
        <button type="submit" class="btn btn-primary btn-block">Subir Versión Inmutable</button>
      </form>
    `);
    document.getElementById("upload-doc-form").onsubmit = async (ev) => {
      ev.preventDefault();
      const form = ev.target;
      const fd = new FormData();
      fd.append("period_requirement_id", prId);
      fd.append("component_code", form.component_code.value);
      fd.append("doc_expiry_date", form.doc_expiry_date.value);
      fd.append("comment", form.comment.value);
      fd.append("is_remediation_doc", isRemediation ? "1" : "0");
      fd.append("is_marsh_evidence", form.is_marsh_evidence.checked ? "1" : "0");
      for (const file of form.files.files) fd.append("file", file);
      try {
        const res = await API.post("/api/documents/upload", fd);
        const dup = res.uploaded.some(u => u.is_duplicate_hash);
        showToast(dup ? "Archivo cargado (ADVERTENCIA: Hash SHA-256 duplicado detectado)." : `Se cargaron ${res.uploaded.length} archivo(s) exitosamente.`);
        App.closeModal();
        App.refresh();
      } catch (e) { showToast(e.message, true); }
    };
  },

  async validationMatrix(container) {
    const f = App.getFilters();
    const activeTab = App.viewParams.tab || "econ30_eval";
    const selectedWorkerId = App.viewParams.worker_id || "";
    const isAdmin = ["SUPERADMIN", "COORDINATOR"].includes(App.user.role);
    const isSeyses = ["SUPERADMIN", "COORDINATOR", "AUDITOR"].includes(App.user.role);

    const [lcRes, critRes] = await Promise.all([
      API.get("/api/labor-compliance/concepts", { ...f, worker_id: selectedWorkerId }),
      isSeyses ? API.get("/api/validation-criteria") : Promise.resolve({ criteria: [] }),
    ]);

    const workers = lcRes.workers || [];
    const sum = lcRes.summary || { cumplimiento_laboral: { display: "No aplicable" }, conform: 0, applicable: 0, non_conform: 0, na: 0, total_difference: "0.00" };
    const concepts = lcRes.concepts || [];
    const isWorkerMode = lcRes.mode === "worker" && lcRes.worker;
    const allCriteria = critRes.criteria || [];
    const econCatalog = allCriteria.filter(c => c.validation_type === "NOMINA_ECONOMICA");
    const docCatalog = allCriteria.filter(c => c.validation_type !== "NOMINA_ECONOMICA");

    container.innerHTML = `
      <div class="page-header">
        <div>
          <h2>Cumplimiento Laboral — 27 Conceptos Económicos de Nómina</h2>
          <p>Fórmula oficial: <strong>Evaluaciones conformes / (${sum.worker_period_slots || 0} trab. × ${sum.concepts_count || 27} conceptos) × 100</strong>${isWorkerMode ? ` · Trabajador: <strong>${esc(lcRes.worker.full_name)}</strong> (${esc(lcRes.worker.contractor_name)})` : ""} · Pólizas (SCTR y Vida Ley) auditadas aparte en REQ-02/REQ-03</p>
        </div>
        <div class="actions-row">
          <select id="lc-worker-filter" style="padding:7px 10px;border:1px solid var(--border-strong);border-radius:3px;background:var(--surface);color:var(--text);font-size:12.5px;min-width:240px;">
            <option value="">Todos los Trabajadores (${workers.length})</option>
            ${workers.map(w => `<option value="${esc(w.id)}" ${w.id === selectedWorkerId ? "selected" : ""}>${esc(w.full_name)} — ${esc(w.contractor_short)} (${esc(w.dni)})</option>`).join("")}
          </select>
          ${selectedWorkerId ? `<button class="btn btn-outline btn-sm" onclick="App.navigate('validation_matrix', {tab:'econ30_eval'})">Limpiar trabajador</button>` : ""}
          ${isAdmin ? `<button class="btn btn-teal btn-sm" onclick="ViewsAdmin.openImportExcelModal()">Importar Matriz (.xlsx)</button>` : ""}
        </div>
      </div>

      <div class="kpi-grid" style="margin-bottom:14px;">
        <div class="kpi-card blue">
          <div class="kpi-label">Cumplimiento Laboral</div>
          <div class="kpi-value">${esc(sum.cumplimiento_laboral.display)}</div>
          <div class="kpi-sub">${isWorkerMode ? "Individual del trabajador" : "Consolidado del filtro actual"}</div>
        </div>
        <div class="kpi-card green">
          <div class="kpi-label">Evaluaciones Conformes</div>
          <div class="kpi-value">${sum.conform} / ${sum.applicable}</div>
          <div class="kpi-sub">${sum.worker_period_slots || 0} trab. × ${sum.concepts_count || 27} conceptos</div>
        </div>
        <div class="kpi-card red">
          <div class="kpi-label">Evaluaciones Observadas</div>
          <div class="kpi-value">${sum.non_conform}</div>
          <div class="kpi-sub">Con hallazgo abierto en nómina</div>
        </div>
        <div class="kpi-card amber">
          <div class="kpi-label">Saldo Pendiente</div>
          <div class="kpi-value">${fmtPEN(sum.total_difference)}</div>
          <div class="kpi-sub">Contingencia pendiente deduplicada</div>
        </div>
      </div>

      ${isSeyses ? `
        <div class="demo-strip">
          <button class="demo-chip ${activeTab === "econ30_eval" ? "active" : ""}" onclick="App.navigate('validation_matrix', {tab:'econ30_eval', worker_id:'${esc(selectedWorkerId)}'})">Evaluación 27 Conceptos Económicos (En vivo)</button>
          <button class="demo-chip ${activeTab === "econ30_cat" ? "active" : ""}" onclick="App.navigate('validation_matrix', {tab:'econ30_cat', worker_id:'${esc(selectedWorkerId)}'})">Catálogo 27 Conceptos (${econCatalog.length})</button>
          <button class="demo-chip ${activeTab === "doc" ? "active" : ""}" onclick="App.navigate('validation_matrix', {tab:'doc', worker_id:'${esc(selectedWorkerId)}'})">Controles Documentales y Pólizas (${docCatalog.length})</button>
        </div>
      ` : ""}

      ${activeTab === "econ30_eval" || !isSeyses ? `
        <div class="card">
          <div class="card-header">
            <h3 class="card-title">${isWorkerMode ? `Detalle de los 27 Conceptos Económicos — ${esc(lcRes.worker.full_name)}` : "Evaluación Consolidada — 27 Conceptos Económicos de Nómina"}</h3>
            <span class="badge badge-blue">${esc(sum.cumplimiento_laboral.display)} (${sum.conform}/${sum.applicable})</span>
          </div>
          <div class="table-wrap">
            <table>
              ${isWorkerMode ? `
                <thead>
                  <tr>
                    <th>N.º</th><th>Concepto Económico</th><th>Naturaleza</th><th>Req.</th>
                    <th class="text-right">Declarado</th><th class="text-right">Recalculado</th>
                    <th class="text-right">Pendiente</th><th>Estado</th><th>Observación</th>
                  </tr>
                </thead>
                <tbody>
                  ${concepts.map(c => {
                    const clk = c.sample_finding_id ? `style="cursor:pointer;" title="Clic para abrir hallazgo ${esc(c.sample_finding_code || "")}" onclick="ViewsAudit.openFindingDetailDrawer('${c.sample_finding_id}')"` : "";
                    return `
                    <tr ${clk}>
                      <td class="mono"><strong>${c.seq}</strong></td>
                      <td><strong>${esc(c.name)}</strong></td>
                      <td><span class="badge badge-gray">${esc(c.nature)}</span></td>
                      <td class="mono">${esc(c.req)}</td>
                      <td class="text-right mono">${fmtPEN(c.declared_amount)}</td>
                      <td class="text-right mono"><strong>${fmtPEN(c.recalculated_amount)}</strong></td>
                      <td class="text-right mono" style="color:${Number(c.economic_difference) > 0 ? "var(--red)" : "inherit"};"><strong>${fmtPEN(c.economic_difference)}</strong></td>
                      <td>${badgeStatus(c.status)}</td>
                      <td style="font-size:11.5px;max-width:260px;">${esc(c.observation || "—")}</td>
                    </tr>`;
                  }).join("")}
                </tbody>
              ` : `
                <thead>
                  <tr>
                    <th>N.º</th><th>Concepto Económico</th><th>Naturaleza</th>
                    <th class="text-right">Evaluados (Trab.)</th><th class="text-right">Conformes</th>
                    <th class="text-right">Observados</th><th class="text-right">% Cumplim.</th>
                    <th class="text-right">Pendiente (PEN)</th>
                  </tr>
                </thead>
                <tbody>
                  ${concepts.map(ec => {
                    const pctBadge = ec.non_conform_count === 0
                      ? `<span class="badge badge-green">${esc(ec.compliance_display)}</span>`
                      : `<span class="badge ${ec.compliance_pct >= 80 ? "badge-amber" : "badge-red"}">${esc(ec.compliance_display)}</span>`;
                    const clk = ec.sample_finding_id ? `style="cursor:pointer;" title="Clic para abrir hallazgo ${esc(ec.sample_finding_code || "")}" onclick="ViewsAudit.openFindingDetailDrawer('${ec.sample_finding_id}')"` : "";
                    return `
                      <tr ${clk}>
                        <td class="mono"><strong>${ec.seq}</strong></td>
                        <td><strong>${esc(ec.name)}</strong> <span class="mono muted" style="font-size:10.5px;">(${esc(ec.req)})</span></td>
                        <td><span class="badge badge-gray">${esc(ec.nature)}</span></td>
                        <td class="text-right mono">${ec.evaluated_count}</td>
                        <td class="text-right mono" style="color:var(--green);"><strong>${ec.conform_count}</strong></td>
                        <td class="text-right mono" style="color:${ec.non_conform_count > 0 ? "var(--red)" : "inherit"};"><strong>${ec.non_conform_count}</strong></td>
                        <td class="text-right">${pctBadge}</td>
                        <td class="text-right mono">${Number(ec.economic_difference) > 0 ? `<strong>${fmtPEN(ec.economic_difference)}</strong>` : fmtPEN(0)}</td>
                      </tr>`;
                  }).join("")}
                </tbody>
              `}
            </table>
          </div>
        </div>
      ` : `
        <div class="card">
          <div class="table-wrap">
            <table>
              <thead><tr><th>Req.</th><th>Código</th><th>Categoría</th><th>Obligación y Concepto</th><th>Base Normativa</th><th>Fórmula / Método</th><th>Tipo</th><th>Criticidad</th><th>Versión</th></tr></thead>
              <tbody>
                ${(activeTab === "econ30_cat" ? econCatalog : docCatalog).map(c => `
                  <tr>
                    <td class="mono"><strong>${esc(c.requirement_code)}</strong></td>
                    <td class="mono">${esc(c.criterion_code)}</td>
                    <td>${esc(c.labor_category)}</td>
                    <td><strong>${esc(c.labor_obligation)}</strong><div class="muted" style="font-size:11.5px;">${esc(c.control_description)}</div></td>
                    <td style="font-size:11.5px;">${esc(c.legal_basis)}</td>
                    <td class="mono" style="font-size:11px;">${esc(c.formula || c.calculation_method || "—")}</td>
                    <td>${esc(c.validation_type)}</td>
                    <td>${badgeCriticality(c.default_criticality)}</td>
                    <td>v${esc(c.version)}</td>
                  </tr>`).join("")}
              </tbody>
            </table>
          </div>
        </div>
      `}
    `;

    const wSel = container.querySelector("#lc-worker-filter");
    if (wSel) {
      wSel.onchange = () => App.navigate("validation_matrix", { tab: "econ30_eval", worker_id: wSel.value });
    }
  },

  openImportExcelModal() {
    App.openModal("Importar Matriz Maestra de Validaciones SEYSES (.xlsx)", `
      <form id="import-excel-form">
        <div class="alert-banner alert-info">Columnas esperadas desde fila 2: Requisito (REQ-01..REQ-17), Código Criterio, Categoría, Obligación, Concepto, Descripción, Fuente, Base Normativa, Régimen, Periodicidad, Tipo, Evidencia, Criticidad.</div>
        <div class="form-group"><label>Archivo Excel (.xlsx)</label><input type="file" name="file" accept=".xlsx" required /></div>
        <button type="submit" class="btn btn-teal btn-block">Importar y Versionar Criterios</button>
      </form>
    `);
    document.getElementById("import-excel-form").onsubmit = async (ev) => {
      ev.preventDefault();
      const fd = new FormData();
      fd.append("file", ev.target.file.files[0]);
      try {
        const r = await API.post("/api/validation-criteria/import-excel", fd);
        showToast(`Matriz importada: ${r.imported} criterios actualizados, ${r.rejected.length} rechazados.`);
        App.closeModal();
        App.refresh();
      } catch (e) { showToast(e.message, true); }
    };
  },

  async accreditation(container) {
    const res = await API.get("/api/accreditation", App.getFilters());
    const isSeysesCoord = ["SUPERADMIN", "COORDINATOR"].includes(App.user.role);
    const isClient = App.user.role === "CLIENT_VIEWER";

    container.innerHTML = `
      <div class="page-header">
        <div>
          <h2>Resultados de Acreditación Laboral</h2>
          <p>SEYSES emite el resultado técnico de supervisión (bloqueando conformidad si existen críticos abiertos o cobertura &lt; 80%). Statkraft conserva la decisión contractual.</p>
        </div>
      </div>
      <div class="card">
        <div class="table-wrap">
          <table>
            <thead><tr><th>Contratista</th><th>Proyecto / Periodo</th><th>Cump. Doc.</th><th>Cump. Lab.</th><th>Cobertura</th><th>Crít. / Alt.</th><th>Cont. Pend.</th><th>Resultado Técnico SEYSES</th><th>Decisión Contractual Cliente</th><th>Acción</th></tr></thead>
            <tbody>
              ${res.accreditations.map(a => `
                <tr>
                  <td><strong>${esc(a.contractor_name)}</strong></td>
                  <td>${esc(a.project_name)}<br><span class="muted">${esc(a.period_code)}</span></td>
                  <td class="mono">${esc(a.evaluation.metrics.cumplimiento_documental)}</td>
                  <td class="mono">${esc(a.evaluation.metrics.cumplimiento_laboral)}</td>
                  <td class="mono">${esc(a.evaluation.metrics.cobertura_evaluacion)}</td>
                  <td><span class="badge badge-red">${a.evaluation.metrics.critical_open}</span> / <span class="badge badge-amber">${a.evaluation.metrics.high_open}</span></td>
                  <td class="mono">${fmtPEN(a.evaluation.metrics.contingency_pending)}</td>
                  <td>
                    ${badgeStatus(a.accreditation_status)}
                    <div class="muted" style="font-size:11px;margin-top:3px;">${esc(a.evaluation.reasons[0] || "")}</div>
                  </td>
                  <td>${a.client_decision ? `<span class="badge badge-navy">${esc(a.client_decision)}</span>` : '<span class="muted">Pendiente</span>'}</td>
                  <td>
                    ${isSeysesCoord ? `<button class="btn btn-teal btn-sm" onclick="ViewsAdmin.approveClosePeriod('${a.id}')">Aprobar Cierre</button>` : ""}
                    ${isClient ? `<button class="btn btn-primary btn-sm" onclick="ViewsAdmin.openClientDecisionModal('${a.id}', '${esc(a.contractor_name)}')">Decisión Cliente</button>` : ""}
                  </td>
                </tr>`).join("")}
            </tbody>
          </table>
        </div>
      </div>
    `;
  },

  async approveClosePeriod(pid) {
    try {
      const r = await API.post(`/api/periods/${pid}/close`, {});
      showToast(`Periodo cerrado. Resultado técnico: ${r.accreditation.suggested_status}.`);
      App.refresh();
    } catch (e) { showToast(e.message, true); }
  },

  openClientDecisionModal(pid, name) {
    App.openModal(`Decisión Contractual Cliente – ${name}`, `
      <form id="client-dec-form">
        <div class="form-group">
          <label>Decisión Contractual (Statkraft Perú)</label>
          <select name="client_decision" required>
            <option value="HABILITADO_CON_COMPROMISO">Habilitado con Compromiso de Subsanación</option>
            <option value="RETENCION_PARCIAL_FACTURACION">Retención Parcial Preventiva de Facturación</option>
            <option value="SUSPENSION_TEMPORAL_INGRESO">Suspensión Temporal de Ingreso a Sitio</option>
            <option value="CONFORME_CONTRACTUAL">Conformidad Contractual Sin Restricciones</option>
          </select>
        </div>
        <button type="submit" class="btn btn-primary btn-block">Registrar Decisión Contractual</button>
      </form>
    `);
    document.getElementById("client-dec-form").onsubmit = async (ev) => {
      ev.preventDefault();
      const fd = Object.fromEntries(new FormData(ev.target).entries());
      await API.put(`/api/accreditation/${pid}`, fd);
      showToast("Decisión contractual registrada en auditoría.");
      App.closeModal();
      App.refresh();
    };
  },

  async reports(container) {
    const res = await API.get("/api/reports", App.getFilters());
    const isSeyses = ["SUPERADMIN", "COORDINATOR", "AUDITOR"].includes(App.user.role);
    const isCoord = ["SUPERADMIN", "COORDINATOR"].includes(App.user.role);
    container.innerHTML = `
      <div class="page-header">
        <div>
          <h2>Informes y Reportes Exportables (PDF & Excel)</h2>
          <p>Los informes aprobados conservan una fotografía histórica inmutable de KPIs, hallazgos, contingencias y papeles de trabajo.</p>
        </div>
        <div class="actions-row">
          ${isSeyses ? `<button class="btn btn-primary" onclick="ViewsAdmin.openGenerateReportModal()">+ Generar Nuevo Informe</button>` : ""}
        </div>
      </div>
      <div class="card">
        <div class="table-wrap">
          <table>
            <thead><tr><th>Código</th><th>Título y Tipo</th><th>Periodo</th><th>Contratista</th><th>Elaborado Por</th><th>Estado</th><th>Exportación</th></tr></thead>
            <tbody>
              ${res.reports.map(r => `
                <tr>
                  <td class="mono"><strong>${esc(r.report_code)}</strong></td>
                  <td><strong>${esc(r.title)}</strong><div class="muted" style="font-size:11px;">${esc(res.report_types[r.report_type] || r.report_type)}</div></td>
                  <td>${esc(r.period_code)}</td>
                  <td>${esc(r.contractor_name || "Consolidado Cliente")}</td>
                  <td>${esc(r.prepared_by_name || "—")}<br><span class="muted">${fmtDatePE(r.created_at)}</span></td>
                  <td>${badgeStatus(r.status)}</td>
                  <td>
                    <div class="actions-row">
                      <a class="btn btn-outline btn-sm" href="/api/reports/${r.id}/export?format=pdf" target="_blank">PDF</a>
                      <a class="btn btn-teal btn-sm" href="/api/reports/${r.id}/export?format=xlsx" target="_blank">Excel (.xlsx)</a>
                      ${isCoord && r.status === "BORRADOR" ? `<button class="btn btn-primary btn-sm" onclick="ViewsAdmin.approveReport('${r.id}')">Aprobar</button>` : ""}
                    </div>
                  </td>
                </tr>`).join("")}
            </tbody>
          </table>
        </div>
      </div>
    `;
  },

  async openGenerateReportModal() {
    const [repRes, clRes, ctRes, perRes] = await Promise.all([
      API.get("/api/reports"),
      API.get("/api/clients"),
      API.get("/api/contractors"),
      API.get("/api/periods"),
    ]);
    const uniquePeriods = [...new Set((perRes.periods || []).map(p => p.period_code))].sort().reverse();
    const periodOpts = (uniquePeriods.length ? uniquePeriods : ["2027-03", "2027-02", "2027-01"])
      .map(code => `<option value="${esc(code)}">${esc(code)}</option>`).join("");
    App.openModal("Generar Informe Técnico con Fotografía Histórica", `
      <form id="gen-rep-form">
        <div class="form-group">
          <label>Tipo de Informe (14 Tipos SEYSES)</label>
          <select name="report_type" required>
            ${Object.entries(repRes.report_types).map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join("")}
          </select>
        </div>
        <div class="form-grid-2">
          <div class="form-group">
            <label>Cliente Principal</label>
            <select name="client_id" required>${clRes.clients.map(c => `<option value="${c.id}">${esc(c.business_name)}</option>`).join("")}</select>
          </div>
          <div class="form-group">
            <label>Periodo</label>
            <select name="period_code">${periodOpts}</select>
          </div>
        </div>
        <div class="form-group">
          <label>Contratista (Opcional – vacío para Consolidado)</label>
          <select name="contractor_id">
            <option value="">Consolidado Todas las Contratistas</option>
            ${ctRes.contractors.map(c => `<option value="${c.id}">${esc(c.business_name)}</option>`).join("")}
          </select>
        </div>
        <button type="submit" class="btn btn-primary btn-block">Capturar Fotografía y Generar Informe</button>
      </form>
    `);
    document.getElementById("gen-rep-form").onsubmit = async (ev) => {
      ev.preventDefault();
      const fd = Object.fromEntries(new FormData(ev.target).entries());
      await API.post("/api/reports", fd);
      showToast("Informe generado con fotografía histórica inmutable.");
      App.closeModal();
      App.refresh();
    };
  },

  async approveReport(rid) {
    await API.put(`/api/reports/${rid}/approve`, {});
    showToast("Informe aprobado y publicado para el cliente principal.");
    App.refresh();
  },

  async clientsProjects(container) {
    const [clRes, prRes, ctRes] = await Promise.all([API.get("/api/clients"), API.get("/api/projects"), API.get("/api/contracts")]);
    const isAdmin = App.user.role === "SUPERADMIN";
    container.innerHTML = `
      <div class="page-header">
        <div><h2>Administración de Clientes, Proyectos y Contratos de Servicio</h2><p>Estructura multiempresa y multiproyecto con trazabilidad independiente</p></div>
        <div class="actions-row">
          ${isAdmin ? `<button class="btn btn-primary" onclick="ViewsAdmin.openNewClientModal()">+ Nuevo Cliente</button><button class="btn btn-teal" onclick="ViewsAdmin.openNewProjectModal()">+ Nuevo Proyecto</button>` : ""}
        </div>
      </div>
      <div class="grid-2">
        <div class="card">
          <div class="card-header"><h3 class="card-title">Clientes Principales (${clRes.clients.length})</h3></div>
          <div class="table-wrap"><table><thead><tr><th>Código</th><th>RUC</th><th>Razón Social</th><th>Sector</th><th>Estado</th></tr></thead>
          <tbody>${clRes.clients.map(c => `<tr><td class="mono">${esc(c.code)}</td><td class="mono">${esc(c.ruc)}</td><td><strong>${esc(c.business_name)}</strong></td><td>${esc(c.sector)}</td><td>${badgeStatus(c.status)}</td></tr>`).join("")}</tbody></table></div>
        </div>
        <div class="card">
          <div class="card-header"><h3 class="card-title">Proyectos (${prRes.projects.length})</h3></div>
          <div class="table-wrap"><table><thead><tr><th>Código</th><th>Proyecto</th><th>Cliente</th><th>Ubicación</th></tr></thead>
          <tbody>${prRes.projects.map(p => `<tr><td class="mono">${esc(p.code)}</td><td><strong>${esc(p.name)}</strong></td><td>${esc(p.client_name)}</td><td>${esc(p.location)}</td></tr>`).join("")}</tbody></table></div>
        </div>
      </div>
      <div class="card">
        <div class="card-header"><h3 class="card-title">Contratos de Servicio (${ctRes.contracts.length})</h3></div>
        <div class="table-wrap"><table><thead><tr><th>Contrato</th><th>Proyecto</th><th>Empresa Contratista</th><th>Riesgo SCTR</th><th>MARSH</th><th>PDT 601</th><th>Estado</th></tr></thead>
        <tbody>${ctRes.contracts.map(sc => `<tr><td class="mono"><strong>${esc(sc.contract_number)}</strong></td><td>${esc(sc.project_name)}</td><td>${esc(sc.contractor_name)}</td><td>${sc.risk_activity ? "Sí" : "No"}</td><td>${sc.marsh_allowed ? "Permitido" : "No"}</td><td>${sc.pdt601_required ? "Sí" : "No"}</td><td>${badgeStatus(sc.status)}</td></tr>`).join("")}</tbody></table></div>
      </div>
    `;
  },

  openNewClientModal() {
    App.openModal("Crear Cliente Principal", `
      <form id="new-cli-form">
        <div class="form-grid-2">
          <div class="form-group"><label>RUC (11 dígitos)</label><input name="ruc" required maxlength="11" /></div>
          <div class="form-group"><label>Sector</label><input name="sector" value="Energía y Minería" /></div>
        </div>
        <div class="form-group"><label>Razón Social</label><input name="business_name" required /></div>
        <div class="form-group"><label>Contacto / Correo</label><input name="contact_email" type="email" /></div>
        <button type="submit" class="btn btn-primary btn-block">Registrar Cliente</button>
      </form>
    `);
    document.getElementById("new-cli-form").onsubmit = async (ev) => {
      ev.preventDefault();
      await API.post("/api/clients", Object.fromEntries(new FormData(ev.target).entries()));
      showToast("Cliente registrado.");
      App.closeModal();
      await App.loadGlobalFilters();
      App.refresh();
    };
  },

  async openNewProjectModal() {
    const clRes = await API.get("/api/clients");
    App.openModal("Crear Proyecto", `
      <form id="new-prj-form">
        <div class="form-group"><label>Cliente Principal</label><select name="client_id" required>${clRes.clients.map(c => `<option value="${c.id}">${esc(c.business_name)}</option>`).join("")}</select></div>
        <div class="form-group"><label>Nombre del Proyecto</label><input name="name" required /></div>
        <div class="form-grid-2">
          <div class="form-group"><label>Ubicación</label><input name="location" value="Lima, Perú" /></div>
          <div class="form-group"><label>Inicio</label><input type="date" name="start_date" value="2027-01-01" /></div>
        </div>
        <button type="submit" class="btn btn-teal btn-block">Crear Proyecto</button>
      </form>
    `);
    document.getElementById("new-prj-form").onsubmit = async (ev) => {
      ev.preventDefault();
      await API.post("/api/projects", Object.fromEntries(new FormData(ev.target).entries()));
      showToast("Proyecto creado.");
      App.closeModal();
      await App.loadGlobalFilters();
      App.refresh();
    };
  },

  async contractors(container) {
    const res = await API.get("/api/contractors", App.getFilters());
    const isAdmin = ["SUPERADMIN", "COORDINATOR"].includes(App.user.role);
    container.innerHTML = `
      <div class="page-header">
        <div><h2>Gestión de Empresas Contratistas y Subcontratistas</h2><p>Aislamiento multiempresa estricto, régimen laboral, REMYPE, SENCICO y CONAFOVICER</p></div>
        <div class="actions-row">${isAdmin ? `<button class="btn btn-primary" onclick="ViewsAdmin.openNewContractorModal()">+ Registrar Contratista / Subcontratista</button>` : ""}</div>
      </div>
      <div class="card">
        <div class="table-wrap">
          <table>
            <thead><tr><th>RUC</th><th>Razón Social</th><th>Tipo</th><th>Régimen Default</th><th>REMYPE</th><th>SENCICO</th><th>CONAFOVICER</th><th>Trabajadores</th><th>Estado</th></tr></thead>
            <tbody>
              ${res.contractors.map(c => `
                <tr>
                  <td class="mono">${esc(c.ruc)}</td>
                  <td><strong>${esc(c.business_name)}</strong>${c.parent_contractor_name ? `<div class="muted" style="font-size:11px;">Subcontratista de: ${esc(c.parent_contractor_name)}</div>` : ""}</td>
                  <td><span class="badge ${c.company_type === "SUBCONTRATISTA" ? "badge-amber" : "badge-navy"}">${esc(c.company_type)}</span></td>
                  <td>${esc(c.default_labor_regime)}</td>
                  <td>${c.is_remype ? `Sí (${esc(c.remype_category)})` : "No"}</td>
                  <td>${c.sencico_applicable ? "Aplicable" : "No aplicable"}</td>
                  <td>${c.conafovicer_applicable ? "Aplicable" : "No aplicable"}</td>
                  <td><strong>${c.workers_count}</strong></td>
                  <td>${badgeStatus(c.status)}</td>
                </tr>`).join("")}
            </tbody>
          </table>
        </div>
      </div>
    `;
  },

  async openNewContractorModal() {
    const [clRes, prRes] = await Promise.all([API.get("/api/clients"), API.get("/api/projects")]);
    App.openModal("Registrar Empresa Contratista / Subcontratista", `
      <form id="new-ctr-form">
        <div class="form-grid-2">
          <div class="form-group"><label>Cliente</label><select name="client_id">${clRes.clients.map(c => `<option value="${c.id}">${esc(c.business_name)}</option>`).join("")}</select></div>
          <div class="form-group"><label>Proyecto Asignado</label><select name="project_id">${prRes.projects.map(p => `<option value="${p.id}">${esc(p.name)}</option>`).join("")}</select></div>
        </div>
        <div class="form-grid-2">
          <div class="form-group"><label>RUC</label><input name="ruc" required maxlength="11" /></div>
          <div class="form-group"><label>Tipo</label><select name="company_type"><option value="CONTRATISTA">CONTRATISTA</option><option value="SUBCONTRATISTA">SUBCONTRATISTA</option></select></div>
        </div>
        <div class="form-group"><label>Razón Social</label><input name="business_name" required /></div>
        <div class="form-grid-2">
          <div class="form-group"><label>Régimen Laboral</label><select name="default_labor_regime"><option value="REGIMEN_GENERAL">REGIMEN_GENERAL</option><option value="CONSTRUCCION_CIVIL">CONSTRUCCION_CIVIL</option><option value="REMYPE_PEQUENA">REMYPE_PEQUENA</option></select></div>
          <div class="form-group"><label>Actividad Económica</label><input name="economic_activity" value="Servicios Industriales" /></div>
        </div>
        <button type="submit" class="btn btn-primary btn-block">Registrar Empresa</button>
      </form>
    `);
    document.getElementById("new-ctr-form").onsubmit = async (ev) => {
      ev.preventDefault();
      await API.post("/api/contractors", Object.fromEntries(new FormData(ev.target).entries()));
      showToast("Empresa contratista registrada.");
      App.closeModal();
      await App.loadGlobalFilters();
      App.refresh();
    };
  },

  async workers(container) {
    const f = App.getFilters();
    const res = await API.get("/api/workers", { ...f, search: App.searchTerm, unmask: App.unmaskPii ? "1" : "0" });
    const canAdd = ["SUPERADMIN", "COORDINATOR", "AUDITOR", "CONTRACTOR_ADMIN", "CONTRACTOR_USER"].includes(App.user.role);
    container.innerHTML = `
      <div class="page-header">
        <div>
          <h2>Gestión de Trabajadores (${res.workers.length})</h2>
          <p>Enmascaramiento de datos personales conforme a Ley N.º 29733. Clic en un trabajador para abrir su Ficha Individual.</p>
        </div>
        <div class="actions-row">
          ${App.user.role !== "CLIENT_VIEWER" ? `<button class="btn btn-outline" onclick="App.unmaskPii=!App.unmaskPii;App.refresh()">${App.unmaskPii ? "Enmascarar DNI" : "Mostrar DNI Completo"}</button>` : ""}
          ${canAdd ? `<button class="btn btn-primary" onclick="ViewsAdmin.openNewWorkerModal()">+ Registrar Trabajador</button>` : ""}
        </div>
      </div>
      <div class="card">
        <div class="table-wrap">
          <table>
            <thead><tr><th>DNI</th><th>Apellidos y Nombres</th><th>Empresa</th><th>Cargo</th><th>Régimen</th><th>Pensión</th><th>Ingreso</th><th class="text-right">Básico</th><th>Hallazgos</th><th>Estado</th></tr></thead>
            <tbody>
              ${res.workers.map(w => `
                <tr style="cursor:pointer;" onclick="ViewsAdmin.openWorkerDossier('${w.id}')">
                  <td class="mono">${esc(w.dni_display)}</td>
                  <td><strong>${esc(w.full_name)}</strong></td>
                  <td>${esc(w.contractor_name)}</td>
                  <td>${esc(w.position)}</td>
                  <td>${esc(w.labor_regime)}</td>
                  <td>${esc(w.pension_system)}</td>
                  <td>${fmtDatePE(w.hire_date)}</td>
                  <td class="text-right mono">${esc(w.base_salary_display)}</td>
                  <td>${w.open_findings_count > 0 ? `<span class="badge badge-red">${w.open_findings_count}</span>` : '<span class="badge badge-green">0</span>'}</td>
                  <td>${badgeStatus(w.status)}</td>
                </tr>`).join("")}
            </tbody>
          </table>
        </div>
      </div>
    `;
  },

  async openWorkerDossier(workerId) {
    const d = await API.get(`/api/workers/${workerId}/dossier`);
    const w = d.worker;
    App.openDrawer(`Ficha Individual del Trabajador – ${w.full_name}`, `
      <div class="card" style="padding:12px;">
        <div><strong>${esc(w.full_name)}</strong> ${badgeStatus(w.status)}</div>
        <div class="muted">DNI: <span class="mono">${esc(w.dni)}</span> · Empresa: ${esc(w.contractor_name)} · Proyecto: ${esc(w.project_name)}</div>
        <div class="muted">Cargo: ${esc(w.position)} · Régimen: ${esc(w.labor_regime)} · Pensión: ${esc(w.pension_system)} · Ingreso: ${fmtDatePE(w.hire_date)}</div>
        <div class="muted">Alta T-Registro: ${fmtDatePE(w.t_registro_alta_date)} · Baja: ${fmtDatePE(w.t_registro_baja_date)}</div>
      </div>
      <h4>Hallazgos Laborales (${d.findings.length})</h4>
      ${d.findings.length ? d.findings.map(fi => `
        <div class="card" style="padding:10px;">
          <strong>${esc(fi.code)}</strong> (${esc(fi.period_code)}) ${badgeCriticality(fi.criticality)} ${badgeStatus(fi.status)}
          <div style="font-size:12px;margin-top:4px;">${esc(fi.description)}</div>
          <div class="muted" style="font-size:11px;">Pendiente: ${fmtPEN(fi.contingency_pending)}</div>
        </div>`).join("") : '<p class="muted">Sin hallazgos registrados.</p>'}
      <h4>Papel de Trabajo Reciente (${d.workpapers.length})</h4>
      <div class="table-wrap">
        <table>
          <thead><tr><th>Periodo</th><th>Concepto</th><th class="text-right">Declarado</th><th class="text-right">Recalc.</th><th>Resultado</th></tr></thead>
          <tbody>
            ${d.workpapers.slice(0, 14).map(wp => `<tr><td>${esc(wp.period_code)}</td><td>${esc(wp.concept_name)}</td><td class="text-right mono">${fmtPEN(wp.declared_amount)}</td><td class="text-right mono">${fmtPEN(wp.recalculated_amount)}</td><td>${badgeStatus(wp.result)}</td></tr>`).join("")}
          </tbody>
        </table>
      </div>
    `);
  },

  async openNewWorkerModal() {
    const ctRes = await API.get("/api/contractors");
    App.openModal("Registrar Trabajador", `
      <form id="new-wrk-form">
        <div class="form-group"><label>Empresa Contratista</label><select name="contractor_id">${ctRes.contractors.map(c => `<option value="${c.id}">${esc(c.business_name)}</option>`).join("")}</select></div>
        <div class="form-grid-2">
          <div class="form-group"><label>DNI (8 dígitos)</label><input name="dni" required maxlength="8" /></div>
          <div class="form-group"><label>Fecha de Ingreso</label><input type="date" name="hire_date" value="2027-01-15" required /></div>
        </div>
        <div class="form-group"><label>Apellidos y Nombres</label><input name="full_name" required /></div>
        <div class="form-grid-2">
          <div class="form-group"><label>Cargo</label><input name="position" value="Técnico Electromecánico" /></div>
          <div class="form-group"><label>Remuneración Básica (PEN)</label><input type="number" step="0.01" name="base_salary" value="2600.00" /></div>
        </div>
        <div class="form-grid-2">
          <div class="form-group"><label>Régimen</label><select name="labor_regime"><option value="REGIMEN_GENERAL">REGIMEN_GENERAL</option><option value="CONSTRUCCION_CIVIL">CONSTRUCCION_CIVIL</option><option value="REMYPE_PEQUENA">REMYPE_PEQUENA</option></select></div>
          <div class="form-group"><label>Sistema Pensionario</label><select name="pension_system"><option value="AFP_INTEGRA">AFP_INTEGRA</option><option value="AFP_PRIMA">AFP_PRIMA</option><option value="ONP">ONP</option></select></div>
        </div>
        <div class="form-group"><label><input type="checkbox" name="has_family_allowance" style="width:auto;margin-right:6px;" /> Aplica Asignación Familiar (10% RMV)</label></div>
        <button type="submit" class="btn btn-primary btn-block">Registrar Trabajador</button>
      </form>
    `);
    document.getElementById("new-wrk-form").onsubmit = async (ev) => {
      ev.preventDefault();
      const form = ev.target;
      const fd = Object.fromEntries(new FormData(form).entries());
      fd.has_family_allowance = form.has_family_allowance.checked;
      await API.post("/api/workers", fd);
      showToast("Trabajador registrado en el padrón.");
      App.closeModal();
      App.refresh();
    };
  },

  async periods(container) {
    const res = await API.get("/api/periods", App.getFilters());
    const isAdmin = ["SUPERADMIN", "COORDINATOR"].includes(App.user.role);
    container.innerHTML = `
      <div class="page-header">
        <div><h2>Periodos de Supervisión (Inicial, Mensual y Cierre)</h2><p>Cada periodo habilitado instancia automáticamente los 17 requisitos documentarios y evalúa reglas de aplicabilidad</p></div>
        <div class="actions-row">
          ${isAdmin ? `<button class="btn btn-teal" onclick="ViewsAdmin.openReloadAuditExcelModal()">↑ Cargar / Sincronizar Excel (.xlsx)</button><button class="btn btn-primary" onclick="ViewsAdmin.openEnablePeriodModal()">+ Habilitar Nuevo Periodo</button>` : ""}
        </div>
      </div>
      <div class="card">
        <div class="table-wrap">
          <table>
            <thead><tr><th>Periodo</th><th>Tipo</th><th>Contratista</th><th>Proyecto</th><th>Límite</th><th>Reqs Conformes</th><th>Hallazgos Abiertos</th><th>Estado Periodo</th><th>Acreditación</th></tr></thead>
            <tbody>
              ${res.periods.map(p => `
                <tr>
                  <td class="mono"><strong>${esc(p.period_code)}</strong></td>
                  <td>${esc(p.supervision_type)}</td>
                  <td><strong>${esc(p.contractor_name)}</strong></td>
                  <td>${esc(p.project_name)}</td>
                  <td>${fmtDatePE(p.submission_deadline)}</td>
                  <td class="mono">${p.reqs_conform} / ${p.reqs_applicable}</td>
                  <td>${p.open_findings > 0 ? `<span class="badge badge-red">${p.open_findings}</span>` : '<span class="badge badge-green">0</span>'}</td>
                  <td>${badgeStatus(p.status)}</td>
                  <td>${badgeStatus(p.accreditation_status)}</td>
                </tr>`).join("")}
            </tbody>
          </table>
        </div>
      </div>
    `;
  },

  async openReloadAuditExcelModal() {
    let permData = null;
    try {
      permData = await API.get("/api/audit-excel/permissions");
    } catch (e) {
      showToast(e.message || "No se pudieron consultar permisos.", true);
      return;
    }
    const perms = permData.permissions || {};
    const cloudInfo = permData.cloud_persistence || {};
    if (!perms.can_sync) {
      showToast(`Tu rol (${permData.role_label}) no tiene permisos para cargar archivos Excel.`, true);
      return;
    }
    const cloudBadge = cloudInfo.enabled
      ? `<span class="badge badge-green" title="Respaldo automático en ${esc(cloudInfo.repo || "")}@${esc(cloudInfo.branch || "")}">☁ Persistencia en la nube ACTIVA</span>`
      : `<span class="badge badge-gray" title="Los datos se guardan en disco local. En Render Free configure CLOUD_BACKUP_TOKEN para persistencia permanente.">💾 Solo disco local</span>`;
    const isSuperadmin = !!perms.can_replace;
    const isContractor = !!perms.scope_to_own_contractor;
    const entityLabels = {
      normative_parameters: "Parámetros Normativos",
      contractors: "Empresas Contratistas",
      workers: "Trabajadores",
      supervision_periods: "Periodos de Supervisión",
      period_requirements: "Requisitos Documentarios (17)",
      payroll_records: "Registros de Nómina",
      payroll_workpapers: "Papeles de Trabajo",
      liquidations: "Liquidaciones (REQ-15)",
      findings: "Observaciones y Hallazgos",
      remediations: "Regularizaciones",
    };

    const allowedBadges = [
      perms.can_sync_contractor_inputs ? '<span class="badge badge-green">✓ Hojas (contratista): Bases, Asistencia, Quinta, Declarada</span>' : "",
      perms.can_sync_documents ? '<span class="badge badge-green">✓ Documentos (17 req.)</span>' : '<span class="badge badge-gray">✕ Documentos (solo SEYSES)</span>',
      perms.can_sync_audit_results ? '<span class="badge badge-green">✓ Auditoría: Recálculo, Hallazgos, Liquidaciones</span>' : '<span class="badge badge-gray">✕ Hallazgos / Auditoría (solo SEYSES)</span>',
      perms.can_sync_parameters ? '<span class="badge badge-green">✓ Parámetros / Afectaciones</span>' : '<span class="badge badge-gray">✕ Parámetros normativos (solo Coord./Admin)</span>',
      perms.can_create_contractors ? '<span class="badge badge-green">✓ Crear empresas / periodos</span>' : '<span class="badge badge-gray">✕ Crear empresas / periodos</span>',
    ].filter(Boolean).join(" ");

    App.openModal("Cargar y Sincronizar Excel de Auditoría (.xlsx)", `
      <form id="reload-audit-excel-form">
        <div class="alert-banner alert-info">
          <strong>Rol activo: ${esc(permData.role_label)}</strong><br>
          ${esc(perms.label)}
          <div style="margin-top:8px;display:flex;flex-wrap:wrap;gap:6px;">${allowedBadges} ${cloudBadge}</div>
          <div style="margin-top:10px;display:flex;gap:8px;flex-wrap:wrap;">
            <button type="button" class="btn btn-outline btn-sm" onclick="App.downloadScopedExcel(false)">↓ Descargar Excel (filtro actual)</button>
            <button type="button" class="btn btn-outline btn-sm" onclick="App.downloadScopedExcel(true)">↓ Descargar Excel (todos los periodos)</button>
          </div>
        </div>
        <div class="form-group">
          <label>Archivo Excel (.xlsx) ${isContractor ? "(obligatorio – solo se procesarán las hojas contratista de tu empresa)" : "(si se deja vacío sincroniza el archivo actual del servidor)"}</label>
          <input type="file" id="audit-excel-file" accept=".xlsx" ${isContractor ? "required" : ""} />
        </div>
        ${isSuperadmin ? `
          <div class="form-group">
            <label>Modo de sincronización (exclusivo Superadmin)</label>
            <select id="audit-excel-mode">
              <option value="sync" selected>Sincronización incremental – detectar cambios y crear nuevos registros (Recomendado)</option>
              <option value="replace">Reemplazo total – reiniciar base operativa desde este Excel</option>
            </select>
          </div>
        ` : ""}
        <button type="submit" id="excel-sync-submit-btn" class="btn btn-teal btn-block">Analizar y Sincronizar Excel</button>
      </form>
      <div id="excel-sync-result" class="hidden" style="margin-top:16px;"></div>
    `);

    document.getElementById("reload-audit-excel-form").onsubmit = async (ev) => {
      ev.preventDefault();
      const btn = document.getElementById("excel-sync-submit-btn");
      const outBox = document.getElementById("excel-sync-result");
      const fileInput = document.getElementById("audit-excel-file");
      const modeSel = document.getElementById("audit-excel-mode");
      const mode = modeSel ? modeSel.value : "sync";

      btn.disabled = true;
      btn.textContent = "Procesando hojas y detectando cambios...";
      try {
        let res;
        if (fileInput.files && fileInput.files.length > 0) {
          const fd = new FormData();
          fd.append("file", fileInput.files[0]);
          fd.append("mode", mode);
          res = await API.post("/api/audit-excel/sync", fd);
        } else {
          res = await API.post("/api/audit-excel/sync", { mode });
        }
        if (res.token) API.setToken(res.token);
        const s = res.summary;
        const t = s.totals || { created: 0, updated: 0, unchanged: 0 };
        const byEnt = s.by_entity || {};
        const changes = s.changes || [];
        const notices = s.skipped_notices || [];

        const rowsHtml = Object.entries(entityLabels).map(([k, lbl]) => {
          const st = byEnt[k] || { created: 0, updated: 0, unchanged: 0 };
          if (st.created === 0 && st.updated === 0 && st.unchanged === 0) return "";
          return `<tr>
            <td>${esc(lbl)}</td>
            <td class="text-right mono">${st.created > 0 ? `<span class="badge badge-green">+${st.created}</span>` : "0"}</td>
            <td class="text-right mono">${st.updated > 0 ? `<span class="badge badge-amber">~${st.updated}</span>` : "0"}</td>
            <td class="text-right mono muted">${st.unchanged}</td>
          </tr>`;
        }).join("");

        const noticesHtml = notices.length ? `
          <div class="alert-banner alert-warning" style="margin-top:10px;">
            <strong>Protecciones aplicadas por permisos de rol (${esc(s.role)}):</strong>
            <ul style="margin:6px 0 0 18px;font-size:12px;">
              ${notices.map(n => `<li>${esc(n)}</li>`).join("")}
            </ul>
          </div>
        ` : "";

        const cb = res.cloud_backup || {};
        const cloudResultHtml = cb.enabled
          ? (cb.saved
              ? `<div class="alert-banner alert-success" style="margin-top:10px;">☁ <strong>Guardado permanente en la nube:</strong> ${esc(cb.message || "Snapshot respaldado correctamente.")}</div>`
              : `<div class="alert-banner alert-warning" style="margin-top:10px;">⚠ <strong>Aviso de respaldo en la nube:</strong> ${esc(cb.message || "No se pudo respaldar en la nube.")}</div>`)
          : "";

        const changesHtml = changes.length ? `
          <h4 style="margin:14px 0 8px;">Detalle de Cambios Detectados (${changes.length}${s.changes_truncated ? "+" : ""})</h4>
          <div class="table-wrap" style="max-height:220px;overflow-y:auto;">
            <table>
              <thead><tr><th>Acción</th><th>Entidad</th><th>Clave</th><th>Detalle</th></tr></thead>
              <tbody>
                ${changes.map(c => `
                  <tr>
                    <td><span class="badge ${c.action === "CREADO" ? "badge-green" : "badge-amber"}">${esc(c.action)}</span></td>
                    <td>${esc(entityLabels[c.entity] || c.entity)}</td>
                    <td class="mono"><strong>${esc(c.key)}</strong></td>
                    <td style="font-size:11.5px;">${esc(c.detail)}</td>
                  </tr>`).join("")}
              </tbody>
            </table>
          </div>
        ` : `<div class="alert-banner alert-info" style="margin-top:10px;">No se detectaron cambios ni nuevos registros dentro de tu alcance permitido.</div>`;

        outBox.innerHTML = `
          ${cloudResultHtml}
          <div class="kpi-grid" style="grid-template-columns:repeat(3,1fr);margin-bottom:12px;">
            <div class="kpi-card green"><div class="kpi-label">Nuevos Creados</div><div class="kpi-value">+${t.created}</div></div>
            <div class="kpi-card amber"><div class="kpi-label">Actualizados</div><div class="kpi-value">~${t.updated}</div></div>
            <div class="kpi-card"><div class="kpi-label">Sin Cambios</div><div class="kpi-value">${t.unchanged}</div></div>
          </div>
          <div class="table-wrap">
            <table>
              <thead><tr><th>Entidad</th><th class="text-right">Nuevos</th><th class="text-right">Modificados</th><th class="text-right">Sin cambios</th></tr></thead>
              <tbody>${rowsHtml}</tbody>
            </table>
          </div>
          ${noticesHtml}
          ${changesHtml}
          <div style="margin-top:12px;text-align:right;">
            <button type="button" class="btn btn-primary" onclick="App.closeModal()">Cerrar y Ver Datos Actualizados</button>
          </div>
        `;
        outBox.classList.remove("hidden");
        showToast(`Sincronización completada: +${t.created} nuevos, ~${t.updated} modificados.`);
        await App.loadGlobalFilters();
        App.refresh();
      } catch (e) {
        showToast(e.message, true);
      } finally {
        btn.disabled = false;
        btn.textContent = "Analizar y Sincronizar Excel";
      }
    };
  },

  async openEnablePeriodModal() {
    const scRes = await API.get("/api/contracts");
    App.openModal("Habilitar Periodo de Supervisión", `
      <form id="new-per-form">
        <div class="form-group"><label>Contrato de Servicio / Contratista</label><select name="service_contract_id" required>${scRes.contracts.map(sc => `<option value="${sc.id}">${esc(sc.contractor_name)} – ${esc(sc.contract_number)}</option>`).join("")}</select></div>
        <div class="form-grid-2">
          <div class="form-group"><label>Periodo (AAAA-MM)</label><input name="period_code" value="2027-03" required /></div>
          <div class="form-group"><label>Tipo de Supervisión</label><select name="supervision_type"><option value="MENSUAL">MENSUAL</option><option value="INICIAL">INICIAL</option><option value="CIERRE">CIERRE</option></select></div>
        </div>
        <div class="form-group"><label>Fecha Límite de Presentación</label><input type="date" name="submission_deadline" value="2027-04-05" required /></div>
        <button type="submit" class="btn btn-primary btn-block">Habilitar Periodo e Instanciar 17 Requisitos</button>
      </form>
    `);
    document.getElementById("new-per-form").onsubmit = async (ev) => {
      ev.preventDefault();
      try {
        await API.post("/api/periods", Object.fromEntries(new FormData(ev.target).entries()));
        showToast("Periodo habilitado con los 17 requisitos documentarios.");
        App.closeModal();
        App.refresh();
      } catch (e) { showToast(e.message, true); }
    };
  },

  async normative(container) {
    const res = await API.get("/api/normative");
    const isAdmin = ["SUPERADMIN", "COORDINATOR"].includes(App.user.role);
    container.innerHTML = `
      <div class="page-header">
        <div><h2>Configuración Normativa Histórica (Legislación Laboral Peruana)</h2><p>Los cálculos históricos utilizan los parámetros verificados vigentes en el periodo evaluado. Parámetros de demo 2027 claramente identificados.</p></div>
        <div class="actions-row">${isAdmin ? `<button class="btn btn-primary" onclick="ViewsAdmin.openNewNormativeModal()">+ Nuevo Parámetro</button>` : ""}</div>
      </div>
      <div class="card">
        <div class="table-wrap">
          <table>
            <thead><tr><th>Código</th><th>Parámetro</th><th>Categoría</th><th>Valor</th><th>Vigencia</th><th>Base Normativa y Fuente</th><th>Estado</th></tr></thead>
            <tbody>
              ${res.parameters.map(p => `
                <tr>
                  <td class="mono"><strong>${esc(p.param_code)}</strong></td>
                  <td><strong>${esc(p.name)}</strong></td>
                  <td>${esc(p.category)}</td>
                  <td class="mono"><strong>${esc(p.value)}</strong> <span class="muted">${esc(p.unit)}</span></td>
                  <td>${fmtDatePE(p.valid_from)} → ${p.valid_to ? fmtDatePE(p.valid_to) : "Vigente"}</td>
                  <td style="font-size:11.5px;">${esc(p.legal_basis)}<div class="muted">${esc(p.source)} · v${esc(p.version)}</div></td>
                  <td>
                    ${p.is_verified ? '<span class="badge badge-green">Verificado</span>' : '<span class="badge badge-amber">Pendiente</span>'}
                    ${p.is_fictitious_demo ? '<div><span class="badge badge-blue" style="margin-top:3px;">Ref. Demo 2027</span></div>' : ""}
                  </td>
                </tr>`).join("")}
            </tbody>
          </table>
        </div>
      </div>
    `;
  },

  openNewNormativeModal() {
    App.openModal("Agregar Parámetro Normativo", `
      <form id="new-norm-form">
        <div class="form-grid-2">
          <div class="form-group"><label>Código</label><input name="param_code" required placeholder="Ej. RMV" /></div>
          <div class="form-group"><label>Categoría</label><input name="category" value="Remuneraciones" /></div>
        </div>
        <div class="form-group"><label>Nombre</label><input name="name" required /></div>
        <div class="form-grid-2">
          <div class="form-group"><label>Valor</label><input name="value" required /></div>
          <div class="form-group"><label>Unidad</label><select name="unit"><option value="PEN">PEN</option><option value="PORCENTAJE">PORCENTAJE</option><option value="DIAS">DIAS</option><option value="FACTOR">FACTOR</option></select></div>
        </div>
        <div class="form-grid-2">
          <div class="form-group"><label>Vigencia Desde</label><input type="date" name="valid_from" value="2027-01-01" required /></div>
          <div class="form-group"><label>Base Normativa</label><input name="legal_basis" required /></div>
        </div>
        <button type="submit" class="btn btn-primary btn-block">Guardar Parámetro Verificado</button>
      </form>
    `);
    document.getElementById("new-norm-form").onsubmit = async (ev) => {
      ev.preventDefault();
      await API.post("/api/normative", Object.fromEntries(new FormData(ev.target).entries()));
      showToast("Parámetro normativo registrado en trazabilidad.");
      App.closeModal();
      App.refresh();
    };
  },

  async securityAudit(container) {
    const [logsRes, usersRes] = await Promise.all([
      API.get("/api/audit-logs"),
      ["SUPERADMIN", "COORDINATOR"].includes(App.user.role) ? API.get("/api/users") : Promise.resolve({ users: [] }),
    ]);
    const ch = logsRes.chain_integrity;
    container.innerHTML = `
      <div class="page-header">
        <div>
          <h2>Seguridad, Usuarios, RBAC y Trazabilidad Inmutable</h2>
          <p>Cadena hash SHA-256 verificable · Protección de datos Ley N.º 29733 · MFA TOTP en perfiles privilegiados SEYSES</p>
        </div>
        <div class="actions-row">
          <span class="badge ${ch.valid ? "badge-green" : "badge-red"}">${ch.valid ? `✓ Cadena Inmutable Íntegra (${ch.checked} registros)` : "⚠ Integridad comprometida"}</span>
          ${App.user.role === "SUPERADMIN" ? `<button class="btn btn-primary" onclick="ViewsAdmin.openNewUserModal()">+ Crear Usuario</button>` : ""}
        </div>
      </div>

      ${usersRes.users.length ? `
        <div class="card">
          <div class="card-header"><h3 class="card-title">Usuarios y Perfiles RBAC (${usersRes.users.length})</h3></div>
          <div class="table-wrap">
            <table>
              <thead><tr><th>Usuario</th><th>Correo</th><th>Rol</th><th>Alcance Empresa</th><th>MFA TOTP</th><th>Último Acceso</th></tr></thead>
              <tbody>
                ${usersRes.users.map(u => `
                  <tr>
                    <td><strong>${esc(u.full_name)}</strong></td>
                    <td class="mono">${esc(u.email)}</td>
                    <td><span class="badge badge-navy">${esc(u.role)}</span></td>
                    <td>${esc(u.contractor_name || u.client_name || "Global SEYSES")}</td>
                    <td>${u.mfa_enabled ? '<span class="badge badge-green">Activo</span>' : '<span class="badge badge-gray">Opcional</span>'}</td>
                    <td>${fmtDatePE(u.last_login_at)}</td>
                  </tr>`).join("")}
              </tbody>
            </table>
          </div>
        </div>` : ""}

      <div class="card">
        <div class="card-header"><h3 class="card-title">Registro Inmutable de Auditoría (Últimos ${logsRes.logs.length} eventos)</h3></div>
        <div class="table-wrap" style="max-height:420px;overflow-y:auto;">
          <table>
            <thead><tr><th>#</th><th>Fecha / Hora (Lima)</th><th>Usuario / Rol</th><th>Acción</th><th>Entidad</th><th>Motivo</th><th>Hash SHA-256</th></tr></thead>
            <tbody>
              ${logsRes.logs.map(l => `
                <tr>
                  <td class="mono">${l.seq_num}</td>
                  <td class="mono" style="font-size:11.5px;">${esc(l.created_at.replace("T", " "))}</td>
                  <td>${esc(l.user_email)} <span class="badge badge-gray" style="font-size:10px;">${esc(l.user_role)}</span></td>
                  <td><strong>${esc(l.action)}</strong></td>
                  <td class="mono" style="font-size:11px;">${esc(l.entity_type)}</td>
                  <td>${esc(l.reason || "")}</td>
                  <td class="mono" style="font-size:10.5px;">${esc(l.entry_hash.slice(0, 14))}...</td>
                </tr>`).join("")}
            </tbody>
          </table>
        </div>
      </div>
    `;
  },

  async openNewUserModal() {
    const [clRes, ctRes] = await Promise.all([API.get("/api/clients"), API.get("/api/contractors")]);
    App.openModal("Crear Usuario del Sistema", `
      <form id="new-usr-form">
        <div class="form-grid-2">
          <div class="form-group"><label>Correo Corporativo</label><input type="email" name="email" required /></div>
          <div class="form-group"><label>Contraseña Inicial</label><input type="password" name="password" value="Contratista2027!" required /></div>
        </div>
        <div class="form-group"><label>Nombre Completo</label><input name="full_name" required /></div>
        <div class="form-grid-2">
          <div class="form-group">
            <label>Rol RBAC</label>
            <select name="role">
              <option value="CONTRACTOR_ADMIN">Administrador Contratista</option>
              <option value="CONTRACTOR_USER">Usuario Operativo Contratista</option>
              <option value="AUDITOR">Auditor Laboral SEYSES (MFA)</option>
              <option value="COORDINATOR">Coordinador SEYSES (MFA)</option>
              <option value="CLIENT_VIEWER">Cliente Principal (Statkraft)</option>
            </select>
          </div>
          <div class="form-group"><label>Cliente</label><select name="client_id">${clRes.clients.map(c => `<option value="${c.id}">${esc(c.business_name)}</option>`).join("")}</select></div>
        </div>
        <div class="form-group">
          <label>Empresa Contratista (obligatorio para roles contratista)</label>
          <select name="contractor_id"><option value="">Ninguna (SEYSES / Cliente)</option>${ctRes.contractors.map(c => `<option value="${c.id}">${esc(c.business_name)}</option>`).join("")}</select>
        </div>
        <button type="submit" class="btn btn-primary btn-block">Crear Usuario</button>
      </form>
    `);
    document.getElementById("new-usr-form").onsubmit = async (ev) => {
      ev.preventDefault();
      const fd = Object.fromEntries(new FormData(ev.target).entries());
      if (!fd.contractor_id) delete fd.contractor_id;
      try {
        await API.post("/api/users", fd);
        showToast("Usuario creado y auditado.");
        App.closeModal();
        App.refresh();
      } catch (e) { showToast(e.message, true); }
    };
  },

  async emailAlerts(container) {
    const critFilter = App.viewParams.criticality || "";
    const isSeyses = ["SUPERADMIN", "COORDINATOR", "AUDITOR"].includes(App.user.role);
    const [cfgRes, boxRes] = await Promise.all([
      API.get("/api/alerts/email-config"),
      API.get("/api/alerts/outbox", critFilter ? { criticality: critFilter } : {}),
    ]);
    const st = cfgRes.settings || {};
    const prov = cfgRes.provider_status || {};
    const stats = cfgRes.stats || { total: 0, sent: 0, simulated: 0, errors: 0 };
    const contractors = cfgRes.contractors || [];
    const emails = boxRes.emails || [];

    const provBanner = prov.real_delivery
      ? `<div class="alert-banner alert-success">✓ <strong>Envío Real Activo (${esc(prov.label)}):</strong> Remitente <code>${esc(prov.from_name)} &lt;${esc(prov.from_email)}&gt;</code>. Los correos llegan en tiempo real a la bandeja de entrada configurada.</div>`
      : `<div class="alert-banner alert-info">ℹ <strong>${esc(prov.label)}:</strong> Todas las alertas quedan registradas abajo con vista previa HTML corporativa. Para entrega real en bandeja desde Render Free, añade <code>BREVO_API_KEY</code> y <code>EMAIL_FROM</code> (o credenciales <code>SMTP_*</code>) en las variables de entorno de Render.</div>`;

    container.innerHTML = `
      <div class="page-header">
        <div>
          <h2>Centro de Alertas Automáticas por Correo (Según Criticidad)</h2>
          <p>Enrutamiento automático por nivel de riesgo P × I: solicitud de subsanación a contratista (CC Statkraft) o alerta directa a Statkraft</p>
        </div>
        <div class="actions-row">
          ${isSeyses ? `<button class="btn btn-teal" id="btn-send-test-email">✉ Enviar Correo de Prueba a Statkraft</button>` : ""}
          <button class="btn btn-outline" onclick="App.navigate('findings')">Ir a Hallazgos</button>
        </div>
      </div>

      ${provBanner}

      <div class="grid-2">
        <div class="card">
          <div class="card-header"><h3 class="card-title">Reglas de Notificación por Nivel de Riesgo</h3><span class="badge badge-navy">Metodología P × I</span></div>
          <div style="display:flex;flex-direction:column;gap:10px;font-size:12.5px;">
            <div style="padding:11px 13px;border-radius:4px;border-left:4px solid var(--seyses-green);background:var(--surface-alt);">
              <div>${badgeCriticality("BAJO")} ${badgeCriticality("MEDIO")} <span class="mono muted">(Puntaje 1–9)</span></div>
              <div style="margin-top:6px;"><strong>Para:</strong> Correo de la empresa contratista o subcontratista afectada</div>
              <div><strong>Copia (CC):</strong> <span class="mono">${esc(st.statkraft_email || "mcencara@seyses.com")}</span> (Statkraft)</div>
              <div class="muted" style="font-size:11.5px;margin-top:3px;">Solicita formalmente la subsanación correspondiente con fecha límite y detalle técnico.</div>
            </div>
            <div style="padding:11px 13px;border-radius:4px;border-left:4px solid var(--red);background:var(--surface-alt);">
              <div>${badgeCriticality("ALTO")} ${badgeCriticality("CRITICO")} <span class="mono muted">(Puntaje 10–25)</span></div>
              <div style="margin-top:6px;"><strong>Alerta Directa (Para):</strong> <span class="mono"><strong>${esc(st.statkraft_email || "mcencara@seyses.com")}</strong></span> (Statkraft)</div>
              ${st.seyses_cc_email ? `<div><strong>Copia (CC):</strong> <span class="mono">${esc(st.seyses_cc_email)}</span></div>` : ""}
              <div class="muted" style="font-size:11.5px;margin-top:3px;">Permite a Statkraft tomar medidas preventivas y correctivas oportunas frente a contingencias o sanciones laborales.</div>
            </div>
          </div>
          <div class="kpi-grid" style="grid-template-columns:repeat(3,1fr);margin-top:14px;margin-bottom:0;">
            <div class="kpi-card green" style="padding:10px;"><div class="kpi-label">Enviados Reales</div><div class="kpi-value" style="font-size:18px;">${stats.sent}</div></div>
            <div class="kpi-card blue" style="padding:10px;"><div class="kpi-label">Simulados</div><div class="kpi-value" style="font-size:18px;">${stats.simulated}</div></div>
            <div class="kpi-card red" style="padding:10px;"><div class="kpi-label">Errores</div><div class="kpi-value" style="font-size:18px;">${stats.errors}</div></div>
          </div>
        </div>

        <div class="card">
          <div class="card-header"><h3 class="card-title">Destinatarios de Prueba / Demo</h3><span class="badge badge-blue">Statkraft & Contratistas</span></div>
          <form id="email-config-form">
            <div class="form-group">
              <label>Correo Statkraft (Perfil Cliente / Demo)</label>
              <input type="email" name="statkraft_email" value="${esc(st.statkraft_email || "mcencara@seyses.com")}" ${isSeyses ? "required" : "disabled"} />
            </div>
            <div class="form-grid-2">
              <div class="form-group">
                <label>CC Coordinación SEYSES (opcional)</label>
                <input type="email" name="seyses_cc_email" value="${esc(st.seyses_cc_email || "")}" placeholder="coordinador@seyses.com" ${isSeyses ? "" : "disabled"} />
              </div>
              <div class="form-group">
                <label>Redirigir correos contratistas (demo, opcional)</label>
                <input type="email" name="demo_override_contractor_email" value="${esc(st.demo_override_contractor_email || "")}" placeholder="Dejar vacío para usar correo de cada empresa" ${isSeyses ? "" : "disabled"} />
              </div>
            </div>
            <div class="form-group">
              <label>Correos por Empresa Contratista</label>
              <div style="display:flex;flex-direction:column;gap:6px;">
                ${contractors.map(c => `
                  <div style="display:flex;align-items:center;gap:8px;">
                    <span style="min-width:120px;font-size:12px;font-weight:700;">${esc(c.trade_name || c.business_name)}</span>
                    <input type="email" data-ctr-email="${esc(c.id)}" value="${esc(c.contact_email || "")}" ${isSeyses ? "" : "disabled"} style="flex:1;padding:6px 8px;" />
                  </div>`).join("")}
              </div>
            </div>
            <div style="display:flex;gap:14px;flex-wrap:wrap;font-size:12px;margin:10px 0;">
              <label style="display:inline-flex;align-items:center;gap:5px;cursor:pointer;"><input type="checkbox" name="auto_send_on_create" ${st.auto_send_on_create ? "checked" : ""} ${isSeyses ? "" : "disabled"} style="width:auto;" /> Enviar al crear hallazgo</label>
              <label style="display:inline-flex;align-items:center;gap:5px;cursor:pointer;"><input type="checkbox" name="auto_send_on_notify" ${st.auto_send_on_notify ? "checked" : ""} ${isSeyses ? "" : "disabled"} style="width:auto;" /> Enviar al notificar</label>
              <label style="display:inline-flex;align-items:center;gap:5px;cursor:pointer;"><input type="checkbox" name="auto_send_on_escalate" ${st.auto_send_on_escalate ? "checked" : ""} ${isSeyses ? "" : "disabled"} style="width:auto;" /> Enviar al escalar a Alto/Crítico</label>
            </div>
            ${isSeyses ? `<button type="submit" class="btn btn-primary btn-block">Guardar Configuración de Alertas</button>` : ""}
          </form>
        </div>
      </div>

      <div class="demo-strip">
        ${[["", "Todas las Alertas"], ["CRITICO", "Crítico"], ["ALTO", "Alto"], ["MEDIO", "Moderado"], ["BAJO", "Bajo"]].map(([c, lbl]) => `
          <button class="demo-chip ${critFilter === c ? "active" : ""}" onclick="App.navigate('email_alerts', ${c ? `{criticality:'${c}'}` : "{}"})">${lbl}</button>
        `).join("")}
      </div>

      <div class="card">
        <div class="card-header"><h3 class="card-title">Bandeja de Salida de Alertas (${emails.length})</h3><span class="muted">Haz clic en "Ver Correo" para inspeccionar el mensaje corporativo</span></div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Fecha</th><th>Hallazgo</th><th>Criticidad</th><th>Regla Aplicada</th><th>Para / CC</th><th>Estado</th><th>Acción</th></tr></thead>
            <tbody>
              ${emails.length ? emails.map((em, idx) => {
                const stBadge = em.delivery_status === "ENVIADO"
                  ? `<span class="badge badge-green">✓ ENVIADO (${esc(em.provider)})</span>`
                  : (em.delivery_status === "ERROR"
                      ? `<span class="badge badge-red" title="${esc(em.error_message || "")}">✕ ERROR</span>`
                      : `<span class="badge badge-blue">SIMULADO</span>`);
                const ruleLbl = em.routing_rule === "ALERTA_DIRECTA_STATKRAFT"
                  ? `<span class="badge badge-red">Directo a Statkraft</span>`
                  : (em.routing_rule === "PRUEBA" ? `<span class="badge badge-navy">Prueba</span>` : `<span class="badge badge-green">Contratista + CC Statkraft</span>`);
                return `
                  <tr>
                    <td class="mono" style="font-size:11px;">${fmtDatePE(em.created_at)}<div class="muted">${esc((em.created_at || "").slice(11, 16))}</div></td>
                    <td class="mono"><strong>${esc(em.finding_code || "—")}</strong><div class="muted" style="font-family:var(--font-primary);font-size:11px;">${esc(em.contractor_name || "")}</div></td>
                    <td>${badgeCriticality(em.criticality)} <span class="mono muted" style="font-size:10.5px;">(${em.risk_score || 0})</span></td>
                    <td>${ruleLbl}</td>
                    <td style="font-size:11.5px;">
                      <div><strong>Para:</strong> <span class="mono">${esc(em.to_emails)}</span></div>
                      ${em.cc_emails ? `<div class="muted"><strong>CC:</strong> <span class="mono">${esc(em.cc_emails)}</span></div>` : ""}
                    </td>
                    <td>${stBadge}${em.error_message ? `<div style="font-size:10.5px;color:var(--red);max-width:200px;">${esc(em.error_message)}</div>` : ""}</td>
                    <td><button class="btn btn-outline btn-sm" data-preview-em="${idx}">👁 Ver Correo</button></td>
                  </tr>`;
              }).join("") : `<tr><td colspan="7" class="muted" style="text-align:center;padding:20px;">Aún no se han enviado alertas. Usa "✉ Enviar Correo de Prueba" o el botón "✉ Alerta" en cualquier hallazgo.</td></tr>`}
            </tbody>
          </table>
        </div>
      </div>
    `;

    container.querySelectorAll("[data-preview-em]").forEach(btn => {
      btn.onclick = () => ViewsAdmin.openEmailPreviewModal(emails[Number(btn.dataset.previewEm)]);
    });

    const testBtn = container.querySelector("#btn-send-test-email");
    if (testBtn) {
      testBtn.onclick = async () => {
        testBtn.disabled = true;
        try {
          const res = await API.post("/api/alerts/test", {});
          if (res.delivery_status === "ERROR") {
            showToast(`Error al enviar correo de prueba: ${res.error}`, true);
          } else {
            showToast(`Correo de prueba (${res.delivery_status}) → ${res.entry.to_emails}`);
          }
          ViewsAdmin.openEmailPreviewModal(res.entry);
          App.refresh();
        } catch (e) {
          showToast(e.message || "Error al enviar prueba.", true);
        } finally {
          testBtn.disabled = false;
        }
      };
    }

    const cfgForm = container.querySelector("#email-config-form");
    if (cfgForm && isSeyses) {
      cfgForm.onsubmit = async (ev) => {
        ev.preventDefault();
        const fd = new FormData(cfgForm);
        const contractor_emails = [...cfgForm.querySelectorAll("[data-ctr-email]")].map(inp => ({
          id: inp.dataset.ctrEmail,
          contact_email: inp.value.trim(),
        }));
        try {
          await API.put("/api/alerts/email-config", {
            statkraft_email: fd.get("statkraft_email"),
            seyses_cc_email: fd.get("seyses_cc_email"),
            demo_override_contractor_email: fd.get("demo_override_contractor_email"),
            auto_send_on_create: cfgForm.auto_send_on_create.checked,
            auto_send_on_notify: cfgForm.auto_send_on_notify.checked,
            auto_send_on_escalate: cfgForm.auto_send_on_escalate.checked,
            contractor_emails,
          });
          showToast("Configuración de alertas y correos guardada.");
          App.refresh();
        } catch (e) {
          showToast(e.message || "Error al guardar configuración.", true);
        }
      };
    }
  },

  openEmailPreviewModal(em) {
    if (!em) return;
    App.openModal(`Vista Previa de Correo — ${em.finding_code || "Alerta"}`, `
      <div style="font-size:12px;margin-bottom:10px;padding:10px;background:var(--surface-alt);border:1px solid var(--border);border-radius:4px;">
        <div><strong>Asunto:</strong> ${esc(em.subject)}</div>
        <div><strong>Para:</strong> <span class="mono">${esc(em.to_emails)}</span></div>
        ${em.cc_emails ? `<div><strong>CC:</strong> <span class="mono">${esc(em.cc_emails)}</span></div>` : ""}
        <div><strong>Estado:</strong> ${esc(em.delivery_status)} (${esc(em.provider)}) · <strong>Regla:</strong> ${esc(em.routing_rule)}</div>
        ${em.error_message ? `<div style="color:var(--red);margin-top:4px;"><strong>Detalle error:</strong> ${esc(em.error_message)}</div>` : ""}
      </div>
      <iframe id="email-preview-iframe" sandbox="" style="width:100%;height:420px;border:1px solid var(--border);border-radius:4px;background:#F4F5F6;"></iframe>
    `);
    const ifr = document.getElementById("email-preview-iframe");
    if (ifr) ifr.srcdoc = em.html_body || "";
  },
};
