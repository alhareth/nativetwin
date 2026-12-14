import json
import os
import shutil
import struct
import subprocess
import tempfile
import zlib

import colors as C

WIDTHS = dict(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789",
                  [722, 722, 722, 722, 667, 611, 778, 722, 278, 556, 722, 611, 833, 722, 778, 667, 778, 722, 667, 611, 722, 667, 944, 667, 667, 611] + [556] * 10))
ANDROID = {"mdpi": 108, "hdpi": 162, "xhdpi": 216, "xxhdpi": 324, "xxxhdpi": 432}


def png_size(path):
    with open(path, "rb") as fh:
        head = fh.read(24)
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    return struct.unpack(">II", head[16:24])


def letter_of(spec):
    for ch in spec["app"]["name"] + spec["app"]["id"].split(".")[-1]:
        if ch.upper() in WIDTHS:
            return ch.upper()
    return "A"


def brand_rgb(spec):
    p = spec["theme"].get("primary")
    argb = C.Scheme(C.parse_hex(p)).argb("primary") if p else 0xFF6750A4
    return C.rgb(argb)


def _pdf(letter, rgb, size=1024):
    r, g, b = [c / 255 for c in rgb]
    fs = size * 0.5
    w = fs * WIDTHS[letter] / 1000
    content = (f"{r:.3f} {g:.3f} {b:.3f} rg 0 0 {size} {size} re f 1 1 1 rg BT /F1 {fs:.0f} Tf "
               f"{(size - w) / 2:.0f} {size * 0.32:.0f} Td ({letter}) Tj ET").encode()
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {size} {size}] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>".encode(),
            b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>"]
    out, offs = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    x = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1) + b"".join(b"%010d 00000 n \n" % o for o in offs)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, x)
    return out


def _solid_png(path, rgb, size):
    row = b"\x00" + bytes(rgb) * size
    raw = zlib.compress(row * size, 9)
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    with open(path, "wb") as fh:
        fh.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)) + chunk(b"IDAT", raw) + chunk(b"IEND", b""))


def _sips():
    return shutil.which("sips")


def _paeth(a, b, c):
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    return a if pa <= pb and pa <= pc else (b if pb <= pc else c)


def _read_png(path):
    with open(path, "rb") as fh:
        data = fh.read()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise RuntimeError("icon must be a PNG file")
    pos, idat, palette, trns = 8, b"", b"", b""
    w = h = depth = ctype = interlace = 0
    while pos < len(data):
        n, kind = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + n]
        pos += 12 + n
        if kind == b"IHDR":
            w, h, depth, ctype, _, _, interlace = struct.unpack(">IIBBBBB", body)
        elif kind == b"PLTE":
            palette = body
        elif kind == b"tRNS":
            trns = body
        elif kind == b"IDAT":
            idat += body
    if depth != 8 or interlace or ctype not in (0, 2, 3, 4, 6):
        raise RuntimeError("icon PNG must be 8-bit and not interlaced")
    ch = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[ctype]
    raw = zlib.decompress(idat)
    stride = w * ch
    prev = bytearray(stride)
    px = bytearray()
    i = 0
    for _ in range(h):
        f = raw[i]
        line = bytearray(raw[i + 1:i + 1 + stride])
        i += 1 + stride
        for x in range(stride):
            a = line[x - ch] if x >= ch else 0
            b = prev[x]
            c = prev[x - ch] if x >= ch else 0
            if f == 1:
                line[x] = (line[x] + a) & 255
            elif f == 2:
                line[x] = (line[x] + b) & 255
            elif f == 3:
                line[x] = (line[x] + ((a + b) >> 1)) & 255
            elif f == 4:
                line[x] = (line[x] + _paeth(a, b, c)) & 255
        prev = line
        for x in range(w):
            v = line[x * ch:(x + 1) * ch]
            if ctype == 0:
                px += bytes((v[0], v[0], v[0], 255))
            elif ctype == 2:
                px += bytes((v[0], v[1], v[2], 255))
            elif ctype == 3:
                k = v[0]
                px += palette[k * 3:k * 3 + 3] + bytes((trns[k] if k < len(trns) else 255,))
            elif ctype == 4:
                px += bytes((v[0], v[0], v[0], v[1]))
            else:
                px += v
    return w, h, px


def _scale(w, h, px, size):
    out = bytearray()
    for ty in range(size):
        y0, y1 = ty * h // size, max(ty * h // size + 1, (ty + 1) * h // size)
        for tx in range(size):
            x0, x1 = tx * w // size, max(tx * w // size + 1, (tx + 1) * w // size)
            acc = [0, 0, 0, 0]
            for y in range(y0, y1):
                row = y * w * 4
                for x in range(x0, x1):
                    k = row + x * 4
                    acc[0] += px[k]
                    acc[1] += px[k + 1]
                    acc[2] += px[k + 2]
                    acc[3] += px[k + 3]
            n = (y1 - y0) * (x1 - x0)
            out += bytes(v // n for v in acc)
    return out


def _write_rgba(path, size, px):
    stride = size * 4
    raw = b"".join(b"\x00" + bytes(px[y * stride:(y + 1) * stride]) for y in range(size))
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    with open(path, "wb") as fh:
        fh.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
                 + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def resize(src, dst, size):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if _sips():
        r = subprocess.run(["sips", "-s", "format", "png", "-z", str(size), str(size), src, "--out", dst], capture_output=True)
        if r.returncode == 0 and os.path.exists(dst):
            return
    if not src.endswith(".png"):
        raise RuntimeError("icon must be a PNG file")
    w, h, px = _read_png(src)
    if (w, h) == (size, size):
        shutil.copyfile(src, dst)
        return
    _write_rgba(dst, size, _scale(w, h, px, size))


def source_icon(spec, spec_dir, work):
    rel = spec["app"].get("icon")
    if rel:
        path = os.path.normpath(os.path.join(spec_dir, rel))
        if os.path.isfile(path):
            return path, False
    out = os.path.join(work, "letter.png")
    if _sips():
        pdf = os.path.join(work, "letter.pdf")
        with open(pdf, "wb") as fh:
            fh.write(_pdf(letter_of(spec), brand_rgb(spec)))
        resize(pdf, out, 1024)
    else:
        _solid_png(out, brand_rgb(spec), 1024)
    return out, True


def write_ios(root, target, spec, spec_dir):
    with tempfile.TemporaryDirectory() as work:
        src, placeholder = source_icon(spec, spec_dir, work)
        d = os.path.join(root, target, "Assets.xcassets", "AppIcon.appiconset")
        resize(src, os.path.join(d, "icon.png"), 1024)
    data = {"images": [{"filename": "icon.png", "idiom": "universal", "platform": "ios", "size": "1024x1024"}],
            "info": {"author": "xcode", "version": 1}}
    with open(os.path.join(d, "Contents.json"), "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
        fh.write("\n")
    return {"icon": "placeholder" if placeholder else "custom"}


def write_android(root, spec, spec_dir):
    res = os.path.join(root, "app", "src", "main", "res")
    with tempfile.TemporaryDirectory() as work:
        src, placeholder = source_icon(spec, spec_dir, work)
        for dens, px in ANDROID.items():
            resize(src, os.path.join(res, f"mipmap-{dens}", "ic_launcher_foreground.png"), px)
    os.makedirs(os.path.join(res, "mipmap-anydpi-v26"), exist_ok=True)
    with open(os.path.join(res, "mipmap-anydpi-v26", "ic_launcher.xml"), "w", encoding="utf-8") as fh:
        fh.write('<?xml version="1.0" encoding="utf-8"?>\n<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">\n'
                 '    <background android:drawable="@color/nt_ic_launcher_background" />\n'
                 '    <foreground android:drawable="@mipmap/ic_launcher_foreground" />\n</adaptive-icon>\n')
    rgb = brand_rgb(spec)
    os.makedirs(os.path.join(res, "values"), exist_ok=True)
    with open(os.path.join(res, "values", "nt_icon.xml"), "w", encoding="utf-8") as fh:
        fh.write('<?xml version="1.0" encoding="utf-8"?>\n<resources>\n'
                 f'    <color name="nt_ic_launcher_background">#{rgb[0]:02X}{rgb[1]:02X}{rgb[2]:02X}</color>\n</resources>\n')
    return {"icon": "placeholder" if placeholder else "custom"}
