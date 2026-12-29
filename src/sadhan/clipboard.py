"""Read and write the desktop clipboard only in response to explicit shortcuts."""

import asyncio
import os

from .images import MAX_BYTES, MIMES


def _backends():
    if os.getenv("WAYLAND_DISPLAY") and os.access("/usr/bin/wl-paste", os.X_OK):
        yield ["/usr/bin/wl-paste", "--list-types"], ["/usr/bin/wl-paste", "--no-newline", "--type"]
    if os.getenv("DISPLAY") and os.access("/usr/bin/xclip", os.X_OK):
        reader = ["/usr/bin/xclip", "-selection", "clipboard", "-o", "-t"]
        yield [*reader, "TARGETS"], reader


async def _read(args, limit):
    proc = await asyncio.create_subprocess_exec(*args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
    try:
        data = bytearray()
        while chunk := await proc.stdout.read(65536):
            data.extend(chunk)
            if len(data) > limit:
                raise ValueError("Clipboard content is too large.")
        return bytes(data) if await proc.wait() == 0 else b""
    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.communicate()


async def read_clipboard() -> bytes | str | None:
    """Prefer actual image data over the text or URL often offered alongside it."""
    async with asyncio.timeout(3):
        for targets, reader in _backends():
            types = (await _read(targets, 65536)).decode(errors="replace").splitlines()
            offered = {mime.split(";")[0].strip().lower(): mime for mime in types}
            for mime in (*MIMES, "image/jpg", "utf8_string", "text/plain", "string"):
                if mime not in offered:
                    continue
                data = await _read([*reader, offered[mime]], MAX_BYTES)
                if data:
                    return data if mime.startswith("image/") else data.decode(errors="replace")
            if types:
                raise ValueError("Clipboard has no readable image or text.")
    return None


async def write_clipboard(value: bytes | str) -> bool:
    image = isinstance(value, bytes)
    if os.getenv("WAYLAND_DISPLAY") and os.access("/usr/bin/wl-copy", os.X_OK):
        args = ["/usr/bin/wl-copy", "--type", "image/png" if image else "text/plain;charset=utf-8"]
    elif os.getenv("DISPLAY") and os.access("/usr/bin/xclip", os.X_OK):
        args = ["/usr/bin/xclip", "-selection", "clipboard", "-in", "-t", "image/png" if image else "UTF8_STRING"]
    else:
        return False

    proc = await asyncio.create_subprocess_exec(
        *args, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL
    )
    try:
        async with asyncio.timeout(3):
            await proc.communicate(value if image else value.encode())
        return proc.returncode == 0
    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()
