/* Dashboards (Client Executive, SEYSES Operative, Contractor Portal) & Consolidated 17-Req Matrix */
const ViewsDashboards = {
  async executive(container) {
    const f = App.getFilters();
    const d = await API.get("/api/dashboards/executive", f);
    const g = d.general, e = d.economic, r = d.risks, ch = d.charts;

    const coverageBanner = g.coverage_warning
      ? `<div class="alert-banner alert-warning">⚠ <strong>Advertencia de Cobertura (${esc(g.cobertura_evaluacion.display)}):</strong> La cobertura de evaluación es menor al 80% o existen controles pendientes (${g.controls_pending}) / con información insuficiente (${g.controls_insufficient}). No emitir cumplimiento definitivo.</div>`
      : "";

    container.innerHTML = `
      <div class="page-header">
        <div>
          <h2>Dashboard Ejecutivo de Cumplimiento Laboral</h2>
          <p>Indicadores técnicos, económicos y de riesgo calculados en tiempo real desde la base de datos (Moneda: PEN S/)</p>
        </div>
        <div class="actions-row">
          <button class="btn btn-outline" onclick="App.navigate('consolidated_matrix')">Matriz Consolidada 17 Req.</button>
          <button class="btn btn-teal" onclick="App.navigate('reports')">Informes PDF / Excel</button>
        </div>
      </div>
      ${coverageBanner}

      <div class="kpi-grid">
        <div class="kpi-card teal" onclick="App.navigate('contractor_portal')">
          <div class="kpi-label">Avance Documental</div>
          <div class="kpi-value">${esc(g.avance_documental.display)}</div>
          <div class="kpi-sub">${g.reqs_submitted} / ${g.reqs_applicable} reqs exigibles (${g.reqs_not_applicable} NA)</div>
        </div>
        <div class="kpi-card green" onclick="App.navigate('consolidated_matrix')">
          <div class="kpi-label">Cumplimiento Documental</div>
          <div class="kpi-value">${esc(g.cumplimiento_documental.display)}</div>
          <div class="kpi-sub">${g.reqs_conform} conformes · ${g.reqs_observed} observados · ${g.reqs_pending} pend.</div>
        </div>
        <div class="kpi-card blue" onclick="App.navigate('validation_matrix')" title="Fórmula: Evaluaciones conformes / (Trabajadores × 27 conceptos económicos) × 100. Clic para filtrar por trabajador.">
          <div class="kpi-label">Cumplimiento Laboral (27 Conceptos)</div>
          <div class="kpi-value">${esc(g.cumplimiento_laboral.display)}</div>
          <div class="kpi-sub">${g.econ_concepts_conform} / ${g.econ_concepts_applicable} conformes · <strong>${g.econ_concepts_non_conform} obs.</strong> (${g.econ_worker_period_slots} trab. × ${g.econ_concepts_base_count})</div>
        </div>
        <div class="kpi-card" onclick="App.navigate('workers')">
          <div class="kpi-label">Trabajadores Supervisados</div>
          <div class="kpi-value">${g.workers_evaluated} / ${g.workers_registered}</div>
          <div class="kpi-sub">Afectados: <strong>${g.workers_affected}</strong> · Empresas: ${g.contractors_supervised}</div>
        </div>
        <div class="kpi-card red" onclick="App.navigate('contingencies')">
          <div class="kpi-label">Contingencia Pendiente</div>
          <div class="kpi-value">${fmtPEN(e.contingency_pending)}</div>
          <div class="kpi-sub">Confirmada: ${fmtPEN(e.contingency_confirmed)} · Reg.: ${fmtPEN(e.contingency_regularized)}</div>
        </div>
        <div class="kpi-card ${e.economic_risk_level === "CRITICO" ? "red" : e.economic_risk_level === "ALTO" ? "amber" : e.economic_risk_level === "MODERADO" ? "blue" : "green"}" onclick="App.navigate('contingencies')"
             data-tip-title="Riesgo Económico sobre Planilla Bruta"
             data-tip-body="Mide la exposición financiera: Saldo Pendiente (${fmtPEN(e.contingency_pending)}) ÷ Planilla Bruta Evaluada (${fmtPEN(e.gross_payroll_total)}) × 100. Es independiente del % de Cumplimiento Laboral (${esc(g.cumplimiento_laboral.display)}) y Documental (${esc(g.cumplimiento_documental.display)})."
             data-tip-color="${e.economic_risk_level === "CRITICO" ? "#C53030" : e.economic_risk_level === "ALTO" ? "#D97706" : "#117894"}"
             data-tip-hint="Clic para ver el detalle de exposición por contratista">
          <div class="kpi-label">Riesgo Económico (% Planilla)</div>
          <div class="kpi-value">${esc(e.economic_risk_display || "Sin planilla")}</div>
          <div class="kpi-sub">Planilla bruta: <strong>${fmtPEN(e.gross_payroll_total)}</strong> · <em>Exposición ≠ Cumplimiento</em></div>
        </div>
        <div class="kpi-card amber" onclick="App.navigate('findings', {only_open:'1'})"
             data-tip-title="Riesgos Críticos y Altos (P × I)"
             data-tip-body="Crítico (16–25): escalamiento inmediato a Statkraft. Alto (10–15): plan correctivo y seguimiento prioritario."
             data-tip-color="#D97706"
             data-tip-hint="Clic para ver hallazgos abiertos">
          <div class="kpi-label">Riesgos Críticos / Altos</div>
          <div class="kpi-value">${r.critico} Crít. / ${r.alto} Alt.</div>
          <div class="kpi-sub">Abiertos: ${r.open_findings} · Reincidencias: ${r.recidivists} · Subsanación: ${esc(g.tasa_subsanacion.display)}</div>
        </div>
      </div>

      <div class="grid-3">
        <div class="card">
          <div class="card-header"><h3 class="card-title">Indicador Económico Laboral</h3><span class="badge badge-navy">${e.unique_obligations_count} oblig. únicas</span></div>
          <div class="table-wrap" style="border:none;">
            <table>
              <tr style="background:var(--surface-alt);"><td><strong>Planilla Bruta Total Evaluada</strong></td><td class="text-right mono"><strong>${fmtPEN(e.gross_payroll_total)}</strong></td></tr>
              <tr><td>Contingencia Confirmada</td><td class="text-right mono"><strong>${fmtPEN(e.contingency_confirmed)}</strong></td></tr>
              <tr><td>Importe Regularizado Acreditado</td><td class="text-right mono" style="color:var(--green);"><strong>${fmtPEN(e.contingency_regularized)}</strong></td></tr>
              <tr><td><strong>Contingencia Pendiente (Diferencia)</strong></td><td class="text-right mono" style="color:var(--red);"><strong>${fmtPEN(e.contingency_pending)}</strong></td></tr>
              <tr style="background:var(--surface-alt);"
                  data-tip-title="Porcentaje de Riesgo Económico"
                  data-tip-body="Porcentaje que representa el saldo pendiente (${fmtPEN(e.contingency_pending)}) respecto a la planilla bruta total (${fmtPEN(e.gross_payroll_total)}). Indicador financiero distinto al % de cumplimiento laboral y documental."
                  data-tip-color="#C53030">
                <td><strong>Riesgo Económico (% s/ Planilla Bruta)</strong></td>
                <td class="text-right mono"><span class="badge ${e.economic_risk_level === "CRITICO" ? "badge-red" : e.economic_risk_level === "ALTO" ? "badge-amber" : e.economic_risk_level === "MODERADO" ? "badge-blue" : "badge-green"}">${esc(e.economic_risk_display || "Sin planilla")}</span></td>
              </tr>
              <tr><td class="muted">Diferencias Remunerativas y Conciliación</td><td class="text-right mono">${fmtPEN(e.diff_remunerativas)}</td></tr>
              <tr><td class="muted">Diferencias Previsionales</td><td class="text-right mono">${fmtPEN(e.diff_previsionales)}</td></tr>
              <tr><td class="muted">Diferencias Beneficios Sociales</td><td class="text-right mono">${fmtPEN(e.diff_beneficios_sociales)}</td></tr>
              ${Number(e.diff_seguros_polizas || 0) > 0 ? `<tr><td class="muted">Seguros / Pólizas Obligatorias</td><td class="text-right mono">${fmtPEN(e.diff_seguros_polizas)}</td></tr>` : ""}
            </table>
          </div>
        </div>

        <div class="card">
          <div class="card-header"><h3 class="card-title">Hallazgos por Criticidad</h3><span class="muted" style="font-size:11px;">Hover = guía · Clic = detalle</span></div>
          <div id="chart-crit-donut">
            ${Charts.donut(ch.findings_by_criticality, {
              labelKey: "criticality",
              valueKey: "count",
              colors: ["#C53030", "#D97706", "#117894", "#86B5D8"],
              labelMap: { CRITICO: "CRÍTICO", ALTO: "ALTO", MEDIO: "MODERADO", BAJO: "BAJO" },
              tooltipMap: CRITICALITY_HELP,
              onClickAttr: "criticality",
            })}
          </div>
        </div>

        <div class="card">
          <div class="card-header"><h3 class="card-title">Evolución Mensual de Cumplimiento</h3></div>
          ${Charts.verticalComparison(ch.monthly_evolution, {
            labelKey: "period_code",
            series: [
              { key: "cumplimiento_documental", label: "Cump. Documental", color: "#3B414E" },
              { key: "cumplimiento_laboral", label: "Cump. Laboral", color: "#117894" },
            ],
          })}
        </div>
      </div>

      <div class="grid-2">
        <div class="card">
          <div class="card-header"><h3 class="card-title">Ranking de Cumplimiento y Riesgo Económico por Contratista</h3><span class="muted">Clic para filtrar</span></div>
          <div class="table-wrap">
            <table>
              <thead><tr><th>Empresa Contratista / Subcontratista</th><th>Cump. Doc.</th><th>Cump. Lab.</th><th class="text-right">Planilla Bruta</th><th class="text-right">Pendiente</th><th class="text-right">% Riesgo Econ.</th><th>Crít.</th><th>Acreditación</th></tr></thead>
              <tbody>
                ${ch.contractor_ranking.map(c => {
                  const rCls = c.economic_risk_level === "CRITICO" ? "badge-red" : c.economic_risk_level === "ALTO" ? "badge-amber" : c.economic_risk_level === "MODERADO" ? "badge-blue" : "badge-green";
                  return `
                  <tr style="cursor:pointer;" onclick="App.setContractorFilter('${c.contractor_id}')">
                    <td><strong>${esc(c.contractor_name)}</strong><br><span class="muted" style="font-size:11px;">${esc(c.company_type)}</span></td>
                    <td class="mono">${c.cumplimiento_documental.toFixed(1)}%</td>
                    <td class="mono"><strong>${c.cumplimiento_laboral.toFixed(1)}%</strong></td>
                    <td class="text-right mono">${fmtPEN(c.gross_payroll_total)}</td>
                    <td class="text-right mono" style="color:${c.contingency_pending > 0 ? "var(--red)" : "var(--green)"};"><strong>${fmtPEN(c.contingency_pending)}</strong></td>
                    <td class="text-right mono">
                      <span class="badge ${rCls}"
                            data-tip-title="Riesgo Económico — ${esc(c.contractor_name)}"
                            data-tip-body="Exposición sobre planilla: ${fmtPEN(c.contingency_pending)} pendiente ÷ ${fmtPEN(c.gross_payroll_total)} planilla bruta = ${esc(c.economic_risk_display || "Sin planilla")}. Indicador distinto al cumplimiento laboral (${c.cumplimiento_laboral.toFixed(1)}%)."
                            data-tip-color="${c.economic_risk_level === "CRITICO" ? "#C53030" : c.economic_risk_level === "ALTO" ? "#D97706" : "#117894"}">${esc(c.economic_risk_display || "—")}</span>
                    </td>
                    <td>${c.critical_findings > 0 ? `<span class="badge badge-red">${c.critical_findings}</span>` : `<span class="badge badge-green">0</span>`}</td>
                    <td>${badgeStatus(c.accreditation_status)}</td>
                  </tr>`;
                }).join("")}
              </tbody>
            </table>
          </div>
        </div>

        <div class="card">
          <div class="card-header"><h3 class="card-title">Hallazgos por Requisito (Identificados · Pendientes · Subsanados)</h3></div>
          <div id="chart-req-bars">
            ${Charts.requirementFindingsBreakdown(ch.findings_by_requirement)}
          </div>
        </div>
      </div>

      <div class="grid-2">
        <div class="card">
          <div class="card-header"><h3 class="card-title">Contingencias por Concepto Laboral (PEN y %)</h3></div>
          ${Charts.horizontalBars(ch.contingencies_by_concept.slice(0, 10), {
            labelKey: "concept", valueKey: "amount", pctKey: "pct", color: "#3B414E", suffix: "PEN",
          })}
        </div>

        ${ch.risk_history_by_company && ch.risk_history_by_company.companies && ch.risk_history_by_company.companies.length ? `
          <div class="card">
            <div class="card-header">
              <div>
                <h3 class="card-title">Resumen de Riesgo Histórico (Gráfico de Puntos)</h3>
                <span class="muted" style="font-size:11.5px;">Activa o desactiva empresas para comparar su evolución mensual</span>
              </div>
              <div class="actions-row">
                <select id="risk-hist-metric" style="padding:5px 9px;border:1px solid var(--border-strong);border-radius:3px;background:var(--surface-alt);color:var(--text);font-size:12px;">
                  <option value="accumulated_pending" selected>Saldo Pendiente Acumulado (S/)</option>
                  <option value="confirmed">Contingencia Confirmada Mensual (S/)</option>
                  <option value="regularized">Importe Regularizado Mensual (S/)</option>
                </select>
              </div>
            </div>
            <div class="demo-strip" id="risk-hist-company-chips" style="margin-bottom:10px;">
              <button type="button" class="demo-chip active" data-rh-all="1">Todas (${ch.risk_history_by_company.companies.length})</button>
              ${ch.risk_history_by_company.companies.map(c => `
                <button type="button" class="demo-chip active" data-rh-cid="${esc(c.contractor_id)}">✓ ${esc(c.name)}</button>
              `).join("")}
            </div>
            <div id="risk-hist-dot-chart">
              ${Charts.multiCompanyDotChart(ch.risk_history_by_company, { metricKey: "accumulated_pending" })}
            </div>
          </div>
        ` : ""}
      </div>

      ${ch.economic_concepts_matrix && ch.economic_concepts_matrix.length ? `
        <div class="card">
          <div class="card-header">
            <div>
              <h3 class="card-title">Matriz de 27 Conceptos Económicos de Nómina — Cumplimiento Laboral</h3>
              <span class="muted" style="font-size:11.5px;">Fórmula: <strong>Conformes (${g.econ_concepts_conform}) / Auditadas (${g.econ_concepts_applicable} = ${g.econ_worker_period_slots} trab. × ${g.econ_concepts_base_count} conceptos) × 100 = ${esc(g.cumplimiento_laboral.display)}</strong> · Observadas: <strong>${g.econ_concepts_non_conform}</strong> (Pólizas SCTR y Vida Ley auditadas en REQ-02/REQ-03)</span>
            </div>
            <button class="btn btn-outline btn-sm" onclick="App.navigate('validation_matrix')">Filtrar por Trabajador →</button>
          </div>
          <div class="table-wrap" style="max-height:380px;overflow-y:auto;">
            <table>
              <thead>
                <tr>
                  <th>N.º</th><th>Concepto Económico</th><th>Naturaleza</th>
                  <th class="text-right">Evaluados (Trab.)</th><th class="text-right">Conformes</th>
                  <th class="text-right">Observados</th><th class="text-right">% Cumplim.</th>
                  <th class="text-right">Pendiente (PEN)</th>
                </tr>
              </thead>
              <tbody>
                ${ch.economic_concepts_matrix.map(ec => {
                  const pctBadge = ec.non_conform_count === 0
                    ? `<span class="badge badge-green">${esc(ec.compliance_display)}</span>`
                    : `<span class="badge ${ec.compliance_pct >= 80 ? "badge-amber" : "badge-red"}">${esc(ec.compliance_display)}</span>`;
                  const rowClick = ec.sample_finding_id
                    ? `style="cursor:pointer;" data-tip-title="${esc(ec.name)} (${esc(ec.req)})" data-tip-body="${ec.non_conform_count} observado(s) de ${ec.evaluated_count} evaluaciones · Pendiente: ${fmtPEN(ec.economic_difference)}" data-tip-color="#C53030" data-tip-hint="Clic para abrir el detalle del hallazgo ${esc(ec.sample_finding_code || "")}" onclick="ViewsAudit.openFindingDetailDrawer('${ec.sample_finding_id}')"`
                    : "";
                  return `
                    <tr ${rowClick}>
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
            </table>
          </div>
        </div>
      ` : ""}
    `;

    container.querySelectorAll("#chart-req-bars [data-chart-click]").forEach(el => {
      el.addEventListener("click", () => App.navigate("findings", { requirement_code: el.dataset.chartClick }));
    });
    container.querySelectorAll("#chart-crit-donut [data-donut-click]").forEach(el => {
      el.addEventListener("click", () => App.navigate("findings", { criticality: el.dataset.donutClick, only_open: "1" }));
    });

    // Interactive Multi-Company Historical Risk Dot Chart controls
    const histData = ch.risk_history_by_company;
    if (histData && histData.companies && histData.companies.length) {
      let selectedCids = histData.companies.map(c => c.contractor_id);
      const metricSel = container.querySelector("#risk-hist-metric");
      const chartBox = container.querySelector("#risk-hist-dot-chart");
      const chipsWrap = container.querySelector("#risk-hist-company-chips");
      const redrawHist = () => {
        const allBtn = chipsWrap.querySelector("[data-rh-all]");
        if (allBtn) allBtn.classList.toggle("active", selectedCids.length === histData.companies.length);
        chipsWrap.querySelectorAll("[data-rh-cid]").forEach(btn => {
          const cid = btn.dataset.rhCid;
          const on = selectedCids.includes(cid);
          btn.classList.toggle("active", on);
          const comp = histData.companies.find(c => c.contractor_id === cid);
          if (comp) btn.textContent = `${on ? "✓" : "+"} ${comp.name}`;
        });
        chartBox.innerHTML = Charts.multiCompanyDotChart(histData, {
          metricKey: metricSel ? metricSel.value : "accumulated_pending",
          selectedIds: selectedCids,
        });
      };
      if (metricSel) metricSel.onchange = redrawHist;
      if (chipsWrap) {
        chipsWrap.querySelectorAll("[data-rh-cid]").forEach(btn => {
          btn.onclick = () => {
            const cid = btn.dataset.rhCid;
            if (selectedCids.includes(cid)) {
              selectedCids = selectedCids.filter(x => x !== cid);
            } else {
              selectedCids = [...selectedCids, cid];
            }
            redrawHist();
          };
        });
        const allBtn = chipsWrap.querySelector("[data-rh-all]");
        if (allBtn) {
          allBtn.onclick = () => {
            selectedCids = histData.companies.map(c => c.contractor_id);
            redrawHist();
          };
        }
      }
    }
  },

  async seysesOperative(container) {
    const d = await API.get("/api/dashboards/seyses", App.getFilters());
    const op = d.operative;
    const g = d.kpis.general;
    const r = d.kpis.risks;

    container.innerHTML = `
      <div class="page-header">
        <div>
          <h2>Dashboard Operativo – Equipo Auditor SEYSES Perú</h2>
          <p>Bandeja priorizada por criticidad, vencimiento y antigüedad, carga de auditores y control de SLA</p>
        </div>
        <div class="actions-row">
          <button class="btn btn-teal" onclick="App.navigate('payroll_audit')">Ejecutar Auditoría de Nómina</button>
          <button class="btn btn-primary" onclick="App.navigate('remediations')">Revisar Subsanaciones (${op.remediations_pending})</button>
        </div>
      </div>

      <div class="kpi-grid">
        <div class="kpi-card blue"><div class="kpi-label">Documentos por Revisar</div><div class="kpi-value">${op.docs_pending}</div><div class="kpi-sub">Revisados: ${op.docs_reviewed}</div></div>
        <div class="kpi-card amber"><div class="kpi-label">Subsanaciones Pendientes</div><div class="kpi-value">${op.remediations_pending}</div><div class="kpi-sub">Tasa cierre: ${esc(g.tasa_subsanacion.display)}</div></div>
        <div class="kpi-card red"><div class="kpi-label">Casos Críticos Abiertos</div><div class="kpi-value">${r.critico}</div><div class="kpi-sub">Hallazgos abiertos: ${r.open_findings}</div></div>
        <div class="kpi-card teal"><div class="kpi-label">Cumplimiento de Plazos</div><div class="kpi-value">${esc(g.cumplimiento_plazos.display)}</div><div class="kpi-sub">Tiempo prom. revisión: ${op.avg_review_hours}h</div></div>
        <div class="kpi-card"><div class="kpi-label">Informes Borrador</div><div class="kpi-value">${op.reports_pending}</div><div class="kpi-sub">Pendientes de aprobación</div></div>
      </div>

      <div class="card">
        <div class="card-header"><h3 class="card-title">Bandeja de Trabajo Priorizada (Criticidad & Vencimiento)</h3></div>
        <div class="table-wrap">
          <table>
            <thead><tr><th>Código</th><th>Criticidad</th><th>Contratista</th><th>Periodo</th><th>Requisito</th><th>Concepto Laboral</th><th>Límite</th><th>Cont. Pend.</th><th>Estado</th></tr></thead>
            <tbody>
              ${op.priority_queue.map(q => `
                <tr style="cursor:pointer;" title="Clic para abrir el detalle del hallazgo ${esc(q.code)}" onclick="ViewsAudit.openFindingDetailDrawer('${q.id}')">
                  <td class="mono"><strong>${esc(q.code)}</strong> ${q.is_recidivist ? '<span class="badge badge-red">REINC</span>' : ""}</td>
                  <td>${badgeCriticality(q.criticality)}</td>
                  <td>${esc(q.contractor_name)}</td>
                  <td>${esc(q.period_code)}</td>
                  <td class="mono">${esc(q.requirement_code)}</td>
                  <td>${esc(q.labor_concept)}</td>
                  <td>${fmtDatePE(q.remediation_due_date)}</td>
                  <td class="mono">${fmtPEN(q.contingency_pending)}</td>
                  <td>${badgeStatus(q.status)}</td>
                </tr>`).join("")}
            </tbody>
          </table>
        </div>
      </div>

      <div class="grid-2">
        <div class="card">
          <div class="card-header"><h3 class="card-title">Carga de Trabajo por Auditor</h3></div>
          <div class="table-wrap">
            <table>
              <thead><tr><th>Auditor / Coordinador</th><th>Periodos Asignados</th><th>Hallazgos Abiertos</th></tr></thead>
              <tbody>
                ${op.auditor_workload.map(a => `<tr><td><strong>${esc(a.auditor_name)}</strong></td><td>${a.assigned_periods}</td><td>${a.open_findings}</td></tr>`).join("")}
              </tbody>
            </table>
          </div>
        </div>
        <div class="card">
          <div class="card-header"><h3 class="card-title">Avance por Requisito (Matriz 17 Requisitos)</h3></div>
          <div class="table-wrap" style="max-height:280px;overflow-y:auto;">
            <table>
              <thead><tr><th>Código</th><th>Requisito</th><th>Exigibles</th><th>Conformes</th><th>Observados</th></tr></thead>
              <tbody>
                ${op.progress_by_requirement.map(p => `<tr><td class="mono"><strong>${esc(p.requirement_code)}</strong></td><td>${esc(p.requirement_name)}</td><td>${p.applicable}</td><td><span class="badge badge-green">${p.conform}</span></td><td><span class="badge badge-amber">${p.observed}</span></td></tr>`).join("")}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    `;
  },

  async contractorPortal(container) {
    const f = App.getFilters();
    const d = await API.get("/api/dashboards/contractor", f);
    const c = d.contractor, g = d.kpis.general, e = d.kpis.economic;
    const selectedPeriod = d.periods.find(p => !f.period_code || p.period_code === f.period_code) || d.periods[0];
    let reqData = { requirements: [] };
    if (selectedPeriod) {
      reqData = await API.get(`/api/periods/${selectedPeriod.id}/requirements`);
    }

    container.innerHTML = `
      <div class="page-header">
        <div>
          <h2>Portal de Empresa Contratista: ${esc(c.business_name)}</h2>
          <p>RUC: ${esc(c.ruc)} · Régimen: ${esc(c.default_labor_regime)} · Proyecto: ${esc(selectedPeriod ? selectedPeriod.project_name : "—")} · Periodo: <strong>${esc(selectedPeriod ? selectedPeriod.period_code : "—")}</strong></p>
        </div>
        <div class="actions-row">
          ${selectedPeriod ? `<button class="btn btn-teal" onclick="ViewsDashboards.submitFormalPeriod('${selectedPeriod.id}')">Presentación Formal del Periodo</button>` : ""}
          <button class="btn btn-outline" onclick="App.navigate('remediations')">Mis Subsanaciones</button>
        </div>
      </div>

      <div class="kpi-grid">
        <div class="kpi-card teal"><div class="kpi-label">Avance Documental</div><div class="kpi-value">${esc(g.avance_documental.display)}</div><div class="kpi-sub">Presentados: ${g.reqs_submitted} / Exigibles: ${g.reqs_applicable}</div></div>
        <div class="kpi-card green"><div class="kpi-label">Requisitos Conformes</div><div class="kpi-value">${g.reqs_conform}</div><div class="kpi-sub">Pendientes: ${g.reqs_pending} · Observados: ${g.reqs_observed} · NA: ${g.reqs_not_applicable}</div></div>
        <div class="kpi-card amber"><div class="kpi-label">Trabajadores / Afectados</div><div class="kpi-value">${g.workers_registered} / ${g.workers_affected}</div><div class="kpi-sub">Fecha límite: ${fmtDatePE(selectedPeriod ? selectedPeriod.submission_deadline : null)}</div></div>
        <div class="kpi-card red"><div class="kpi-label">Contingencias Notificadas</div><div class="kpi-value">${fmtPEN(e.contingency_pending)}</div><div class="kpi-sub">Regularizado: ${fmtPEN(e.contingency_regularized)}</div></div>
        <div class="kpi-card blue"><div class="kpi-label">Estado de Acreditación</div><div class="kpi-value" style="font-size:14px;">${badgeStatus(selectedPeriod ? selectedPeriod.accreditation_status : "PENDIENTE")}</div><div class="kpi-sub">Solo matriz de 17 requisitos autorizados</div></div>
      </div>

      <div class="card">
        <div class="card-header">
          <h3 class="card-title">Matriz Documental del Contratista (Exclusivamente los 17 Requisitos REQ-01 a REQ-17)</h3>
          <span class="badge badge-navy">${reqData.requirements.length} / 17 requisitos</span>
        </div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Código</th><th>Requisito</th><th>Aplicabilidad</th><th>Periodicidad</th>
                <th>Fecha Límite</th><th>Esperados</th><th>Presentados</th><th>Estado</th>
                <th>Última Act.</th><th>Observaciones</th><th>Adjuntar</th><th>Subsanar</th>
              </tr>
            </thead>
            <tbody>
              ${reqData.requirements.map(r => `
                <tr>
                  <td class="mono"><strong>${esc(r.requirement_code)}</strong></td>
                  <td>
                    <strong>${esc(r.requirement_name)}</strong>
                    ${!r.is_applicable && r.non_applicable_reason ? `<div class="muted" style="font-size:11px;">Motivo NA: ${esc(r.non_applicable_reason)}</div>` : ""}
                    ${r.documents.length ? `<div class="muted" style="font-size:11px;">Último: ${esc(r.documents[0].original_filename)} (v${r.documents[0].version_number})</div>` : ""}
                  </td>
                  <td>${r.is_applicable ? '<span class="badge badge-green">Aplicable</span>' : '<span class="badge badge-gray">No aplicable</span>'}</td>
                  <td>${esc(r.periodicity)}</td>
                  <td>${fmtDatePE(r.due_date)}</td>
                  <td class="text-right">${r.expected_docs_count}</td>
                  <td class="text-right"><strong>${r.submitted_docs_count}</strong></td>
                  <td>${badgeStatus(r.doc_status)}</td>
                  <td>${fmtDatePE(r.last_updated_at)}</td>
                  <td>${r.open_findings_count > 0 ? `<span class="badge badge-red">${r.open_findings_count} abierta(s)</span>` : '<span class="muted">0</span>'}</td>
                  <td>
                    ${!r.is_applicable ? '<span class="muted">N/A</span>' : (["CONTRACTOR_ADMIN", "CONTRACTOR_USER"].includes(App.user.role) && selectedPeriod && ["CERRADO", "APROBADO"].includes(selectedPeriod.status) ? '<span class="badge badge-gray">Cerrado</span>' : `<button class="btn btn-primary btn-sm" onclick="ViewsAdmin.openUploadModal('${r.id}', '${esc(r.requirement_code)}', false)">+ Adjuntar</button>`)}
                  </td>
                  <td>
                    ${r.open_findings_count > 0 && !(["CONTRACTOR_ADMIN", "CONTRACTOR_USER"].includes(App.user.role) && selectedPeriod && ["CERRADO", "APROBADO"].includes(selectedPeriod.status)) ? `<button class="btn btn-outline btn-sm" onclick="ViewsAdmin.openUploadModal('${r.id}', '${esc(r.requirement_code)}', true)">Subsanar</button>` : '<span class="muted">—</span>'}
                  </td>
                </tr>`).join("")}
            </tbody>
          </table>
        </div>
      </div>
    `;
  },

  async submitFormalPeriod(periodId) {
    try {
      await API.post(`/api/periods/${periodId}/submit`, {});
      showToast("Presentación formal del periodo registrada correctamente.");
      App.refresh();
    } catch (e) { showToast(e.message, true); }
  },

  async consolidatedMatrix(container) {
    const data = await API.get("/api/matrix/consolidated", App.getFilters());
    container.innerHTML = `
      <div class="page-header">
        <div>
          <h2>Matriz Consolidada de Supervisión (17 Requisitos × Contratistas / Periodos)</h2>
          <p>Haga clic en cualquier celda del semáforo para auditar documentos, criterios, hallazgos, contingencias y subsanaciones</p>
        </div>
        <div class="actions-row">
          <span class="badge badge-green">● Conforme</span>
          <span class="badge badge-amber">● Observado</span>
          <span class="badge badge-red">● No conforme</span>
          <span class="badge badge-blue">● En revisión</span>
          <span class="badge badge-gray">● No aplicable / Pendiente</span>
        </div>
      </div>
      <div class="card">
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th style="min-width:280px;">Requisito Documentario (17 Exclusivos)</th>
                ${data.columns.map(c => `<th style="min-width:140px;text-align:center;">${esc(c.contractor_name)}<br><span style="font-weight:400;">${esc(c.period_code)}</span></th>`).join("")}
              </tr>
            </thead>
            <tbody>
              ${data.rows.map(row => `
                <tr>
                  <td><strong class="mono">${esc(row.code)}</strong> – ${esc(row.name)}</td>
                  ${row.cells.map(cell => `
                    <td style="padding:5px;">
                      <button class="matrix-cell-btn light-${cell.traffic_light}" onclick="ViewsDashboards.openMatrixCellDrawer('${cell.period_requirement_id}')">
                        ${esc(cell.label)}
                        ${cell.open_findings > 0 ? `<div style="font-size:10px;">${cell.open_findings} hallazgo(s)</div>` : ""}
                      </button>
                    </td>`).join("")}
                </tr>`).join("")}
            </tbody>
          </table>
        </div>
      </div>
    `;
  },

  async openMatrixCellDrawer(prId) {
    if (!prId || prId === "null") return;
    const d = await API.get(`/api/matrix/cell/${prId}`);
    const c = d.cell;
    const isSeyses = ["SUPERADMIN", "COORDINATOR", "AUDITOR"].includes(App.user.role);
    App.openDrawer(`${c.requirement_code} – ${c.contractor_name} (${c.period_code})`, `
      <div style="margin-bottom:14px;">
        <div style="font-weight:700;font-size:15px;">${esc(c.requirement_name)}</div>
        <div class="muted">${esc(c.project_name)} · Estado actual: ${badgeStatus(c.doc_status)}</div>
        ${!c.is_applicable ? `<div class="alert-banner alert-info" style="margin-top:8px;">No aplicable: ${esc(c.non_applicable_reason)}</div>` : ""}
      </div>

      ${isSeyses ? `
        <div class="card" style="padding:12px;">
          <div style="font-weight:700;margin-bottom:8px;">Acción Rápida de Revisión SEYSES</div>
          <div class="actions-row">
            <button class="btn btn-teal btn-sm" onclick="ViewsDashboards.setReqStatus('${prId}', 'CONFORME')">Marcar Conforme</button>
            <button class="btn btn-outline btn-sm" onclick="ViewsDashboards.setReqStatus('${prId}', 'EN_REVISION')">En Revisión</button>
            <button class="btn btn-danger btn-sm" onclick="ViewsDashboards.setReqStatus('${prId}', 'OBSERVADO')">Marcar Observado</button>
          </div>
        </div>` : ""}

      <h4>Documentos y Versiones (${d.documents.length})</h4>
      ${d.documents.length ? d.documents.map(doc => `
        <div class="card" style="padding:10px;margin-bottom:8px;">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">
            <div>
              <strong>${esc(doc.original_filename)}</strong> <span class="badge badge-navy">v${doc.version_number}</span>
              ${doc.is_duplicate_hash ? '<span class="badge badge-amber">Duplicado SHA-256</span>' : ""}
              ${doc.is_marsh_evidence ? `<span class="badge ${doc.marsh_validated ? "badge-green" : "badge-amber"}">${doc.marsh_validated ? "MARSH Validado" : "MARSH Pendiente"}</span>` : ""}
              <div class="muted" style="font-size:11px;">${fmtDatePE(doc.created_at)} · ${esc(doc.uploader_comment || "")}</div>
            </div>
            <div class="actions-row">
              <button class="btn btn-outline btn-sm" onclick="ViewsAdmin.downloadSigned('${doc.id}')">Descargar</button>
              <button class="btn btn-outline btn-sm" onclick="ViewsAdmin.openOcrDrawer('${doc.id}')">OCR</button>
            </div>
          </div>
        </div>`).join("") : '<p class="muted">No hay archivos adjuntos.</p>'}

      <h4>Criterios de Validación (${d.evaluations.length})</h4>
      <div class="table-wrap" style="margin-bottom:14px;">
        <table>
          <thead><tr><th>Código</th><th>Concepto</th><th>Resultado</th></tr></thead>
          <tbody>
            ${d.evaluations.map(ev => `<tr><td class="mono">${esc(ev.criterion_code)}</td><td>${esc(ev.evaluated_concept)}</td><td>${badgeStatus(ev.result)}</td></tr>`).join("")}
          </tbody>
        </table>
      </div>

      <h4>Hallazgos Asociados (${d.findings.length}) · Contingencia Pendiente: ${fmtPEN(d.contingencies.contingency_pending)}</h4>
      ${d.findings.length ? d.findings.map(fi => `
        <div class="card" style="padding:10px;margin-bottom:8px;">
          <div><strong>${esc(fi.code)}</strong> ${badgeCriticality(fi.criticality)} ${badgeStatus(fi.status)}</div>
          <div style="font-size:12.5px;margin-top:4px;">${esc(fi.description)}</div>
          <div class="muted" style="font-size:11.5px;margin-top:4px;">Confirmada: ${fmtPEN(fi.contingency_confirmed)} · Regularizada: ${fmtPEN(fi.regularized_amount)} · Pendiente: ${fmtPEN(fi.contingency_pending)}</div>
        </div>`).join("") : '<p class="muted">Sin hallazgos registrados en esta celda.</p>'}
    `);
  },

  async setReqStatus(prId, status) {
    try {
      await API.put(`/api/period-requirements/${prId}`, { doc_status: status });
      showToast(`Estado documentario actualizado a ${status}.`);
      App.closeDrawer();
      App.refresh();
    } catch (e) { showToast(e.message, true); }
  },
};
