"""Phone remote: screenshots with a labelled grid, so from Telegram you can say 'c3' to click that cell,
'zoom c3' to look closer, 'type hello', 'key ctrl+c', 'scroll down'. JARVIS' AI does not need to see the screen for this:
YOU see it on your phone and decide where to click."""
import io, os, re
from PIL import Image, ImageDraw, ImageFont
import core, tools

COLS, ROWS = 10, 6
CELL = r"[a-j][1-6](?:-[a-d][1-4])?"
CMD = re.compile(rf"^(?:(click|tap|dbl|double|right|zoom|drag)\s+)?({CELL})(?:\s+(?:to\s+)?({CELL}))?$", re.I)


def init_dpi():
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.user32.SetProcessDPIAware()  # type: ignore[attr-defined]
        except Exception:
            pass


def screen_size():
    init_dpi()
    if os.name == "nt":
        import ctypes
        u = ctypes.windll.user32  # type: ignore[attr-defined]
        return u.GetSystemMetrics(0), u.GetSystemMetrics(1)
    return grab().size


def grab():
    init_dpi()
    from PIL import ImageGrab
    return ImageGrab.grab()


def _font(size):
    for name in ("arial.ttf", "segoeui.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            pass
    return ImageFont.load_default()


def with_grid(img, cols=COLS, rows=ROWS):
    im = img.convert("RGBA")
    ov = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    W, H = im.size
    lw, f = max(1, W // 1000), _font(max(11, H // 45))
    for c in range(1, cols):
        x = round(W * c / cols); d.line([(x, 0), (x, H)], fill=(255, 181, 46, 140), width=lw)
    for r in range(1, rows):
        y = round(H * r / rows); d.line([(0, y), (W, y)], fill=(255, 181, 46, 140), width=lw)
    for r in range(rows):
        for c in range(cols):
            d.text((round(W * c / cols) + 4, round(H * r / rows) + 2), f"{chr(65 + c)}{r + 1}", font=f, fill=(255, 255, 255, 255), stroke_width=2, stroke_fill=(0, 0, 0, 255))
    return Image.alpha_composite(im, ov).convert("RGB")


def to_jpeg(img, maxw=1280, q=72):
    img = img.convert("RGB")
    if img.width > maxw:
        img = img.resize((maxw, round(img.height * maxw / img.width)), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=q, optimize=True)
    return buf.getvalue()


def screenshot_jpeg(grid=False):
    img = grab()
    return to_jpeg(with_grid(img) if grid else img)


def cell_box(code, W, H):
    m = re.fullmatch(r"([a-j])([1-6])(?:-([a-d])([1-4]))?", code.lower())
    if not m: return None
    c, r = ord(m.group(1)) - 97, int(m.group(2)) - 1
    x0, x1, y0, y1 = W * c / COLS, W * (c + 1) / COLS, H * r / ROWS, H * (r + 1) / ROWS
    if m.group(3):
        sc, sr = ord(m.group(3)) - 97, int(m.group(4)) - 1
        w, h = (x1 - x0) / 4, (y1 - y0) / 4
        x0, y0 = x0 + w * sc, y0 + h * sr
        x1, y1 = x0 + w, y0 + h
    return x0, y0, x1, y1


def cell_center(code, W, H):
    b = cell_box(code, W, H)
    return None if not b else (int((b[0] + b[2]) / 2), int((b[1] + b[3]) / 2))


def zoom_jpeg(code):
    img = grab()
    x0, y0, x1, y1 = cell_box(code.split("-")[0], *img.size)
    crop = img.crop((int(x0), int(y0), int(x1), int(y1)))
    crop = crop.resize((1280, max(1, round(crop.height * 1280 / crop.width))), Image.LANCZOS)
    return to_jpeg(with_grid(crop, 4, 4))


def parse_command(text):
    t = text.strip()
    low = t.lower()
    if low.startswith("type "): return {"kind": "type", "text": t[5:]}
    if low.startswith("key "): return {"kind": "key", "keys": t[4:].strip()}
    m = re.fullmatch(r"scroll\s+(up|down)(?:\s+(\d+))?", low)
    if m: return {"kind": "scroll", "dir": m.group(1), "n": int(m.group(2) or 5)}
    m = CMD.match(low)
    if not m: return None
    verb, a, b = (m.group(1) or "").lower(), m.group(2), m.group(3)
    if verb == "zoom": return {"kind": "zoom", "a": a}
    if verb == "drag" or (not verb and b): return {"kind": "drag", "a": a, "b": b} if b else None
    if b: return None
    return {"kind": {"dbl": "double", "double": "double", "right": "right"}.get(verb, "click"), "a": a}


def perform(cmd):
    if core.get_settings()["permissions"].get("input") == "deny":
        return "DENIED: keyboard and mouse control is switched off in Permissions."
    W, H = screen_size()
    k = cmd["kind"]
    try:
        if k in ("click", "double", "right"):
            x, y = cell_center(cmd["a"], W, H)
            tools.click(None, x, y, "right" if k == "right" else "left", k == "double")
            return f"Clicked {cmd['a'].upper()}."
        if k == "drag":
            (x1, y1), (x2, y2) = cell_center(cmd["a"], W, H), cell_center(cmd["b"], W, H)
            return tools.drag(None, x1, y1, x2, y2)
        if k == "type": return tools.type_text(None, cmd["text"])
        if k == "key": return tools.press_keys(None, cmd["keys"])
        if k == "scroll": return tools.scroll(None, cmd["dir"], cmd["n"])
    except Exception as e:  # noqa
        return f"Could not do that: {e}"
    return "Unknown command."
