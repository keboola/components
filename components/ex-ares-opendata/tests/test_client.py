import pytest

from client import Batch, Client, Dataset, DownloadError, choose_year

ARES = "/ekonomicke-subjekty-notifikace"


def make_client(base_url: str) -> Client:
    return Client(justice_url=base_url, ares_url=base_url, connect_timeout=2, read_timeout=2, retries=2, backoff=0)


def test_catalog_selects_newest_year_only(fake, base_url):
    names = ["sro-actual-praha-2026", "sro-actual-praha-2025", "spolek-actual-brno-2026", "sro-full-praha-2026", "x"]
    fake.json("GET", "/api/3/action/package_list", {"result": names})
    datasets = make_client(base_url).list_datasets()
    assert [d.name for d in datasets] == ["spolek-actual-brno-2026", "sro-actual-praha-2026"]
    assert datasets[1] == Dataset("sro-actual-praha-2026", "sro", 2026)


def test_year_guard_falls_back_to_the_year_before(caplog):
    old = [Dataset(f"f{i}-actual-praha-2025", f"f{i}", 2025) for i in range(100)]
    new = [Dataset(f"f{i}-actual-praha-2026", f"f{i}", 2026) for i in range(89)]
    chosen = choose_year(old + new)
    assert {d.year for d in chosen} == {2025} and len(chosen) == 100
    assert "using 2025" in caplog.text


def test_year_guard_keeps_a_complete_new_year():
    old = [Dataset(f"f{i}-actual-praha-2025", f"f{i}", 2025) for i in range(100)]
    new = [Dataset(f"f{i}-actual-praha-2026", f"f{i}", 2026) for i in range(90)]
    assert {d.year for d in choose_year(old + new)} == {2026}


def test_download_checks_the_size(fake, base_url, tmp_path):
    fake.file("/api/file/sro-actual-praha-2026.xml.gz", b"0123456789")
    target = tmp_path / "a.gz"
    assert make_client(base_url).download(Dataset("sro-actual-praha-2026", "sro", 2026), target) == 10
    assert target.read_bytes() == b"0123456789"


def test_short_body_is_retried_then_fails_without_a_file(fake, base_url, tmp_path):
    name = "sro-actual-praha-2026"
    fake.file(f"/api/file/{name}.xml.gz", b"0123", content_length=10)
    target = tmp_path / "a.gz"
    with pytest.raises(DownloadError):
        make_client(base_url).download(Dataset(name, "sro", 2026), target)
    assert not target.exists()
    assert fake.calls.count(("GET", f"/api/file/{name}.xml.gz")) == 2


def test_server_error_is_retried(fake, base_url, tmp_path):
    name = "sro-actual-praha-2026"
    fake.file(f"/api/file/{name}.xml.gz", b"x", status=503)
    with pytest.raises(DownloadError):
        make_client(base_url).download(Dataset(name, "sro", 2026), tmp_path / "a.gz")
    assert fake.calls.count(("GET", f"/api/file/{name}.xml.gz")) == 2


def test_not_found_fails_at_once(fake, base_url, tmp_path):
    with pytest.raises(DownloadError):
        make_client(base_url).download(Dataset("nope-actual-praha-2026", "nope", 2026), tmp_path / "a.gz")
    assert len(fake.calls) == 1


def test_batches_and_icos(fake, base_url):
    fake.json(
        "POST",
        f"{ARES}/vyhledat",
        {
            "notifikacniDavky": [
                {"cisloDavky": 7, "datovyZdroj": "vr", "datumUvolneniDavky": "2026-11-30", "pocetZmen": 2}
            ]
        },
    )
    fake.json(
        "GET",
        f"{ARES}/datovy-zdroj/vr/cislo-davky/7",
        {"seznamNotifikaci": [{"typZmeny": "U", "icoId": "99000001"}, {"typZmeny": "U", "icoId": "ARES_5"}]},
    )
    client = make_client(base_url)
    (batch,) = client.list_batches()
    assert batch == Batch(7, "2026-11-30", 2)
    assert client.batch_icos(batch) == ["99000001", "ARES_5"]


def test_batch_with_wrong_count_fails(fake, base_url):
    fake.json("GET", f"{ARES}/datovy-zdroj/vr/cislo-davky/7", {"seznamNotifikaci": [{"icoId": "99000001"}]})
    with pytest.raises(DownloadError, match="1 changes listed, 3 announced"):
        make_client(base_url).batch_icos(Batch(7, "2026-11-30", 3))
