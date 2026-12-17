"""Fill a database with a made-up but believable collection: a level 72 trainer who plays most events.

Used for local development (scripts/dev.sh --seed), screenshots and public demos. It refuses to run unless
DEX_DATA_DIR ends in var-dev or var-demo, or DEX_DEMO=1 is set, so it can never touch a real collection.
The same seed always gives the same collection.
"""
import contextlib
import datetime as dt
import os
import pathlib
import random
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from godex import config, services  # noqa: E402
from godex.db import Database  # noqa: E402
from godex.rallies import Rallies  # noqa: E402

cfg = config.load()
if not (str(cfg.data_dir).rstrip("/").endswith(("var-dev", "var-demo")) or os.environ.get("DEX_DEMO") == "1"):
    sys.exit("demo data only goes into var-dev or var-demo (or set DEX_DEMO=1)")
db = Database(cfg.db_path)
rnd = random.Random(72)
chance = rnd.random

# In-person events this trainer went to (location backgrounds), if the catalog has them.
ATTENDED = ["LC_2023_LONDON_GOFEST_001", "LC_2024_MADRID_GOFEST_001", "LC_2024_MILAN_CITYSAFARI_001",
            "LC_2026_COPENHAGEN_GOFEST_001"]


def registered_rate(kind, cls, dex, shiny, align, max_):
    """How likely this trainer has registered a variant."""
    newest = dex >= 906                                   # Paldea: still catching up
    if max_ == "gigantamax":
        return 0.18 if shiny else 0.82
    if kind == "mega":
        return 0.45 if shiny else 0.95
    if kind == "event":
        return 0.05 if shiny else 0.45
    if kind == "costume":                             # event regular: most costumes, many shiny
        return 0.55 if shiny else 0.96
    if align == "shadow":
        return 0.22 if shiny else 0.86
    if align == "purified":
        return 0.12 if shiny else 0.74
    if shiny:
        base = {"legendary": 0.45, "mythical": 0.3, "ultra_beast": 0.35}.get(cls, 0.64)
        return base * (0.7 if newest else 1)
    return 0.9 if newest else 0.985


def owned_count(kind, cls, shiny, align):
    """How many they still have, given it is registered (0 = registered, then transferred or traded)."""
    keep = 0.85 if shiny else 0.88 if cls else 0.6 if kind == "costume" else 0.5
    if align == "shadow":
        keep = 0.6
    if chance() > keep:
        return 0
    if shiny and chance() < 0.12:
        return rnd.randint(2, 6)                          # Community Day leftovers
    return rnd.choice((1, 1, 1, 1, 2, 2, 3))


with db.write() as conn:
    if conn.execute("SELECT count(*) FROM entries").fetchone()[0]:
        sys.exit("already has entries; delete the database first to start again")
    batch = services.new_batch()
    q = lambda sql, *a: conn.execute(sql, a).fetchall()  # noqa: E731
    variants = q("""SELECT v.id, v.shiny, v.alignment, v.max, f.kind, f.dex, s.class, s.gender_diff
                    FROM variants v JOIN forms f ON f.id = v.form_id JOIN species s ON s.dex = f.dex
                    WHERE coalesce(v.target_override, v.catalog_target) = 1 ORDER BY f.dex, f.sort, v.id""")
    special_bgs = [r[0] for r in q("SELECT id FROM backgrounds WHERE kind = 'special' AND custom = 0")]
    attended = [b for b in ATTENDED if q("SELECT 1 FROM backgrounds WHERE id = ?", b)]

    owned_plain = []                                     # (variant id, dex, class, gender_diff) kept, for specials
    for vid, shiny, align, max_, kind, dex, cls, gd in variants:
        if chance() > registered_rate(kind, cls, dex, shiny, align, max_):
            continue
        n = owned_count(kind, cls, shiny, align) if kind != "mega" else 0   # Megas are registered, not kept
        trade = 0
        if n >= 2 and align != "shadow" and chance() < 0.4:
            trade = rnd.randint(1, n - 1)
        services.save_entry(conn, batch, {"variant_id": vid, "registered": 1, "owned": n, "for_trade": trade,
                                          "source": "demo"})
        if n and max_ == "none" and kind in ("base", "regional", "alternate"):
            owned_plain.append((vid, dex, cls, gd))

    def special(vid, **fields):
        services.save_entry(conn, batch, {"variant_id": vid, "registered": 1, "owned": 1, "source": "demo", **fields})

    seen = {}
    for vid, dex, cls, gd in owned_plain:                # one row per species is enough for the specials
        seen.setdefault(dex, (vid, cls, gd))
    species = list(seen.items())
    for _dex, (vid, cls, gd) in species:
        if chance() < 0.52:                              # lucky dex about half done
            special(vid, lucky=1, iv_atk=rnd.randint(12, 15), iv_def=rnd.randint(12, 15), iv_sta=rnd.randint(12, 15))
        if chance() < (0.35 if cls else 0.14):           # hundos: raids make legendary ones likelier
            special(vid, iv_atk=15, iv_def=15, iv_sta=15, lucky=int(chance() < 0.15))
        if chance() < 0.34:
            special(vid, size="xxl", gender="female" if gd and chance() < 0.4 else "")
        if chance() < 0.29:
            special(vid, size="xxs")
        if special_bgs and chance() < 0.2:               # in-game event backgrounds
            special(vid, background_id=rnd.choice(special_bgs))
        if attended and chance() < 0.035:                # caught at an event they went to
            special(vid, background_id=rnd.choice(attended))
    # Location backgrounds from events they never went to arrive in trades (a trade can also make it lucky).
    location_bgs = [r[0] for r in q("SELECT id FROM backgrounds WHERE kind = 'location' AND custom = 0")]
    for bg_id in rnd.sample(location_bgs, min(45, len(location_bgs))):
        _dex, (vid, _cls, _gd) = rnd.choice(species)
        year = int(bg_id[3:7]) if bg_id[3:7].isdigit() else 2024
        special(vid, background_id=bg_id, lucky=int(chance() < 0.35), tags=["traded"],
                caught_on=f"{year}-{rnd.randint(1, 12):02d}-{rnd.randint(1, 28):02d}")
    # A few named favourites with their CP, and shiny luckies from trades.
    names = ["Sparky", "Ember", "Bubbles", "Captain", "Pebble", "Noodle", "Biscuit", "Ziggy", "Mochi", "Sunny", "Pip", "Rex"]
    for nick, (_dex, (vid, _cls, _gd)) in zip(names, rnd.sample(species, len(names)), strict=True):
        special(vid, nickname=nick, cp=rnd.randint(1500, 4200), gender=rnd.choice(["", "male", "female"]),
                caught_on=f"{rnd.randint(2018, 2026)}-{rnd.randint(1, 12):02d}-{rnd.randint(1, 28):02d}")
    shiny_owned = q("""SELECT DISTINCT e.variant_id FROM entries e JOIN variants v ON v.id = e.variant_id
                       WHERE v.shiny = 1 AND v.alignment = 'normal' AND v.max = 'none' AND e.owned > 0""")
    for (vid,) in rnd.sample(shiny_owned, min(30, len(shiny_owned))):
        special(vid, lucky=1, tags=["traded"])
    for _dex, (vid, _cls, _gd) in rnd.sample(species, min(40, len(species))):
        special(vid, tags=["pvp"], moves=rnd.choice(["Counter / Ice Punch", "Mud Shot / Earthquake",
                                                      "Shadow Claw / Shadow Ball", "Dragon Breath / Sky Attack",
                                                      "Charm / Moonblast"]),
                note=rnd.choice(["Great League", "Ultra League", "Master League"]))

    # Dynamax from Max Battles (recorded, not counted towards completion). Its own random stream, so the rest of
    # the demo stays the same whenever the catalog's Dynamax list grows.
    drnd = random.Random(884)
    for vid, shiny in q("""SELECT v.id, v.shiny FROM variants v JOIN forms f ON f.id = v.form_id
                           WHERE v.max = 'dynamax' ORDER BY f.dex, f.sort, v.id"""):
        if drnd.random() < (0.12 if shiny else 0.55):
            services.save_entry(conn, batch, {"variant_id": vid, "registered": 1, "owned": drnd.choice((1, 1, 2)),
                                              "source": "demo"})

    # A Scrapbook: a random spread over every rally (some done, some under way, some untouched), with gifts from
    # friends and most ready rewards claimed. Its own random stream, so the rest of the demo stays the same.
    srnd = random.Random(1225)
    friends = ["Misty", "Brock", "Dawn", "Cilan", "Serena", "Gladion", "Lillie", "Hop", "Nemona", "Iris"]
    rallies = Rallies(cfg.rallies_path)
    shares = [1, 1, 0.75, 0.5, 0.5, 0.25, 0]                 # two finished, some under way, one untouched
    srnd.shuffle(shares)

    def stamp_day(r):
        first = r.get("starts") or "2025-06-01"
        last = min(r.get("ends") or "2026-12-10", "2026-12-10")
        a, b = (dt.date.fromisoformat(x) for x in (first, last))
        return (a + dt.timedelta(days=srnd.randint(0, max(0, (b - a).days)))).isoformat()

    for r in rallies.doc()["rallies"]:
        groups = r["groups"]
        if r["rule"] == "pairs":                     # Poké Lids: a handful of prefectures, a few stamps in each
            groups = srnd.sample(groups, min(len(groups), srnd.randint(10, 16)))
            share = None
        else:
            share = shares.pop() if shares else srnd.choice([0, 0.5, 1])
            if not share:
                continue
        for g in groups:
            stamps = [st["id"] for st in g["stamps"]]
            n = round(len(stamps) * share) if share else srnd.randint(1, min(len(stamps), 7))
            for sid in srnd.sample(stamps, n):
                gift = share != 1 and srnd.random() < 0.18
                services.set_stamps(conn, batch, rallies, r["id"], [sid], "gift" if gift else "self",
                                    srnd.choice(friends) if gift else "", stamp_day(r))
        mine = {row[0] for row in q("SELECT stamp_id FROM rally_stamps WHERE rally_id = ? AND how = 'self'", r["id"])}
        if r["rule"] == "all":
            ready = [""] if len(mine) == sum(len(g["stamps"]) for g in r["groups"]) else []
        elif r["rule"] == "each":
            ready = sorted(mine)
        elif r["rule"] == "pairs":
            ready = [f"{g['name']}#{i}" for g in r["groups"]
                     for i in range(1, len([x for x in g["stamps"] if x["id"] in mine]) // 2 + 1)]
        else:                                        # rewards not verified yet: nothing to claim
            ready = []
        for rid in ready:
            if srnd.random() < 0.8:
                services.set_rally_reward(conn, batch, rallies, r["id"], rid, True, stamp_day(r))

    # A wishlist this kind of trainer would keep: missing shinies, a few perfect or special ones.
    have = {r[0] for r in q("SELECT DISTINCT variant_id FROM entries WHERE owned > 0")}
    missing_shiny = [r for r in q("""SELECT v.id, f.dex, f.id, s.class FROM variants v JOIN forms f ON f.id = v.form_id
                                     JOIN species s ON s.dex = f.dex
                                     WHERE v.shiny = 1 AND v.alignment = 'normal' AND v.max = 'none'
                                       AND coalesce(v.target_override, v.catalog_target) = 1
                                       AND f.kind IN ('base', 'costume')""")
                     if r[0] not in have]
    for _vid, dex, form_id, cls in rnd.sample(missing_shiny, min(9, len(missing_shiny))):
        services.save_wish(conn, batch, {"dex": dex, "form_id": form_id, "shiny": 1,
                                         "priority": "high" if cls else rnd.choice(["normal", "normal", "someday"]),
                                         "tags": ["special-trade"] if cls == "legendary" and chance() < 0.5 else []})
    for w in [
        {"dex": 484, "form_id": "PALKIA_ORIGIN", "min_iv_atk": 15, "min_iv_def": 15, "min_iv_sta": 15, "tags": ["pvp"],
         "note": "For Master League"},
        {"dex": 321, "size": "xxl", "priority": "someday", "note": "The biggest Wailord there is"},
        {"dex": 384, "background": "location", "priority": "high", "note": "Any in-person event background"},
        {"dex": 25, "shiny": 1, "lucky": 1, "priority": "normal"},
        {"dex": 448, "shiny": 1, "alignment": "shadow", "priority": "someday"},
        {"dex": 778, "size": "xxs", "priority": "normal"},
        {"dex": 150, "shiny": 1, "min_iv_atk": 15, "min_iv_def": 15, "min_iv_sta": 15, "priority": "someday"},
    ]:
        with contextlib.suppress(services.Invalid):        # a form this catalog doesn't have
            services.save_wish(conn, batch, w)
    services.save_settings(conn, batch, {
        "owner_name": os.environ.get("DEX_DEMO_OWNER", "Sam"), "title": "Pokédex",
        "intro": os.environ.get("DEX_DEMO_INTRO", "Demo collection of a level 72 trainer who plays most events. "
                                                  "Search it like the in-game Pokédex: try \"shiny, missing\" or \"xxl\"."),
        "link_label": os.environ.get("DEX_DEMO_LINK_LABEL", ""), "link_url": os.environ.get("DEX_DEMO_LINK_URL", ""),
    })
    # The seed is not anyone's edit: keep it out of the history, so Undo can't wipe the demo.
    conn.execute("DELETE FROM changes WHERE batch = ?", (batch,))
    counts = q("SELECT count(*), coalesce(sum(owned), 0), coalesce(sum(for_trade), 0) FROM entries")[0]
    print(f"demo collection: {counts[0]} entries, {counts[1]} Pokémon owned, {counts[2]} for trade, "
          f"{q('SELECT count(*) FROM wishes')[0][0]} wishes")
