from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from apps.power_automate_review.services.desktop.evidence_parser import (  # noqa: E402
    evidence_to_json_text,
    parse_desktop_txt_to_evidence,
)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Genera JSON evidence v1 desde un TXT de Power Automate Desktop."
    )
    parser.add_argument("txt_path", help="Ruta del archivo .txt de Power Automate Desktop")
    parser.add_argument(
        "--out",
        default="tmp_desktop_evidence.json",
        help="Ruta de salida del JSON generado. Default: tmp_desktop_evidence.json",
    )
    parser.add_argument("--pretty", action="store_true", help="Guardar JSON con indentación")

    args = parser.parse_args()

    txt_path = Path(args.txt_path)
    if not txt_path.exists():
        print(f"No existe el archivo TXT: {txt_path}", file=sys.stderr)
        return 1

    evidence = parse_desktop_txt_to_evidence(txt_path)
    out_path = Path(args.out)
    out_path.write_text(
        evidence_to_json_text(evidence, pretty=args.pretty),
        encoding="utf-8",
    )

    source = evidence.get("source", {})
    summary = evidence.get("summary", {})

    print("JSON evidence generado correctamente")
    print(f"Archivo fuente: {source.get('file_name')}")
    print(f"Flow: {source.get('flow_name')}")
    print(f"TXT original bytes: {source.get('original_size_bytes')}")
    print(f"TXT análisis bytes: {source.get('analysis_size_bytes')}")
    print(f"Acciones: {summary.get('total_actions')}")
    print(f"Variables: {summary.get('total_variables')}")
    print(f"Literales: {summary.get('total_hardcoded_literals')}")
    print(f"IDs candidatos: {summary.get('total_requirement_id_candidates')}")
    print(f"Salida: {out_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
