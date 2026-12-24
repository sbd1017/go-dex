"""Fetch the icons a released form is still missing, for your own copy of the site. Off unless DEX_ICON_SOURCE is set.

The images are © Nintendo / Creatures / GAME FREAK / Niantic and are not part of this project. Run by
`godex.cli catalog-update` after the catalog itself: new costumes and Megas are announced before their icons are
published anywhere, so each run asks again for what is missing. Files go in <sprites>/auto/ and never replace one you
put in the sprites folder yourself.
"""
import datetime as dt
import json
import os
import pathlib
import time
import urllib.error
import urllib.parse
import urllib.request

from .sprites import AUTO, SpriteIndex

PNG = b"\x89PNG\r\n\x1a\n"
MAX_BYTES = 4 * 1024 * 1024
MAX_PER_RUN = 300
EAGER_DAYS = 14      # a new icon is asked for daily this long, then once every RETRY_DAYS
RETRY_DAYS = 7


def missing(catalog: dict, sprites_dir: pathlib.Path) -> list[str]:
    """GO icon names (pm25.fVS_2019, pm25.fVS_2019.s) of released forms without a picture of their own."""
    idx = SpriteIndex(sprites_dir)
    idx.refresh()
    names = []
    for f in catalog["forms"]:
        if not f.get("released"):
            continue
        for image, custom in ((f.get("image"), f["id"]), (f.get("gmax_image"), f"{f['id']}.gmax")):
            for suffix in ("", ".s") if f.get("shiny") else ("",):
                if image and not idx.find(f"custom/{custom}{suffix}", f"{image}{suffix}.icon", f"{AUTO}/{image}{suffix}.icon"):
                    names.append(image + suffix)
    return list(dict.fromkeys(names))


def due(names: list[str], tried: dict, today: dt.date) -> list[str]:
    """Leave out icons the source has not had for a while and was asked about recently."""
    def is_due(name):
        if name not in tried:
            return True
        first, last = (dt.date.fromisoformat(d) for d in tried[name])
        return (today - last).days >= (1 if (today - first).days < EAGER_DAYS else RETRY_DAYS)
    return [n for n in names if is_due(n)]


def download(url: str) -> bytes | None:
    """The PNG, or None if the source does not have it. Other failures raise."""
    req = urllib.request.Request(url, headers={"User-Agent": "godex-sprite-fetch"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            data = r.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise
    return data if data.startswith(PNG) and len(data) <= MAX_BYTES else None


def fetch_missing(catalog: dict, sprites_dir: pathlib.Path, source: str, state: pathlib.Path,
                  today: dt.date | None = None, get=download, pause: float = 0.1) -> dict:
    """Returns {"added": [...], "not_there": n, "waiting": n, "error": text or None}."""
    today = today or dt.date.today()
    dest = sprites_dir / AUTO
    dest.mkdir(parents=True, exist_ok=True)
    try:
        tried = json.loads(state.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        tried = {}
    names = missing(catalog, sprites_dir)
    tried = {n: d for n, d in tried.items() if n in names}
    todo = due(names, tried, today)[:MAX_PER_RUN]
    added, not_there, error = [], 0, None
    for name in todo:
        try:
            data = get(source.rstrip("/") + "/" + urllib.parse.quote(f"{name}.icon.png"))
        except (OSError, TimeoutError) as exc:      # down, or refusing: stop asking until the next run
            error = f"{name}: {type(exc).__name__}: {exc}"
            break
        if data is None:
            not_there += 1
            tried[name] = [tried.get(name, [today.isoformat()])[0], today.isoformat()]
        else:
            tmp = dest / f"{name}.part"
            tmp.write_bytes(data)
            tmp.chmod(0o644)
            os.replace(tmp, dest / f"{name}.icon.png")
            tried.pop(name, None)
            added.append(name)
        time.sleep(pause)
    tmp = state.with_suffix(".tmp")
    tmp.write_text(json.dumps(tried, indent=0), encoding="utf-8")
    os.replace(tmp, state)
    return {"added": added, "not_there": not_there, "waiting": len(names) - len(added) - not_there, "error": error}
