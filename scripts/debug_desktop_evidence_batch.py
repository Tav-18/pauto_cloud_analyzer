from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Iterable

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from apps.power_automate_review.services.desktop.evidence_parser import (  # noqa: E402
    evidence_to_json_text,
    parse_desktop_txt_to_evidence,
)


def _safe_name(value: str) -> str:
    safe = "".join(char if char.isalnum() or char in "._-" else "_" for char in value)
    return safe.strip("._-") or "desktop_flow"


def _collect_txt_files(paths: Iterable[Path], temp_root: Path) -> list[Path]:
    txt_files: list[Path] = []

    for path in paths:
        if not path.exists():
            raise FileNotFoundError(f"No existe la ruta: {path}")

        if path.is_file() and path.suffix.lower() == ".txt":
            txt_files.append(path)
            continue

        if path.is_dir():
            txt_files.extend(
                sorted(
                    (candidate for candidate in path.rglob("*.txt") if candidate.is_file()),
                    key=lambda item: item.as_posix().lower(),
                )
            )
            continue

        if path.is_file() and path.suffix.lower() == ".zip":
            extract_root = temp_root / _safe_name(path.stem)
            extract_root.mkdir(parents=True, exist_ok=True)

            try:
                with zipfile.ZipFile(path, "r") as zip_file:
                    for member in zip_file.infolist():
                        if member.is_dir() or Path(member.filename).suffix.lower() != ".txt":
                            continue

                        target_path = (extract_root / member.filename).resolve()
                        try:
                            target_path.relative_to(extract_root.resolve())
                        except ValueError as exc:
                            raise ValueError(f"Ruta insegura dentro del ZIP: {member.filename}") from exc

                        target_path.parent.mkdir(parents=True, exist_ok=True)
                        with zip_file.open(member, "r") as source_obj:
                            with target_path.open("wb") as target_obj:
                                shutil.copyfileobj(source_obj, target_obj)
            except zipfile.BadZipFile as exc:
                raise ValueError(f"ZIP inválido: {path}") from exc

            txt_files.extend(
                sorted(
                    (candidate for candidate in extract_root.rglob("*.txt") if candidate.is_file()),
                    key=lambda item: item.as_posix().lower(),
                )
            )
            continue

        raise ValueError(f"Ruta no soportada, usa .txt, carpeta o .zip: {path}")

    unique: dict[str, Path] = {}
    for txt_file in txt_files:
        unique[str(txt_file.resolve())] = txt_file

    return list(unique.values())


def _warning_types(evidence: dict) -> list[str]:
    warnings = evidence.get("parser_warnings") or []
    if not isinstance(warnings, list):
        return []

    types: list[str] = []
    seen: set[str] = set()
    for item in warnings:
        if not isinstance(item, dict):
            continue
        warning_type = str(item.get("type") or "").strip()
        if warning_type and warning_type not in seen:
            types.append(warning_type)
            seen.add(warning_type)
    return types


def _warning_severities(evidence: dict) -> list[str]:
    warnings = evidence.get("parser_warnings") or []
    if not isinstance(warnings, list):
        return []

    severities: list[str] = []
    seen: set[str] = set()
    for item in warnings:
        if not isinstance(item, dict):
            continue
        severity = str(item.get("severity") or "").strip()
        if severity and severity not in seen:
            severities.append(severity)
            seen.add(severity)
    return severities


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Genera un JSON evidence por cada TXT de Power Automate Desktop "
            "para validar extracción antes de llamar a Claude."
        )
    )
    parser.add_argument(
        "paths",
        nargs="+",
        help="Uno o varios .txt, carpetas o .zip con TXT de Power Automate Desktop.",
    )
    parser.add_argument(
        "--out-dir",
        default="tmp_desktop_evidence_batch",
        help="Carpeta temporal de salida. Default: tmp_desktop_evidence_batch",
    )
    parser.add_argument(
        "--pretty",
        action="store_true",
        help="Guardar cada JSON con indentación.",
    )
    parser.add_argument(
        "--clean",
        action="store_true",
        help="Vaciar la carpeta de salida antes de generar los JSON.",
    )
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    if args.clean and out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="desktop_evidence_zip_") as temp_name:
        txt_files = _collect_txt_files(
            [Path(value) for value in args.paths],
            temp_root=Path(temp_name),
        )

        if not txt_files:
            print("No se encontraron archivos .txt para procesar.", file=sys.stderr)
            return 1

        summary_rows: list[dict] = []
        generated_names: set[str] = set()

        for index, txt_path in enumerate(txt_files, start=1):
            evidence = parse_desktop_txt_to_evidence(txt_path)
            source = evidence.get("source", {})
            summary = evidence.get("summary", {})
            parser_warnings = evidence.get("parser_warnings") or []

            flow_name = str(source.get("flow_name") or txt_path.stem)
            base_name = _safe_name(flow_name)
            output_name = f"{base_name}.evidence.json"

            if output_name in generated_names:
                output_name = f"{base_name}_{index}.evidence.json"

            generated_names.add(output_name)
            output_path = out_dir / output_name
            output_path.write_text(
                evidence_to_json_text(evidence, pretty=args.pretty),
                encoding="utf-8",
            )

            warning_types = _warning_types(evidence)
            warning_severities = _warning_severities(evidence)

            summary_rows.append(
                {
                    "source_file": str(txt_path),
                    "json_file": str(output_path),
                    "flow_name": flow_name,
                    "original_size_bytes": source.get("original_size_bytes", 0),
                    "analysis_size_bytes": source.get("analysis_size_bytes", 0),
                    "total_actions": summary.get("total_actions", 0),
                    "total_variables": summary.get("total_variables", 0),
                    "total_hardcoded_literals": summary.get("total_hardcoded_literals", 0),
                    "total_requirement_id_candidates": summary.get("total_requirement_id_candidates", 0),
                    "total_disabled_items": summary.get("total_disabled_items", 0),
                    "total_disabled_structural_lines": summary.get("total_disabled_structural_lines", 0),
                    "total_comments": summary.get("total_comments", 0),
                    "total_error_handlers": summary.get("total_error_handlers", 0),
                    "total_logs": summary.get("total_logs", 0),
                    "total_email_actions": summary.get("total_email_actions", 0),
                    "total_ui_actions": summary.get("total_ui_actions", 0),
                    "total_delays": summary.get("total_delays", 0),
                    "total_parser_warnings": summary.get(
                        "total_parser_warnings",
                        len(parser_warnings) if isinstance(parser_warnings, list) else 0,
                    ),
                    "parser_warning_types": warning_types,
                    "parser_warning_severities": warning_severities,
                }
            )

    summary_path = out_dir / "summary.json"
    summary_path.write_text(
        json.dumps(summary_rows, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print("JSON evidence batch generado correctamente")
    print(f"TXT procesados: {len(summary_rows)}")
    print(f"Carpeta salida: {out_dir}")
    print(f"Resumen: {summary_path}")

    for row in summary_rows:
        warning_count = row.get("total_parser_warnings", 0)
        warning_types = row.get("parser_warning_types", []) or []
        warning_suffix = ""
        if warning_count:
            warning_suffix = f" | warnings={warning_count} ({', '.join(warning_types)})"

        print(
            "- "
            f"{row['flow_name']} | "
            f"acciones={row['total_actions']} | "
            f"variables={row['total_variables']} | "
            f"literales={row['total_hardcoded_literals']} | "
            f"ids={row['total_requirement_id_candidates']} | "
            f"json={row['json_file']}"
            f"{warning_suffix}"
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
