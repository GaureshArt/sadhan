import asyncio
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from PIL import Image

from sadhan import clipboard
from sadhan.images import MAX_IMAGES, data_bytes
from sadhan.tui import TerminalUI


def png(color="blue"):
    buf = BytesIO()
    Image.new("RGB", (3, 3), color).save(buf, format="PNG")
    return buf.getvalue()


@pytest.mark.parametrize("desktop", ["wayland", "x11"])
def test_desktop_clipboard_formats(monkeypatch, desktop):
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.setenv("WAYLAND_DISPLAY" if desktop == "wayland" else "DISPLAY", "test")
    monkeypatch.setattr(clipboard.os, "access", lambda path, mode: True)
    raw = png()
    read = AsyncMock(side_effect=[b"text/plain\nimage/png\n", raw, b"text/plain;charset=utf-8\n", "héllo".encode()])
    monkeypatch.setattr(clipboard, "_read", read)
    assert asyncio.run(clipboard.read_clipboard()) == raw
    assert read.await_args_list[1].args[0][-1] == "image/png"
    assert asyncio.run(clipboard.read_clipboard()) == "héllo"
    proc = SimpleNamespace(returncode=0, communicate=AsyncMock())
    spawn = AsyncMock(return_value=proc)
    monkeypatch.setattr(clipboard.asyncio, "create_subprocess_exec", spawn)
    assert asyncio.run(clipboard.write_clipboard(raw))
    assert spawn.await_args.args[-1] == "image/png"
    proc.communicate.assert_awaited_with(raw)
    assert asyncio.run(clipboard.write_clipboard("hello"))
    proc.communicate.assert_awaited_with(b"hello")


def test_ctrl_c_v_images_text_and_vision_switch(tmp_path, monkeypatch):
    app = TerminalUI(tmp_path, "test/model")
    app.provider = SimpleNamespace(supports_vision=False)
    app.history = []
    app.submit_prompt = AsyncMock()
    read = AsyncMock(side_effect=[png(), "hello\r\nworld", png("red")])
    write = AsyncMock(return_value=True)
    monkeypatch.setattr("sadhan.tui.read_clipboard", read)
    monkeypatch.setattr("sadhan.tui.write_clipboard", write)

    async def check():
        async with app.run_test(size=(90, 32)) as pilot:
            await pilot.press("ctrl+v")
            assert len(app.attachments) == 1 and app.image_bar.display
            first = app.attachments[0]
            await pilot.press("ctrl+c")
            write.assert_awaited_once_with(data_bytes(first.url))
            await pilot.press("ctrl+v")
            assert app.input_box.value == "hello\nworld"
            await pilot.press("shift+left", "ctrl+c")
            write.assert_awaited_with("d")
            await pilot.press("right", "ctrl+v", "enter")
            assert len(app.attachments) == 2 and app.input_box.value == "hello\nworld"
            app.submit_prompt.assert_not_awaited()
            app.action_select_image(0)
            await pilot.press("ctrl+c")
            write.assert_awaited_with(data_bytes(first.url))
            images = tuple(app.attachments)
            app.provider.supports_vision = True
            await pilot.press("enter")
            await pilot.pause()
            app.submit_prompt.assert_awaited_once_with("hello\nworld", images=images)
            assert not app.attachments and not app.selected_image

    asyncio.run(check())


def test_paste_text_replaces_selection_at_image_limit(tmp_path, monkeypatch):
    app = TerminalUI(tmp_path, "test/model")
    app.history = []
    app.provider = SimpleNamespace(supports_vision=True)
    read = AsyncMock(side_effect=[png()] * (MAX_IMAGES + 1) + ["z"])
    monkeypatch.setattr("sadhan.tui.read_clipboard", read)

    async def check():
        async with app.run_test() as pilot:
            await pilot.press(*(["ctrl+v"] * (MAX_IMAGES + 1)))
            assert len(app.attachments) == MAX_IMAGES
            await pilot.press("a", "b", "shift+left", "ctrl+v")
            assert app.input_box.value == "az"

    asyncio.run(check())


def test_copy_embedded_image_from_chat(tmp_path, monkeypatch):
    from sadhan.images import ImageBlock
    from sadhan.messages import Message

    app = TerminalUI(tmp_path, "test/model")
    image = ImageBlock.from_bytes("clipboard-1.png", png())
    app.history = [Message.user("inspect", (image,))]
    write = AsyncMock(return_value=True)
    monkeypatch.setattr("sadhan.tui.write_clipboard", write)

    async def check():
        async with app.run_test() as pilot:
            await pilot.click(".image-label")
            await pilot.press("ctrl+c")
            write.assert_awaited_once_with(data_bytes(image.url))
            assert app.focused is app.input_box

    asyncio.run(check())


@pytest.mark.parametrize("mime", ["text/uri-list", "application/x-kde4-urilist", "x-special/gnome-copied-files"])
def test_ctrl_v_file_manager_images(tmp_path, monkeypatch, mime):
    paths = [tmp_path / "Screenshot #1.png", tmp_path / "second.PNG"]
    for path in paths:
        path.write_bytes(png())
    prefix = "copy\n" if mime.startswith("x-special") else "# comment\r\n"
    files = (prefix + "\r\n".join(path.as_uri() for path in paths) + "\r\n").encode()
    targets = f"application/x-kde-cutselection\n{mime}\ntext/plain\n".encode()
    monkeypatch.setattr(clipboard, "_backends", lambda: [(["types"], ["read"])])
    read = AsyncMock(side_effect=[targets, files])
    monkeypatch.setattr(clipboard, "_read", read)
    app = TerminalUI(tmp_path, "test/model")
    app.history = []
    app.provider = SimpleNamespace(supports_vision=True)

    async def check():
        async with app.run_test() as pilot:
            await pilot.press("ctrl+v")
            assert [image.name for image in app.attachments] == [path.name for path in paths]
            assert app.image_bar.display and not app.input_box.value
            assert read.await_args.args[0] == ["read", mime]

    asyncio.run(check())


def test_file_copy_is_explicit_local_and_atomic(tmp_path, monkeypatch):
    path = tmp_path / "test.png"
    path.write_bytes(png())
    uri = path.as_uri()
    assert not clipboard._image_paths(b"file://other-host/test.png")
    assert not clipboard._image_paths(b"https://example.invalid/test.png")
    assert not clipboard._image_paths(b"file:///tmp/a.txt")
    monkeypatch.setattr(clipboard, "_backends", lambda: [(["types"], ["read"])])
    monkeypatch.setattr(clipboard, "_read", AsyncMock(side_effect=[b"text/plain", uri.encode()]))
    assert asyncio.run(clipboard.read_clipboard()) == uri
    link = tmp_path / "link.png"
    link.symlink_to(path)
    with pytest.raises(ValueError, match="Cannot open"):
        clipboard.load_clipboard_images((path, link))


def test_empty_image_transfer_falls_back_to_file_list(tmp_path, monkeypatch):
    path = tmp_path / "image.png"
    monkeypatch.setattr(clipboard, "_backends", lambda: [(["types"], ["read"])])
    read = AsyncMock(side_effect=[b"image/png\ntext/uri-list", b"", path.as_uri().encode()])
    monkeypatch.setattr(clipboard, "_read", read)
    assert asyncio.run(clipboard.read_clipboard()) == (path,)


def test_unusable_wayland_formats_fall_back_to_x11(monkeypatch):
    monkeypatch.setattr(clipboard, "_backends", lambda: [(["wayland"], ["read"]), (["x11"], ["read"])])
    raw = png()
    read = AsyncMock(side_effect=[b"application/x-qt-image", b"image/png", raw])
    monkeypatch.setattr(clipboard, "_read", read)
    assert asyncio.run(clipboard.read_clipboard()) == raw
