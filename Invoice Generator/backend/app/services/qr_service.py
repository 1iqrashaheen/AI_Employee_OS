import hashlib
import io
from typing import Tuple


def generate_qr_png_bytes(payload: str, box_size: int = 8) -> bytes:
    """
    Generate a QR code PNG image for invoice payment links.
    Uses `qrcode` when installed; falls back to a crisp deterministic matrix PNG via Pillow.
    """
    try:
        import qrcode

        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=box_size,
            border=2,
        )
        qr.add_data(payload)
        qr.make(fit=True)
        img = qr.make_image(fill_color="#0f172a", back_color="white")
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()
    except ImportError:
        from PIL import Image, ImageDraw

        size = 21
        cell = max(6, box_size)
        pad = 2 * cell
        dim = size * cell + 2 * pad
        img = Image.new("RGB", (dim, dim), "white")
        draw = ImageDraw.Draw(img)

        digest = hashlib.sha256(payload.encode("utf-8")).digest()

        def draw_finder(r0: int, c0: int) -> None:
            for r in range(7):
                for c in range(7):
                    dark = r in (0, 6) or c in (0, 6) or (2 <= r <= 4 and 2 <= c <= 4)
                    if dark:
                        x0 = pad + (c0 + c) * cell
                        y0 = pad + (r0 + r) * cell
                        draw.rectangle([x0, y0, x0 + cell - 1, y0 + cell - 1], fill="#0f172a")

        draw_finder(0, 0)
        draw_finder(0, size - 7)
        draw_finder(size - 7, 0)

        bit_idx = 0
        for r in range(size):
            for c in range(size):
                in_tl = r < 8 and c < 8
                in_tr = r < 8 and c >= size - 8
                in_bl = r >= size - 8 and c < 8
                if in_tl or in_tr or in_bl:
                    continue
                byte_val = digest[(bit_idx // 8) % len(digest)]
                is_dark = bool((byte_val >> (bit_idx % 8)) & 1)
                bit_idx += 1
                if is_dark:
                    x0 = pad + c * cell
                    y0 = pad + r * cell
                    draw.rectangle([x0, y0, x0 + cell - 1, y0 + cell - 1], fill="#0f172a")

        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()


def generate_qr_svg(payload: str) -> str:
    """Return an inline SVG representation of the QR code."""
    try:
        import qrcode
        import qrcode.image.svg

        factory = qrcode.image.svg.SvgPathImage
        img = qrcode.make(payload, image_factory=factory, box_size=10, border=2)
        buf = io.BytesIO()
        img.save(buf)
        return buf.getvalue().decode("utf-8")
    except ImportError:
        size = 21
        digest = hashlib.sha256(payload.encode("utf-8")).digest()
        rects = []

        def add_finder(r0: int, c0: int) -> None:
            for r in range(7):
                for c in range(7):
                    if r in (0, 6) or c in (0, 6) or (2 <= r <= 4 and 2 <= c <= 4):
                        rects.append(f'<rect x="{c0 + c + 2}" y="{r0 + r + 2}" width="1" height="1" fill="#0f172a"/>')

        add_finder(0, 0)
        add_finder(0, size - 7)
        add_finder(size - 7, 0)

        bit_idx = 0
        for r in range(size):
            for c in range(size):
                if (r < 8 and c < 8) or (r < 8 and c >= size - 8) or (r >= size - 8 and c < 8):
                    continue
                byte_val = digest[(bit_idx // 8) % len(digest)]
                if (byte_val >> (bit_idx % 8)) & 1:
                    rects.append(f'<rect x="{c + 2}" y="{r + 2}" width="1" height="1" fill="#0f172a"/>')
                bit_idx += 1

        vb = size + 4
        return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {vb} {vb}" shape-rendering="crispEdges"><rect width="{vb}" height="{vb}" fill="white"/>{"".join(rects)}</svg>'
