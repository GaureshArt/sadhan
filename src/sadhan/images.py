"""Bounded raster images for messages, the Linux clipboard and terminal previews."""

import asyncio
import base64
import os
from io import BytesIO
from typing import Literal
from urllib.parse import urlsplit

from PIL import Image, ImageOps
from pydantic import BaseModel, ConfigDict, Field, field_validator
from rich.style import Style
from rich.text import Text

MAX_IMAGES = 4
MAX_BYTES = 8 * 1024 * 1024
FORMATS = ("PNG", "JPEG", "WEBP", "GIF")
MIMES = tuple("image/" + fmt.lower() for fmt in FORMATS)
SUFFIXES = (".png", ".jpg", ".jpeg", ".webp", ".gif")
IMAGE_COLOR = "#b49afb"


def decode_image(data: bytes) -> Image.Image:
    if not data or len(data) > MAX_BYTES:
        raise ValueError("Choose an image up to 8 MiB.")
    try:
        with Image.open(BytesIO(data), formats=FORMATS) as image:
            if image.width * image.height > 16_000_000:
                raise ValueError("Choose an image up to 16 megapixels.")
            image.thumbnail((2048, 2048))
            frame = ImageOps.exif_transpose(image).convert("RGBA")
            frame.info.clear()
            return frame
    except (OSError, SyntaxError, OverflowError, Image.DecompressionBombError) as exc:
        raise ValueError("Unreadable image. Use PNG, JPEG, WebP or GIF.") from exc


def data_bytes(url: str) -> bytes:
    if len(url) > 4 * ((MAX_BYTES + 2) // 3) + 32:
        raise ValueError("Image is too large.")
    header, _, payload = url.partition(",")
    if header not in {f"data:{mime};base64" for mime in MIMES}:
        raise ValueError("Unsupported image type or size.")
    try:
        return base64.b64decode(payload, validate=True)
    except ValueError as exc:
        raise ValueError("Invalid image encoding.") from exc


class ImageBlock(BaseModel):
    model_config = ConfigDict(frozen=True, hide_input_in_errors=True)
    type: Literal["image"] = "image"
    name: str = Field(min_length=1, max_length=1024)
    url: str = Field(repr=False)

    @field_validator("url")
    @classmethod
    def validate_url(cls, value: str) -> str:
        if value.startswith("data:"):
            data = data_bytes(value)
            if not 0 < len(data) <= MAX_BYTES:
                raise ValueError("Invalid image size.")
            try:
                with Image.open(BytesIO(data), formats=FORMATS) as image:
                    if image.width * image.height > 16_000_000 or not value.startswith(f"data:image/{image.format.lower()};"):
                        raise ValueError("Invalid image dimensions or format.")
            except (OSError, SyntaxError, OverflowError, Image.DecompressionBombError) as exc:
                raise ValueError("Unreadable image.") from exc
        else:
            if len(value) > 8192 or not value.isascii() or not value.isprintable() or " " in value or "\\" in value:
                raise ValueError("Invalid image link.")
            parts = urlsplit(value)
            if not value.startswith("https://") or not parts.hostname or parts.username is not None:
                raise ValueError("Only HTTPS image links are supported.")
        return value

    @classmethod
    def from_bytes(cls, name: str, data: bytes):
        # Re-encode a single frame without camera or clipboard metadata.
        image = decode_image(data)
        buffer = BytesIO()
        image.save(buffer, format="PNG")
        if buffer.tell() > MAX_BYTES:
            raise ValueError("Image is too large after decoding. Try a smaller image.")
        return cls(name=name, url="data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode("ascii"))


def preview(block: ImageBlock, width: int = 64) -> Text:
    if block.url.startswith("https://"):
        return Text(block.url, style=Style(underline=True, link=block.url))
    try:
        image = decode_image(data_bytes(block.url))
    except ValueError:
        return Text("Unable to preview this image.", style="red")
    image.thumbnail((max(1, width), 36))
    rgb = Image.new("RGB", image.size, "#202020")
    rgb.paste(image, mask=image.getchannel("A"))
    result = Text()
    for y in range(0, image.height, 2):
        if y:
            result.append("\n")
        for x in range(image.width):
            top = "#" + bytes(rgb.getpixel((x, y))).hex()
            bottom = "#" + bytes(rgb.getpixel((x, min(y + 1, image.height - 1)))).hex()
            result.append("▀", style=f"{top} on {bottom}")
    return result


async def clipboard_image() -> bytes | None:
    if os.getenv("WAYLAND_DISPLAY") and os.access("/usr/bin/wl-paste", os.X_OK):
        command = ["/usr/bin/wl-paste", "--no-newline", "--type"]
        targets = ["/usr/bin/wl-paste", "--list-types"]
    elif os.getenv("DISPLAY") and os.access("/usr/bin/xclip", os.X_OK):
        command = ["/usr/bin/xclip", "-selection", "clipboard", "-o", "-t"]
        targets = [*command, "TARGETS"]
    else:
        return None

    async def read(args, limit):
        proc = await asyncio.create_subprocess_exec(*args, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
        try:
            data = bytearray()
            while chunk := await proc.stdout.read(65536):
                data.extend(chunk)
                if len(data) > limit:
                    raise ValueError("Clipboard image is too large.")
            return bytes(data) if await proc.wait() == 0 else b""
        finally:
            if proc.returncode is None:
                proc.kill()
                await proc.communicate()

    async with asyncio.timeout(3):
        offered = (await read(targets, 65536)).decode(errors="replace").splitlines()
        for mime in MIMES:
            if mime in offered:
                return await read([*command, mime], MAX_BYTES)
    return None
