"""Normalize advertised model formats for the picker and image-input checks."""

import os

from pydantic import BaseModel, ConfigDict
from rich.text import Text


class ModelIO(BaseModel):
    model_config = ConfigDict(frozen=True)
    inputs: tuple[str, ...] = ()
    outputs: tuple[str, ...] = ()


UNKNOWN = ModelIO()
# Installed fonts do not tell us which glyphs the terminal can render.
NERD_ICONS = {
    "text": "\U000f0284",
    "image": "\U000f0976",
    "video": "\U000f0bdc",
    "audio": "\U000f147d",
    "3d": "\U000f01a7",
    "file": "\U000f0224",
    "pdf": "\U000f0226",
    "code": "\U000f0174",
    "unknown": "?",
}
ICONS = {
    "text": "T", "image": "Img", "video": "Vid", "audio": "Aud",
    "3d": "3D", "file": "File", "pdf": "PDF", "code": "</>", "unknown": "?",
}


def icons():
    return NERD_ICONS if os.getenv("SADHAN_ICONS") == "nerd" else ICONS


def _formats(values):
    if not isinstance(values, list):
        return ()
    names = {v.lower() for v in values if isinstance(v, str)}
    if names.difference(ICONS):
        names.add("unknown")
    return tuple(name for name in ICONS if name in names)


def catalog_io(info):
    inputs = list(_formats(info.get("supported_modalities")) or ("text",))
    outputs = list(_formats(info.get("supported_output_modalities")) or ("text",))
    for kind in ("image", "video", "audio", "pdf"):
        if info.get(f"supports_{kind}_input") is True or (kind == "image" and info.get("supports_vision") is True):
            if kind not in inputs:
                inputs.append(kind)
        if info.get(f"supports_{kind}_output") is True and kind not in outputs:
            outputs.append(kind)
    return ModelIO(inputs=tuple(inputs), outputs=tuple(outputs))


def router_io(row, fallback=UNKNOWN):
    arch = row.get("architecture")
    if not isinstance(arch, dict):
        arch = {}
    return ModelIO(
        inputs=_formats(arch.get("input_modalities")) or fallback.inputs,
        outputs=_formats(arch.get("output_modalities")) or fallback.outputs,
    )


def format_icons(formats, *, labels=False, spacing=2):
    glyphs = icons()
    parts = []
    for name in formats or ("unknown",):
        icon = glyphs.get(name, "?")
        label = name.upper() if name in ("pdf", "3d") else name.title()
        if labels and glyphs is ICONS:
            parts.append(label)
        else:
            parts.append(f"{icon} {label}" if labels else icon)
    return (" " * spacing).join(parts)


def badges(io: ModelIO, *, labels=False) -> Text:
    incoming = format_icons(io.inputs, labels=labels)
    outgoing = format_icons(io.outputs, labels=labels)
    if labels:
        return Text(f"Input   {incoming}    →    Output   {outgoing}")
    return Text(f"{incoming}  →  {outgoing}")


def model_line(name, io, width, *, marker=" ", header=False):
    """Lay out all rows in terminal cells, including wide characters in names."""
    compact = width < 44
    gap = 2 if compact else 4
    incoming, outgoing = (9, 4) if compact else (13, 6)
    if width >= 58:
        incoming, outgoing = 21, 9
    if width < 28:
        incoming, outgoing = 5, 3
    name_width = width - 2 - gap - incoming - outgoing - 5
    row = Text(f"{marker} ", no_wrap=True)
    label = Text(name, style="bold" if marker == "●" else "")
    if name_width < 6:
        label.truncate(max(1, width - 2), overflow="ellipsis")
        row.append(label)
        return row
    label.truncate(name_width, overflow="ellipsis", pad=True)
    row.append(label)
    row.append(" " * gap)
    for index, (values, size) in enumerate(((io.inputs, incoming), (io.outputs, outgoing))):
        if index:
            row.append("  →  ")
        if header:
            field = Text((("In", "Out") if compact else ("Input", "Output"))[index])
        else:
            field = Text(format_icons(values, spacing=1 if compact else 2))
            if field.cell_len > size:
                field = Text(format_icons(values, spacing=1))
            if field.cell_len > size:
                field = Text(" ".join(v[0].upper() for v in values))
        field.truncate(size, overflow="ellipsis", pad=True)
        row.append(field)
    return row
