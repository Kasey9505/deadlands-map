"""
Kill card picture: a close-up of the map around a PvP kill, with the killer (green dot),
the victim (red X), a line between them and the distance. Posts the kill card that the
Arma server built, with this picture in it, to the kill feed channel.

Payload (from TRD KillFeed.c):
  {"kind": "kill", "embed": {...Discord embed...}, "k": [x, z] or null, "v": [x, z],
   "kn": "killer name", "vn": "victim name", "dist": 143, "places": [["Elkhart", x, z], ...]}
Run locally:  python tools/killcard.py test   -> writes kill.png with made-up positions
"""
import json, os, sys
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = lambda *a: os.path.join(ROOT, *a)

OUT_SIZE = 900            # picture is OUT_SIZE x OUT_SIZE
MIN_SPAN_M = 600          # smallest area shown (metres across)
INSET = 210               # whole-map thumbnail size
KILLER = (64, 214, 96)
VICTIM = (232, 64, 52)
LINE = (255, 214, 64)


def font(size, bold=True):
    names = ["DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf", "arialbd.ttf" if bold else "arial.ttf"]
    for d in ["", "/usr/share/fonts/truetype/dejavu", "C:/Windows/Fonts"]:
        for n in names:
            try:
                return ImageFont.truetype(os.path.join(d, n) if d else n, size)
            except OSError:
                pass
    return ImageFont.load_default(size=size)


def world_to_px(world, xz):
    # world metres = (pixel - origin) / pixelsPerKm * 1000; z grows upward
    x = world["originX"] + xz[0] / 1000.0 * world["pxPerKmX"]
    y = world["originY"] - xz[1] / 1000.0 * world["pxPerKmY"]
    return x, y


def label(d, xy, text, colour, f):
    # text with a dark outline so it reads on any part of the map
    x, y = xy
    d.text((x, y), text, font=f, fill=colour, stroke_width=4, stroke_fill=(15, 15, 15), anchor="mm")


TERRAIN_M_PER_PX = 2.0     # assets/terrain_hd.jpg: 1 pixel = 2 m, north up, (0,0) = world x 0, z = top


def draw(payload, out_path):
    roads = json.load(open(P("config", "roads.json"), encoding="utf-8"))
    size_m = roads["size_m"]
    base = Image.open(P("assets", "terrain_hd.jpg")).convert("RGB")
    W, H = base.size
    ppm = 1.0 / TERRAIN_M_PER_PX
    to_px = lambda xz: (xz[0] * ppm, (size_m - xz[1]) * ppm)

    v = to_px(payload["v"])
    k = to_px(payload["k"]) if payload.get("k") else None
    pts = [v] + ([k] if k else [])
    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)
    gap = max(abs(k[0] - v[0]), abs(k[1] - v[1])) if k else 0
    span = max(MIN_SPAN_M * ppm, gap * 1.7 + 250 * ppm)
    span = min(span, min(W, H))
    x0 = min(max(cx - span / 2, 0), W - span)
    y0 = min(max(cy - span / 2, 0), H - span)
    zoom = OUT_SIZE / span
    img = base.resize((OUT_SIZE, OUT_SIZE), Image.LANCZOS, box=(x0, y0, x0 + span, y0 + span))
    to_out = lambda p: ((p[0] - x0) * zoom, (p[1] - y0) * zoom)
    w_out = lambda xz: to_out(to_px(xz))
    d = ImageDraw.Draw(img, "RGBA")
    fn = font(26)
    fs = font(18)
    fg = font(15)
    span_m = span / ppm

    # 100 m grid (labels match the "grid 045-123" numbers on the card)
    step = 100 if span_m <= 1600 else 500
    left_m, top_m = x0 / ppm, size_m - y0 / ppm
    gx = int(left_m // step + 1) * step
    while gx < left_m + span_m:
        x = w_out((gx, 0))[0]
        d.line([(x, 0), (x, OUT_SIZE)], fill=(0, 0, 0, 55), width=1)
        d.text((x + 3, 3), "%03d" % (gx // 100), font=fg, fill=(255, 255, 255, 200), stroke_width=2, stroke_fill=(0, 0, 0, 160))
        gx += step
    gz = int((top_m - span_m) // step + 1) * step
    while gz < top_m:
        y = w_out((0, gz))[1]
        d.line([(0, y), (OUT_SIZE, y)], fill=(0, 0, 0, 55), width=1)
        d.text((3, y - 18), "%03d" % (gz // 100), font=fg, fill=(255, 255, 255, 200), stroke_width=2, stroke_fill=(0, 0, 0, 160))
        gz += step

    # roads
    for r in roads["roads"]:
        line = [w_out(p) for p in r["pts"]]
        xs = [p[0] for p in line]
        ys = [p[1] for p in line]
        if max(xs) < -50 or min(xs) > OUT_SIZE + 50 or max(ys) < -50 or min(ys) > OUT_SIZE + 50:
            continue
        width = max(2, int(r["w"] * zoom * 2.2))
        d.line(line, fill=(60, 52, 40, 255), width=width + 3, joint="curve")
        d.line(line, fill=(226, 214, 186, 255) if r["w"] >= 2 else (200, 184, 150, 255), width=width, joint="curve")

    # place names the server sent (nearest map names)
    for name, px, pz in payload.get("places", []):
        p = w_out((px, pz))
        if -40 < p[0] < OUT_SIZE + 40 and -20 < p[1] < OUT_SIZE + 20:
            label(d, p, name.upper(), (250, 246, 230), font(20))

    vo = to_out(v)
    ko = to_out(k) if k else None
    if ko:
        d.line([ko, vo], fill=(15, 15, 15), width=9)
        d.line([ko, vo], fill=LINE, width=4)
        mx, my = (ko[0] + vo[0]) / 2, (ko[1] + vo[1]) / 2
        if payload.get("dist", -1) >= 0:
            # beside the line, not on it
            lx, ly = vo[0] - ko[0], vo[1] - ko[1]
            ln = max((lx * lx + ly * ly) ** 0.5, 1)
            nx, ny = -ly / ln, lx / ln
            if ny > 0:
                nx, ny = -nx, -ny
            label(d, (mx + nx * 30, my + ny * 30), f"{payload['dist']} m", LINE, fn)

    # victim: red X
    r_ = 13
    for a, b in [((-r_, -r_), (r_, r_)), ((-r_, r_), (r_, -r_))]:
        d.line([(vo[0] + a[0], vo[1] + a[1]), (vo[0] + b[0], vo[1] + b[1])], fill=(15, 15, 15), width=10)
        d.line([(vo[0] + a[0], vo[1] + a[1]), (vo[0] + b[0], vo[1] + b[1])], fill=VICTIM, width=5)
    # killer: green dot
    if ko:
        d.ellipse([ko[0] - 12, ko[1] - 12, ko[0] + 12, ko[1] + 12], fill=KILLER, outline=(15, 15, 15), width=4)

    # names on the far side from the other player so they don't overlap
    def name_pos(p, other):
        if other is None:
            return p[0], p[1] - 34
        return p[0], p[1] + (34 if p[1] - other[1] >= 0 else -34)
    label(d, name_pos(vo, ko), payload.get("vn", "victim"), VICTIM, fn)
    if ko:
        label(d, name_pos(ko, vo), payload.get("kn", "killer"), KILLER, fn)

    # scale bar (bottom left)
    bar_m = 100 if span_m < 1200 else 250 if span_m < 2500 else 500
    bar_px = bar_m * ppm * zoom
    bx, by = 24, OUT_SIZE - 30
    d.rectangle([bx - 8, by - 34, bx + bar_px + 8, by + 12], fill=(15, 15, 15, 220))
    d.line([(bx, by), (bx + bar_px, by)], fill=(240, 240, 240), width=5)
    d.text((bx, by - 30), f"{bar_m} m", font=fs, fill=(240, 240, 240))

    # whole map (territory picture) top right, with the close-up area marked
    try:
        cfg = json.load(open(P("config", "regions.json"), encoding="utf-8"))["world"]
        terr = Image.open(P("assets", "map_base.png")).convert("RGB")
        tw = INSET / terr.width
        thumb = terr.resize((INSET, round(terr.height * tw)), Image.LANCZOS)
        td = ImageDraw.Draw(thumb)
        def t_px(xz):
            return ((cfg["originX"] + xz[0] / 1000.0 * cfg["pxPerKmX"]) * tw,
                    (cfg["originY"] - xz[1] / 1000.0 * cfg["pxPerKmY"]) * tw)
        a = t_px((left_m, top_m))
        b = t_px((left_m + span_m, top_m - span_m))
        td.rectangle([a[0] - 2, a[1] - 2, b[0] + 2, b[1] + 2], outline=(255, 214, 64), width=3)
        tx = OUT_SIZE - INSET - 14
        d.rectangle([tx - 4, 10, tx + INSET + 4, 14 + thumb.height + 4], fill=(15, 15, 15))
        img.paste(thumb, (tx, 14))
    except (OSError, KeyError) as e:
        print("No territory thumbnail:", e)

    img.save(out_path, optimize=False)
    return out_path


def post(payload, path):
    import requests
    url = os.environ.get("KILLFEED_WEBHOOK_URL", "").strip()
    if not url:
        print("No KILLFEED_WEBHOOK_URL secret - picture made but not posted")
        return
    embed = payload.get("embed") or {}
    embed.setdefault("image", {"url": "attachment://kill.png"})
    body = {"embeds": [embed], "allowed_mentions": {"parse": []},
            "attachments": [{"id": 0, "filename": "kill.png"}]}
    with open(path, "rb") as f:
        r = requests.post(url, timeout=30, data={"payload_json": json.dumps(body)},
                          files={"files[0]": ("kill.png", f, "image/png")})
    print("Discord:", r.status_code, r.text[:300])
    r.raise_for_status()


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "test":
        demo = {"kind": "kill", "k": [4800, 3900], "v": [4920, 4010], "kn": "Kasey", "vn": "Bob", "dist": 163,
                "places": [["Test Town", 4870, 3960]]}
        print("wrote", draw(demo, "kill.png"))
        sys.exit(0)
    raw = os.environ.get("PAYLOAD", "").strip()
    payload = json.loads(raw) if raw and raw != "null" else {}
    if payload.get("kind") != "kill" or not payload.get("v"):
        print("Not a kill payload - nothing to do")
        sys.exit(0)
    post(payload, draw(payload, "kill.png"))
