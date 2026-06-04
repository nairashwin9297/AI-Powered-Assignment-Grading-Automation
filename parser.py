"""
parser.py — .ipynb file parser for the grading pipeline.

Takes raw Jupyter notebook files and extracts clean, structured content
suitable for sending to Claude for grading.
"""

import json
from typing import Optional


def parse_notebook(file_bytes: bytes) -> dict:
    """
    Parse a .ipynb file from raw bytes into a structured dict.

    Returns:
        {
            "cells": [
                {
                    "index": 0,
                    "type": "code" | "markdown",
                    "source": "...",
                    "outputs": "..." | None
                },
                ...
            ],
            "cell_count": int,
            "code_cell_count": int,
            "markdown_cell_count": int,
        }
    """
    nb = json.loads(file_bytes.decode("utf-8"))
    cells = []

    for i, cell in enumerate(nb.get("cells", [])):
        cell_type = cell.get("cell_type", "unknown")

        # Skip raw cells and unknown types
        if cell_type not in ("code", "markdown"):
            continue

        # Extract source — can be a list of strings or a single string
        source_raw = cell.get("source", [])
        if isinstance(source_raw, list):
            source = "".join(source_raw)
        else:
            source = str(source_raw)

        # Skip empty cells
        if not source.strip():
            continue

        # Extract text outputs for code cells
        outputs = None
        if cell_type == "code":
            outputs = _extract_outputs(cell.get("outputs", []))

        cells.append({
            "index": i,
            "type": cell_type,
            "source": source,
            "outputs": outputs,
        })

    return {
        "cells": cells,
        "cell_count": len(cells),
        "code_cell_count": sum(1 for c in cells if c["type"] == "code"),
        "markdown_cell_count": sum(1 for c in cells if c["type"] == "markdown"),
    }


def _extract_outputs(outputs: list) -> Optional[str]:
    """
    Extract text-based outputs from a code cell's output list.
    Skips image data (base64 blobs) and only keeps readable text.
    """
    parts = []

    for output in outputs:
        output_type = output.get("output_type", "")

        # Stream output (print statements)
        if output_type == "stream":
            text = output.get("text", [])
            if isinstance(text, list):
                text = "".join(text)
            parts.append(text)

        # execute_result or display_data — grab text/plain only
        elif output_type in ("execute_result", "display_data"):
            data = output.get("data", {})
            # Prefer text/plain, skip text/html and image/*
            text_plain = data.get("text/plain", "")
            if isinstance(text_plain, list):
                text_plain = "".join(text_plain)
            if text_plain:
                parts.append(text_plain)

        # Errors
        elif output_type == "error":
            ename = output.get("ename", "Error")
            evalue = output.get("evalue", "")
            # Traceback is a list of strings with ANSI codes — grab just the summary
            parts.append(f"[ERROR] {ename}: {evalue}")

    if not parts:
        return None

    combined = "\n".join(parts).strip()
    # Truncate very long outputs to avoid blowing up the prompt
    max_output_chars = 2000
    if len(combined) > max_output_chars:
        combined = combined[:max_output_chars] + "\n... [output truncated]"

    return combined


def format_for_claude(parsed_notebook: dict) -> str:
    """
    Convert a parsed notebook into a clean text format for Claude.

    Example output:
        --- Cell 1 [markdown] ---
        ## Question 1: Load the dataset

        --- Cell 2 [code] ---
        import pandas as pd
        df = pd.read_csv('data.csv')

        [Output]:
           col1  col2
        0  ...   ...
    """
    lines = []

    for cell in parsed_notebook["cells"]:
        cell_num = cell["index"] + 1
        cell_type = cell["type"]
        lines.append(f"--- Cell {cell_num} [{cell_type}] ---")
        lines.append(cell["source"])

        if cell["outputs"]:
            lines.append("")
            lines.append("[Output]:")
            lines.append(cell["outputs"])

        lines.append("")  # blank line between cells

    return "\n".join(lines)
