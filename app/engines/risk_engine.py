"""
Official SEYSES Labor Risk Evaluation Engine (Probability P 1..5 × Impact I 1..5 = Score 1..25).

Risk Levels:
- 1–4   : BAJO     (Bajo)     -> Solicitar corrección ordinaria.
- 5–9   : MEDIO    (Moderado) -> Solicitar evidencia de subsanación y verificar su cumplimiento.
- 10–15 : ALTO     (Alto)     -> Notificar el incumplimiento, solicitar un plan correctivo y realizar seguimiento prioritario.
- 16–25 : CRITICO  (Crítico)  -> Escalar inmediatamente a Statkraft y realizar seguimiento prioritario hasta acreditar la subsanación.
"""
from __future__ import annotations

from decimal import Decimal
from typing import Any

from app.config import dec

PROBABILITY_SCALE: list[dict[str, Any]] = [
    {
        "value": 1,
        "level": "Muy baja",
        "criterion": "Caso aislado, sin antecedentes y con controles eficaces.",
        "example_1": "Error puntual de redondeo en el cálculo de horas extras.",
        "example_2": "Error involuntario en el cálculo de una tardanza.",
    },
    {
        "value": 2,
        "level": "Baja",
        "criterion": "Incidencia ocasional, con controles mayormente eficaces.",
        "example_1": "Omisión ocasional del pago de horas extras de un trabajador.",
        "example_2": "Descuento incorrecto de una inasistencia por error de digitación.",
    },
    {
        "value": 3,
        "level": "Media",
        "criterion": "Deficiencia en el proceso con posibilidad de extensión.",
        "example_1": "Fórmula incorrecta para determinar el valor hora de las HHEE.",
        "example_2": "Exclusión de un concepto remunerativo computable en el cálculo de CTS.",
    },
    {
        "value": 4,
        "level": "Alta",
        "criterion": "Incumplimiento recurrente o que afecta a varios trabajadores.",
        "example_1": "Pago incompleto de HHEE durante varios meses.",
        "example_2": "Aplicación incorrecta de las tasas de descuento AFP a varios trabajadores.",
    },
    {
        "value": 5,
        "level": "Muy alta",
        "criterion": "Deficiencia sistémica o ausencia generalizada de controles.",
        "example_1": "Omisión generalizada del pago de HHEE por falta de control de asistencia.",
        "example_2": "Exclusión sistemática de conceptos remunerativos de la base de cálculo de beneficios sociales y aportes.",
    },
]

IMPACT_SCALE: list[dict[str, Any]] = [
    {
        "value": 1,
        "level": "Insignificante",
        "criterion": "Incidencia formal sin afectación acreditada de derechos.",
        "example_1": "Error en la descripción de un concepto de la boleta, sin afectar el pago.",
        "example_2": "Diferencia de presentación entre la planilla y la boleta, sin afectar los importes.",
    },
    {
        "value": 2,
        "level": "Menor",
        "criterion": "Deficiencia documental o afectación limitada.",
        "example_1": "Falta del comprobante de depósito de CTS, cuyo pago oportuno se acredita por otro medio válido.",
        "example_2": "Diferencia en el reporte de asistencia que no afecta la remuneración.",
    },
    {
        "value": 3,
        "level": "Moderado",
        "criterion": "Afectación económica individual.",
        "example_1": "Pago incompleto de horas extras de un trabajador.",
        "example_2": "Descuento previsional superior al importe que corresponde legalmente.",
    },
    {
        "value": 4,
        "level": "Significativo",
        "criterion": "Afectación económica significativa o colectiva.",
        "example_1": "Pago incorrecto de gratificaciones a varios trabajadores.",
        "example_2": "Omisión del pago de horas extras en diferentes periodos y trabajadores.",
    },
    {
        "value": 5,
        "level": "Grave",
        "criterion": "Vulneración grave de derechos laborales o exposición a falta de cobertura obligatoria.",
        "example_1": "Incumplimiento generalizado y prolongado del pago de remuneraciones.",
        "example_2": "Ausencia acreditada de cobertura SCTR en trabajadores expuestos a actividades de riesgo que requieren dicho seguro.",
    },
]

RISK_LEVELS: list[dict[str, Any]] = [
    {
        "code": "BAJO",
        "label": "Bajo",
        "min_score": 1,
        "max_score": 4,
        "range_text": "1–4",
        "action": "Solicitar corrección ordinaria.",
    },
    {
        "code": "MEDIO",
        "label": "Moderado",
        "min_score": 5,
        "max_score": 9,
        "range_text": "5–9",
        "action": "Solicitar evidencia de subsanación y verificar su cumplimiento.",
    },
    {
        "code": "ALTO",
        "label": "Alto",
        "min_score": 10,
        "max_score": 15,
        "range_text": "10–15",
        "action": "Notificar el incumplimiento, solicitar un plan correctivo y realizar seguimiento prioritario.",
    },
    {
        "code": "CRITICO",
        "label": "Crítico",
        "min_score": 16,
        "max_score": 25,
        "range_text": "16–25",
        "action": "Escalar inmediatamente a Statkraft y realizar seguimiento prioritario hasta acreditar la subsanación.",
    },
]

RISK_LEVEL_BY_CODE: dict[str, dict[str, Any]] = {r["code"]: r for r in RISK_LEVELS}

REFERENCE_CASES: list[dict[str, Any]] = [
    {
        "id": "CASO_01",
        "title": "Caso 01. Horas extras — Riesgo moderado",
        "summary": "Durante la auditoría mensual se identifica que un trabajador recibió un pago incompleto de horas extras.",
        "rows": [
            {"concept": "Horas extras según recálculo", "amount": "S/ 250.00"},
            {"concept": "Horas extras pagadas", "amount": "S/ 211.24"},
            {"concept": "Contingencia económica", "amount": "S/ 38.76"},
        ],
        "probability": 2,
        "probability_reason": "Incidencia ocasional, sin antecedentes recurrentes.",
        "impact": 3,
        "impact_reason": "Afectación económica individual.",
        "score": 6,
        "level_code": "MEDIO",
        "level_label": "Riesgo moderado",
        "action": "Solicitar el reintegro correspondiente y verificar la evidencia de pago.",
    },
    {
        "id": "CASO_02",
        "title": "Caso 02. Horas extras — Riesgo alto",
        "summary": "Se identifica que la empresa contratista utiliza una fórmula incorrecta para determinar el valor de las horas extras, afectando a cinco trabajadores durante el periodo evaluado.",
        "workers_table": [
            {"worker": "Trabajador 01", "correct": "350.00", "paid": "280.00", "diff": "70.00"},
            {"worker": "Trabajador 02", "correct": "420.00", "paid": "336.00", "diff": "84.00"},
            {"worker": "Trabajador 03", "correct": "280.00", "paid": "224.00", "diff": "56.00"},
            {"worker": "Trabajador 04", "correct": "315.00", "paid": "252.00", "diff": "63.00"},
            {"worker": "Trabajador 05", "correct": "490.00", "paid": "392.00", "diff": "98.00"},
            {"worker": "Total", "correct": "1,855.00", "paid": "1,484.00", "diff": "371.00"},
        ],
        "probability": 3,
        "probability_reason": "Deficiencia en la fórmula con posibilidad de extensión a otros trabajadores, sin reincidencia acreditada.",
        "impact": 4,
        "impact_reason": "Afectación económica colectiva.",
        "score": 12,
        "level_code": "ALTO",
        "level_label": "Riesgo alto",
        "action": "Ampliar la revisión, solicitar la corrección de la fórmula, verificar los reintegros y requerir un plan de acción preventivo.",
    },
]


def clamp_pi(val: Any, default: int = 2) -> int:
    try:
        n = int(round(float(val)))
        return max(1, min(5, n))
    except Exception:
        return default


def default_pi_for_criticality(criticality: str | None) -> tuple[int, int]:
    c = (criticality or "BAJO").strip().upper()
    if c == "CRITICO":
        return 4, 5  # 20 (16–25)
    if c == "ALTO":
        return 3, 4  # 12 (10–15)
    if c in ("MEDIO", "MODERADO"):
        return 2, 3  # 6 (5–9)
    return 2, 2  # 4 (1–4)


def evaluate_risk(probability: Any, impact: Any) -> dict[str, Any]:
    """Deterministically evaluate risk level from Probability (1..5) × Impact (1..5)."""
    p = clamp_pi(probability, 2)
    i = clamp_pi(impact, 2)
    score = p * i

    if score >= 16:
        meta = RISK_LEVEL_BY_CODE["CRITICO"]
    elif score >= 10:
        meta = RISK_LEVEL_BY_CODE["ALTO"]
    elif score >= 5:
        meta = RISK_LEVEL_BY_CODE["MEDIO"]
    else:
        meta = RISK_LEVEL_BY_CODE["BAJO"]

    return {
        "probability": p,
        "probability_label": PROBABILITY_SCALE[p - 1]["level"],
        "impact": i,
        "impact_label": IMPACT_SCALE[i - 1]["level"],
        "risk_score": score,
        "criticality": meta["code"],
        "risk_label": meta["label"],
        "supervision_action": meta["action"],
    }


def build_risk_matrix_5x5(findings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Build the 5×5 Risk Evaluation Matrix (P = 5 down to 1, I = 1 to 5)
    aggregating open findings count and deduplicated pending contingency per cell.
    """
    cell_findings: dict[tuple[int, int], list[dict[str, Any]]] = {}
    for f in findings:
        if f.get("status") == "CERRADO":
            continue
        p = clamp_pi(f.get("probability"), default_pi_for_criticality(f.get("criticality"))[0])
        i = clamp_pi(f.get("impact"), default_pi_for_criticality(f.get("criticality"))[1])
        cell_findings.setdefault((p, i), []).append(f)

    rows: list[dict[str, Any]] = []
    for p in range(5, 0, -1):
        cols = []
        for i in range(1, 6):
            ev = evaluate_risk(p, i)
            items = cell_findings.get((p, i), [])
            seen: set[str] = set()
            pend = Decimal("0.00")
            for it in items:
                uid = it.get("obligation_uid") or it.get("id") or ""
                if uid and uid in seen:
                    continue
                if uid:
                    seen.add(uid)
                pend += max(Decimal("0.00"), dec(it.get("contingency_confirmed")) - dec(it.get("regularized_amount")))
            cols.append({
                "probability": p,
                "impact": i,
                "score": ev["risk_score"],
                "criticality": ev["criticality"],
                "risk_label": ev["risk_label"],
                "open_count": len(items),
                "contingency_pending": float(pend),
            })
        rows.append({
            "probability": p,
            "probability_label": PROBABILITY_SCALE[p - 1]["level"],
            "cells": cols,
        })
    return rows


def get_risk_methodology_payload() -> dict[str, Any]:
    return {
        "purpose": (
            "La evaluación de riesgos laborales tiene como finalidad determinar el nivel de criticidad "
            "de los hallazgos identificados durante la supervisión documental y económica de las empresas "
            "contratistas, permitiendo establecer prioridades de atención, seguimiento, subsanación y escalamiento."
        ),
        "formula": "Nivel de riesgo = Probabilidad (P) × Impacto (I)",
        "probability_note": (
            "La probabilidad no mide la posibilidad de que ocurra un incumplimiento que ya fue identificado, "
            "sino la posibilidad de que este vuelva a ocurrir o se extienda a otros trabajadores o periodos."
        ),
        "impact_note": (
            "El impacto mide la gravedad de las consecuencias generadas por el hallazgo, considerando afectaciones "
            "económicas directas, vulneración de derechos, contingencias legales o exposición a sanciones administrativas."
        ),
        "probability_scale": PROBABILITY_SCALE,
        "impact_scale": IMPACT_SCALE,
        "risk_levels": RISK_LEVELS,
        "reference_cases": REFERENCE_CASES,
    }
