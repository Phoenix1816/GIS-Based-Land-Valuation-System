import pytest

from app.schemas import RawField
from app.services.cadastral_text import extract_cadastral, mentions_shared_ownership
from app.services.textnorm import (NumberParseError, norm_parcel_no, norm_place, parse_tr_date, parse_tr_number,
                                   redact_personal)
from app.services.validation import compute_unit_price, normalize_field, validate_fields


@pytest.mark.parametrize("text,val", [("1.250.000 TL", 1250000), ("1.250,75", 1250.75), ("1,250.75", 1250.75),
                                      ("125,5", 125.5), ("1.250", 1250), ("12.5", 12.5), ("11,000,000 TL", 11000000),
                                      ("500 m²", 500), (" 2 500 ", 2500)])
def test_parse_tr_number(text, val):
    assert parse_tr_number(text)[0] == val


@pytest.mark.parametrize("bad", ["abc", "-5", "", None, "1.2.3,4,5", float("nan")])
def test_parse_tr_number_invalid(bad):
    with pytest.raises(NumberParseError):
        parse_tr_number(bad)


def test_dates_and_places():
    assert parse_tr_date("12 Aralık 2025") == "2025-12-12"
    assert parse_tr_date("01.02.2024") == "2024-02-01"
    assert parse_tr_date("31.02.2024") is None
    assert norm_place("YUNUS EMRE MAH.") == norm_place("Yunus Emre Mahallesi") == "yunus emre"
    assert norm_place("İSTANBUL") == "istanbul"
    assert norm_parcel_no("007") == "7" and norm_parcel_no("") == "0" and norm_parcel_no("12.0") == "12"


def test_cadastral_patterns():
    cases = {"123 ada 4 parsel": ("123", "4"), "Ada: 55 Parsel: 7": ("55", "7"), "Ada/Parsel: 55/7": ("55", "7"),
             "parsel 9 ada 12": ("12", "9"), "123 adada 4 nolu parsel": ("123", "4")}
    for t, (a, p) in cases.items():
        r = extract_cadastral(t).ada_parsel
        assert [(x["ada"], x["parsel"]) for x in r] == [(a, p)], t
    assert extract_cadastral("Adana Seyhan 2 parsel birleşik").ada_parsel == []
    c = extract_cadastral("Pafta: N23-a-04-b tapu alanı 1.250,5 m2")
    assert c.pafta[0]["value"] == "N23-a-04-b" and c.parcel_area[0]["value"] == 1250.5


def test_shared_and_redaction():
    assert mentions_shared_ownership("1/2 hisseli tapu") and not mentions_shared_ownership("hissesiz tek tapu")
    out = redact_personal("0532 123 45 67 +90 (532) 123-45-67 a@b.com 5.100.000 TL")
    assert "532" not in out and "a@b.com" not in out and "5.100.000" in out


def test_status_rules():
    assert normalize_field("price_tl", None).status == "NOT_FOUND"
    assert normalize_field("kaks", RawField(raw="Belirtilmemiş")).status == "NOT_FOUND"
    assert normalize_field("area_m2", RawField(raw="abc")).status == "NEEDS_REVIEW"
    assert normalize_field("price_tl", RawField(raw="100 USD")).status == "NEEDS_REVIEW"
    assert normalize_field("province", RawField(raw="İstanbul", weak=True)).status == "NEEDS_REVIEW"
    assert normalize_field("province", RawField(raw="İstanbul")).status == "EXTRACTED"
    f = normalize_field("area_m2", RawField(raw="500", user_edited=True))
    assert (f.status, f.source) == ("VERIFIED", "Manual user input")
    amb = normalize_field("area_m2", RawField(raw="500", candidates=["500", "600"]))
    assert amb.status == "AMBIGUOUS" and amb.value is None
    # biçim farkı aday sayılmaz
    same = normalize_field("price_tl", RawField(raw="11000000 TRY", candidates=["11.000.000 TL", "11000000 TRY"]))
    assert same.status == "EXTRACTED" and same.value == 11000000


def test_unit_price():
    p, a = normalize_field("price_tl", RawField(raw="1.000.000 TL")), normalize_field("area_m2", RawField(raw="500"))
    assert compute_unit_price(p, a).value == 2000
    assert compute_unit_price(p, normalize_field("area_m2", None)).status == "NOT_FOUND"
    assert compute_unit_price(p, normalize_field("area_m2", RawField(raw="0"))).value is None  # sıfıra bölme yok
    assert compute_unit_price(p, normalize_field("area_m2", RawField(raw="abc"))).value is None


def test_description_merge_and_ambiguity():
    f, w, _, shared = validate_fields({"title_deed": RawField(raw="Hisseli Tapu")}, "55 ada 7 parsel. Tel 0532 111 22 33")
    assert (f["ada"].value, f["parsel"].value, f["ada"].source) == ("55", "7", "Listing description")
    assert shared and any(x.code == "SHARED_OWNERSHIP" for x in w)
    f, w, _, _ = validate_fields({"ada": RawField(raw="1"), "parsel": RawField(raw="2")}, "55 ada 7 parsel")
    assert f["ada"].status == "AMBIGUOUS" and f["ada"].value is None and "1/2" in f["ada"].candidates
    f, *_ = validate_fields({}, None)
    assert f["ada"].status == "NOT_FOUND" and f["unit_tl_m2"].status == "NOT_FOUND"


def test_area_mismatch_warning():
    _, w, _, _ = validate_fields({"area_m2": RawField(raw="500"), "parcel_area_m2": RawField(raw="1.000")}, None)
    assert any(x.code == "AREA_MISMATCH" for x in w)


def test_ilan_no_rules():
    assert normalize_field("ilan_no", RawField(raw="20138827")).value == "20138827"
    assert normalize_field("ilan_no", RawField(raw="İlan No: 20138827")).value == "20138827"
    for bad in ("1", "abc", "12"):
        f = normalize_field("ilan_no", RawField(raw=bad))
        assert f.value is None and f.status == "NEEDS_REVIEW"          # varsayılan/uydurma değer yok
    f, w, _, _ = validate_fields({}, None)
    assert f["ilan_no"].value is None and any(x.code == "MISSING_LISTING_NO" for x in w)
    f, *_ = validate_fields({"ilan_no": RawField(raw="20138827", candidates=["20138827", "20138828"])}, None)
    assert f["ilan_no"].status == "AMBIGUOUS" and f["ilan_no"].value is None


def test_district_province_prefix():
    f, *_ = validate_fields({"province": RawField(raw="Ankara"), "district": RawField(raw="Ankara Gölbaşı"),
                             "neighborhood": RawField(raw="Gölbaşı Bahçelievler Mahallesi")}, None)
    assert f["district"].value == "Gölbaşı" and f["neighborhood"].value == "Bahçelievler Mahallesi"
    f, *_ = validate_fields({"province": RawField(raw="Ankara"), "district": RawField(raw="Gölbaşı"),
                             "neighborhood": RawField(raw="Gölbaşı Mahallesi")}, None)
    assert f["district"].value == "Gölbaşı" and f["neighborhood"].value == "Gölbaşı Mahallesi"
    f, *_ = validate_fields({"province": RawField(raw="Ankara"), "district": RawField(raw="Ankara Gölbaşı", user_edited=True)}, None)
    assert f["district"].value == "Ankara Gölbaşı"                       # kullanıcı girdisine dokunulmaz
