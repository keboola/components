"""Streaming parser of one Ministry of Justice open data file (`<form>-actual-<court>-<year>.xml.gz`).

Pure: a binary file object goes in, rows for the tables `firmy`, `fosoby` and `posoby` come out. The XML schema is
https://dataor.justice.cz/files/opendata-xml-metadata.xsd. Memory stays flat: every subject is cleared after it is read.
"""

import gzip
import io
import json
from collections.abc import Iterator
from dataclasses import dataclass
from typing import IO

from lxml import etree

FIRMY_COLUMNS = [
    "aktualizace_db",
    "datum_vypisu",
    "cas_vypisu",
    "typ_vypisu",
    "rejstrik",
    "ico",
    "obchodni_firma",
    "datum_zapisu",
    "datum_vymazu",
    "sidlo",
]
FOSOBY_COLUMNS = [
    "ico",
    "nazev_organu",
    "datum_zapisu",
    "datum_vymazu",
    "nazev_funkce",
    "jmeno",
    "prijmeni",
    "titul_pred",
    "titul_za",
    "adresa",
    "bydliste",
]
POSOBY_COLUMNS = [
    "ico",
    "nazev_organu",
    "datum_zapisu",
    "datum_vymazu",
    "nazev_funkce",
    "obchodni_firma",
    "ico_organ",
    "adresa",
]
TABLE_COLUMNS = {"firmy": FIRMY_COLUMNS, "fosoby": FOSOBY_COLUMNS, "posoby": POSOBY_COLUMNS}

# Organ sections (Udaj kod) and the kod of their members. Everything else (shareholders, proxies, liquidators,
# insolvency administrators, founders, `*_ZASTOUPENI`) is not an organ of the old export.
ORGAN_MEMBER_KOD = {
    "STATUTARNI_ORGAN": "STATUTARNI_ORGAN_CLEN",
    "DOZORCI_RADA": "DOZORCI_RADA_CLEN",
    "KONTROLNI_KOMISE": "KONTROLNI_KOMISE_CLEN",
    "SPRAVNI_RADA": "SPRAVNI_RADA_CLEN",
}
SIDLO_KOD = "SIDLO"
# Value seen in archived ARES VREO answers (web.archive.org, darv_vreo.cgi, 2021 and 2023): `Typ_vypisu` = aktualni
TYP_VYPISU = "aktualni"

# open data address key -> key of the old export (keys not listed keep their name, unknown ones are dropped)
ADDRESS_KEYS = {
    "statNazev": "stat",
    "obec": "obec",
    "castObce": "castObce",
    "ulice": "ulice",
    "cisloPo": "cisloPop",
    "cisloOr": "cisloOr",
    "cisloEv": "cisloEv",
    "cisloText": "cisloTxt",
    "psc": "psc",
    "okres": "okres",
    "adresaText": "text",
    "doplnujiciText": "doplnujiciText",
}


@dataclass
class Stats:
    """Counters of one file. Counts only, never a value."""

    subjects: int = 0
    skipped_no_ico: int = 0
    firmy: int = 0
    fosoby: int = 0
    posoby: int = 0


def _text(el: etree._Element | None, name: str) -> str:
    """Text of the child `name`, stripped; empty string when missing."""
    if el is None:
        return ""
    return (el.findtext(name) or "").strip()


def _pad_ico(ico: str) -> str:
    return ico.zfill(8) if ico.isdigit() else ico


def address_json(address: etree._Element | None) -> str:
    """JSON of an address with the keys of the old export; only keys that are present. Empty string for none."""
    if address is None:
        return ""
    result = {}
    for child in address:
        key = ADDRESS_KEYS.get(child.tag)
        value = (child.text or "").strip()
        if key and value:
            result[key] = value
    if not result:
        return ""
    return json.dumps(result, ensure_ascii=False)


def _sidlo(subject: etree._Element) -> str:
    """Address of the current seat: top-level SIDLO without `vymazDatum`, the newest `zapisDatum` when several."""
    best: etree._Element | None = None
    best_date = ""
    for udaj in subject.iterfind("udaje/Udaj"):
        if udaj.findtext("udajTyp/kod") != SIDLO_KOD or udaj.find("vymazDatum") is not None:
            continue
        written = _text(udaj, "zapisDatum")
        if best is None or written > best_date:
            best, best_date = udaj, written
    return address_json(best.find("adresa")) if best is not None else ""


def _organ_rows(subject: etree._Element, ico: str) -> Iterator[tuple[str, list[str]]]:
    for section in subject.iterfind("udaje/Udaj"):
        member_kod = ORGAN_MEMBER_KOD.get(section.findtext("udajTyp/kod") or "")
        if member_kod is None:
            continue
        organ_name = _text(section, "hlavicka").removesuffix(":").strip() or _text(section, "udajTyp/nazev")
        for member in section.iterfind("podudaje/Udaj"):
            if member.findtext("udajTyp/kod") != member_kod:
                continue
            person = member.find("osoba")
            if person is None:
                continue
            function = _text(member, "funkce") or _text(member, "hlavicka").removesuffix(":").strip()
            head = [ico, organ_name, _text(member, "zapisDatum"), _text(member, "vymazDatum"), function]
            if person.find("jmeno") is not None or person.find("prijmeni") is not None:
                yield (
                    "fosoby",
                    [
                        *head,
                        _text(person, "jmeno"),
                        _text(person, "prijmeni"),
                        _text(person, "titulPred"),
                        _text(person, "titulZa"),
                        address_json(member.find("adresa")),
                        address_json(member.find("bydliste")),
                    ],
                )
            elif person.find("nazev") is not None:
                yield (
                    "posoby",
                    [
                        *head,
                        _text(person, "nazev"),
                        _pad_ico(_text(person, "ico")),
                        address_json(member.find("adresa")),
                    ],
                )


def parse_subjects(
    source: IO[bytes] | io.BufferedIOBase, rejstrik: str, snapshot_date: str, stats: Stats
) -> Iterator[tuple[str, list]]:
    """Yield `(table, row)` for every subject of an XML file object (already decompressed)."""
    for _, subject in etree.iterparse(source, tag="Subjekt"):
        stats.subjects += 1
        raw_ico = _text(subject, "ico")
        if not raw_ico:
            stats.skipped_no_ico += 1
        else:
            ico = _pad_ico(raw_ico)
            stats.firmy += 1
            yield (
                "firmy",
                [
                    snapshot_date,
                    snapshot_date,
                    "",
                    TYP_VYPISU,
                    rejstrik,
                    ico,
                    _text(subject, "nazev"),
                    _text(subject, "zapisDatum"),
                    _text(subject, "vymazDatum"),
                    _sidlo(subject),
                ],
            )
            for table, row in _organ_rows(subject, ico):
                setattr(stats, table, getattr(stats, table) + 1)
                yield table, row
        subject.clear()
        while subject.getprevious() is not None:
            del subject.getparent()[0]


def parse_gz(path: str, rejstrik: str, snapshot_date: str, stats: Stats) -> Iterator[tuple[str, list]]:
    """Parse a `.xml.gz` file on disk."""
    with gzip.open(path, "rb") as source:
        yield from parse_subjects(source, rejstrik, snapshot_date, stats)
