from __future__ import annotations

import os
import sys

from anthropic import Anthropic
from dotenv import load_dotenv


def get_required_env(name: str) -> str:
    value = (os.getenv(name) or "").strip()

    if not value:
        raise RuntimeError(
            f"Falta la variable de entorno requerida: {name}"
        )

    return value


def main() -> int:
    load_dotenv()

    api_key = get_required_env("ANTHROPIC_API_KEY")
    skill_id = get_required_env(
        "ANTHROPIC_DESKTOP_SKILL_ID"
    )

    client = Anthropic(
        api_key=api_key,
        max_retries=0,
    )

    print("=" * 72)
    print("Power Automate Desktop Skill Version Inspector")
    print("=" * 72)
    print(f"Skill ID: {skill_id}")
    print()

    try:
        skill = client.beta.skills.retrieve(
            skill_id=skill_id,
        )
    except AttributeError as exc:
        raise RuntimeError(
            "La versión instalada del SDK anthropic no expone "
            "client.beta.skills. Actualiza el SDK con: "
            "pip install -U anthropic"
        ) from exc
    except Exception as exc:
        raise RuntimeError(
            "No se pudo recuperar la Skill. Valida que la API key "
            "pertenezca al mismo workspace donde se creó la Skill y "
            "que ANTHROPIC_DESKTOP_SKILL_ID sea correcto."
        ) from exc

    latest_version = getattr(
        skill,
        "latest_version",
        None,
    )

    print("Skill metadata")
    print("-" * 72)
    print(
        "Display title: "
        f"{getattr(skill, 'display_title', None) or 'N/A'}"
    )
    print(
        "Source: "
        f"{getattr(skill, 'source', None) or 'N/A'}"
    )
    print(
        "Latest version: "
        f"{latest_version or 'NO VERSION REPORTED'}"
    )
    print()

    try:
        versions_page = client.beta.skills.versions.list(
            skill_id=skill_id,
        )
    except Exception as exc:
        raise RuntimeError(
            "La Skill fue recuperada, pero no se pudieron listar sus "
            "versiones."
        ) from exc

    versions = list(
        getattr(versions_page, "data", []) or []
    )

    print("Available versions")
    print("-" * 72)

    if not versions:
        print("No se encontraron versiones para esta Skill.")
        print()
        return 1

    for index, version_info in enumerate(
        versions,
        start=1,
    ):
        version = getattr(
            version_info,
            "version",
            None,
        ) or getattr(
            version_info,
            "id",
            None,
        )

        marker = (
            "  <-- latest"
            if version == latest_version
            else ""
        )

        print(
            f"{index}. {version}{marker}"
        )
        print(
            "   Created at: "
            f"{getattr(version_info, 'created_at', None) or 'N/A'}"
        )
        print(
            "   Name: "
            f"{getattr(version_info, 'name', None) or 'N/A'}"
        )

    print()
    print("=" * 72)

    if latest_version:
        print("Copy this value to your .env:")
        print(
            "ANTHROPIC_DESKTOP_SKILL_VERSION="
            f"{latest_version}"
        )
    else:
        print(
            "La API no reportó latest_version. "
            "Revisa la lista de versiones mostrada arriba."
        )

    print("=" * 72)

    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
