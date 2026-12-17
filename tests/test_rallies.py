"""Stamp identities must not share collection state across prefectures."""
import copy
import json
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from godex import config, services
from godex.rallies import Rallies
from godex.web import create_app


def rally_doc():
    return {"rallies": [{"id": "poke-lid", "name": "Poké Lid", "rule": "pairs", "groups": [
        {"name": "Miyagi", "stamps": [{"id": "miyagi-misato", "legacy_id": "misato", "name": "Misato"}]},
        {"name": "Miyazaki", "stamps": [{"id": "miyazaki-misato", "legacy_id": "misato", "name": "Misato"}]},
    ]}]}


def write_doc(tmp_path, doc):
    path = tmp_path / "rallies.json"
    path.write_text(json.dumps(doc))
    return path


@pytest.mark.parametrize("kind", ["rally", "stamp", "group", "alias"])
def test_rejects_ambiguous_catalogue(tmp_path, kind):
    doc = rally_doc()
    r = doc["rallies"][0]
    if kind == "rally":
        doc["rallies"].append(copy.deepcopy(r))
    elif kind == "stamp":
        r["groups"][1]["stamps"][0]["id"] = "miyagi-misato"
    elif kind == "group":
        r["groups"][1]["name"] = "Miyagi"
    else:
        r["groups"][0]["stamps"][0]["id"] = "misato"
    with pytest.raises(ValueError):
        Rallies(write_doc(tmp_path, doc)).doc()


@pytest.fixture()
def fixture(tmp_path):
    cfg = replace(config.load(), data_dir=tmp_path / "var", rallies_path=write_doc(tmp_path, rally_doc()),
                  sprites_dir=tmp_path / "sprites", auth="none", secure_cookies=False)
    app = create_app(cfg)
    return TestClient(app, headers={"x-csrf-token": "dev"}), app.state.db, Rallies(cfg.rallies_path)


def legacy_row(db):
    row = {"rally_id": "poke-lid", "stamp_id": "misato", "how": "gift", "friend": "Misty", "got_on": "2026-05-21"}
    with db.write() as conn:
        services._put_stamp(conn, row, "poke-lid", "misato")
    return row


def test_prefectures_have_independent_state(fixture):
    client, _, _ = fixture
    for sid, how in [("miyagi-misato", "gift"), ("miyazaki-misato", "self")]:
        assert client.post("/dex/api/admin/stamps", json={"rally_id": "poke-lid", "stamp_ids": [sid], "how": how}).status_code == 200
    got = client.get("/dex/api/scrapbook").json()["stamps"]
    assert {s["stamp_id"]: s["how"] for s in got} == {"miyagi-misato": "gift", "miyazaki-misato": "self"}
    assert client.post("/dex/api/admin/stamps", json={"rally_id": "poke-lid", "stamp_ids": ["misato"], "how": "self"}).status_code == 400


def test_legacy_is_preserved_private_and_resolved_with_undo(fixture):
    client, db, _ = fixture
    original = legacy_row(db)
    public = client.get("/dex/api/scrapbook").json()
    assert public["stamps"] == []
    assert "Misty" not in json.dumps(public)
    assert "unresolved_stamps" not in public
    admin = client.get("/dex/api/admin/scrapbook").json()
    assert admin["stamps"] == []
    pending = admin["unresolved_stamps"][0]
    assert {k: pending[k] for k in original} == original
    assert pending["candidates"] == [
        {"id": "miyagi-misato", "name": "Misato", "group": "Miyagi"},
        {"id": "miyazaki-misato", "name": "Misato", "group": "Miyazaki"},
    ]
    assert client.get("/dex/api/admin/export.json").json()["stamps"] == [original]
    result = client.post("/dex/api/admin/resolve-stamp", json={
        "rally_id": "poke-lid", "stamp_id": "misato", "stamp_ids": ["miyazaki-misato"]})
    assert result.status_code == 200, result.text
    assert client.get("/dex/api/admin/scrapbook").json()["stamps"] == [original | {"stamp_id": "miyazaki-misato"}]
    assert client.get("/dex/api/admin/scrapbook").json()["unresolved_stamps"] == []
    assert client.post("/dex/api/admin/resolve-stamp", json={
        "rally_id": "poke-lid", "stamp_id": "misato", "stamp_ids": ["miyagi-misato"]}).status_code == 400
    assert client.post("/dex/api/admin/undo", json={"batch": result.json()["batch"]}).status_code == 200
    assert client.get("/dex/api/admin/export.json").json()["stamps"] == [original]
    assert client.get("/dex/api/admin/scrapbook").json()["stamps"] == []


def test_resolution_validates_all_targets_before_writing(fixture):
    client, db, _ = fixture
    original = legacy_row(db)
    for targets in ([], ["unknown"], ["miyagi-misato", "unknown"], "miyagi-misato"):
        result = client.post("/dex/api/admin/resolve-stamp", json={
            "rally_id": "poke-lid", "stamp_id": "misato", "stamp_ids": targets})
        assert result.status_code == 400
        assert client.get("/dex/api/admin/export.json").json()["stamps"] == [original]
    client.post("/dex/api/admin/stamps", json={"rally_id": "poke-lid", "stamp_ids": ["miyazaki-misato"], "how": "self"})
    before = client.get("/dex/api/admin/export.json").json()["stamps"]
    result = client.post("/dex/api/admin/resolve-stamp", json={
        "rally_id": "poke-lid", "stamp_id": "misato", "stamp_ids": ["miyagi-misato", "miyazaki-misato"]})
    assert result.status_code == 400
    assert client.get("/dex/api/admin/export.json").json()["stamps"] == before


def test_legacy_export_import_round_trip_and_dry_run(fixture):
    client, db, rallies = fixture
    original = legacy_row(db)
    exported = client.get("/dex/api/admin/export.json").json()
    with db.write() as conn:
        conn.execute("DELETE FROM rally_stamps")
    # The HTTP import supports a transaction rollback dry run.
    result = client.post("/dex/api/admin/import", json={"data": exported, "mode": "merge", "dry_run": True})
    assert result.status_code == 200, result.text
    assert result.json()["report"]["skipped"] == []
    assert client.get("/dex/api/admin/export.json").json()["stamps"] == []
    with db.write() as conn:
        report = services.import_collection(conn, "legacy-import", exported, "merge", rallies)
    assert report["skipped"] == []
    assert client.get("/dex/api/admin/export.json").json()["stamps"] == [original]
    with db.write() as conn:
        report = services.import_collection(conn, "legacy-replace", exported, "replace", rallies)
    assert report["skipped"] == []
    assert client.get("/dex/api/admin/export.json").json()["stamps"] == [original]
    with db.write() as conn:
        services.undo(conn, "legacy-replace")
    assert client.get("/dex/api/admin/export.json").json()["stamps"] == [original]


def test_explicit_assignment_to_both_locations_is_reversible(fixture):
    client, db, _ = fixture
    original = legacy_row(db)
    result = client.post("/dex/api/admin/resolve-stamp", json={
        "rally_id": "poke-lid", "stamp_id": "misato", "stamp_ids": ["miyagi-misato", "miyazaki-misato"]})
    assert result.status_code == 200
    assert result.json()["changed"] == 2
    assert client.get("/dex/api/admin/export.json").json()["stamps"] == [
        original | {"stamp_id": "miyagi-misato"}, original | {"stamp_id": "miyazaki-misato"}]
    assert client.post("/dex/api/admin/undo", json={"batch": result.json()["batch"]}).status_code == 200
    assert client.get("/dex/api/admin/export.json").json()["stamps"] == [original]


def test_undo_old_edit_keeps_legacy_record_unresolved(fixture):
    client, db, rallies = fixture
    original = legacy_row(db)
    with db.write() as conn:
        services.set_stamps(conn, "old-edit", rallies, "poke-lid", ["misato"], None, _allow_legacy=True)
    assert client.get("/dex/api/admin/export.json").json()["stamps"] == []
    assert client.post("/dex/api/admin/undo", json={"batch": "old-edit"}).status_code == 200
    assert client.get("/dex/api/admin/export.json").json()["stamps"] == [original]
    assert client.get("/dex/api/scrapbook").json()["stamps"] == []


def test_shipped_catalogue_has_unique_stamp_ids():
    rallies = Rallies(config.ROOT / "data" / "rallies.json")
    assert rallies.doc()["rallies"]
    for old in ("hirono", "kami", "misato", "ono", "mihama", "wakasa", "nichinan", "tsuno"):
        candidates = rallies.legacy_candidates("poke-lid", old)
        assert len(candidates) == 2
        assert len({s["id"] for s in candidates}) == 2
        assert len({s["group"] for s in candidates}) == 2
        assert rallies.stamp_group("poke-lid", old) is None


def test_unknown_reward_rule_has_no_invented_reward_ids(tmp_path):
    doc = rally_doc()
    doc["rallies"][0]["rule"] = "unknown"
    rallies = Rallies(write_doc(tmp_path, doc))
    assert rallies.reward_ids("poke-lid") == set()


def test_catalogue_art_has_download_sources():
    from tools.fetch_stamps import PREFIXES, wanted
    from pathlib import PurePosixPath

    doc = Rallies(config.ROOT / "data" / "rallies.json").doc()
    assets = json.loads((config.ROOT / "data" / "stamp-art.json").read_text())["assets"]
    for file in wanted(doc):
        path = PurePosixPath(file)
        assert not path.is_absolute() and ".." not in path.parts
        assert path.suffix == ".png"
        assert assets[file]["url"].startswith(PREFIXES)
