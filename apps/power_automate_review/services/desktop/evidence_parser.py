from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any


CONTROL_REPOSITORY_MARKERS = (
    "# [ControlRepository][PowerAutomateDesktop]",
    "# [ImageRepository][PowerAutomateDesktop]",
)

REQUIREMENT_ID_PATTERN = re.compile(
    r"\b(?:[A-Z]{2,10}\.\d{3}(?:\.\d{3}){1,3}|REQ[-_ ]?\d{2,6})\b",
    flags=re.IGNORECASE,
)

PAD_STRING_PATTERN = re.compile(
    r"\$'''(?P<triple_single>.*?)'''"
    r'|\$"""(?P<triple_double>.*?)"""'
    r"|'(?P<single>[^']*)'"
    r'|"(?P<double>[^"]*)"',
    flags=re.DOTALL,
)

# PAD variables can appear as %Var%, %Config.Nombre%, %dt_Data.Rows%.
VARIABLE_TOKEN_PATTERN = re.compile(r"%([A-Za-z_][A-Za-z0-9_.]*)%")

OUTPUT_PATTERN = re.compile(
    r"(?:@?[A-Za-z_][A-Za-z0-9_]*\s*=>\s*|=>\s*)(?P<name>[A-Za-z_][A-Za-z0-9_]*)\b"
)

SET_PATTERN = re.compile(
    r"^SET\s+%?(?P<name>[A-Za-z_][A-Za-z0-9_]*)%?\s+(?:TO|=)\s+(?P<value>.+)$",
    flags=re.IGNORECASE | re.DOTALL,
)

FUNCTION_PATTERN = re.compile(
    r"^FUNCTION\s+(?P<name>[A-Za-z_][A-Za-z0-9_]*)\b",
    flags=re.IGNORECASE,
)

PROPERTY_NAME_RE = re.compile(r"@?[A-Za-z_][A-Za-z0-9_]*")

COMMENT_PREFIXES = ("//", "#", "/#", "COMMENT", "NOTE", "REM")

STRUCTURAL_STARTS = (
    "FUNCTION ",
    "END FUNCTION",
    "**REGION",
    "**ENDREGION",
    "REGION ",
    "END REGION",
    "ON ERROR",
    "ON BLOCK ERROR",
    "END",
    "IF ",
    "ELSE",
    "LOOP",
    "FOREACH",
)

TECHNICAL_PROPERTY_VALUES = {
    "true",
    "false",
    "yes",
    "no",
    "none",
    "null",
}

TECHNICAL_LITERAL_PROPERTIES = {
    "appendnewline",
    "iffielexists",  # typo-tolerant defensive entry
    "iffileexists",
    "encoding",
    "comparisontype",
    "activateescapesequences",
    "ignorecase",
    "infercontenttype",
}



def _safe_str(value: Any) -> str:
    return "" if value is None else str(value).strip()



def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="ignore")).hexdigest()



def _strip_repositories(text: str) -> tuple[str, list[str]]:
    notes: list[str] = []
    cut_positions = [
        text.find(marker)
        for marker in CONTROL_REPOSITORY_MARKERS
        if marker in text
    ]

    if not cut_positions:
        return text, notes

    cut_at = min(cut_positions)
    notes.append(
        "Se omitió ControlRepository/ImageRepository para generar evidencia IA más ligera."
    )
    return text[:cut_at].rstrip(), notes



def _guess_flow_name(path: str | Path, text: str) -> str:
    for line in text.splitlines()[:80]:
        clean = line.strip()
        if not clean:
            continue

        match = FUNCTION_PATTERN.match(clean)
        if match:
            return match.group("name")

        match = re.match(
            r"^(?:Subflow|Flow)\s*[:=]\s*(?P<name>[A-Za-z_][A-Za-z0-9_]*)\b",
            clean,
            flags=re.IGNORECASE,
        )
        if match:
            return match.group("name")

    return Path(path).stem.strip()



def _is_metadata_line(line: str) -> bool:
    return line.strip().startswith("@@")



def _is_comment_line(line: str) -> bool:
    upper = line.strip().upper()
    return any(upper.startswith(prefix) for prefix in COMMENT_PREFIXES)



def _is_region_start(line: str) -> bool:
    upper = line.strip().upper()
    return upper.startswith("**REGION") or upper.startswith("REGION ")



def _is_region_end(line: str) -> bool:
    upper = line.strip().upper()
    return upper.startswith("**ENDREGION") or upper.startswith("END REGION")



def _region_name(line: str) -> str:
    clean = line.strip()
    clean = re.sub(r"^\*\*REGION\s*", "", clean, flags=re.IGNORECASE).strip()
    clean = re.sub(r"^REGION\s*", "", clean, flags=re.IGNORECASE).strip()
    return clean.rstrip(":").strip()





def _pad_triple_state(text: str, current: str | None = None) -> str | None:
    # Return the currently open PAD triple-string delimiter, if any.
    cursor = 0
    length = len(text or "")

    while cursor < length:
        if current:
            close_at = text.find(current, cursor)
            if close_at < 0:
                return current
            cursor = close_at + len(current)
            current = None
            continue

        single_at = text.find("$" + "'''", cursor)
        double_at = text.find('$' + '"""', cursor)

        candidates = [pos for pos in (single_at, double_at) if pos >= 0]
        if not candidates:
            return None

        next_at = min(candidates)
        if single_at == next_at:
            current = "'''"
            cursor = next_at + 4
        else:
            current = '"""'
            cursor = next_at + 4

    return current


def _iter_logical_lines(text: str) -> list[dict[str, Any]]:
    # Convert physical PAD TXT lines into logical review units.
    items: list[dict[str, Any]] = []
    block_comment: list[str] = []
    block_comment_start: int | None = None
    logical_buffer: list[str] = []
    logical_start: int | None = None
    open_delimiter: str | None = None

    for line_number, raw_line in enumerate(text.splitlines(), start=1):
        raw = raw_line.rstrip()
        clean = raw.strip()

        if block_comment:
            block_comment.append(raw)
            if "#/" in clean:
                items.append(
                    {
                        "line_number": block_comment_start or line_number,
                        "raw": "\n".join(part.strip() for part in block_comment).strip(),
                        "kind_hint": "comment",
                    }
                )
                block_comment = []
                block_comment_start = None
            continue

        if logical_buffer:
            logical_buffer.append(raw)
            open_delimiter = _pad_triple_state(raw, open_delimiter)
            if open_delimiter:
                continue
            items.append(
                {
                    "line_number": logical_start or line_number,
                    "raw": "\n".join(part.strip() for part in logical_buffer).strip(),
                    "kind_hint": None,
                }
            )
            logical_buffer = []
            logical_start = None
            continue

        if not clean:
            continue

        if clean.startswith("/#"):
            if "#/" in clean:
                items.append(
                    {
                        "line_number": line_number,
                        "raw": clean,
                        "kind_hint": "comment",
                    }
                )
            else:
                block_comment = [raw]
                block_comment_start = line_number
            continue

        open_delimiter = _pad_triple_state(raw, None)
        if open_delimiter:
            logical_buffer = [raw]
            logical_start = line_number
            continue

        items.append(
            {
                "line_number": line_number,
                "raw": clean,
                "kind_hint": None,
            }
        )

    if block_comment:
        items.append(
            {
                "line_number": block_comment_start or 1,
                "raw": "\n".join(part.strip() for part in block_comment).strip(),
                "kind_hint": "comment",
            }
        )

    if logical_buffer:
        items.append(
            {
                "line_number": logical_start or 1,
                "raw": "\n".join(part.strip() for part in logical_buffer).strip(),
                "kind_hint": None,
            }
        )

    return items


def _is_disabled_structural_line(clean: str, action_type: str) -> bool:
    # True for disabled END/ELSE markers that are structure, not reviewable actions.
    normalized_action = (action_type or "").strip().upper()
    normalized_line = (clean or "").strip().upper()
    return normalized_action in {"END", "ELSE"} or normalized_line in {"DISABLE END", "DISABLE ELSE"}

def _is_structural_line(line: str) -> bool:
    upper = line.strip().upper()
    if not upper:
        return True
    if _is_region_start(upper) or _is_region_end(upper):
        return True
    return any(upper.startswith(prefix) for prefix in STRUCTURAL_STARTS)



def _line_kind(line: str) -> str:
    clean = line.strip()
    upper = clean.upper()

    if not clean:
        return "empty"
    if clean.startswith("@@"):
        return "metadata"
    if upper.startswith("DISABLE "):
        return "disabled"
    if _is_comment_line(clean):
        return "comment"
    if _is_region_start(clean):
        return "region_start"
    if _is_region_end(clean):
        return "region_end"
    if upper.startswith("ON ERROR") or upper.startswith("ON BLOCK ERROR"):
        return "error_handler"
    if upper in {"END", "END FUNCTION"} or upper.startswith("FUNCTION "):
        return "structural"
    if SET_PATTERN.match(clean):
        return "set"
    return "action"



def _extract_strings(value: str) -> list[str]:
    strings: list[str] = []
    for match in PAD_STRING_PATTERN.finditer(value or ""):
        current = next(
            (
                group
                for group in match.groupdict().values()
                if group is not None
            ),
            "",
        )
        current = current.strip()
        if current:
            strings.append(current)
    return strings



def _is_variable_only(value: str) -> bool:
    text = _safe_str(value)
    if not text:
        return False
    without_vars = VARIABLE_TOKEN_PATTERN.sub("", text).strip()
    return without_vars == ""



def _is_bare_identifier_or_enum(value: str) -> bool:
    text = _safe_str(value)
    if not text:
        return False
    # ObjBlob, StrValue, Config.Nombre, File.IfExists.Overwrite are references/enums, not literals.
    return bool(re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*", text))



def _is_indexer_literal(container_text: str, literal: str) -> bool:
    escaped = re.escape(literal)
    return bool(re.search(rf"\[\s*['\"]{escaped}['\"]\s*\]", container_text or ""))



def _is_probably_hardcoded_literal(value: str, *, property_name: str = "", container_text: str = "") -> bool:
    text = _safe_str(value)
    if not text:
        return False

    if _is_indexer_literal(container_text, text):
        return False

    if _is_variable_only(text):
        return False

    if text.lower() in TECHNICAL_PROPERTY_VALUES:
        return False

    if property_name.casefold() in TECHNICAL_LITERAL_PROPERTIES:
        return False

    if _is_bare_identifier_or_enum(text):
        return False

    return True



def _read_property_name(raw_line: str, index: int) -> tuple[str, int] | None:
    match = PROPERTY_NAME_RE.match(raw_line, index)
    if not match:
        return None

    name = match.group(0)
    cursor = match.end()

    while cursor < len(raw_line) and raw_line[cursor].isspace():
        cursor += 1

    if cursor >= len(raw_line):
        return None

    if raw_line.startswith("=>", cursor):
        return None

    if raw_line[cursor] != ":":
        return None

    return name.lstrip("@"), cursor + 1



def _find_next_property(raw_line: str, start: int) -> int:
    cursor = start
    in_single = False
    in_double = False
    in_triple_single = False
    in_triple_double = False

    while cursor < len(raw_line):
        chunk = raw_line[cursor:]

        if in_triple_single:
            if chunk.startswith("'''"):
                in_triple_single = False
                cursor += 3
                continue
            cursor += 1
            continue

        if in_triple_double:
            if chunk.startswith('"""'):
                in_triple_double = False
                cursor += 3
                continue
            cursor += 1
            continue

        char = raw_line[cursor]

        if not in_double and chunk.startswith("$'''"):
            in_triple_single = True
            cursor += 4
            continue

        if not in_single and chunk.startswith('$"""'):
            in_triple_double = True
            cursor += 4
            continue

        if char == "'" and not in_double:
            in_single = not in_single
            cursor += 1
            continue

        if char == '"' and not in_single:
            in_double = not in_double
            cursor += 1
            continue

        if not in_single and not in_double and char.isspace():
            lookahead = cursor + 1
            while lookahead < len(raw_line) and raw_line[lookahead].isspace():
                lookahead += 1
            if _read_property_name(raw_line, lookahead):
                return cursor

        cursor += 1

    return len(raw_line)



def _parse_properties(raw_line: str) -> dict[str, str]:
    properties: dict[str, str] = {}
    cursor = 0
    length = len(raw_line)

    while cursor < length:
        found = _read_property_name(raw_line, cursor)
        if not found:
            cursor += 1
            continue

        name, value_start = found
        value_end = _find_next_property(raw_line, value_start)
        value = raw_line[value_start:value_end].strip()

        # Remove output declarations from a property value if Claude/PAD wrote it inline.
        value = re.sub(r"\s+@?[A-Za-z_][A-Za-z0-9_]*\s*=>\s*[A-Za-z_][A-Za-z0-9_]*\b.*$", "", value).strip()

        if name and value:
            properties[name] = value

        cursor = max(value_end, value_start + 1)

    return properties



def _parse_outputs(raw_line: str) -> list[str]:
    outputs: list[str] = []
    for match in OUTPUT_PATTERN.finditer(raw_line):
        name = match.group("name").strip()
        if name and name not in outputs:
            outputs.append(name)
    return outputs



def _parse_action_type(raw_line: str) -> str:
    clean = raw_line.strip()
    if not clean:
        return ""
    if clean.upper().startswith("DISABLE "):
        clean = clean[8:].strip()
    return clean.split(maxsplit=1)[0].strip()



def _looks_like_email_action(action_type: str, raw_line: str) -> bool:
    value = f"{action_type} {raw_line}".lower()
    return any(token in value for token in ("sendemail", "send_email", "enviar correo", "smtp", "outlook.send", "exchange"))



def _looks_like_ui_action(action_type: str, raw_line: str) -> bool:
    value = f"{action_type} {raw_line}".lower()
    return any(
        token in value
        for token in (
            "uiautomation.",
            "mouseandkeyboard.",
            "webautomation.",
            "window.",
            "click",
            "populate",
            "pressbutton",
            "gettext",
            "settext",
            "sendkeys",
        )
    )



def _looks_like_log_action(action_type: str, raw_line: str) -> bool:
    value = f"{action_type} {raw_line}".lower()
    return any(token in value for token in ("addtolog", "logmessage", "strmessagelog", "mensaje de registro"))



def _looks_like_delay_action(action_type: str, raw_line: str) -> bool:
    value = f"{action_type} {raw_line}".lower()
    if value.startswith("on error") or value.startswith("on block error"):
        return False
    return any(token in value for token in ("delay", "esperar", "sleep", "wait.for", "waitfor"))



def _strip_output_declarations(raw_line: str) -> str:
    text = raw_line or ""
    text = re.sub(r"\s+@?[A-Za-z_][A-Za-z0-9_]*\s*=>\s*[A-Za-z_][A-Za-z0-9_]*\b", "", text)
    text = re.sub(r"\s+=>\s*[A-Za-z_][A-Za-z0-9_]*\b", "", text)
    return text



def _strip_set_left_side(raw_line: str) -> str:
    match = SET_PATTERN.match(raw_line.strip())
    if not match:
        return raw_line
    return match.group("value")



def _extract_variable_tokens(raw_line: str) -> list[str]:
    variables: list[str] = []
    for match in VARIABLE_TOKEN_PATTERN.finditer(raw_line or ""):
        name = match.group(1).strip()
        if name and name not in variables:
            variables.append(name)
    return variables



def _extract_requirement_candidates(lines: list[dict[str, Any]]) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    seen: set[tuple[str, int]] = set()

    for item in lines:
        raw = _safe_str(item.get("raw"))
        for match in REQUIREMENT_ID_PATTERN.finditer(raw):
            value = match.group(0).strip()
            key = (value.casefold(), int(item["line_number"]))
            if key in seen:
                continue
            seen.add(key)
            candidates.append(
                {
                    "value": value,
                    "line_number": item["line_number"],
                    "context": raw[:300],
                }
            )

    return candidates



def _normalize_region_path(region_stack: list[str]) -> list[str]:
    return [region for region in region_stack if region]



def _build_variable_inventory(actions: list[dict[str, Any]], lines: list[dict[str, Any]]) -> list[dict[str, Any]]:
    created: dict[str, dict[str, Any]] = {}

    for action in actions:
        if action.get("is_disabled"):
            continue

        if action.get("kind") == "set" and action.get("set_variable"):
            name = action["set_variable"]
            created.setdefault(
                name,
                {
                    "name": name,
                    "created_by": "SET",
                    "created_at_action_index": action["index"],
                    "created_at_line": action["line_number"],
                    "assigned_value": action.get("set_value", ""),
                    "usage_locations": [],
                    "used_after": False,
                },
            )

        for output in action.get("outputs", []):
            created.setdefault(
                output,
                {
                    "name": output,
                    "created_by": "=>",
                    "created_at_action_index": action["index"],
                    "created_at_line": action["line_number"],
                    "assigned_value": "",
                    "usage_locations": [],
                    "used_after": False,
                },
            )

    created_names = list(created.keys())

    for variable in created.values():
        created_line = int(variable.get("created_at_line", 0) or 0)
        name = variable["name"]
        usage_locations: list[int] = []

        for item in lines:
            line_number = int(item["line_number"])
            if line_number <= created_line:
                continue

            if item.get("kind") == "disabled":
                continue

            raw = _safe_str(item.get("raw"))
            searchable = _strip_output_declarations(_strip_set_left_side(raw))

            used = False
            if name in _extract_variable_tokens(searchable):
                used = True
            elif re.search(rf"\b{re.escape(name)}\b", searchable):
                # Only count bare mentions when the variable is known and the mention is not just another output declaration.
                used = True

            if used:
                usage_locations.append(line_number)

        variable["usage_locations"] = usage_locations
        variable["used_after"] = bool(usage_locations)

    return sorted(
        created.values(),
        key=lambda item: (int(item.get("created_at_line", 0) or 0), item.get("name", "")),
    )



def _build_location(flow_name: str, region_path: list[str], action_type: str, property_name: str) -> str:
    parts = [flow_name]
    parts.extend(region_path)
    parts.append(action_type)
    if property_name:
        parts.append(f"propiedad {property_name}")
    return " / ".join(part for part in parts if part)



def _parse_error_handler(raw_line: str, line_number: int, region_path: list[str]) -> dict[str, Any]:
    repeat_count = None
    wait_seconds = None

    repeat_match = re.search(r"REPEAT\s+(\d+)\s+TIMES", raw_line, flags=re.IGNORECASE)
    if repeat_match:
        repeat_count = int(repeat_match.group(1))

    wait_match = re.search(r"WAIT\s+(\d+(?:\.\d+)?)", raw_line, flags=re.IGNORECASE)
    if wait_match:
        wait_seconds = float(wait_match.group(1))

    return {
        "line_number": line_number,
        "text": raw_line,
        "region_path": region_path,
        "repeat_count": repeat_count,
        "wait_seconds": wait_seconds,
    }





def _build_parser_warnings(
    *,
    requirement_candidates: list[dict[str, Any]],
    actions: list[dict[str, Any]],
    disabled_content: list[dict[str, Any]],
    disabled_structural_lines: list[dict[str, Any]],
    comments: list[dict[str, Any]],
    regions: list[dict[str, Any]],
    error_handlers: list[dict[str, Any]],
    logs: list[dict[str, Any]],
    pending_metadata: list[dict[str, Any]],
    open_regions: list[str],
) -> list[dict[str, Any]]:
    """
    Build objective parser warnings for downstream AI review.

    These warnings do not decide rule compliance. They only expose source facts
    that commonly require closer review by the Desktop skill.
    """
    warnings: list[dict[str, Any]] = []

    def add_warning(
        warning_type: str,
        message: str,
        *,
        severity: str = "info",
        count: int | None = None,
        line_numbers: list[int] | None = None,
    ) -> None:
        item: dict[str, Any] = {
            "type": warning_type,
            "severity": severity,
            "message": message,
        }
        if count is not None:
            item["count"] = count
        if line_numbers:
            item["line_numbers"] = line_numbers[:25]
        warnings.append(item)

    if not requirement_candidates:
        add_warning(
            "missing_requirement_id_candidate",
            "No se detectó un candidato visible de ID de requerimiento en comentarios o texto del subflujo.",
            severity="medium",
        )

    if not any(region.get("event") == "start" for region in regions):
        add_warning(
            "no_region_markers_detected",
            "No se detectaron marcadores REGION visibles en el subflujo.",
            severity="medium",
        )

    if not logs:
        add_warning(
            "no_log_evidence_detected",
            "No se detectaron acciones o variables asociadas a mensajes de log.",
            severity="medium",
        )

    if disabled_content:
        add_warning(
            "disabled_content_detected",
            "Se detectó contenido deshabilitado en el subflujo.",
            severity="info",
            count=len(disabled_content),
            line_numbers=[int(item.get("line_number", 0) or 0) for item in disabled_content],
        )

    if disabled_structural_lines:
        add_warning(
            "disabled_structural_lines_detected",
            "Se detectaron líneas estructurales deshabilitadas como DISABLE END o DISABLE ELSE.",
            severity="info",
            count=len(disabled_structural_lines),
            line_numbers=[int(item.get("line_number", 0) or 0) for item in disabled_structural_lines],
        )

    multiline_actions = [
        action
        for action in actions
        if "\n" in _safe_str(action.get("raw"))
    ]
    if multiline_actions:
        add_warning(
            "multiline_action_text_detected",
            "Se detectaron acciones con texto multilínea; revisar raw/set_value como fuente principal de evidencia.",
            severity="info",
            count=len(multiline_actions),
            line_numbers=[int(action.get("line_number", 0) or 0) for action in multiline_actions],
        )

    if len(actions) > 100:
        add_warning(
            "large_subflow_detected",
            "El subflujo contiene más de 100 acciones detectadas en el JSON evidence.",
            severity="info",
            count=len(actions),
        )

    if comments:
        multiline_comments = [
            comment
            for comment in comments
            if "\n" in _safe_str(comment.get("content"))
        ]
        if multiline_comments:
            add_warning(
                "multiline_comments_detected",
                "Se detectaron comentarios multilínea conservados como evidencia documental, no como acciones.",
                severity="info",
                count=len(multiline_comments),
                line_numbers=[int(comment.get("line_number", 0) or 0) for comment in multiline_comments],
            )

    if pending_metadata:
        add_warning(
            "unattached_metadata_detected",
            "Se detectaron líneas de metadata que no pudieron asociarse a una acción posterior.",
            severity="medium",
            count=len(pending_metadata),
            line_numbers=[int(item.get("line_number", 0) or 0) for item in pending_metadata],
        )

    if open_regions:
        add_warning(
            "unclosed_region_detected",
            "Se detectaron regiones abiertas al finalizar el parseo del subflujo.",
            severity="medium",
            count=len(open_regions),
        )

    if error_handlers and not any(action.get("is_disabled") is False for action in actions):
        add_warning(
            "error_handlers_without_enabled_actions_detected",
            "Se detectaron manejadores de error, pero no acciones habilitadas asociadas en el subflujo.",
            severity="medium",
            count=len(error_handlers),
        )

    return warnings


def parse_desktop_txt_to_evidence(txt_path: str | Path) -> dict[str, Any]:
    """
    Convierte un TXT exportado/copied de Power Automate Desktop en JSON evidence.

    Este parser NO decide cumplimiento/incumplimiento. Solo extrae evidencia objetiva,
    repetible y más limpia para que la IA revise con menos variabilidad.
    """
    path = Path(txt_path)
    original_text = path.read_text(encoding="utf-8", errors="ignore")
    analysis_text, preprocessing_notes = _strip_repositories(original_text)

    flow_name = _guess_flow_name(path, analysis_text)

    line_items: list[dict[str, Any]] = []
    actions: list[dict[str, Any]] = []
    hardcoded_literals: list[dict[str, Any]] = []
    disabled_content: list[dict[str, Any]] = []
    disabled_structural_lines: list[dict[str, Any]] = []
    comments: list[dict[str, Any]] = []
    regions: list[dict[str, Any]] = []
    error_handlers: list[dict[str, Any]] = []
    logs: list[dict[str, Any]] = []
    email_actions: list[dict[str, Any]] = []
    ui_actions: list[dict[str, Any]] = []
    delays: list[dict[str, Any]] = []

    action_index = 0
    region_stack: list[str] = []
    pending_metadata: list[dict[str, Any]] = []

    for logical_item in _iter_logical_lines(analysis_text):
        line_number = int(logical_item.get("line_number", 0) or 0)
        clean = _safe_str(logical_item.get("raw"))
        if not clean:
            continue

        kind = logical_item.get("kind_hint") or _line_kind(clean)
        current_region_path = _normalize_region_path(region_stack)

        line_items.append(
            {
                "line_number": line_number,
                "kind": kind,
                "raw": clean,
                "region_path": current_region_path,
            }
        )

        if kind == "comment":
            comments.append(
                {
                    "line_number": line_number,
                    "region_path": current_region_path,
                    "content": clean,
                }
            )
            continue

        if kind == "region_start":
            name = _region_name(clean)
            regions.append(
                {
                    "line_number": line_number,
                    "event": "start",
                    "name": name,
                    "path_before": current_region_path,
                }
            )
            region_stack.append(name)
            continue

        if kind == "region_end":
            ended = region_stack.pop() if region_stack else ""
            regions.append(
                {
                    "line_number": line_number,
                    "event": "end",
                    "name": ended,
                    "path_after": _normalize_region_path(region_stack),
                }
            )
            continue

        if kind == "metadata":
            metadata_properties = _parse_properties(clean)
            pending_metadata.append(
                {
                    "line_number": line_number,
                    "raw": clean,
                    "properties": metadata_properties,
                }
            )
            continue

        if kind == "error_handler":
            error_handlers.append(
                _parse_error_handler(
                    clean,
                    line_number,
                    current_region_path,
                )
            )
            continue

        if kind in {"empty", "comment", "structural"}:
            continue

        action_type = _parse_action_type(clean)

        if kind == "disabled":
            if _is_disabled_structural_line(clean, action_type):
                disabled_structural_lines.append(
                    {
                        "line_number": line_number,
                        "region_path": current_region_path,
                        "content": clean,
                    }
                )
                continue

            disabled_content.append(
                {
                    "line_number": line_number,
                    "region_path": current_region_path,
                    "content": clean,
                }
            )

        if kind not in {"action", "set", "disabled"}:
            continue

        action_index += 1
        properties = _parse_properties(clean)
        outputs = _parse_outputs(clean)

        set_variable = ""
        set_value = ""
        set_candidate = clean[8:].strip() if kind == "disabled" and clean.upper().startswith("DISABLE ") else clean
        set_match = SET_PATTERN.match(set_candidate)
        if set_match:
            set_variable = set_match.group("name").strip()
            set_value = set_match.group("value").strip()

        searchable_for_vars = _strip_output_declarations(_strip_set_left_side(clean))
        variable_uses = _extract_variable_tokens(searchable_for_vars)

        action = {
            "index": action_index,
            "line_number": line_number,
            "kind": kind,
            "action_type": action_type,
            "display_name": action_type,
            "raw": clean,
            "region_path": current_region_path,
            "metadata": pending_metadata,
            "properties": properties,
            "outputs": outputs,
            "variable_uses": variable_uses,
            "set_variable": set_variable,
            "set_value": set_value,
            "is_disabled": kind == "disabled",
        }
        actions.append(action)
        pending_metadata = []

        if _looks_like_log_action(action_type, clean):
            logs.append(
                {
                    "action_index": action_index,
                    "line_number": line_number,
                    "region_path": current_region_path,
                    "raw": clean,
                }
            )
        if _looks_like_email_action(action_type, clean):
            email_actions.append(
                {
                    "action_index": action_index,
                    "line_number": line_number,
                    "region_path": current_region_path,
                    "raw": clean,
                }
            )
        if _looks_like_ui_action(action_type, clean):
            ui_actions.append(
                {
                    "action_index": action_index,
                    "line_number": line_number,
                    "region_path": current_region_path,
                    "raw": clean,
                }
            )
        if _looks_like_delay_action(action_type, clean):
            delays.append(
                {
                    "action_index": action_index,
                    "line_number": line_number,
                    "region_path": current_region_path,
                    "raw": clean,
                }
            )

        # Literales por propiedad: D01/D02 debe poder evaluar cada ubicación por separado.
        for property_name, property_value in properties.items():
            strings = _extract_strings(property_value)
            for literal in strings:
                if _is_probably_hardcoded_literal(
                    literal,
                    property_name=property_name,
                    container_text=property_value,
                ):
                    hardcoded_literals.append(
                        {
                            "action_index": action_index,
                            "line_number": line_number,
                            "action_type": action_type,
                            "region_path": current_region_path,
                            "property": property_name,
                            "value": literal,
                            "location": _build_location(flow_name, current_region_path, action_type, property_name),
                        }
                    )

        if set_value:
            strings = _extract_strings(set_value)
            for literal in strings:
                if _is_probably_hardcoded_literal(
                    literal,
                    property_name="SET",
                    container_text=set_value,
                ):
                    hardcoded_literals.append(
                        {
                            "action_index": action_index,
                            "line_number": line_number,
                            "action_type": action_type,
                            "region_path": current_region_path,
                            "property": "SET",
                            "value": literal,
                            "location": _build_location(flow_name, current_region_path, "SET", f"variable {set_variable}"),
                        }
                    )

    variables = _build_variable_inventory(actions, line_items)
    requirement_candidates = _extract_requirement_candidates(line_items)
    parser_warnings = _build_parser_warnings(
        requirement_candidates=requirement_candidates,
        actions=actions,
        disabled_content=disabled_content,
        disabled_structural_lines=disabled_structural_lines,
        comments=comments,
        regions=regions,
        error_handlers=error_handlers,
        logs=logs,
        pending_metadata=pending_metadata,
        open_regions=region_stack,
    )

    evidence = {
        "schema_version": "desktop_evidence_v2",
        "platform": "Power Automate Desktop",
        "source": {
            "file_name": path.name,
            "flow_name": flow_name,
            "original_size_bytes": len(original_text.encode("utf-8", errors="ignore")),
            "analysis_size_bytes": len(analysis_text.encode("utf-8", errors="ignore")),
            "original_sha256": _sha256_text(original_text),
            "analysis_sha256": _sha256_text(analysis_text),
            "preprocessing_notes": preprocessing_notes,
        },
        "summary": {
            "total_source_lines": len(analysis_text.splitlines()),
            "total_lines": len(line_items),
            "total_actions": len(actions),
            "total_variables": len(variables),
            "total_hardcoded_literals": len(hardcoded_literals),
            "total_requirement_id_candidates": len(requirement_candidates),
            "total_disabled_items": len(disabled_content),
            "total_disabled_structural_lines": len(disabled_structural_lines),
            "total_comments": len(comments),
            "total_regions": len([item for item in regions if item.get("event") == "start"]),
            "total_error_handlers": len(error_handlers),
            "total_logs": len(logs),
            "total_email_actions": len(email_actions),
            "total_ui_actions": len(ui_actions),
            "total_delays": len(delays),
            "total_parser_warnings": len(parser_warnings),
        },
        "parser_warnings": parser_warnings,
        "requirement_id_evidence": {
            "candidates": requirement_candidates,
        },
        "actions": actions,
        "variables": variables,
        "hardcoded_literals": hardcoded_literals,
        "disabled_content": disabled_content,
        "disabled_structural_lines": disabled_structural_lines,
        "comments": comments,
        "regions": regions,
        "error_handlers": error_handlers,
        "logs": logs,
        "email_actions": email_actions,
        "ui_actions": ui_actions,
        "delays": delays,
    }

    return evidence



def evidence_to_json_text(evidence: dict[str, Any], *, pretty: bool = False) -> str:
    return json.dumps(
        evidence,
        ensure_ascii=False,
        indent=2 if pretty else None,
        separators=None if pretty else (",", ":"),
    )
