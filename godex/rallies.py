"""The GO Stamp Rallies the Scrapbook knows: data/rallies.json, read when it changes.

Each rally has groups of stamps (PokéStops with coordinates) and a reward rule:
  all    one reward for collecting every stamp
  each   a reward for every stamp
  pairs  a reward for every 2 stamps in the same group (Poké Lids: per prefecture)
  unknown  reward details have not been verified; no reward ids are generated
Only stamps you collected yourself count towards rewards; gifted ones fill the Scrapbook but not the reward track.
"""
import json
import pathlib

RULES = ("all", "each", "pairs", "unknown")


class Rallies:
    def __init__(self, path: pathlib.Path):
        self.path = path
        self._stamp = None
        self._doc = {"rallies": []}
        self._index = {}
        self._legacy = {}

    def _load(self):
        try:
            stamp = self.path.stat().st_mtime_ns
        except OSError:
            return
        if stamp == self._stamp:
            return
        doc = json.loads(self.path.read_text(encoding="utf-8"))
        index, legacy = {}, {}
        for r in doc.get("rallies", []):
            rid = r.get("id")
            if not isinstance(rid, str) or not rid or "|" in rid or rid in index:
                raise ValueError(f"duplicate or invalid rally id: {rid}")
            if r.get("rule") not in RULES:
                raise ValueError(f"rally {rid}: rule must be one of {RULES}")
            stamps, aliases, groups = {}, {}, set()
            for g in r["groups"]:
                group = g["name"]
                if group in groups:
                    raise ValueError(f"rally {rid}: duplicate group {group}")
                groups.add(group)
                for s in g["stamps"]:
                    sid = s.get("id")
                    if not isinstance(sid, str) or not sid or "|" in sid or sid in stamps:
                        raise ValueError(f"rally {rid}: duplicate or invalid stamp id {sid}")
                    stamps[sid] = group
                    if "legacy_id" in s:
                        old = s["legacy_id"]
                        if not isinstance(old, str) or not old or "|" in old:
                            raise ValueError(f"rally {rid}: invalid legacy stamp id {old}")
                        aliases.setdefault(old, []).append({"id": sid, "name": s["name"], "group": group})
            if stamps.keys() & aliases.keys():
                raise ValueError(f"rally {rid}: legacy ids must not also be active stamp ids")
            index[rid], legacy[rid] = stamps, aliases
        # Publish only a fully validated document. A bad reload must not replace the last valid index.
        self._doc, self._index, self._legacy, self._stamp = doc, index, legacy, stamp

    def doc(self) -> dict:
        self._load()
        return self._doc

    def stamp_group(self, rally_id: str, stamp_id: str) -> str | None:
        """The group a stamp belongs to ('' for a rally without groups), or None if there is no such stamp."""
        self._load()
        return self._index.get(rally_id, {}).get(stamp_id)

    def legacy_candidates(self, rally_id: str, stamp_id: str) -> list[dict]:
        """Possible homes of a formerly shared id; never infer which one was collected."""
        self._load()
        return self._legacy.get(rally_id, {}).get(stamp_id, [])

    def has(self, rally_id: str) -> bool:
        self._load()
        return rally_id in self._index

    def get(self, rally_id: str) -> dict | None:
        return next((r for r in self.doc()["rallies"] if r["id"] == rally_id), None)

    def reward_ids(self, rally_id: str) -> set[str]:
        r = self.get(rally_id)
        if not r or r["rule"] == "unknown":
            return set()
        if r["rule"] == "all":
            return {""}
        if r["rule"] == "each":
            return {s["id"] for g in r["groups"] for s in g["stamps"]}
        return {f"{g['name']}#{i}" for g in r["groups"] for i in range(1, len(g["stamps"]) // 2 + 1)}
