"""The one place where a drawing becomes pixels (resvg)."""
from io import BytesIO

import resvg_py
from PIL import Image


def render(svg: str, size: int = 192) -> Image.Image:
    png = resvg_py.svg_to_bytes(svg_string=svg, width=size, height=size, skip_system_fonts=True)
    return Image.open(BytesIO(bytes(png))).convert("RGBA")
