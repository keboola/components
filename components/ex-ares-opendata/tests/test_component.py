"""End to end: `Component.run()` in a temp data dir against the fake servers, with synthetic data only."""

import csv
import json
import shutil
from datetime import date, timedelta

import pytest
from keboola.component.exceptions import UserException
from synthetic import gz_document, member, person, section, subject, udaj

import component as component_module
from client import Client
from component import CHANGE_SET_COLUMNS, Component
from parser import TABLE_COLUMNS

ARES = "/ekonomicke-subjekty-notifikace"
TODAY = date(2026, 12, 1)


@pytest.fixture
def datadir(tmp_path, monkeypatch):
    for sub in ("in", "out/tables", "out/files"):
        (tmp_path / sub).mkdir(parents=True)
    monkeypatch.setenv("KBC_DATADIR", str(tmp_path))
    monkeypatch.setattr(component_module, "today", lambda: TODAY)
    return tmp_path


def configure(datadir, parameters: dict, state: dict | None = None):
    (datadir / "config.json").write_text(json.dumps({"parameters": parameters}))
    if state is not None:
        (datadir / "in" / "state.json").write_text(json.dumps(state))


def serve(fake):
    org = section(
        "STATUTARNI_ORGAN",
        "Statutární orgán",
        member("STATUTARNI_ORGAN_CLEN", person("Jan", "Testovací"), funkce="jednatel"),
    )
    fake.json(
        "GET",
        "/api/3/action/package_list",
        {
            "result": [
                "sro-actual-praha-2026",
                "spolek-actual-brno-2026",
                "xx-actual-praha-2026",
                "sro-actual-praha-2025",
            ]
        },
    )
    fake.file(
        "/api/file/sro-actual-praha-2026.xml.gz",
        gz_document(subject("Testovací s.r.o.", "99000001", udaj("SIDLO"), org), subject("Bez IČO", None)),
    )
    fake.file("/api/file/spolek-actual-brno-2026.xml.gz", gz_document(subject("Testovací spolek", "99000002")))
    fake.json(
        "POST",
        f"{ARES}/vyhledat",
        {
            "notifikacniDavky": [
                {"cisloDavky": 1, "datumUvolneniDavky": "2026-11-29", "pocetZmen": 2},
                {"cisloDavky": 2, "datumUvolneniDavky": "2026-11-30", "pocetZmen": 3},
            ]
        },
    )
    fake.json(
        "GET",
        f"{ARES}/datovy-zdroj/vr/cislo-davky/1",
        {"seznamNotifikaci": [{"icoId": "99000001"}, {"icoId": "ARES_77"}]},
    )
    fake.json(
        "GET",
        f"{ARES}/datovy-zdroj/vr/cislo-davky/2",
        {"seznamNotifikaci": [{"icoId": "99000001"}, {"icoId": "99000001"}, {"icoId": "99000002"}]},
    )


def run(base_url, tmp_path) -> Component:
    client = Client(justice_url=base_url, ares_url=base_url, connect_timeout=2, read_timeout=2, retries=1, backoff=0)
    comp = Component(client=client, tmp_dir=str(tmp_path))
    comp.run()
    return comp


def read_change_set(datadir):
    path = datadir / "out" / "tables" / "ico_change_set"
    (slice_file,) = path.iterdir()
    with open(slice_file, encoding="utf-8", newline="") as f:
        return list(csv.reader(f))


def read(datadir, table):
    with open(datadir / "out" / "tables" / f"{table}.csv", encoding="utf-8", newline="") as f:
        return list(csv.reader(f))


def test_first_run_with_dead_url_and_old_state_then_same_day_skip(fake, base_url, datadir, tmp_path):
    serve(fake)
    configure(
        datadir,
        {"ares_url": "http://wwwinfo.invalid/ares/ares_vreo_all.tar.gz", "confirm_new_source": True},
        {"last_update": (TODAY - timedelta(days=60)).isoformat()},
    )
    run(base_url, tmp_path)

    firmy = read(datadir, "firmy")
    assert [r[5] for r in firmy] == ["99000002", "99000001"]  # sorted by dataset name: spolek, sro
    assert [r[4] for r in firmy] == ["SR", "OR"]
    assert len(read(datadir, "fosoby")) == 1 and read(datadir, "posoby") == []
    assert read_change_set(datadir) == [
        ["99000001", "2026-11-29", "2026-12-01"],
        ["99000001", "2026-11-30", "2026-12-01"],
        ["99000002", "2026-11-30", "2026-12-01"],
    ]
    for table, columns in {**TABLE_COLUMNS, "ico_change_set": CHANGE_SET_COLUMNS}.items():
        name = f"{table}.csv" if table != "ico_change_set" else table
        manifest = json.loads((datadir / "out" / "tables" / f"{name}.manifest").read_text())
        assert [c["name"] for c in manifest["schema"]] == columns
        assert manifest["incremental"] is False
        keys = [c["name"] for c in manifest["schema"] if c.get("primary_key")]
        assert keys == (["ICO", "CHANGE_DT"] if table == "ico_change_set" else [])
    assert json.loads((datadir / "out" / "state.json").read_text()) == {"last_update": "2026-12-01"}
    assert not any(p.name.endswith(".gz") for p in tmp_path.iterdir())

    # same day: the next run starts from the state of the first one
    shutil.rmtree(datadir / "out" / "tables")
    (datadir / "out" / "tables").mkdir()
    (datadir / "in" / "state.json").write_text((datadir / "out" / "state.json").read_text())
    fake.calls.clear()
    run(base_url, tmp_path)
    assert sorted(p.name for p in (datadir / "out" / "tables").iterdir()) == [
        "ico_change_set",
        "ico_change_set.manifest",
    ]
    assert not [c for c in fake.calls if c[1].startswith("/api/")]  # no catalog, no file


def test_confirmed_source_and_missing_state_succeed(fake, base_url, datadir, tmp_path):
    serve(fake)
    configure(datadir, {"confirm_new_source": True})
    run(base_url, tmp_path)
    assert len(read(datadir, "firmy")) == 2


def test_unparseable_state_downloads(fake, base_url, datadir, tmp_path):
    serve(fake)
    configure(datadir, {"confirm_new_source": True}, {"last_update": "not a date"})
    run(base_url, tmp_path)
    assert len(read(datadir, "firmy")) == 2


def test_failed_download_leaves_no_tables_and_no_state(fake, base_url, datadir, tmp_path):
    serve(fake)
    fake.file("/api/file/sro-actual-praha-2026.xml.gz", b"x", status=500)
    configure(datadir, {"confirm_new_source": True}, {"last_update": "2025-10-01"})
    with pytest.raises(Exception, match="download sro-actual-praha-2026"):
        run(base_url, tmp_path)
    assert list((datadir / "out" / "tables").iterdir()) == []
    assert not (datadir / "out" / "state.json").exists()


def test_debug_run_does_not_record_http(fake, base_url, datadir, tmp_path, monkeypatch):
    serve(fake)
    configure(datadir, {"confirm_new_source": True})
    monkeypatch.setenv("KBC_COMPONENT_RUN_MODE", "debug")
    client = Client(justice_url=base_url, ares_url=base_url, connect_timeout=2, read_timeout=2, retries=1, backoff=0)
    Component(client=client, tmp_dir=str(tmp_path)).execute_action()
    assert len(read(datadir, "firmy")) == 2
    assert not (datadir / "cassettes").exists()
    assert not list((datadir / "out" / "files").glob("vcr_debug_*"))  # where the SDK writes debug recordings


@pytest.mark.parametrize(
    "parameters",
    [
        {"ares_url": "http://wwwinfo.invalid/ares/ares_vreo_all.tar.gz"},
        {},
        {"confirm_new_source": False},
        {"ares_url": "http://wwwinfo.invalid/x", "confirm_new_source": False},
    ],
)
def test_unconfirmed_source_fails_before_any_work(fake, base_url, datadir, tmp_path, parameters):
    serve(fake)
    configure(datadir, parameters, {"last_update": "2025-10-01"})
    with pytest.raises(UserException, match="tick the checkbox") as caught:
        run(base_url, tmp_path)
    assert "old ARES data source no longer exists" in str(caught.value)
    assert fake.calls == []
    assert list((datadir / "out" / "tables").iterdir()) == []
    assert list((datadir / "out" / "files").iterdir()) == []
    assert not (datadir / "out" / "state.json").exists()
