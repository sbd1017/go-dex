"""The GO Stamp Rallies the Scrapbook knows: data/rallies.json, read when it changes.

Each rally has groups of stamps (PokéStops with coordinates) and a reward rule:
  all    one reward for collecting every stamp
  each   a reward for every stamp
  pairs  a reward for every 2 stamps in the same group (Poké Lids: per prefecture)
Only stamps you collected yourself count towards rewards; gifted ones fill the Scrapbook but not the reward track.
"""
import json
import pathlib

RULES = ("all", "each", "pairs")


class Rallies:
    def __init__(self, path: pathlib.Path):
        self.path = path
        self._stamp = None
        self._doc = {"rallies": []}
        self._index = {}

    def _load(self):
        try:
            stamp = self.path.stat().st_mtime_ns
        except OSError:
            return
        if stamp == self._stamp:
            return
        doc = json.loads(self.path.read_text(encoding="utf-8"))
        index = {}
        for r in doc.get("rallies", []):
            if r.get("rule") not in RULES:
                raise ValueError(f"rally {r.get('id')}: rule must be one of {RULES}")
            index[r["id"]] = {s["id"]: g["name"] for g in r["groups"] for s in g["stamps"]}
        self._doc, self._index, self._stamp = doc, index, stamp

    def doc(self) -> dict:
        self._load()
        return self._doc

    def stamp_group(self, rally_id: str, stamp_id: str) -> str | None:
        """The group a stamp belongs to ('' for a rally without groups), or None if there is no such stamp."""
        self._load()
        return self._index.get(rally_id, {}).get(stamp_id)

    def has(self, rally_id: str) -> bool:
        self._load()
        return rally_id in self._index

    def get(self, rally_id: str) -> dict | None:
        return next((r for r in self.doc()["rallies"] if r["id"] == rally_id), None)

    def reward_ids(self, rally_id: str) -> set[str]:
        r = self.get(rally_id)
        if not r:
            return set()
        if r["rule"] == "all":
            return {""}
        if r["rule"] == "each":
            return {s["id"] for g in r["groups"] for s in g["stamps"]}
        return {f"{g['name']}#{i}" for g in r["groups"] for i in range(1, len(g["stamps"]) // 2 + 1)}
