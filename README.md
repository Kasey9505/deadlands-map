# Deadlands territory map

The Arma Reforger server (KaseysEcon mod) sends land-conquest updates here. A GitHub Action
colours the captured areas on the map, publishes the map web page, and can keep a map message
up to date in Discord.

```
Arma server ──(maptest / captures)──> GitHub Action ──> web page (GitHub Pages)
                                                     └─> Discord map message (optional)
```

## 1. Make the repo
1. On GitHub: **New repository** → name it e.g. `deadlands-map` → **Public** → Create.
2. Upload everything in this folder, including the hidden `.github` folder: on the empty repo
   page click **uploading an existing file** and drag the folder's contents in.
   (If `.github` doesn't come along: **Add file → Create new file**, type
   `.github/workflows/trd-map.yml` as the name and paste that file's contents.)
3. **Settings → Pages → Build and deployment → Source: GitHub Actions.**
4. **Actions** tab → *TRD map update* → **Run workflow**. When it finishes, the page is live at
   `https://YourGitHubName.github.io/deadlands-map/`.

## 2. Make a token for the game server
1. GitHub → your picture (top right) → **Settings** → **Developer settings** →
   **Personal access tokens** → **Fine-grained tokens** → **Generate new token**.
2. Name: `deadlands-server`. Expiration: your choice (make a new one when it runs out).
3. **Repository access** → **Only select repositories** → `deadlands-map`.
4. **Repository permissions** → **Contents** → **Read and write**.
5. Generate and copy the token (starts with `github_pat_`). Keep it secret.

## 3. Put it on the server
After the server has started once with the new KaseysEcon, there is a file in the server's
profile folder: `TRD/webmap.json`. Fill it in and restart:

```json
{
  "enabled": 1,
  "repo": "YourGitHubName/deadlands-map",
  "token": "github_pat_..."
}
```

Never put the token in the mod or in this repo.

## 4. Test
In game, as admin, run the admin command `maptest`.
- In chat a few seconds later: **"Map test: GitHub accepted it."**
- **Actions** tab: a *TRD map update* run starts. When it's done, the web page's *Latest* list
  shows "Connection test from the server".

If it says refused: the repo in webmap.json must be exactly `Owner/name`, and the token needs
**Contents: Read and write** on that repo.

## 5. Discord (optional)
Repo **Settings → Secrets and variables → Actions → New repository secret**:
name `DISCORD_WEBHOOK_URL`, value = a webhook link for the channel the map should live in.
The Action posts the map once, then edits that same message on every update.

## Changing things
- **Faction names and colours:** `config/factions.json` (keys are the in-game faction keys).
- **The map picture:** replace `assets/map_base.png`. If the area outlines change,
  `assets/regions.png` (which pixels belong to which area) has to be rebuilt too.
- **Areas:** `config/regions.json` (which area is which on the picture). The game server puts
  up each area's flag pole by itself; admins move one with `setpoint <area>` in game.

## What the map shows
- Areas in a faction's colour = held by that faction. Green stripes = unclaimed.
- Red-orange outline = a conquest is going on there right now.
- An area in a dark version of its colour = its outpost has been sabotaged (the holders have to
  reclaim it at the flag pole).
