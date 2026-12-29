"""Read and write the desktop clipboard only in response to explicit shortcuts."""

import asyncio
import os
import stat
from pathlib import Path
from urllib.parse import unquote, urlsplit

from .images import MAX_BYTES, MIMES, SUFFIXES, ImageBlock

FILE_TYPES = ("text/uri-list", "x-special/gnome-copied-files", "application/x-kde4-urilist")
TEXT_TYPES = ("utf8_string", "text/plain", "string")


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


def _image_paths(data: bytes) -> tuple[Path, ...]:
    """Only file-manager formats can request local files. Plain text stays text."""
    paths = []
    for line in data.decode(errors="replace").splitlines():
        if not line or line.startswith("#") or line in ("copy", "cut"):
            continue
        uri = urlsplit(line)
        if uri.scheme != "file" or uri.netloc.lower() not in ("", "localhost") or uri.query or uri.fragment:
            return ()
        path = Path(unquote(uri.path))
        if not path.is_absolute() or path.suffix.lower() not in SUFFIXES or not str(path).isprintable():
            return ()
        paths.append(path)
    return tuple(dict.fromkeys(paths))


def load_clipboard_images(paths: tuple[Path, ...]) -> list[ImageBlock]:
    images = []
    for path in paths:
        try:
            fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, "rb") as stream:
                info = os.fstat(fd)
                if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_BYTES:
                    raise ValueError("Choose regular image files up to 8 MiB each.")
                images.append(ImageBlock.from_bytes(path.name, stream.read(MAX_BYTES + 1)))
        except OSError:
            raise ValueError("Cannot open a copied image file. Check that it still exists or copy the image directly.") from None
    return images


async def read_clipboard() -> bytes | str | tuple[Path, ...] | None:
    """Accept raw pixels, explicit local image file lists and ordinary text."""
    seen = set()
    async with asyncio.timeout(5):
        for targets, reader in _backends():
            types = (await _read(targets, 65536)).decode(errors="replace").splitlines()
            offered = {mime.split(";")[0].strip().lower(): mime for mime in types}
            seen.update(offered)
            for mime in (*MIMES, "image/jpg", *FILE_TYPES, *TEXT_TYPES):
                if mime not in offered:
                    continue
                data = await _read([*reader, offered[mime]], MAX_BYTES)
                if not data:
                    continue
                if mime.startswith("image/"):
                    return data
                if mime in FILE_TYPES:
                    if paths := _image_paths(data):
                        return paths
                    continue
                return data.decode(errors="replace")
    if seen.intersection(FILE_TYPES):
        raise ValueError("Copy only local PNG, JPEG, WebP or GIF files, or use Copy Image.")
    if seen.intersection((*MIMES, "image/jpg", *TEXT_TYPES)):
        raise ValueError("Clipboard advertised an image or text but returned no data. Copy it again from the source.")
    if seen:
        raise ValueError("Unsupported clipboard format. Use Copy Image or copy a local PNG, JPEG, WebP or GIF file.")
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
