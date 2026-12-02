"""
Optional: keeps ONE message in a Discord channel showing the latest map picture.
Needs the repo secret DISCORD_WEBHOOK_URL (Settings -> Secrets and variables -> Actions).
The message id is remembered in data/discord_message_id.txt, so the same message is edited
every time instead of posting a new one.
"""
import json, os, sys
import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ID_FILE = os.path.join(ROOT, "data", "discord_message_id.txt")
url = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
if not url:
    print("No DISCORD_WEBHOOK_URL secret - skipping Discord")
    sys.exit(0)

with open(os.path.join(ROOT, "data", "state.json"), encoding="utf-8") as f:
    state = json.load(f)
latest = state.get("history", [{}])[0].get("text", "") if state.get("history") else ""
content = "**Deadlands territory**" + (f"\nLatest: {latest}" if latest else "")
body = {"content": content, "allowed_mentions": {"parse": []},
        "attachments": [{"id": 0, "filename": "map.png"}]}


def send(method, endpoint):
    with open(os.path.join(ROOT, "_site", "map.png"), "rb") as img:
        return requests.request(method, endpoint, timeout=30,
                                data={"payload_json": json.dumps(body)},
                                files={"files[0]": ("map.png", img, "image/png")})


msg_id = open(ID_FILE).read().strip() if os.path.exists(ID_FILE) else ""
if msg_id:
    r = send("PATCH", f"{url}/messages/{msg_id}")
    if r.ok:
        print("Discord message updated")
        sys.exit(0)
    print("Could not edit the old message (", r.status_code, ") - posting a new one")

r = send("POST", url + "?wait=true")
r.raise_for_status()
with open(ID_FILE, "w") as f:
    f.write(str(r.json()["id"]))
print("Discord message posted")
