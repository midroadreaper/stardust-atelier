"""Pure-Python PNG metadata privacy stripper.

Removes ComfyUI `prompt` / `workflow` text chunks (`tEXt`, `zTXt`, `iTXt`, `eXIf`)
while preserving all pixel and color-profile chunks (`IHDR`, `PLTE`, `tRNS`, `IDAT`,
`IEND`, `pHYs`, `sRGB`, `gAMA`, `cHRM`, `iCCP`, `bKGD`).
"""

from __future__ import annotations

import struct

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_METADATA_CHUNK_TYPES = frozenset({b"tEXt", b"zTXt", b"iTXt", b"eXIf"})


def strip_png_metadata(png_bytes: bytes) -> bytes:
    """Return a valid PNG byte stream with all embedded text/workflow metadata removed."""
    if not png_bytes or not png_bytes.startswith(PNG_SIGNATURE):
        raise ValueError("Input bytes are not a valid PNG stream")

    out = bytearray(PNG_SIGNATURE)
    pos = len(PNG_SIGNATURE)
    n = len(png_bytes)
    saw_iend = False

    while pos + 8 <= n:
        length = struct.unpack(">I", png_bytes[pos : pos + 4])[0]
        chunk_type = png_bytes[pos + 4 : pos + 8]
        chunk_end = pos + 12 + length
        if chunk_end > n:
            raise ValueError(f"Truncated PNG chunk {chunk_type!r} at offset {pos}")

        if chunk_type not in _METADATA_CHUNK_TYPES:
            out.extend(png_bytes[pos:chunk_end])

        pos = chunk_end
        if chunk_type == b"IEND":
            saw_iend = True
            break

    if not saw_iend:
        raise ValueError("PNG stream missing IEND terminator")

    return bytes(out)


def has_png_text_metadata(png_bytes: bytes) -> bool:
    """Inspect whether a PNG contains any `tEXt`, `zTXt`, `iTXt`, or `eXIf` chunks."""
    if not png_bytes or not png_bytes.startswith(PNG_SIGNATURE):
        return False
    pos = len(PNG_SIGNATURE)
    n = len(png_bytes)
    while pos + 8 <= n:
        length = struct.unpack(">I", png_bytes[pos : pos + 4])[0]
        chunk_type = png_bytes[pos + 4 : pos + 8]
        chunk_end = pos + 12 + length
        if chunk_end > n:
            break
        if chunk_type in _METADATA_CHUNK_TYPES:
            return True
        pos = chunk_end
        if chunk_type == b"IEND":
            break
    return False
