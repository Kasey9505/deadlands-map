"""
Takes one update from the Arma server (the PAYLOAD environment variable, sent by TRD_WebMap),
saves it, and builds the map web page into _site/.

Payload the server sends (all optional except kind):
  {
    "kind": "map" | "test",
    "time": "2026-12-01 22:25:03",
    "owners": {"RELOG": "Legion", "LUCKY": "", ...},   faction key per area, "" = uncaptured
    "contested": ["VERNON"],                          areas being captured right now
    "attackers": {"VERNON": "NAC"},                   who is attacking each of those
    "sabotaged": ["A1"],                              held areas whose outpost is sabotaged
    "event": "Legion captured RELOG from Raiders"
  }
Run with no PAYLOAD to just rebuild the site from the saved state.
"""
import json, os, sys, shutil
from datetime import datetime, timezone
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = lambda *a: os.path.join(ROOT, *a)

STATE = P("data", "state.json")
HISTORY_MAX = 60
WEB_WIDTH = 1600          # width of the map picture on the page and in Discord
BASE_GREEN = 162.0        # brightness of the uncaptured green stripes


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def hex_rgb(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], dtype=float)


def font(size, bold=True):
    names = ["DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"]
    dirs = ["/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/dejavu", ""]
    for d in dirs:
        for n in names:
            try:
                return ImageFont.truetype(os.path.join(d, n) if d else n, size)
            except OSError:
                pass
    return ImageFont.load_default(size=size)


def update_state(payload):
    state = load_json(STATE, {"owners": {}, "contested": [], "history": [], "updated": "", "last_test": None})
    kind = payload.get("kind", "map")
    when = payload.get("time") or datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    if kind == "test":
        state["last_test"] = {"time": when, "by": payload.get("by", ""), "players": payload.get("players", 0)}
        state["history"].insert(0, {"time": when, "text": "Connection test from the server" + (f" (by {payload['by']})" if payload.get("by") else "")})
    else:
        if isinstance(payload.get("owners"), dict):
            state["owners"] = {k: (v or "") for k, v in payload["owners"].items()}
        state["contested"] = list(payload.get("contested") or [])
        state["attackers"] = dict(payload.get("attackers") or {})
        state["sabotaged"] = list(payload.get("sabotaged") or [])
        if payload.get("event"):
            state["history"].insert(0, {"time": when, "text": payload["event"]})
        state["updated"] = when

    state["history"] = state["history"][:HISTORY_MAX]
    os.makedirs(P("data"), exist_ok=True)
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=1, ensure_ascii=False)
    return state


def render(state, out_path):
    regions = load_json(P("config", "regions.json"), {})["regions"]
    factions = load_json(P("config", "factions.json"), {})
    base = np.array(Image.open(P("assets", "map_base.png")).convert("RGB")).astype(float)
    mask = np.array(Image.open(P("assets", "regions.png")))
    R, G, B = base[..., 0], base[..., 1], base[..., 2]
    stripes = (G > R + 50) & (G > B + 25) & (G > 90)            # the green hatching lines
    shade = np.clip(G / BASE_GREEN, 0.55, 1.25)[..., None]        # keeps the hatching's light and dark

    out = base.copy()
    owners = state.get("owners", {})
    contested = set(state.get("contested", []))
    sabotaged = set(state.get("sabotaged", []))
    for r in regions:
        owner = owners.get(r["id"], "")
        area = (mask == r["index"]) & stripes
        if owner in factions:
            colour = hex_rgb(factions[owner]["color"])
            if r["id"] in sabotaged:
                colour = colour * 0.45            # sabotaged outpost: the area goes dark
            out[area] = np.clip(colour * shade[area], 0, 255)

    img = Image.fromarray(out.astype(np.uint8))
    img = img.resize((WEB_WIDTH, round(img.height * WEB_WIDTH / img.width)), Image.LANCZOS)

    # Areas being captured right now get a bright red-orange outline
    small_mask = Image.fromarray(mask).resize(img.size, Image.NEAREST)
    small = np.array(small_mask)
    for r in regions:
        if r["id"] not in contested:
            continue
        ys, xs = np.where(small == r["index"])
        if len(xs) == 0:
            continue
        x0, y0 = max(xs.min() - 20, 0), max(ys.min() - 20, 0)
        x1, y1 = min(xs.max() + 21, img.width), min(ys.max() + 21, img.height)
        m = Image.fromarray(((small[y0:y1, x0:x1] == r["index"]) * 255).astype(np.uint8))
        solid = m.filter(ImageFilter.MaxFilter(15)).filter(ImageFilter.MinFilter(15))   # fill the letters
        ring = np.array(solid.filter(ImageFilter.MaxFilter(7))).astype(int) - np.array(solid).astype(int)
        ring_img = Image.fromarray(np.clip(ring, 0, 255).astype(np.uint8))
        img.paste(Image.new("RGB", ring_img.size, (255, 72, 32)), (x0, y0), ring_img)

    # Footer: title, time, how many areas each faction holds, last event
    counts = {}
    for owner in owners.values():
        if owner:
            counts[owner] = counts.get(owner, 0) + 1
    total = len(regions)
    free = total - sum(counts.values())
    bar_h = 120
    page = Image.new("RGB", (img.width, img.height + bar_h), (24, 26, 28))
    page.paste(img, (0, 0))
    d = ImageDraw.Draw(page)
    y = img.height + 12
    d.text((18, y), "DEADLANDS TERRITORY", font=font(30), fill=(235, 235, 235))
    d.text((page.width - 18, y + 6), "Updated " + (state.get("updated") or "-"), font=font(20, False), fill=(170, 170, 170), anchor="ra")
    x = 18
    y2 = y + 46
    items = sorted(counts.items(), key=lambda kv: -kv[1]) + [("", free)]
    for key, n in items:
        if key:
            name = factions.get(key, {}).get("name", key)
            col = tuple(int(v) for v in hex_rgb(factions.get(key, {}).get("color", "#888888")))
        else:
            name, col = "Uncaptured", (44, 163, 101)
        d.rectangle([x, y2 + 4, x + 20, y2 + 24], fill=col, outline=(0, 0, 0))
        label = f"{name} {n}"
        d.text((x + 28, y2 + 2), label, font=font(22), fill=(225, 225, 225))
        x += 28 + d.textlength(label, font=font(22)) + 26
    hist = state.get("history", [])
    if hist:
        d.text((18, y2 + 36), "Latest: " + hist[0]["text"], font=font(18, False), fill=(190, 190, 190))
    page.save(out_path, optimize=True)


def build_site(state):
    site = P("_site")
    shutil.rmtree(site, ignore_errors=True)
    os.makedirs(site)
    render(state, os.path.join(site, "map.png"))
    shutil.copy(P("web", "index.html"), os.path.join(site, "index.html"))
    with open(os.path.join(site, "state.json"), "w", encoding="utf-8") as f:
        json.dump({"state": state,
                   "regions": [r["id"] for r in load_json(P("config", "regions.json"), {})["regions"]],
                   "factions": load_json(P("config", "factions.json"), {})}, f, ensure_ascii=False)


if __name__ == "__main__":
    raw = os.environ.get("PAYLOAD", "").strip()
    payload = json.loads(raw) if raw and raw != "null" else {}
    state = update_state(payload) if payload else load_json(STATE, {"owners": {}, "contested": [], "history": []})
    build_site(state)
    print("kind:", payload.get("kind", "(rebuild)"), "| areas held:", sum(1 for v in state.get("owners", {}).values() if v))
