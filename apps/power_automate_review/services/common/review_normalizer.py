from __future__ import annotations

import re
import unicodedata
from collections import Counter
from typing import Any


EXPECTED_DETAIL_COLUMNS = [
    "No. Issue",
    "Flow",
    "Rule ID",
    "Rule",
    "Severity",
    "Internal Path",
    "Target",
    "Impact Area",
    "Finding",
    "Suggestion",
    "Manual Review Required",
    "Reasoning",
]


def _safe_str(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


# Áreas actuales usadas como lista base/legacy para Cloud y compatibilidad.
# Desktop usa una lista separada para evitar mezclar áreas específicas de AA,
# UiPath o Blue Prism cuando el análisis corresponde a PAD.
ALLOWED_IMPACT_AREAS = {
    "C - Hard Code",
    "M - Parametrizable",
    "L - Comentarios",
    "M - Descripciones",
    "M - Requerimientos",
    "C - Manejo de errores",
    "L - Uso de bloques",
    "L - Condición If",
    "L - Idioma",
    "L - Nombre de Variables",
    "L - Nombre de Argumentos",
    "L - Nombre Módulos",
    "M - Anidaciones",
    "C - Uso de Logs",
    "E - Variable Innecesaria",
    "E - Actividades por App",
    "E - Simulate / Send",
    "M - Inhabilitado",
    "C - Valor Inicial",
    "E - Uso de esperas",
    "L - Nombre de Actividades",
    "L - Nombre y Descripcion",
    "C - Excepciones",
    "C - Try catch",
    "C - Selector confiable",
    "E - Actividades de Interacción",
    "E - Uso de Framework",
    "C - Movimiento en pantalla",
    "Otros",
}


# Lista permitida para Power Automate Desktop.
# Se construyó a partir de las áreas marcadas como PA o General en la tabla de
# actualización, más las áreas necesarias para las reglas Desktop activas.
# No incluye áreas exclusivas de AA, UiPath o Blue Prism salvo que sean
# generales y puedan sostenerse con evidencia PAD.
DESKTOP_ALLOWED_IMPACT_AREAS = {
    "C - Actividades paralelas",
    "C - Bucle infinito",
    "C - Error de importación",
    "C - Excepciones",
    "C - Hard Code",
    "C - Manejo de errores",
    "C - Movimiento en pantalla",
    "C - Recorrido Data Table",
    "C - Secure String",
    "C - Selector confiable",
    "C - Uso de Logs",
    "E - Actividades de Interacción",
    "E - Actividades por App",
    "E - Archivo Innecesario",
    "E - Dependencia no utilizada",
    "E - Lógica",
    "E - Reintentos",
    "E - Uso de esperas",
    "E - Uso de Framework",
    "E - Validación y Analyzer",
    "E - Variable Innecesaria",
    "L - Comentarios",
    "L - Condición If",
    "L - Estructura de carpetas",
    "L - Idioma",
    "L - Nombre asset",
    "L - Nombre de Actividades",
    "L - Nombre de Argumentos",
    "L - Nombre de Variables",
    "L - Nombre Módulos",
    "L - Nombre y Descripcion",
    "L - Uso de bloques",
    "M - Anidaciones",
    "M - Código repetitivo",
    "M - Config",
    "M - Descripciones",
    "M - Inhabilitado",
    "M - Parametrizable",
    "M - Requerimientos",
    "Otros",
}


def _canonical_key(value: Any) -> str:
    text = _safe_str(value)
    text = unicodedata.normalize("NFKD", text)
    text = "".join(
        char
        for char in text
        if not unicodedata.combining(char)
    )
    text = text.replace("*", "")
    text = re.sub(r"[^a-zA-Z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip().casefold()


IMPACT_AREA_ALIASES = {
    _canonical_key("C - Hardcode"): "C - Hard Code",
    _canonical_key("C - Hard Code"): "C - Hard Code",
    _canonical_key("M - Parametrizable"): "M - Parametrizable",
    _canonical_key("T - Trazabilidad"): "M - Requerimientos",
    _canonical_key("M - Requerimientos"): "M - Requerimientos",
    _canonical_key("L - Comentarios"): "L - Comentarios",
    _canonical_key("AA - Comments"): "L - Comentarios",
    _canonical_key("Comments"): "L - Comentarios",
    _canonical_key("M - Descripciones"): "M - Descripciones",
    _canonical_key("Descripciones"): "M - Descripciones",
    _canonical_key("L - Legibilidad"): "M - Anidaciones",
    _canonical_key("L - Escritura"): "L - Idioma",
    _canonical_key("L - Ortografía"): "L - Idioma",
    _canonical_key("Ortografía"): "L - Idioma",
    _canonical_key("L - Nomenclatura"): "L - Nombre de Variables",
    _canonical_key("Nomenclatura de variable"): "L - Nombre de Variables",
    _canonical_key("Nombre de Variables"): "L - Nombre de Variables",
    _canonical_key("Nombre de Argumentos"): "L - Nombre de Argumentos",
    _canonical_key("Nombre Módulos"): "L - Nombre Módulos",
    _canonical_key("Nombre Modulos"): "L - Nombre Módulos",
    _canonical_key("M - Mantenibilidad"): "M - Inhabilitado",
    _canonical_key("C - Manejo de errores"): "C - Manejo de errores",
    _canonical_key("Manejo de errores"): "C - Manejo de errores",
    _canonical_key("C - Uso de Logs"): "C - Uso de Logs",
    _canonical_key("Actividades Log"): "C - Uso de Logs",
    _canonical_key("M - Inhabilitado"): "M - Inhabilitado",
    _canonical_key("M - inhabilitado"): "M - Inhabilitado",
    _canonical_key("Comment Out"): "M - Inhabilitado",
    _canonical_key("Comandos deshabilitados"): "M - Inhabilitado",
    _canonical_key("E - Variable Innecesaria"): "E - Variable Innecesaria",
    _canonical_key("Variable Innecesaria"): "E - Variable Innecesaria",
    _canonical_key("E - Uso de esperas"): "E - Uso de esperas",
    _canonical_key("E - Retrasos"): "E - Uso de esperas",
    _canonical_key("Retrasos"): "E - Uso de esperas",
    _canonical_key("C - Valor Inicial"): "C - Valor Inicial",
    _canonical_key("L - Uso de bloques"): "L - Uso de bloques",
    _canonical_key("Uso de Región"): "L - Uso de bloques",
    _canonical_key("Uso de Region"): "L - Uso de bloques",
    _canonical_key("L - Condición If"): "L - Condición If",
    _canonical_key("L - Condicion If"): "L - Condición If",
    _canonical_key("Condición IF"): "L - Condición If",
    _canonical_key("Condicion IF"): "L - Condición If",
    _canonical_key("C - Bucle infinito"): "C - Bucle infinito",
    _canonical_key("C - Secure String"): "C - Secure String",
    _canonical_key("Secure String"): "C - Secure String",
    _canonical_key("C - Selector confiable"): "C - Selector confiable",
    _canonical_key("Selector confiable"): "C - Selector confiable",
    _canonical_key("E - Reintentos"): "E - Reintentos",
    _canonical_key("Retry Scope"): "E - Reintentos",
    _canonical_key("E - Validación y Analyzer"): "E - Validación y Analyzer",
    _canonical_key("Validation Errors"): "E - Validación y Analyzer",
    _canonical_key("L - Estructura de carpetas"): "L - Estructura de carpetas",
    _canonical_key("Estructura de carpetas"): "L - Estructura de carpetas",
    _canonical_key("M - Config"): "M - Config",
    _canonical_key("Config"): "M - Config",
    _canonical_key("L - Nombre y Descripcion"): "L - Nombre y Descripcion",
    _canonical_key("L - Nombre y Descripción"): "L - Nombre y Descripcion",
    _canonical_key("C - Movimiento en pantalla"): "C - Movimiento en pantalla",
    _canonical_key("Movimiento en pantalla"): "C - Movimiento en pantalla",
    _canonical_key("E - Actividades de Interacción"): "E - Actividades de Interacción",
    _canonical_key("Actividades de Interacción"): "E - Actividades de Interacción",
    _canonical_key("E - Actividades por App"): "E - Actividades por App",
    _canonical_key("Actividades por App"): "E - Actividades por App",
}


RULE_IMPACT_AREA_MAP = {
    _canonical_key("Hardcode"): "C - Hard Code",
    _canonical_key("Hard Code"): "C - Hard Code",
    _canonical_key("Parametrizable"): "M - Parametrizable",
    _canonical_key("Comentarios descriptivos"): "L - Comentarios",
    _canonical_key("Descripciones de flujos"): "M - Descripciones",
    _canonical_key("Id de requerimiento"): "M - Requerimientos",
    _canonical_key("Propiedad Al producirse error"): "C - Manejo de errores",
    _canonical_key("Manejo de errores"): "C - Manejo de errores",
    _canonical_key("Acción de error en bloque vacía"): "C - Manejo de errores",
    _canonical_key("Uso de Región"): "L - Uso de bloques",
    _canonical_key("Uso de Region"): "L - Uso de bloques",
    _canonical_key("Condición IF"): "L - Condición If",
    _canonical_key("Condición If incompleta"): "L - Condición If",
    _canonical_key("Recomendaciones de escritura"): "L - Idioma",
    _canonical_key("Nomenclatura de variables"): "L - Nombre de Variables",
    _canonical_key("Nombre de Variables"): "L - Nombre de Variables",
    _canonical_key("Prefijos variables / parámetros"): "L - Nombre de Argumentos",
    _canonical_key("Nombre de Argumentos"): "L - Nombre de Argumentos",
    _canonical_key("If anidados"): "M - Anidaciones",
    _canonical_key("Límite de acciones por subflujo"): "M - Anidaciones",
    _canonical_key("Mensajes de registro"): "C - Uso de Logs",
    _canonical_key("Nomenclatura para Flujos y Subflujos"): "L - Nombre Módulos",
    _canonical_key("Nomenclatura de flujos"): "L - Nombre Módulos",
    _canonical_key("Nombre Módulos"): "L - Nombre Módulos",
    _canonical_key("Variables sin utilizar"): "E - Variable Innecesaria",
    _canonical_key("Variables sin usar"): "E - Variable Innecesaria",
    _canonical_key("Envío de Correos"): "E - Actividades por App",
    _canonical_key("Actividades UI"): "E - Actividades de Interacción",
    _canonical_key("Contenido sin uso y/o inhabilitado"): "M - Inhabilitado",
    _canonical_key("Valores predeterminados de variables de entrada"): "C - Valor Inicial",
    _canonical_key("Retraso"): "E - Uso de esperas",
    _canonical_key("Retrasos"): "E - Uso de esperas",
    _canonical_key("Retrasos (Delay y Wait)"): "E - Uso de esperas",
}


DESKTOP_RULE_IMPACT_AREA_MAP = {
    **RULE_IMPACT_AREA_MAP,
    _canonical_key("Actividades UI"): "E - Actividades de Interacción",
    _canonical_key("Uso de Región"): "L - Uso de bloques",
    _canonical_key("Uso de Region"): "L - Uso de bloques",
    _canonical_key("Envío de Correos"): "E - Actividades por App",
    _canonical_key("Retrasos"): "E - Uso de esperas",
    _canonical_key("Retrasos (Delay y Wait)"): "E - Uso de esperas",
}


def _allowed_impact_areas_for_payload(
    *,
    schema_version: str,
    review_scope: dict[str, Any],
) -> set[str]:
    platform = _safe_str(review_scope.get("platform")).casefold()

    if (
        schema_version == "pauto_desktop_rows_v1"
        or "desktop" in platform
    ):
        return DESKTOP_ALLOWED_IMPACT_AREAS

    return ALLOWED_IMPACT_AREAS


def _rule_impact_map_for_payload(
    *,
    schema_version: str,
    review_scope: dict[str, Any],
) -> dict[str, str]:
    platform = _safe_str(review_scope.get("platform")).casefold()

    if (
        schema_version == "pauto_desktop_rows_v1"
        or "desktop" in platform
    ):
        return DESKTOP_RULE_IMPACT_AREA_MAP

    return RULE_IMPACT_AREA_MAP


def _normalize_impact_area(
    value: Any,
    *,
    allowed_impact_areas: set[str] | None = None,
) -> str:
    allowed = allowed_impact_areas or ALLOWED_IMPACT_AREAS
    text = _safe_str(value)
    text = text.replace("*", "")
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"\s*-\s*", " - ", text, count=1)

    if text in allowed:
        return text

    aliased = IMPACT_AREA_ALIASES.get(
        _canonical_key(text),
        text,
    )

    if aliased in allowed:
        return aliased

    return aliased


GENERIC_OR_OLD_IMPACT_KEYS = {
    _canonical_key("M - Mantenibilidad"),
    _canonical_key("T - Trazabilidad"),
    _canonical_key("L - Legibilidad"),
    _canonical_key("L - Escritura"),
    _canonical_key("L - Nomenclatura"),
}


def _impact_area_for_rule(
    rule_name: str,
    impact_area: Any,
    *,
    allowed_impact_areas: set[str] | None = None,
    rule_impact_area_map: dict[str, str] | None = None,
) -> str:
    allowed = allowed_impact_areas or ALLOWED_IMPACT_AREAS
    rule_map = rule_impact_area_map or RULE_IMPACT_AREA_MAP
    normalized_area = _normalize_impact_area(
        impact_area,
        allowed_impact_areas=allowed,
    )
    expected_area = rule_map.get(_canonical_key(rule_name))

    if not expected_area:
        return normalized_area if normalized_area in allowed else "Otros"

    if (
        not normalized_area
        or normalized_area not in allowed
        or _canonical_key(impact_area) in GENERIC_OR_OLD_IMPACT_KEYS
    ):
        return expected_area

    if normalized_area in {"M - Inhabilitado", "M - Requerimientos"} and expected_area != normalized_area:
        original_key = _canonical_key(impact_area)
        if original_key in {
            _canonical_key("M - Mantenibilidad"),
            _canonical_key("T - Trazabilidad"),
        }:
            return expected_area

    return normalized_area


def _severity_to_int(severity: str) -> int:
    match = re.search(r"(\d+)", severity or "")
    if not match:
        return 0
    return int(match.group(1))


def _short_rule_name(rule: str) -> str:
    value = _safe_str(rule)

    match = re.match(r"^Rule\s+\d+\s*-\s*(.+)$", value, flags=re.IGNORECASE)
    if match:
        return match.group(1).strip()

    return value


def _row_to_dict(columns: list[str], row: list[Any]) -> dict[str, Any]:
    mapped: dict[str, Any] = {}

    for index, column in enumerate(columns):
        mapped[column] = row[index] if index < len(row) else ""

    return mapped


def _clean_visible_name(value: str) -> str:
    """
    Limpia espacios sin humanizar nombres técnicos.

    En Desktop, nombres como Copia_de_Main, Excel_PasteData o
    General_DoBaseCruce deben conservar el guion bajo porque son el nombre real
    visible en PAD y se usan para ubicar el hallazgo.
    """
    text = _safe_str(value)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _normalize_location_segment(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", _safe_str(value))
    normalized = "".join(
        char
        for char in normalized
        if not unicodedata.combining(char)
    )
    return re.sub(r"[^a-z0-9]", "", normalized.lower())


def _split_location(value: str) -> tuple[list[str], str | None]:
    text = _safe_str(value)

    if " / " in text or "/" in text:
        return [
            part.strip()
            for part in re.split(r"\s*/\s*", text)
            if part.strip()
        ], " / "

    if " > " in text or ">" in text:
        return [
            part.strip()
            for part in re.split(r"\s*>\s*", text)
            if part.strip()
        ], " > "

    return [text] if text else [], None


def _clean_duplicate_flow_segment(
    value: str,
    *,
    flow_name: str,
    ensure_flow_prefix: bool = False,
) -> str:
    """
    Evita rutas como:
    Copia_de_Main / Copia de Main / Mover archivos

    La comparación ignora espacios, guiones, guion bajo, acentos y mayúsculas,
    pero la salida conserva el Flow real del TXT.
    """
    text = _safe_str(value)
    flow = _safe_str(flow_name)
    if not text or not flow:
        return text

    parts, separator = _split_location(text)
    if not separator or not parts:
        return text

    flow_key = _normalize_location_segment(flow)
    if not flow_key:
        return text

    cleaned_parts: list[str] = []

    first_key = _normalize_location_segment(parts[0])
    if first_key == flow_key:
        cleaned_parts.append(flow)
    elif ensure_flow_prefix:
        cleaned_parts.append(flow)
        cleaned_parts.append(parts[0])
    else:
        cleaned_parts.append(parts[0])

    for part in parts[1:]:
        if _normalize_location_segment(part) == flow_key:
            continue
        cleaned_parts.append(part)

    return separator.join(cleaned_parts)


def _normalize_internal_path(flow: str, internal_path: str, target: str) -> str:
    """
    Queremos que Internal Path quede estilo:
    - Flow / Action
    - Flow / Scope / Action
    - Flow / Parameters / Parameter[/Subfield]
    """
    flow = _safe_str(flow)
    raw_internal = _safe_str(internal_path)
    raw_target = _safe_str(target)

    # Si el internal_path ya viene legible tipo "Flow / Activity", conservarlo
    # pero quitando duplicados humanizados del Flow.
    if raw_internal and " / " in raw_internal:
        return _clean_duplicate_flow_segment(
            raw_internal,
            flow_name=flow,
            ensure_flow_prefix=True,
        )

    # Si parece ruta técnica de parameters
    if "parameters." in raw_internal.lower():
        after = raw_internal.split("parameters.", 1)[1]
        after = after.replace(".defaultValue.", ".")
        after = after.replace(".defaultValue", "")
        parts = [p for p in after.split(".") if p]
        parts = [_clean_visible_name(p) for p in parts]
        if flow and parts:
            return _clean_duplicate_flow_segment(
                f"{flow} / Parameters / " + " / ".join(parts),
                flow_name=flow,
                ensure_flow_prefix=True,
            )

    # Si parece ruta técnica de actions
    if "actions." in raw_internal.lower():
        after = raw_internal.split("actions.", 1)[1]
        parts = [p for p in after.split(".actions.") if p]
        parts = [segment.split(".inputs")[0].split(".runAfter")[0] for segment in parts]
        parts = [_clean_visible_name(p) for p in parts if p]
        if flow and parts:
            return _clean_duplicate_flow_segment(
                f"{flow} / " + " / ".join(parts),
                flow_name=flow,
                ensure_flow_prefix=True,
            )

    # Si no hay internal_path técnico usable, usar Flow / Target
    clean_target = _clean_visible_name(raw_target)
    if flow and clean_target:
        return _clean_duplicate_flow_segment(
            f"{flow} / {clean_target}",
            flow_name=flow,
            ensure_flow_prefix=True,
        )
    if flow:
        return flow
    return clean_target


def _normalize_target(target: str, internal_path: str, flow: str = "") -> str:
    """
    Target corto = elemento puntual:
    - actividad
    - parámetro
    - subcampo
    """
    raw_target = _safe_str(target)
    raw_internal = _safe_str(internal_path)

    if raw_target:
        return _clean_duplicate_flow_segment(
            _clean_visible_name(raw_target),
            flow_name=flow,
            ensure_flow_prefix=False,
        )

    if "parameters." in raw_internal.lower():
        after = raw_internal.split("parameters.", 1)[1]
        after = after.replace(".defaultValue.", ".")
        after = after.replace(".defaultValue", "")
        parts = [p for p in after.split(".") if p]
        if parts:
            return _clean_visible_name(parts[-1])

    if "actions." in raw_internal.lower():
        after = raw_internal.split("actions.", 1)[1]
        parts = [p for p in after.split(".actions.") if p]
        parts = [segment.split(".inputs")[0].split(".runAfter")[0] for segment in parts]
        if parts:
            return _clean_visible_name(parts[-1])

    return _clean_visible_name(raw_internal)


def normalize_review_payload(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("El payload de Claude no es un objeto JSON válido.")

    detail_columns = payload.get("detail_columns") or EXPECTED_DETAIL_COLUMNS
    detail_rows = payload.get("detail_rows") or []

    if not isinstance(detail_columns, list):
        detail_columns = EXPECTED_DETAIL_COLUMNS

    if not isinstance(detail_rows, list):
        detail_rows = []

    schema_version = _safe_str(payload.get("schema_version"))
    review_scope = (
        payload.get("review_scope")
        if isinstance(payload.get("review_scope"), dict)
        else {}
    )
    allowed_impact_areas = _allowed_impact_areas_for_payload(
        schema_version=schema_version,
        review_scope=review_scope,
    )
    rule_impact_area_map = _rule_impact_map_for_payload(
        schema_version=schema_version,
        review_scope=review_scope,
    )

    raw_findings: list[dict[str, Any]] = []

    for index, row in enumerate(detail_rows, start=1):
        if isinstance(row, list):
            mapped = _row_to_dict(detail_columns, row)
        elif isinstance(row, dict):
            mapped = row
        else:
            continue

        no_issue = _safe_str(mapped.get("No. Issue")) or str(index)
        flow = _safe_str(mapped.get("Flow"))
        rule_id = _safe_str(mapped.get("Rule ID"))
        rule_full_name = _safe_str(mapped.get("Rule"))
        rule_name = _short_rule_name(rule_full_name)
        severity = _safe_str(mapped.get("Severity"))
        severity_level = _severity_to_int(severity)

        raw_internal_path = _safe_str(mapped.get("Internal Path"))
        raw_target = _safe_str(mapped.get("Target"))

        normalized_internal_path = _normalize_internal_path(
            flow=flow,
            internal_path=raw_internal_path,
            target=raw_target,
        )
        normalized_target = _normalize_target(
            target=raw_target,
            internal_path=raw_internal_path,
            flow=flow,
        )

        normalized_internal_path = _clean_duplicate_flow_segment(
            normalized_internal_path,
            flow_name=flow,
            ensure_flow_prefix=True,
        )
        normalized_target = _clean_duplicate_flow_segment(
            normalized_target,
            flow_name=flow,
            ensure_flow_prefix=False,
        )

        impact_area = _impact_area_for_rule(
            rule_name,
            mapped.get("Impact Area"),
            allowed_impact_areas=allowed_impact_areas,
            rule_impact_area_map=rule_impact_area_map,
        )
        finding = _safe_str(mapped.get("Finding"))
        suggestion = _safe_str(mapped.get("Suggestion"))
        manual_review_required = _safe_str(mapped.get("Manual Review Required"))
        reasoning = _safe_str(mapped.get("Reasoning"))

        group_key = f"{rule_id}||{normalized_internal_path}||{normalized_target}||{impact_area}||{suggestion}"

        raw_findings.append(
            {
                "no_issue": no_issue,
                "flow_name": flow,
                "rule_id": rule_id,
                "rule_full_name": rule_full_name,
                "rule_name": rule_name,
                "severity": severity,
                "severity_level": severity_level,
                "internal_path": normalized_internal_path,
                "target": normalized_target,
                "target_pretty": normalized_target,
                "impact_area": impact_area,
                "reason": finding,
                "suggestion": suggestion,
                "manual_review_required": manual_review_required,
                "reasoning": reasoning,
                "group_key": group_key,
            }
        )

    counts = Counter(item["group_key"] for item in raw_findings)

    findings: list[dict[str, Any]] = []
    for item in raw_findings:
        item["repeat_count"] = counts[item["group_key"]]
        item["target_key"] = item["group_key"]
        findings.append(item)

    summary = payload.get("summary") if isinstance(payload.get("summary"), dict) else {}
    review_scope = (
        payload.get("review_scope") if isinstance(payload.get("review_scope"), dict) else {}
    )
    errors = payload.get("errors") if isinstance(payload.get("errors"), list) else []

    return {
        "schema_version": _safe_str(payload.get("schema_version")),
        "project_id": _safe_str(payload.get("project_id")),
        "review_scope": review_scope,
        "summary": summary,
        "errors": errors,
        "findings": findings,
        "detail_columns": detail_columns,
        "detail_rows": detail_rows,
    }


def _finding_dedup_key(finding: dict[str, Any]) -> str:
    """
    La Skill define la deduplicación por:
    Flow + Rule ID + Internal Path + Target.
    """
    flow_name = _safe_str(finding.get("flow_name")).casefold()
    rule_id = _safe_str(finding.get("rule_id")).casefold()
    internal_path = _safe_str(finding.get("internal_path")).casefold()
    target = _safe_str(finding.get("target")).casefold()

    return "||".join(
        [
            flow_name,
            rule_id,
            internal_path,
            target,
        ]
    )


def merge_normalized_reviews(
    normalized_reviews: list[dict[str, Any]],
    *,
    project_id: str = "",
) -> dict[str, Any]:
    """
    Combina los resultados de varios JSON analizados por separado.

    También vuelve a deduplicar los hallazgos porque cada petición de Claude
    desconoce las incidencias obtenidas en las peticiones anteriores.
    """
    combined_errors: list[Any] = []
    combined_detail_rows: list[Any] = []
    combined_findings: dict[str, dict[str, Any]] = {}

    schema_version = "pauto_cloud_rows_v3"
    platform = "Power Automate Cloud"
    active_rules = 0
    flow_names: set[str] = set()

    for review in normalized_reviews:
        if not isinstance(review, dict):
            continue

        current_schema = _safe_str(review.get("schema_version"))
        if current_schema:
            schema_version = current_schema

        current_scope = review.get("review_scope")
        if isinstance(current_scope, dict):
            current_platform = _safe_str(current_scope.get("platform"))
            if current_platform:
                platform = current_platform

            try:
                active_rules = max(
                    active_rules,
                    int(current_scope.get("active_rules", 0) or 0),
                )
            except (TypeError, ValueError):
                pass

        current_errors = review.get("errors")
        if isinstance(current_errors, list):
            combined_errors.extend(current_errors)

        current_rows = review.get("detail_rows")
        if isinstance(current_rows, list):
            combined_detail_rows.extend(current_rows)

        current_findings = review.get("findings")
        if not isinstance(current_findings, list):
            continue

        for finding in current_findings:
            if not isinstance(finding, dict):
                continue

            flow_name = _safe_str(finding.get("flow_name"))
            if flow_name:
                flow_names.add(flow_name)

            dedup_key = _finding_dedup_key(finding)
            repeat_count = max(
                1,
                int(finding.get("repeat_count", 1) or 1),
            )

            if dedup_key not in combined_findings:
                stored_finding = dict(finding)
                stored_finding["group_key"] = dedup_key
                stored_finding["target_key"] = dedup_key
                stored_finding["repeat_count"] = repeat_count
                combined_findings[dedup_key] = stored_finding
                continue

            combined_findings[dedup_key]["repeat_count"] = (
                int(
                    combined_findings[dedup_key].get(
                        "repeat_count",
                        1,
                    )
                    or 1
                )
                + repeat_count
            )

    findings = list(combined_findings.values())

    level_1 = sum(
        1
        for finding in findings
        if int(finding.get("severity_level", 0) or 0) == 1
    )
    level_2 = sum(
        1
        for finding in findings
        if int(finding.get("severity_level", 0) or 0) == 2
    )
    level_3 = sum(
        1
        for finding in findings
        if int(finding.get("severity_level", 0) or 0) == 3
    )

    manual_review_yes = sum(
        1
        for finding in findings
        if _safe_str(
            finding.get("manual_review_required")
        ).casefold()
        == "yes"
    )
    manual_review_no = sum(
        1
        for finding in findings
        if _safe_str(
            finding.get("manual_review_required")
        ).casefold()
        == "no"
    )

    return {
        "schema_version": schema_version,
        "project_id": _safe_str(project_id),
        "review_scope": {
            "platform": platform,
            "active_rules": active_rules,
            "flows_reviewed": len(flow_names),
        },
        "summary": {
            "total_findings": len(findings),
            "level_3_findings": level_3,
            "level_2_findings": level_2,
            "level_1_findings": level_1,
            "manual_review_yes": manual_review_yes,
            "manual_review_no": manual_review_no,
        },
        "errors": combined_errors,
        "findings": findings,
        "detail_columns": EXPECTED_DETAIL_COLUMNS,
        "detail_rows": combined_detail_rows,
    }

