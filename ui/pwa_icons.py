import math
import struct
import zlib
from functools import lru_cache


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    chunk = chunk_type + data
    crc = zlib.crc32(chunk) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk + struct.pack(">I", crc)


def _suavizar(dist: float, largura: float = 1.4) -> float:
    if dist <= -largura:
        return 1.0
    if dist >= largura:
        return 0.0
    return (largura - dist) / (2.0 * largura)


def _misturar(bg, fg, alpha: float):
    a = max(0.0, min(1.0, alpha))
    return (
        int(round(bg[0] * (1.0 - a) + fg[0] * a)),
        int(round(bg[1] * (1.0 - a) + fg[1] * a)),
        int(round(bg[2] * (1.0 - a) + fg[2] * a)),
    )


def _dist_segmento(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    vx, vy = bx - ax, by - ay
    wx, wy = px - ax, py - ay
    c1 = wx * vx + wy * vy
    if c1 <= 0:
        return math.hypot(px - ax, py - ay)
    c2 = vx * vx + vy * vy
    if c2 <= c1:
        return math.hypot(px - bx, py - by)
    t = c1 / c2
    return math.hypot(px - (ax + t * vx), py - (ay + t * vy))


def _dist_triangulo(px: float, py: float, a, b, c) -> float:
    def sign(p1, p2, p3):
        return (p1[0] - p3[0]) * (p2[1] - p3[1]) - (p2[0] - p3[0]) * (p1[1] - p3[1])

    d1 = sign((px, py), a, b)
    d2 = sign((px, py), b, c)
    d3 = sign((px, py), c, a)
    inside = not (((d1 < 0) or (d2 < 0) or (d3 < 0)) and ((d1 > 0) or (d2 > 0) or (d3 > 0)))
    dist_edges = min(
        _dist_segmento(px, py, a[0], a[1], b[0], b[1]),
        _dist_segmento(px, py, b[0], b[1], c[0], c[1]),
        _dist_segmento(px, py, c[0], c[1], a[0], a[1]),
    )
    return -dist_edges if inside else dist_edges


@lru_cache(maxsize=6)
def gerar_icone_png(size: int = 192, maskable: bool = False) -> bytes:
    bg = (15, 23, 42)
    card = (30, 41, 59)
    emerald = (16, 185, 129)
    emerald_light = (52, 211, 153)

    cx = cy = size / 2.0
    raio = size * (0.28 if maskable else 0.31)
    espessura = size * (0.055 if maskable else 0.062)
    meia_esp = espessura / 2.0

    gap_ini = math.radians(-70)
    gap_fim = math.radians(-12)

    p_ini_x = cx + raio * math.cos(gap_fim)
    p_ini_y = cy + raio * math.sin(gap_fim)
    p_fim_x = cx + raio * math.cos(gap_ini)
    p_fim_y = cy + raio * math.sin(gap_ini)

    tx, ty = -math.sin(gap_ini), math.cos(gap_ini)
    nx, ny = math.cos(gap_ini), math.sin(gap_ini)
    seta_comp = espessura * 2.1
    seta_larg = espessura * 1.45

    tip = (p_fim_x + tx * seta_comp * 0.65, p_fim_y + ty * seta_comp * 0.65)
    base_cx = p_fim_x - tx * seta_comp * 0.25
    base_cy = p_fim_y - ty * seta_comp * 0.25
    left = (base_cx + nx * seta_larg, base_cy + ny * seta_larg)
    right = (base_cx - nx * seta_larg, base_cy - ny * seta_larg)

    dot_r = size * 0.065
    badge_r = size * (0.42 if maskable else 0.45)

    raw = bytearray()
    for y in range(size):
        raw.append(0)
        py = y + 0.5
        dy = py - cy
        t_grad = max(0.0, min(1.0, py / size))
        cor_simbolo = _misturar(emerald_light, emerald, t_grad)
        for x in range(size):
            px = x + 0.5
            dx = px - cx
            dist = math.hypot(dx, dy)
            cor = bg

            alpha_badge = _suavizar(dist - badge_r, 1.5) * 0.45
            if alpha_badge > 0:
                cor = _misturar(cor, card, alpha_badge)

            ang = math.atan2(dy, dx)
            if not (gap_ini < ang < gap_fim):
                d_arc = abs(dist - raio) - meia_esp
            else:
                d_arc = min(
                    math.hypot(px - p_ini_x, py - p_ini_y) - meia_esp,
                    math.hypot(px - p_fim_x, py - p_fim_y) - meia_esp,
                )
            d_arc = min(d_arc, math.hypot(px - p_ini_x, py - p_ini_y) - meia_esp)
            d_simbolo = min(d_arc, _dist_triangulo(px, py, tip, left, right))

            alpha_simbolo = _suavizar(d_simbolo, 1.2)
            if alpha_simbolo > 0:
                cor = _misturar(cor, cor_simbolo, alpha_simbolo)

            alpha_dot = _suavizar(dist - dot_r, 1.2)
            if alpha_dot > 0:
                cor = _misturar(cor, emerald_light, alpha_dot)

            raw.extend(cor)

    compressed = zlib.compress(bytes(raw), level=6)
    ihdr = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", compressed)
        + _png_chunk(b"IEND", b"")
    )