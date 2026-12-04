"""Builders of synthetic open data XML. Invented subjects and persons only: never real data."""

import gzip
from xml.sax.saxutils import escape


def tag(name: str, value: str | None) -> str:
    return "" if value is None else f"<{name}>{escape(value)}</{name}>"


def udaj(kod: str, hlavicka: str = "", zapis: str = "2020-01-01", vymaz: str | None = None, inner: str = "") -> str:
    return (
        "<Udaj>"
        + tag("hlavicka", hlavicka)
        + tag("zapisDatum", zapis)
        + tag("vymazDatum", vymaz)
        + inner
        + f"<udajTyp><kod>{kod}</kod><nazev>{kod.title()}</nazev></udajTyp>"
        + "</Udaj>"
    )


def address(**keys: str) -> str:
    return "<adresa>" + "".join(tag(k, v) for k, v in keys.items()) + "</adresa>"


def residence(**keys: str) -> str:
    return "<bydliste>" + "".join(tag(k, v) for k, v in keys.items()) + "</bydliste>"


def person(jmeno: str, prijmeni: str, titul_pred: str | None = None, titul_za: str | None = None) -> str:
    return (
        "<osoba>"
        + tag("jmeno", jmeno)
        + tag("prijmeni", prijmeni)
        + tag("narozDatum", "1980-02-03")
        + tag("titulPred", titul_pred)
        + tag("titulZa", titul_za)
        + "</osoba>"
    )


def company(nazev: str, ico: str | None) -> str:
    return "<osoba>" + tag("nazev", nazev) + tag("ico", ico) + "</osoba>"


def member(kod: str, osoba: str = "", funkce: str | None = None, hlavicka: str = "", vymaz: str | None = None,
           adresa: str = "", bydliste: str = "") -> str:  # fmt: skip
    return udaj(kod, hlavicka, "2021-05-06", vymaz, tag("funkce", funkce) + osoba + adresa + bydliste)


def section(kod: str, hlavicka: str, *members: str) -> str:
    return udaj(kod, hlavicka, inner="<podudaje>" + "".join(members) + "</podudaje>")


def subject(nazev: str, ico: str | None, *udaje: str, zapis: str = "2020-01-01", vymaz: str | None = None) -> str:
    return (
        "<Subjekt>"
        + tag("nazev", nazev)
        + tag("ico", ico)
        + tag("zapisDatum", zapis)
        + tag("vymazDatum", vymaz)
        + "<udaje>"
        + "".join(udaje)
        + "</udaje></Subjekt>"
    )


def document(*subjects: str) -> bytes:
    return ("<?xml version='1.0' encoding='UTF-8'?><xml>" + "".join(subjects) + "</xml>").encode()


def gz_document(*subjects: str) -> bytes:
    return gzip.compress(document(*subjects))
