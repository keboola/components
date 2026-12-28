import io
import json

from synthetic import (
    address,
    company,
    document,
    member,
    person,
    residence,
    section,
    subject,
    udaj,
)

from parser import FIRMY_COLUMNS, FOSOBY_COLUMNS, POSOBY_COLUMNS, Stats, parse_subjects


def parse(*subjects: str):
    stats = Stats()
    rows: dict[str, list[list[str]]] = {"firmy": [], "fosoby": [], "posoby": []}
    for table, row in parse_subjects(io.BytesIO(document(*subjects)), "OR", "2026-12-01", stats):
        assert len(row) == len({"firmy": FIRMY_COLUMNS, "fosoby": FOSOBY_COLUMNS, "posoby": POSOBY_COLUMNS}[table])
        rows[table].append(row)
    return rows, stats


def test_firmy_row_and_seat_keys():
    seat = udaj(
        "SIDLO",
        inner=address(
            statNazev="Česká republika",
            obec="Testov",
            ulice="Zkušební",
            cisloPo="12",
            cisloOr="3",
            cisloText="12/3",
            psc="11000",
            adresaText="Zkušební 12/3, Testov",
        ),
    )
    rows, stats = parse(subject("Testovací s.r.o.", "99000001", seat, zapis="2019-03-04"))
    assert rows["firmy"] == [
        [
            "2026-12-01",
            "2026-12-01",
            "",
            "aktualni",
            "OR",
            "99000001",
            "Testovací s.r.o.",
            "2019-03-04",
            "",
            json.dumps(
                {
                    "stat": "Česká republika",
                    "obec": "Testov",
                    "ulice": "Zkušební",
                    "cisloPop": "12",
                    "cisloOr": "3",
                    "cisloTxt": "12/3",
                    "psc": "11000",
                    "text": "Zkušební 12/3, Testov",
                },
                ensure_ascii=False,
            ),
        ]
    ]
    assert stats.subjects == 1 and stats.firmy == 1


def test_deleted_subject_keeps_its_deletion_date():
    rows, _ = parse(subject("Zaniklá a.s.", "99000002", vymaz="2022-02-02"))
    assert rows["firmy"][0][8] == "2022-02-02"
    assert rows["firmy"][0][9] == ""


def test_ico_is_padded_to_8_digits():
    rows, _ = parse(subject("Krátké IČO", "1234"))
    assert rows["firmy"][0][5] == "00001234"


def test_subject_without_ico_is_skipped_and_counted():
    org = section("STATUTARNI_ORGAN", "Statutární orgán", member("STATUTARNI_ORGAN_CLEN", person("Jan", "Testovací")))
    rows, stats = parse(subject("Bez IČO", None, org))
    assert rows == {"firmy": [], "fosoby": [], "posoby": []}
    assert stats.subjects == 1 and stats.skipped_no_ico == 1


def test_two_seats_the_open_newest_one_wins():
    old = udaj("SIDLO", zapis="2010-01-01", vymaz="2015-01-01", inner=address(obec="Stará"))
    first = udaj("SIDLO", zapis="2016-01-01", inner=address(obec="Prostřední"))
    newest = udaj("SIDLO", zapis="2020-01-01", inner=address(obec="Nová"))
    rows, _ = parse(subject("Dvě sídla", "99000003", old, first, newest))
    assert json.loads(rows["firmy"][0][9]) == {"obec": "Nová"}


def test_only_deleted_seat_gives_empty_seat():
    rows, _ = parse(subject("Bez sídla", "99000004", udaj("SIDLO", vymaz="2015-01-01", inner=address(obec="X"))))
    assert rows["firmy"][0][9] == ""


def test_statutory_organ_with_natural_and_legal_person():
    natural = member(
        "STATUTARNI_ORGAN_CLEN",
        person("Jan", "Testovací", "Ing.", "MBA"),
        funkce="jednatel",
        bydliste=residence(obec="Testov", cisloPo="5"),
    )
    legal = member("STATUTARNI_ORGAN_CLEN", company("Zkušební holding a.s.", "5"), hlavicka="člen představenstva:")
    org = section("STATUTARNI_ORGAN", "Statutární orgán - představenstvo:", natural, legal)
    rows, stats = parse(subject("Firma", "99000005", org))
    assert rows["fosoby"] == [
        [
            "99000005",
            "Statutární orgán - představenstvo",
            "2021-05-06",
            "",
            "jednatel",
            "Jan",
            "Testovací",
            "Ing.",
            "MBA",
            "",
            json.dumps({"obec": "Testov", "cisloPop": "5"}, ensure_ascii=False),
        ]
    ]
    assert rows["posoby"] == [
        [
            "99000005",
            "Statutární orgán - představenstvo",
            "2021-05-06",
            "",
            "člen představenstva",
            "Zkušební holding a.s.",
            "00000005",
            "",
        ]
    ]
    assert (stats.fosoby, stats.posoby) == (1, 1)


def test_supervisory_organs_and_deleted_member():
    board = section(
        "DOZORCI_RADA",
        "Dozorčí rada",
        member("DOZORCI_RADA_CLEN", person("Eva", "Zkušební"), funkce="člen dozorčí rady", vymaz="2023-01-01"),
    )
    commission = section(
        "KONTROLNI_KOMISE", "Kontrolní komise", member("KONTROLNI_KOMISE_CLEN", person("Karel", "Test"))
    )
    council = section("SPRAVNI_RADA", "Správní rada", member("SPRAVNI_RADA_CLEN", company("Nadace Test", "x1")))
    rows, _ = parse(subject("Firma", "99000006", board, commission, council))
    assert [r[1] for r in rows["fosoby"]] == ["Dozorčí rada", "Kontrolní komise"]
    assert rows["fosoby"][0][3] == "2023-01-01"
    assert rows["fosoby"][1][4] == ""  # no function and no member header
    assert rows["posoby"][0][1:2] == ["Správní rada"]
    assert rows["posoby"][0][6] == "x1"  # not only digits: kept as it is


def test_member_without_person_is_skipped():
    org = section("STATUTARNI_ORGAN", "Statutární orgán", member("STATUTARNI_ORGAN_CLEN", funkce="jednatel"))
    rows, _ = parse(subject("Firma", "99000007", org))
    assert rows["fosoby"] == [] and rows["posoby"] == []


def test_other_sections_are_not_organs():
    partner = section("SPOLECNIK", "Společník", member("SPOLECNIK_OSOBA", person("Petr", "Společník")))
    proxy = section("PROKURA", "Prokura", member("PROKURA_PROKURISTA", person("Pavla", "Prokurista")))
    rows, _ = parse(subject("Firma", "99000008", partner, proxy))
    assert rows["fosoby"] == [] and rows["posoby"] == []


def test_organ_name_falls_back_to_the_type_name():
    org = section("STATUTARNI_ORGAN", "", member("STATUTARNI_ORGAN_CLEN", person("Jan", "Testovací")))
    rows, _ = parse(subject("Firma", "99000009", org))
    assert rows["fosoby"][0][1] == "Statutarni_Organ"


def test_empty_address_keys_and_unknown_keys_are_dropped():
    seat = udaj("SIDLO", inner=address(obec="Testov", ulice="", okres="Okres"))
    rows, _ = parse(subject("Firma", "99000010", seat))
    assert json.loads(rows["firmy"][0][9]) == {"obec": "Testov", "okres": "Okres"}
