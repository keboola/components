"""Legal form of a Ministry of Justice open data dataset -> register (`rejstrik`) of the old ARES VREO export.

The dataset name is `<legal form>-actual-<court>-<year>`. Registers: OR commercial, NR foundation, ROPS public benefit
companies, RSVJ owners of units, RU institutes, SR associations. The table was built from the dataset titles in
the catalog and checked against the section letter of the case number (`spisZn/oddil`) of the data.

Trust funds (`sf`, `zsf`) are left out on purpose: by law (304/2013) they are a separate register, and the old
export did not hold them. A form that is not in the table is skipped with a warning.
"""

REJSTRIK_BY_FORM = {
    "as": "OR",  # Akciova spolecnost
    "ctk": "OR",  # Ceska tiskova kancelar
    "dr": "OR",  # Druzstvo
    "evrdrspol": "OR",  # Evropska druzstevni spolecnost
    "evrhzs": "OR",  # Evropske hospodarske zajmove sdruzeni
    "evrspol": "OR",  # Evropska spolecnost
    "gf_ocp": "OR",  # Garancni fond obchodniku s cennymi papiry
    "kom_bur": "OR",  # Komoditni burza
    "komora_ha": "OR",  # Komora (hospodarska, agrarni)
    "ks": "OR",  # Komanditni spolecnost
    "modbororg": "SR",  # Mezinarodni odborova organizace
    "nad": "NR",  # Nadace
    "nadf": "NR",  # Nadacni fond
    "nevlad_org": "SR",  # Mezinarodni nevladni organizace
    "np": "OR",  # Narodni podnik
    "obec": "OR",  # Obec
    "odbororg": "SR",  # Odborova organizace
    "ops": "ROPS",  # Obecne prospesna spolecnost
    "orgzam": "SR",  # Organizace zamestnavatelu
    "os": "OR",  # Obcanske sdruzeni (the data shows section A = OR)
    "os_zfo": "OR",  # Odstepny zavod zahranicni fyzicke osoby
    "osznad": "NR",  # Organizacni slozka zahranicni nadace
    "osznadf": "NR",  # Organizacni slozka zahranicniho nadacniho fondu
    "oszpo": "OR",  # Odstepny zavod zahranicni pravnicke osoby
    "oz": "OR",  # Odstepny zavod
    "p_nevlad_org": "SR",  # Organizacni jednotka mezinarodni nevladni organizace
    "p_odbor_org": "SR",  # Pobocna odborova organizace a organizace zamestnavatelu
    "pfot": "OR",  # Podnikajici fyzicka osoba tuzemska
    "po_zzz": "OR",  # Pravnicka osoba zrizena zvlastnim zakonem
    "pobspolek": "SR",  # Pobocny spolek
    "podn_hz_ps": "OR",  # Podnik nebo hospodarske zarizeni politicke strany
    "podn_hz_sdr": "OR",  # Podnik nebo hospodarske zarizeni sdruzeni
    "prisp": "OR",  # Prispevkova organizace
    "sam_dr_prov": "OR",  # Samostatna drobna provozovna
    "sf_zz": "OR",  # Statni fond ze zakona
    "sp": "OR",  # Statni podnik
    "spol_pod": "OR",  # Spolecny podnik
    "spolek": "SR",  # Spolek
    "sro": "OR",  # Spolecnost s rucenim omezenym
    "svj": "RSVJ",  # Spolecenstvi vlastniku jednotek
    "szdc": "OR",  # Statni organizace Sprava zeleznic
    "ustav": "RU",  # Ustav
    "vos": "OR",  # Verejna obchodni spolecnost
    "z_pobocny_spolek": "SR",  # Zahranicni pobocny spolek
    "zahrfos": "OR",  # Zahranicni fyzicka osoba
    "zaj_sdr": "OR",  # Zajmove sdruzeni (the data shows mostly section A = OR)
    "zaj_sdr_po": "OR",  # Zajmove sdruzeni pravnickych osob zapsane v OR
    "zajzdrpo": "SR",  # Zajmove sdruzeni pravnickych osob
    "zp": "OR",  # Zdravotni pojistovna (mimo VZP)
    "zvlastni_org": "SR",  # Zvlastni organizace pro zastoupeni ceskych zajmu v mezinarodnich nevladnich organizacich
}
