from __future__ import annotations

import os
import re
import shutil
from dataclasses import dataclass
from pathlib import Path


CONTROL_REPOSITORY_MARKERS = (
    "# [ControlRepository][PowerAutomateDesktop]",
    "# [ImageRepository][PowerAutomateDesktop]",
)

DEFAULT_WARN_BYTES = 300 * 1024
DEFAULT_BLOCK_BYTES = 700 * 1024
DEFAULT_SPLIT_TARGET_BYTES = 260 * 1024
DEFAULT_INPUT_TOKEN_RATE_USD_PER_MILLION = 3.0

FUNCTION_PATTERN = re.compile(
    r"^\s*FUNCTION\s+(?P<name>.+?)\s+GLOBAL\s*$",
    re.IGNORECASE | re.MULTILINE,
)

LOGICAL_SPLIT_PATTERN = re.compile(
    r"^\s*(\*\*REGION|\*\*ENDREGION|BLOCK\s+|END\s*$|IF\s+|ELSE\b|LOOP\s+|LABEL\s+|CALL\s+)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class DesktopAiSourceResult:
    original_path: str
    analysis_path: str
    original_size_bytes: int
    analysis_size_bytes: int
    original_characters: int
    analysis_characters: int
    estimated_input_tokens: int
    estimated_input_cost_usd: float
    has_control_repository: bool
    was_cleaned: bool
    is_heavy: bool
    analysis_blocked: bool
    reduction_pct: float
    notes: list[str]
    split_available: bool
    split_part_count: int
    split_analysis_paths: list[str]
    split_estimated_input_tokens: int
    split_estimated_input_cost_usd: float


def _read_int_env(name: str, default: int) -> int:
    raw_value = (os.getenv(name, "") or "").strip()
    if not raw_value:
        return default

    try:
        value = int(raw_value)
    except ValueError:
        return default

    return value if value > 0 else default


def _read_float_env(name: str, default: float) -> float:
    raw_value = (os.getenv(name, "") or "").strip()
    if not raw_value:
        return default

    try:
        value = float(raw_value)
    except ValueError:
        return default

    return value if value > 0 else default


def _estimate_tokens_from_text(text: str) -> int:
    """
    Estimación preventiva simple para UI/costo.

    No sustituye el usage real de Anthropic. Se usa solo antes de ejecutar para
    detectar TXT pesados y evitar llamadas caras accidentalmente.
    """
    if not text:
        return 0

    # Aproximación conservadora frecuente: ~4 caracteres por token.
    return max(1, int(len(text) / 4))


def _estimate_input_cost_usd(estimated_input_tokens: int) -> float:
    rate = _read_float_env(
        "ANTHROPIC_DESKTOP_INPUT_RATE_USD_PER_MILLION",
        DEFAULT_INPUT_TOKEN_RATE_USD_PER_MILLION,
    )
    return round((estimated_input_tokens / 1_000_000) * rate, 6)


def strip_pad_repositories(text: str) -> tuple[str, bool]:
    """
    Remove PAD technical repositories from the text sent to AI.

    The original TXT is not modified. Only the AI working copy is cleaned.
    """
    marker_positions = []
    lower_text = text.lower()

    for marker in CONTROL_REPOSITORY_MARKERS:
        position = lower_text.find(marker.lower())
        if position >= 0:
            marker_positions.append(position)

    if not marker_positions:
        return text, False

    cut_position = min(marker_positions)
    cleaned = text[:cut_position].rstrip()
    cleaned += (
        "\n\n# [AI preprocessing note]\n"
        "# PAD ControlRepository/ImageRepository content was removed before AI review.\n"
        "# The original TXT was not modified.\n"
    )
    return cleaned, True


def _safe_ai_file_name(original_path: Path) -> str:
    stem = original_path.stem or "desktop_source"
    return f"{stem}.ai.txt"


def _encoded_size(text: str) -> int:
    return len(text.encode("utf-8", errors="replace"))


def _detect_function_name(text: str, *, fallback: str) -> str:
    match = FUNCTION_PATTERN.search(text)
    if not match:
        return fallback

    name = match.group("name").strip()
    return name or fallback


def _split_text_by_logical_boundaries(
    text: str,
    *,
    target_bytes: int,
) -> list[str]:
    """
    Divide un TXT grande por líneas y, cuando es posible, en límites lógicos.

    Esto evita cortar una línea de PAD a la mitad. Si el texto tiene marcas como
    REGION, ENDREGION, IF, LOOP, BLOCK, LABEL o CALL cerca del límite, se parte
    ahí. Si no hay un límite lógico disponible, se parte en el último límite de
    línea para mantener el tamaño controlado.
    """
    if _encoded_size(text) <= target_bytes:
        return [text]

    lines = text.splitlines(keepends=True)
    chunks: list[str] = []
    current: list[str] = []
    current_bytes = 0
    last_boundary_index: int | None = None
    last_boundary_bytes = 0
    min_boundary_bytes = max(64 * 1024, int(target_bytes * 0.45))

    for line in lines:
        line_bytes = _encoded_size(line)
        current.append(line)
        current_bytes += line_bytes

        if LOGICAL_SPLIT_PATTERN.match(line.strip()):
            last_boundary_index = len(current)
            last_boundary_bytes = current_bytes

        if current_bytes < target_bytes:
            continue

        if (
            last_boundary_index is not None
            and last_boundary_bytes >= min_boundary_bytes
            and last_boundary_index < len(current)
        ):
            chunk_lines = current[:last_boundary_index]
            remaining_lines = current[last_boundary_index:]
            chunks.append("".join(chunk_lines).rstrip())
            current = remaining_lines
            current_bytes = sum(_encoded_size(item) for item in current)
            last_boundary_index = None
            last_boundary_bytes = 0
        else:
            chunks.append("".join(current).rstrip())
            current = []
            current_bytes = 0
            last_boundary_index = None
            last_boundary_bytes = 0

    if current:
        chunks.append("".join(current).rstrip())

    return [chunk for chunk in chunks if chunk.strip()]


def _build_split_part_text(
    *,
    original_file_name: str,
    subflow_name: str,
    part_index: int,
    total_parts: int,
    chunk_text: str,
) -> str:
    return (
        "/# AI_PREPROCESSING_SPLIT_MODE\n"
        f"Original PAD TXT file: {original_file_name}\n"
        f"Original PAD subflow: {subflow_name}\n"
        f"Part: {part_index} of {total_parts}\n"
        "This content belongs to the same original PAD subflow.\n"
        "It was divided only to control AI cost and request size.\n"
        "Do not treat this part as an independent subflow.\n"
        "Review only findings visible in this part.\n"
        "Do not report whole-subflow/global findings when they require the complete original subflow.\n"
        "# /\n\n"
        f"{chunk_text.rstrip()}\n"
    )


def _write_split_parts(
    *,
    original_path: Path,
    text: str,
    split_root: Path,
    target_bytes: int,
) -> tuple[list[str], int, float]:
    chunks = _split_text_by_logical_boundaries(
        text,
        target_bytes=target_bytes,
    )

    if len(chunks) <= 1:
        return [], 0, 0.0

    split_root.mkdir(parents=True, exist_ok=True)
    subflow_name = _detect_function_name(
        text,
        fallback=original_path.stem or original_path.name,
    )

    part_paths: list[str] = []
    total_tokens = 0
    total_cost = 0.0
    total_parts = len(chunks)

    for index, chunk in enumerate(chunks, start=1):
        part_text = _build_split_part_text(
            original_file_name=original_path.name,
            subflow_name=subflow_name,
            part_index=index,
            total_parts=total_parts,
            chunk_text=chunk,
        )
        part_path = split_root / f"{original_path.stem}.part_{index:02d}_of_{total_parts:02d}.ai.txt"
        part_path.write_text(part_text, encoding="utf-8")
        part_paths.append(str(part_path))

        part_tokens = _estimate_tokens_from_text(part_text)
        total_tokens += part_tokens
        total_cost += _estimate_input_cost_usd(part_tokens)

    return part_paths, total_tokens, round(total_cost, 6)


def build_desktop_ai_source(
    *,
    file_path: Path,
    text: str,
    ai_root: Path,
) -> DesktopAiSourceResult:
    warn_bytes = _read_int_env(
        "ANTHROPIC_DESKTOP_HEAVY_WARN_BYTES",
        DEFAULT_WARN_BYTES,
    )
    block_bytes = _read_int_env(
        "ANTHROPIC_DESKTOP_HEAVY_BLOCK_BYTES",
        DEFAULT_BLOCK_BYTES,
    )
    split_target_bytes = _read_int_env(
        "ANTHROPIC_DESKTOP_SPLIT_TARGET_BYTES",
        DEFAULT_SPLIT_TARGET_BYTES,
    )

    ai_root.mkdir(parents=True, exist_ok=True)

    original_bytes = file_path.stat().st_size
    cleaned_text, was_cleaned = strip_pad_repositories(text)
    analysis_bytes = _encoded_size(cleaned_text)

    analysis_path = ai_root / _safe_ai_file_name(file_path)
    counter = 2
    while analysis_path.exists():
        analysis_path = ai_root / f"{file_path.stem}.ai_{counter}.txt"
        counter += 1

    if was_cleaned:
        analysis_path.write_text(cleaned_text, encoding="utf-8")
    else:
        # Keep a controlled copy so the AI always receives the preprocessed path.
        shutil.copyfile(file_path, analysis_path)

    estimated_tokens = _estimate_tokens_from_text(cleaned_text)
    estimated_cost = _estimate_input_cost_usd(estimated_tokens)
    reduction_pct = 0.0
    if original_bytes > 0:
        reduction_pct = round(
            max(0.0, (1 - (analysis_bytes / original_bytes)) * 100),
            1,
        )

    notes: list[str] = []
    if was_cleaned:
        notes.append(
            "ControlRepository/ImageRepository removed from AI copy."
        )

    if original_bytes >= warn_bytes:
        notes.append("Original TXT is heavy.")

    if analysis_bytes >= warn_bytes:
        notes.append("AI copy is still heavy after cleanup.")

    analysis_blocked = analysis_bytes >= block_bytes

    split_paths: list[str] = []
    split_tokens = 0
    split_cost = 0.0
    if analysis_blocked:
        split_paths, split_tokens, split_cost = _write_split_parts(
            original_path=file_path,
            text=cleaned_text,
            split_root=ai_root / "split_parts" / file_path.stem,
            target_bytes=min(split_target_bytes, max(64 * 1024, block_bytes - 1)),
        )

        notes.append(
            "AI analysis blocked for this file in normal mode because the cleaned copy exceeds the safety threshold."
        )

        if split_paths:
            notes.append(
                f"Split analysis is available in {len(split_paths)} parts."
            )
        else:
            notes.append(
                "Split analysis could not reduce this file into multiple safe parts."
            )

    return DesktopAiSourceResult(
        original_path=str(file_path),
        analysis_path=str(analysis_path),
        original_size_bytes=original_bytes,
        analysis_size_bytes=analysis_bytes,
        original_characters=len(text),
        analysis_characters=len(cleaned_text),
        estimated_input_tokens=estimated_tokens,
        estimated_input_cost_usd=estimated_cost,
        has_control_repository=was_cleaned,
        was_cleaned=was_cleaned,
        is_heavy=(original_bytes >= warn_bytes or analysis_bytes >= warn_bytes),
        analysis_blocked=analysis_blocked,
        reduction_pct=reduction_pct,
        notes=notes,
        split_available=bool(split_paths),
        split_part_count=len(split_paths),
        split_analysis_paths=split_paths,
        split_estimated_input_tokens=split_tokens,
        split_estimated_input_cost_usd=split_cost,
    )
