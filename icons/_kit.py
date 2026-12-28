"""Draw SVG frames with the system librsvg and write them as a lossless looping WebP (Linux)."""
from ctypes import CDLL, byref, c_char_p, c_double, c_int, c_size_t, c_void_p, string_at
from pathlib import Path

P, I, S = c_void_p, c_int, c_char_p


def func(lib, name, result, *args):
    f = getattr(CDLL(lib), name)
    f.restype, f.argtypes = result, args
    return f


def render(svg, n):
    surface = func('libcairo.so.2', 'cairo_image_surface_create', P, I, I, I)(0, n, n)
    context = func('libcairo.so.2', 'cairo_create', P, P)(surface)
    handle = func('librsvg-2.so.2', 'rsvg_handle_new_from_data', P, S, c_size_t, P)(svg, len(svg), None)
    draw = func('librsvg-2.so.2', 'rsvg_handle_render_document', I, P, P, P, P)
    if not handle or not draw(handle, context, (c_double * 4)(0, 0, n, n), None):
        raise ValueError('the SVG cannot be drawn')
    pixels = string_at(func('libcairo.so.2', 'cairo_image_surface_get_data', P, P)(surface), 4 * n * n)
    func('libcairo.so.2', 'cairo_destroy', None, P)(context)
    func('libcairo.so.2', 'cairo_surface_destroy', None, P)(surface)
    func('libgobject-2.0.so.0', 'g_object_unref', None, P)(handle)
    return pixels


def encode(pixels, n):
    out = P()
    size = func('libwebp.so.7', 'WebPEncodeLosslessBGRA', c_size_t, S, I, I, I, P)(pixels, n, n, n * 4, byref(out))
    data = string_at(out, size)
    func('libwebp.so.7', 'WebPFree', None, P)(out)
    return data[12:]


def num(value, length=3):
    return value.to_bytes(length, 'little')


def chunk(kind, body):
    return kind + num(len(body), 4) + body + bytes(len(body) % 2)


def save(target, frames, size=192):
    """frames is a list of (svg bytes, milliseconds)."""
    dim = num(size - 1) * 2
    data = chunk(b'VP8X', num(2, 4) + dim) + chunk(b'ANIM', bytes(6))
    for svg, ms in frames:
        data += chunk(b'ANMF', bytes(6) + dim + num(ms) + b'\x02' + encode(render(svg, size), size))
    Path(target).write_bytes(chunk(b'RIFF', b'WEBP' + data))
