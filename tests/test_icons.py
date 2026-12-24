"""Fetching missing icons (godex/icons.py) and how they are found again."""
import datetime as dt
import json
import urllib.error

from godex import icons
from godex.sprites import SpriteIndex

PIC = icons.PNG + b"x"
DAY = dt.date(2026, 12, 22)


def form(fid, image, released=True, shiny=True, **kw):
    return {"id": fid, "dex": 114, "image": image, "gmax_image": None, "released": released, "shiny": shiny} | kw


CATALOG = {"forms": [
    form("TANGELA", "pm114"), form("TANGELA_WINTER_2026_01", "pm114.fWINTER_2026_01"),
    form("TANGELA_NOSHINY", "pm114.fNOSHINY", shiny=False), form("TANGELA_LATER", "pm114.fLATER", released=False),
]}


def run(tmp_path, have, day=DAY, catalog=CATALOG):
    asked = []

    def get(url):
        asked.append(url.rsplit("/", 1)[1].removesuffix(".icon.png"))
        if isinstance(have, Exception):
            raise have
        return PIC if asked[-1] in have else None
    result = icons.fetch_missing(catalog, tmp_path / "sprites", "https://x.test/icons/", tmp_path / "tried.json", day, get, 0)
    return asked, result


def test_fetches_only_missing_icons_of_released_forms(tmp_path):
    (tmp_path / "sprites").mkdir()
    for n in ("pm114.icon.png", "pm114.s.icon.png"):
        (tmp_path / "sprites" / n).write_bytes(b"mine")
    asked, result = run(tmp_path, {"pm114.fWINTER_2026_01", "pm114.fWINTER_2026_01.s"})
    assert asked == ["pm114.fWINTER_2026_01", "pm114.fWINTER_2026_01.s", "pm114.fNOSHINY"]
    assert result == {"added": asked[:2], "not_there": 1, "waiting": 0, "error": None}
    assert (tmp_path / "sprites" / "pm114.icon.png").read_bytes() == b"mine"
    idx = SpriteIndex(tmp_path / "sprites")
    idx.refresh()
    assert idx.for_form(CATALOG["forms"][1], "pm114")[:2] == [
        "auto/pm114.fWINTER_2026_01.icon.png", "auto/pm114.fWINTER_2026_01.s.icon.png"]
    assert idx.for_form(CATALOG["forms"][2], "pm114")[0] == "pm114.icon.png"      # falls back to the plain one


def test_your_own_file_wins_over_a_fetched_one_and_new_files_are_noticed(tmp_path):
    f = CATALOG["forms"][0]
    run(tmp_path, {"pm114", "pm114.s"})
    idx = SpriteIndex(tmp_path / "sprites")
    idx.refresh()
    assert idx.for_form(f, "pm114")[0] == "auto/pm114.icon.png"
    (tmp_path / "sprites" / "pm114.icon.png").write_bytes(b"mine")
    idx.refresh()
    assert idx.for_form(f, "pm114")[0] == "pm114.icon.png"


def test_absent_icons_are_asked_for_daily_then_weekly(tmp_path):
    cat = {"forms": [form("A", "pm1.fA", shiny=False)]}
    asked = [d for d in range(40) if run(tmp_path, set(), DAY + dt.timedelta(days=d), cat)[0]]
    assert asked == [*range(14), 20, 27, 34]
    assert run(tmp_path, set(), DAY + dt.timedelta(days=34), cat)[0] == []           # not twice on one day
    assert run(tmp_path, {"pm1.fA"}, DAY + dt.timedelta(days=41), cat)[1]["added"] == ["pm1.fA"]
    assert json.loads((tmp_path / "tried.json").read_text()) == {}


def test_a_source_that_is_down_is_asked_once_and_not_held_against_the_icon(tmp_path):
    for exc in (urllib.error.URLError("down"), urllib.error.HTTPError("u", 403, "no", {}, None)):
        asked, result = run(tmp_path, exc)
        assert len(asked) == 1 and result["error"] and not result["added"]
    assert json.loads((tmp_path / "tried.json").read_text()) == {}
