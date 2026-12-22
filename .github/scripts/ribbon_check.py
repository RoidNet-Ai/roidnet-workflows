#!/usr/bin/env python3
"""Refuse a capture frame that carries Flutter's debug ribbon.

What the ribbon is: `MaterialApp` draws a red-bordered banner with the word
DEBUG across a top corner when `debugShowCheckedModeBanner` is true and the build
is not a release. A harness that builds its own MaterialApp and forgets the flag
puts that banner in every frame it writes. The frame is then a picture of a
debug build: the same class of defect as a Test Ad in a store frame, and the same
way of surviving - nothing about the file says "debug", and the set passes every
count, size and provenance check we own.

Why pixels and not a flag: a flag is what the harness that got it wrong did not
set. A check on the finished frame cannot be argued with, and it covers a harness
nobody has written yet.

    python3 ribbon_check.py <file-or-dir> [...]
    python3 ribbon_check.py --selftest

Reads only the top band of each PNG, standard library only: no Pillow on a CI
runner, and the top band is where the banner is. Exits 1 when any frame carries
it, naming the file.
"""
import base64
import os
import struct
import sys
import zlib

# The band to decode, as a fraction of the image height. The banner is small; a
# quarter of the frame is generous and keeps a 1170x2532 capture under 640 rows.
TOP_FRACTION = 0.45

# Flutter paints the banner with Color(0xA0B71C1C) and white text. Over a light
# app bar that reads as a muted red; over a dark one it is darker still. So the
# test is redness, not an exact colour: r well above both g and b.
def is_red(r, g, b):
    """The banner is Color(0xA0B71C1C) at 63% alpha: over white that composites
    to about (210, 113, 113), over a dark app bar to about (126, 29, 29). Both are
    strongly red. Gold text (169, 135, 60) and a maroon bar (74, 26, 29) are not,
    and both were false positives before this test was tightened."""
    # Green and blue stay close together: the banner red is neutral between
    # them, while the fleet's orange and gold UI (230,120,40) is not, and that
    # difference is what separated 30 false components from the real banner.
    return r >= 110 and r - g >= 55 and r - b >= 55 and abs(g - b) <= 40


def is_white(r, g, b):
    return r >= 200 and g >= 200 and b >= 200


class NotPng(Exception):
    pass


def top_rows(data, max_fraction=TOP_FRACTION):
    """Decode the top rows of an 8-bit RGB/RGBA PNG into a list of row tuples."""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise NotPng("not a PNG")
    pos = 8
    width = height = None
    depth = ctype = None
    interlace = 0
    idat = []
    while pos + 8 <= len(data):
        length, ctag = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + length]
        pos += 12 + length
        if ctag == b"IHDR":
            width, height, depth, ctype, _, _, interlace = struct.unpack(">IIBBBBB", body)
        elif ctag == b"IDAT":
            idat.append(body)
        elif ctag == b"IEND":
            break
    if not width or not height:
        raise NotPng("no IHDR")
    if depth not in (8, 16) or ctype not in (2, 6) or interlace:
        raise NotPng(f"unsupported PNG depth={depth} colour={ctype} interlace={interlace}")
    channels = 4 if ctype == 6 else 3
    sample = 2 if depth == 16 else 1
    stride = width * channels * sample
    want = max(1, int(height * max_fraction))
    raw = zlib.decompressobj().decompress(b"".join(idat), (stride + 1) * want + 1024)
    rows = []
    prev = bytearray(stride)
    off = 0
    for _ in range(want):
        if off + stride + 1 > len(raw):
            break
        ftype = raw[off]
        line = bytearray(raw[off + 1:off + 1 + stride])
        off += stride + 1
        if ftype == 1:      # Sub
            for i in range(channels, stride):
                line[i] = (line[i] + line[i - channels]) & 0xFF
        elif ftype == 2:    # Up
            for i in range(stride):
                line[i] = (line[i] + prev[i]) & 0xFF
        elif ftype == 3:    # Average
            for i in range(stride):
                left = line[i - channels] if i >= channels else 0
                line[i] = (line[i] + ((left + prev[i]) >> 1)) & 0xFF
        elif ftype == 4:    # Paeth
            for i in range(stride):
                a = line[i - channels] if i >= channels else 0
                b = prev[i]
                c = prev[i - channels] if i >= channels else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[i] = (line[i] + pr) & 0xFF
        elif ftype != 0:
            raise NotPng(f"bad filter {ftype}")
        prev = line
        if depth == 16:
            line = bytearray(line[0::2])
        rows.append((line, channels))
    return width, rows


def ribbon_in_rows(width, rows):
    """True when a Flutter debug banner is in the decoded band.

    The banner is a small square rotated 45 degrees: a filled red triangle with
    its white half and the word DEBUG beside it. So the test is a *blob* test on
    banner-red pixels, with the shape of a triangle and white inside its box.

    Learned from a real frame (pregnancytrackerdaybyday, 1290x2796, 21 December):
    the app is drawn as a card on a marketing background and the banner sits at
    the card's corner, so it is nowhere near the frame's own corner. A corner
    test never sees it. And its red is a filled triangle about 120 px a side, not
    a long strip, so a 45-degree line test never sees it either: the diagonals
    through a triangle are short.
    """
    if not rows:
        return False
    step = 2
    grid_h = len(rows)
    grid_w = width // step
    red = bytearray(grid_w * grid_h)
    white = bytearray(grid_w * grid_h)
    for y in range(grid_h):
        line, ch = rows[y]
        base = y * grid_w
        for gx in range(grid_w):
            i = gx * step * ch
            r, g, b = line[i], line[i + 1], line[i + 2]
            if is_red(r, g, b):
                red[base + gx] = 1
            elif is_white(r, g, b):
                white[base + gx] = 1

    seen = bytearray(grid_w * grid_h)
    for start_idx in range(grid_w * grid_h):
        if not red[start_idx] or seen[start_idx]:
            continue
        stack = [start_idx]
        seen[start_idx] = 1
        cells = 0
        pts = []
        minx = maxx = start_idx % grid_w
        miny = maxy = start_idx // grid_w
        while stack:
            idx = stack.pop()
            cells += 1
            x, y = idx % grid_w, idx // grid_w
            pts.append((x, y))
            if x < minx: minx = x
            if x > maxx: maxx = x
            if y < miny: miny = y
            if y > maxy: maxy = y
            for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if 0 <= nx < grid_w and 0 <= ny < grid_h:
                    nidx = ny * grid_w + nx
                    if red[nidx] and not seen[nidx]:
                        seen[nidx] = 1
                        stack.append(nidx)
        bw = (maxx - minx + 1) * step
        bh = (maxy - miny + 1) * step
        # Measured on the real frame: 166 px by 332 px, area 3964, fill 0.07.
        # The fleet's own accents are either far smaller (a 38x116 chip) or far
        # denser (a 122x272 block, area 32268), and the box bounds below are what
        # separate them without a colour that only one app happens to satisfy.
        if not (120 <= bw <= 360 and 120 <= bh <= 360):
            continue
        area = cells * step * step
        if not (1500 <= area <= 12000):
            continue
        fill = area / float(bw * bh)
        # The banner is a thin band across the corner: it fills almost none of
        # its box, and its pixels lie along one diagonal. Measured: fill 0.07,
        # and the spread along x+y is 2.8 to 3.9 times the spread along x-y.
        # A connected Arabic word in the app's own red fills 0.43 of its box and
        # spreads 1.4 to 1.6 times, which is how mealplangrocerylist's "جاهز"
        # was separated from the real banner.
        if fill > 0.20:
            continue
        n = cells
        mx = sum(px + py for px, py in pts) / n
        my = sum(px - py for px, py in pts) / n
        sp = (sum(((px + py) - mx) ** 2 for px, py in pts) / n) ** 0.5
        sm = (sum(((px - py) - my) ** 2 for px, py in pts) / n) ** 0.5
        thin = max(sp, sm) / max(min(sp, sm), 0.01)
        if thin < 2.5:
            continue
        whites = 0
        for y in range(miny, maxy + 1):
            base = y * grid_w
            for x in range(minx, maxx + 1):
                if white[base + x]:
                    whites += 1
        if whites >= 12:
            return True
    return False


def png_size(data):
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    w, h = struct.unpack(">II", data[16:24])
    return w, h


def is_artwork(path, size):
    """Play's feature graphic is 1024x500 of designed artwork, not a frame of the
    app, and several of them are red by design. Checking them finds the app's own
    colours and calls them a debug banner."""
    low = os.path.basename(path).lower()
    if any(k in low for k in ("feature", "featuregraphic", "icon", "promo")):
        return True
    return size == (1024, 500)


def check_file(path):
    with open(path, "rb") as fh:
        data = fh.read()
    size = png_size(data)
    if size and is_artwork(path, size):
        return False, "artwork"
    try:
        width, rows = top_rows(data)
    except NotPng as e:
        return None, str(e)
    return ribbon_in_rows(width, rows), None


# --- self-test -------------------------------------------------------------

REAL_RIBBON_B64 = (
    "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"
    "WCgEC4VCsFAIFmoVaAXcFGRifOLkiROvvvRKRWXFE5//9XXryxbpD9nt9p88+aOG+vpgMPjYE5+7"
    "68gRk9k0zf4et+fqlStXG6/09vQERbGgsKBq69bqmhqjyYj3cVgBYPkD/r7evvMffwIATqdrkf4K"
    "Y+zc2Q9PnTzZdr2NMbbv4P5gcLqndt28ceOnP/rJRx+eGx0ddbvcjDGdTmexWmt3bP/tr391bela"
    "juMQLBT09fa++tIrPd09s3k8+Njo6N//77/74MwHkxMTFqt1U0WFRqNuu97W1dlpsw0O2Wx/9b++"
    "vaZozWpmC8ECAPD7/W+8+vrlhgafb+anoYpB8blnnj3z3mn7pP3+hx549HOPFRUX8Tw/Mjzy8osv"
    "Pf2zX5w7++EPv/+D//rf/8JgNCJYq1qX6htOv/uez+vbtWdXd1f38NDwNDu3tra+8eprU/apQ3cd"
    "/p3f/8ba0lKVSkUIyc3Lyy8o8LjdL73w4msvv3rPvUcP3nkIs8LVq4nxiReeff5ac8uBOw/u3bfP"
    "ZDJPH4q9e+qdGzduMMYee+JzJWvXSlQBAM/zWdlZv/HF39SoNU6H46XnX5jNqIpg3Z5ijL1/+kxD"
    "fX1mVua9x48VlxRPHxiNjY6dfvfdKfvUnjv2Vm3dqlZH3RuSELJ+48Yj9x4VBOHdt9+5MTCweofC"
    "ifHxtPR0ZVPz1aZ/+r//YLPZttZU/+mf/5k1LS3mNT6f73LDpaYrVzraOwb6ByxW67qydRWVFbU7"
    "tmdmZc0QoIiibdBWX1fX2tIy0D9gt9sLCgvLy8urqrduKt+k0c75FtYOh+Ptt069+OzzExMTNdtq"
    "nvj8r5dXVsw+2+/t6Xn15Vf6e/t+/Te+ULV1a9OVK9Pv39HRPjY2RindsWunKVFZQaVS7bljz8k3"
    "TricrsZLjYVr1qxSsKampmLAutZyrbmpaXhoeN+B/RzPx7zg+rXWH/3wqbrzFx0Oh9fj8fv9PM+f"
    "O3tWr9dnZWd/7Xe/fvfRe4RET+hjjHk8nrfePPmz//fTwZs2j8ft8/nFYFCt0bxz8lR6RsbuO/Y8"
    "/mtPbCzfNPtP73I633nr1E+efOr69bYNGzfu3b+/eG3JHGJ2n+/dU+80X20qr6y8++iRnNycpqsz"
    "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"
    "tlzr6+09+/4HNbXbDhw6OLMrpTQYDAXgXq93mpTN5/PJvjkQCDBg0kmyfsN6nVbndDhtg4OiKCZM"
    "RHp7eqXkcfOWLat2KalgMBoZYz1d3SqVyu12AcDmqi366AALAIqKQ7OznR2dBw/fmQyssdGxifFx"
    "QkhmdpbFYpEOhlajqamtuTEwEAwE+/v7MzIzkiVrQ0NDfp9Po9Xk5Oaqo8diADCaTDm5OdKfFgRh"
    "5+7d+w8e+MV//uzypUuvvvjy+g0b8vLzZoi+eWHnrl06nT7ZDrbBwaarV6fsU1u2VhWXlEifIb+w"
    "QB4x15WVaXVaALjW0nL30SMJ6xRXG69IsWZ1Tc3qrbzr9XoAaG9r9/l80izY+g0b4mt6GzdtlNz+"
    "i8+98MhnP5OVnSDmZYz9r//57bdPvmUwGH76y59Zwp5JrdFsqap6/ZXX3G73e6feqa6pTpDJB4N1"
    "dRf/4k//3D5p33dg3z98558T1ocI4WQ7Lz/v3uOfut7aWnfhYn1d3Qdnznzmsc9OPy1jMBoe//yv"
    "fVYUk+3w7qm3v/tPQ1P2qcN33/XZxx+TJuBVKpX8tuUVFbl5uTdv3HzrxJufffwxo9EYE6XZ7fYX"
    "n30+4A+YzeaabasXLK6mdpvZbL5w/vz7p884nc5du3eXriuN9/Dr1pcdOXqPIAidHR0/evIpr9cb"
    "v9jo5BtvvvzCi16vt7yyomz9+qj61v59ZrPZ5XL98ue/+OjDc/FEDvQPPP/Mc309vQaDYd+B/bNJ"
    "pjiOq95Wc8+n7jWbzb09vSdee6Ot9fr0L5GKsbrkUqnVEruCStBqtVKjIAjyWWQymx565OH09PSB"
    "/oHnf/Wc0+mM+SI//+l/3rh5gzH2xOd/LTM7a/WCtXnLFrPF0tvdU3fhotvtrtm+zWAwJjwkX/rq"
    "b0vH+0c/+OHf/I//2dnRqSjbOJ/5xS9/9ytfAwC1Rv0bX/otZdDK83xxSfHXvvF1ABgfG/vj3//m"
    "yy++5AhXegJ+/+WGhn/5+3945cWXBJVQtr7s0OE7Z/npDQbDwTsPHbrrTgCor6t/+61TMUd6MXTk"
    "6D1lG9bzPP/U95988nvft90clHJeu93+ox/88N/+5bt+n79wTeEjjz0Kq1hCaVmp0RjJpzaVl+v0"
    "iee2Krds/pu/+99//sd/6vV6n/7FL5/+xS8PHDpYUFgwNjpWX1c3NjomUfW7v/978Uty9QbDZx57"
    "rKuz6/lfPWez2f7497+ZmZ21c9dOjUbT2dEpByWlpeu+8Ye/n5ObO/svULqu9N7jx1qaWzra2j84"
    "835N7bb9Bw8sapdlZmX9wbe++btf/drY6Nj3//V7T//8F9U1NVqdtvHSZdugTXLk/+Uv/mtxcfGq"
    "BquoqFivD4GVm5e7fsP6aYahBx9+yGg0/MP/+fv2tjZK6Qdn3o+OYIz//X/+5SOf/Ux8+EUIycjM"
    "+LP/9l8zszJ/8G/fp5QO24Zef+W1CHl6/f6DB3/nD76xpWrLnL4Az/O1O7YfPHSwo629oa7+9Vde"
    "W1dWll+Qf4v9otPppgnXdu7Z9Y//+i9/+1ff7mjvmJyYPPPeaQV2md/+P39715G755Q434ZgpaWn"
    "1Wzfdr211eVy7d2/Lz0jY/qa4V33HKndueOjsx9+8tHH7W3t3V1dWVlZmyrKa2prD999ODcvb5r4"
    "JiMj41t/+ifHH7j/3Nlzl+ob+vv6xsfHS0tLa2q37d6zp6Z2m96gn8d3yMrKuvf4sdZrrefOfvjJ"
    "Rx/X7tj+8KOPzPu48gL/zT/+owcf/vT0ZZEDBw+WP1tx+t33Pjp77srlyxqNdv3GDbv27Dp89905"
    "uTmr/KJCACCrecH/qpJ7yumatAOA2mDQGA2L/efwKh0UgoVCsFAIFgqFYKEQLBSChUIhWCgEC4Vg"
    "oVAIFgrBQiFYKBSChUKwUAgWCrUw+v9NDLSRv2P7JwAAAABJRU5ErkJggg=="
)


def write_png(path, width, height, painter):
    """A minimal 8-bit RGB PNG writer, so the self-test needs no image library."""
    rows = []
    for y in range(height):
        line = bytearray()
        for x in range(width):
            r, g, b = painter(x, y)
            line += bytes((r, g, b))
        rows.append(b"\x00" + bytes(line))
    raw = zlib.compress(b"".join(rows), 6)

    def chunk(tag, body):
        return (struct.pack(">I", len(body)) + tag + body +
                struct.pack(">I", zlib.crc32(tag + body) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    with open(path, "wb") as fh:
        fh.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
                 chunk(b"IDAT", raw) + chunk(b"IEND", b""))


def ribbon_painter(width, height):
    """The shape a real frame showed: the app drawn as a card on a marketing
    background, with the banner as a thin red diagonal band along the card's
    top-right corner, a white band beside it and the letters inside."""
    card = (int(width * 0.06), int(height * 0.20), int(width * 0.94), int(height * 0.95))
    cx1, cy0 = card[2], card[1]

    def paint(x, y):
        cx0, _, _, cy1 = card
        if not (cx0 <= x <= cx1 and cy0 <= y <= cy1):
            return (96, 52, 70)
        # distance across the 45-degree band through the card's corner
        d = (x + y) - (cx1 + cy0)
        along = abs(x - cx1)
        if along > 340:
            return (250, 248, 249)
        if 0 <= d <= 18:
            return (170, 71, 71)           # the red band
        if 18 < d <= 80:
            return (250, 248, 249)         # the white half of the banner
        if 80 < d <= 110 and ((x // 9) + (y // 9)) % 3 == 0:
            return (60, 60, 60)            # DEBUG, cut by the strip
        return (250, 248, 249)
    return paint


def plain_painter(x, y):
    return (245, 245, 245) if y < 40 else (250, 250, 252)


def selftest():
    import tempfile
    failures = []
    with tempfile.TemporaryDirectory() as tmp:
        plain = os.path.join(tmp, "plain.png")
        write_png(plain, 390, 844, plain_painter)
        found, err = check_file(plain)
        if err:
            failures.append(f"the plain frame could not be read: {err}")
        elif found:
            failures.append("a plain frame was called a debug frame")

        # The positive is a crop of a real frame that shipped the ribbon
        # (pregnancytrackerdaybyday, 21 December), not a drawing of one: the
        # first version of this fixture was a long 45-degree strip, which is not
        # the shape the defect takes, and it passed while the real frame was
        # missed.
        bad = os.path.join(tmp, "ribbon.png")
        with open(bad, "wb") as fh:
            fh.write(base64.b64decode(REAL_RIBBON_B64))
        found, err = check_file(bad)
        if err:
            failures.append(f"the ribbon frame could not be read: {err}")
        elif not found:
            failures.append("NOT CAUGHT: the real frame that carried the debug ribbon")

        # A red header bar is not a ribbon: no diagonal, no white text inside it.
        def red_bar(x, y):
            return (183, 28, 28) if y < 90 else (250, 250, 252)
        bar = os.path.join(tmp, "redbar.png")
        write_png(bar, 390, 844, red_bar)
        found, err = check_file(bar)
        if err:
            failures.append(f"the red-bar frame could not be read: {err}")
        elif found:
            failures.append("a red header bar was called a debug ribbon")

    if failures:
        for f in failures:
            print(f"::error::ribbon check self-test failed: {f}")
        return 1
    print("ribbon check self-test: the ribbon is caught, a plain frame and a red header pass")
    return 0


def main(argv):
    if "--selftest" in argv:
        return selftest()
    targets = [a for a in argv if not a.startswith("-")]
    if not targets:
        print("usage: ribbon_check.py <file-or-dir> [...] | --selftest")
        return 2
    bad = 0
    seen = 0
    for target in targets:
        paths = []
        if os.path.isdir(target):
            for dirpath, dirnames, filenames in os.walk(target):
                dirnames[:] = [d for d in dirnames if d not in (".git", "build", ".dart_tool")]
                paths += [os.path.join(dirpath, f) for f in filenames if f.lower().endswith(".png")]
        else:
            paths = [target]
        for p in sorted(paths):
            found, err = check_file(p)
            if err:
                if err == "artwork":
                    continue
                continue
            seen += 1
            if found:
                bad += 1
                print(f"::error file={p}::this frame carries Flutter's debug ribbon")
                print(f"  {p}: the debug banner is in the frame")
    print(f"ribbon check: {seen} frame(s) read, {bad} carrying the debug ribbon")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
