"""tree_icon.py: the tree app's home-screen icon, drawn with the standard library: a tree made of glowing light dots (mostly warm white, a few
of the classic red, green and blue bulbs) under a warm star, on deep evergreen.

    png(size) -> PNG bytes, full-bleed square (iOS and Android cut their own rounded shape)     SVG -> the same picture as vector (rounded)

One geometry table (LIGHTS, TRUNK, the colors) drives both, so they cannot drift apart. iOS wants a PNG for the Home Screen
(apple-touch-icon 180 x 180); the manifest also lists 192 and 512. Python 3.9, standard library only.
"""
import math
import struct
import zlib

BG_TOP, BG_BOTTOM = (20, 40, 30), (6, 15, 10)
GLOW = (0.5, 0.52, 0.42, (255, 178, 92), 0.16)          # x, y, radius, color, strength: the warm haze behind the tree
WARM, RED, GREEN, BLUE = (255, 204, 136), (255, 98, 86), (70, 214, 132), (96, 152, 255)
STAR_COLOR = (255, 222, 160)
TRUNK = (0.465, 0.845, 0.535, 0.9, (92, 66, 40))       # x0, y0, x1, y1, color


def _lights():
    """[(x, y, radius, color, glow)] in unit coordinates: five rows of 1-5 bulbs, a few colored, and the star on top."""
    colored = {(1, 1): RED, (2, 0): BLUE, (3, 2): GREEN, (4, 0): RED, (4, 3): BLUE}
    out = [(0.5, 0.175, 0.056, STAR_COLOR, 1.0)]
    for k in range(5):
        y = 0.305 + k * 0.128
        for i in range(k + 1):
            x = 0.5 + (i - k / 2.0) * 0.134
            out.append((x, y, 0.041, colored.get((k, i), WARM), 0.75))
    return out


LIGHTS = _lights()


def _hex(c):
    return "#%02x%02x%02x" % c


def _svg():
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><defs>'
             '<linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="%s"/><stop offset="1" stop-color="%s"/></linearGradient>'
             % (_hex(BG_TOP), _hex(BG_BOTTOM)),
             '<radialGradient id="h"><stop offset="0" stop-color="%s" stop-opacity="%.2f"/><stop offset="1" stop-color="%s" stop-opacity="0"/></radialGradient>'
             % (_hex(GLOW[3]), GLOW[4] * 1.6, _hex(GLOW[3])),
             '<filter id="b" x="-1" y="-1" width="3" height="3"><feGaussianBlur stdDeviation="1.7"/></filter></defs>',
             '<rect width="64" height="64" rx="14" fill="url(#g)"/>',
             '<circle cx="%.1f" cy="%.1f" r="%.1f" fill="url(#h)"/>' % (GLOW[0] * 64, GLOW[1] * 64, GLOW[2] * 64)]
    x0, y0, x1, y1, tc = TRUNK
    parts.append('<rect x="%.2f" y="%.2f" width="%.2f" height="%.2f" rx="0.6" fill="%s"/>' % (x0 * 64, y0 * 64, (x1 - x0) * 64, (y1 - y0) * 64, _hex(tc)))
    parts.append('<g filter="url(#b)">')
    for x, y, r, c, g in LIGHTS:
        parts.append('<circle cx="%.2f" cy="%.2f" r="%.2f" fill="%s" opacity="%.2f"/>' % (x * 64, y * 64, r * 64 * 1.9, _hex(c), 0.55 * g))
    parts.append('</g>')
    for x, y, r, c, g in LIGHTS:
        parts.append('<circle cx="%.2f" cy="%.2f" r="%.2f" fill="%s"/>' % (x * 64, y * 64, r * 64, _hex(c)))
    parts.append('</svg>')
    return "".join(parts)


SVG = _svg()


def png(size=180, ss=2):
    """The icon as PNG bytes, size x size, full bleed. `ss` is kept for callers of the first version; edges are anti-aliased analytically."""
    n = size
    buf = []
    gx, gy, gr, gc, gs = GLOW
    for py in range(n):
        y = (py + 0.5) / n
        base = [BG_TOP[i] + (BG_BOTTOM[i] - BG_TOP[i]) * y for i in range(3)]
        row = []
        for px in range(n):
            x = (px + 0.5) / n
            d2 = ((x - gx) ** 2 + (y - gy) ** 2) / (gr * gr)
            h = gs * math.exp(-2.2 * d2) if d2 < 4 else 0.0
            row.append([base[0] + gc[0] * h, base[1] + gc[1] * h, base[2] + gc[2] * h])
        buf.append(row)

    # trunk: exact pixel coverage of an axis-aligned rectangle
    x0, y0, x1, y1, tc = TRUNK
    for py in range(max(0, int(y0 * n) - 1), min(n, int(y1 * n) + 2)):
        cy = max(0.0, min(py + 1, y1 * n) - max(py, y0 * n))
        for px in range(max(0, int(x0 * n) - 1), min(n, int(x1 * n) + 2)):
            cov = cy * max(0.0, min(px + 1, x1 * n) - max(px, x0 * n))
            if cov > 0:
                p = buf[py][px]
                for i in range(3):
                    p[i] += (tc[i] - p[i]) * cov

    # glow, then the bulbs (a hot whitened center fading to the bulb color, anti-aliased edge)
    for lx, ly, lr, lc, lg in LIGHTS:
        cx, cy, rp = lx * n, ly * n, lr * n
        sigma = rp * 1.25
        reach = int(sigma * 3.2) + 1
        for py in range(max(0, int(cy) - reach), min(n, int(cy) + reach + 1)):
            for px in range(max(0, int(cx) - reach), min(n, int(cx) + reach + 1)):
                d2 = (px + 0.5 - cx) ** 2 + (py + 0.5 - cy) ** 2
                k = 0.5 * lg * math.exp(-d2 / (2 * sigma * sigma))
                p = buf[py][px]
                for i in range(3):
                    p[i] += lc[i] * k
        for py in range(max(0, int(cy - rp) - 1), min(n, int(cy + rp) + 2)):
            for px in range(max(0, int(cx - rp) - 1), min(n, int(cx + rp) + 2)):
                d = math.hypot(px + 0.5 - cx, py + 0.5 - cy)
                cov = max(0.0, min(1.0, rp - d + 0.5))
                if cov <= 0:
                    continue
                t = min(1.0, d / rp)
                hot = 0.45 * (1 - t * t)
                p = buf[py][px]
                for i in range(3):
                    col = lc[i] + (255 - lc[i]) * hot
                    p[i] += (col - p[i]) * cov

    raw = bytearray()
    for row in buf:
        raw.append(0)
        for p in row:
            raw += bytes([min(255, int(p[0])), min(255, int(p[1])), min(255, int(p[2])), 255])

    def chunk(kind, data):
        c = struct.pack(">I", len(data)) + kind + data
        return c + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", n, n, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b""))
