"""Alan seviyesinde normalizasyon, durum atama ve birim fiyat hesabı.

Durum kuralları (yüzde/güven skoru üretilmez):
  NOT_FOUND     değer bulunamadı ya da yer tutucu ("Belirtilmemiş")
  AMBIGUOUS     birden fazla farklı aday var, kullanıcı seçmeli
  NEEDS_REVIEW  değer bulundu ama ayrıştırılamadı / zayıf eşleşme / mantık dışı
  EXTRACTED     sayfadan veya açıklamadan çıkarıldı, ayrıştırma başarılı
  VERIFIED      kullanıcı elle girdi/onayladı ya da yetkili/kullanıcı veri setiyle eşleşti
"""
from __future__ import annotations

import re
from typing import Optional

from ..schemas import (ALL_FIELDS, CADASTRAL_FIELDS, LISTING_FIELDS, SRC_CALCULATED, SRC_DESCRIPTION, SRC_MANUAL,
                       SRC_PAGE, STATUS_AMBIGUOUS, STATUS_EXTRACTED, STATUS_NEEDS_REVIEW, STATUS_NOT_FOUND,
                       STATUS_VERIFIED, AnalysisResponse, FieldResult, RawField, Warning_)
from .cadastral_text import extract_cadastral, mentions_shared_ownership
from .textnorm import (NumberParseError, clean_text, detect_currency, fold, is_placeholder, norm_parcel_no,
                       parse_tr_date, parse_tr_number, redact_personal)

NUMERIC_FIELDS = {"area_m2", "price_tl", "parcel_area_m2"}
TEXT_FIELDS = {"ilan_no", "province", "district", "neighborhood", "property_type", "zoning_status",
               "title_deed", "listed_by", "pafta", "gabari"}

AREA_MISMATCH_TOLERANCE = 0.05  # %5


def _fmt_number(v: float) -> float | int:
    return int(v) if float(v).is_integer() else round(v, 4)


def _result(key, value, raw, status, source, note=None, candidates=None) -> FieldResult:
    return FieldResult(key=key, value=value, raw=raw, status=status, source=source, note=note,
                       candidates=candidates or [])


def _normalize_value(key: str, raw: str) -> tuple[object, Optional[str], Optional[str]]:
    """(değer, not, hata). hata doluysa değer None ve alan NEEDS_REVIEW olmalı."""
    raw = clean_text(raw)
    if key in NUMERIC_FIELDS:
        try:
            v, note = parse_tr_number(raw)
        except NumberParseError as e:
            return None, None, str(e)
        if key == "price_tl":
            cur = detect_currency(raw)
            if cur and cur != "TRY":
                return None, None, f"Para birimi TL değil ({cur}); dönüştürme yapılmaz, elle girin"
        if v <= 0:
            return None, None, "Değer sıfırdan büyük olmalı"
        return _fmt_number(v), note, None
    if key == "ilan_no":
        m = re.fullmatch(r"\D{0,25}(\d{5,12})\D{0,3}", raw)   # 'İlan No: 20138827' ve '#20138827' kabul; '1' kabul edilmez
        if not m:
            return None, None, f"İlan numarası en az 5 haneli bir sayı olmalı (gelen: {raw!r}); kayıt NULL bırakılır"
        return m.group(1), None, None
    if key == "listing_date":
        iso = parse_tr_date(raw)
        if iso:
            return iso, None, None
        return None, None, f"Tarih ayrıştırılamadı: {raw!r}"
    if key in ("kaks",):
        try:
            v, note = parse_tr_number(raw)
            return _fmt_number(v), note, None
        except NumberParseError:
            return raw, None, "Sayısal olmayan KAKS/emsal değeri"
    if key in ("ada", "parsel"):
        n = norm_parcel_no(raw)
        if not n.isdigit():
            return raw, None, f"{key} sayısal olmalı: {raw!r}"
        return n, None, None
    return raw, None, None


def _canon(key: str, text: str) -> str:
    """Aday karşılaştırması: sayısal alanlarda biçim farkı ('11.000.000 TL' ≡ '11000000 TRY') aday sayılmaz."""
    if key in NUMERIC_FIELDS:
        try:
            return repr(parse_tr_number(text)[0])
        except NumberParseError:
            pass
    return fold(clean_text(text))


def normalize_field(key: str, rf: Optional[RawField]) -> FieldResult:
    if rf is None or rf.raw is None or is_placeholder(rf.raw):
        # aday varsa (ör. sayfada iki farklı değer) AMBIGUOUS
        cands = [c for c in (rf.candidates if rf else []) if not is_placeholder(c)]
        if len({_canon(key, c) for c in cands}) > 1:
            return _result(key, None, rf.raw if rf else None, STATUS_AMBIGUOUS, rf.source if rf else None,
                           "Birden fazla farklı değer bulundu; birini seçin", cands)
        return _result(key, None, rf.raw if rf else None, STATUS_NOT_FOUND, rf.source if rf else None,
                       rf.note if rf else None)

    cands = [c for c in rf.candidates if c and not is_placeholder(c)]
    distinct = {_canon(key, c) for c in cands} | {_canon(key, rf.raw)}
    if len(distinct) > 1 and not rf.user_edited and not rf.confirmed:
        allc = list(dict.fromkeys([clean_text(rf.raw)] + [clean_text(c) for c in cands]))
        return _result(key, None, rf.raw, STATUS_AMBIGUOUS, rf.source,
                       "Birden fazla farklı değer bulundu; birini seçin", allc)

    value, note, err = _normalize_value(key, rf.raw)
    source = SRC_MANUAL if rf.user_edited else (rf.source or SRC_PAGE)
    if err:
        return _result(key, value, rf.raw, STATUS_NEEDS_REVIEW, source, err)
    note = " · ".join(x for x in (rf.note, note) if x) or None
    if rf.user_edited or rf.confirmed:
        return _result(key, value, rf.raw, STATUS_VERIFIED, source,
                       note or ("Kullanıcı girdi/onayladı" if rf.user_edited else "Doğrulandı"))
    if rf.weak:
        return _result(key, value, rf.raw, STATUS_NEEDS_REVIEW, source,
                       note or "Zayıf eşleşme: değeri kontrol edin")
    return _result(key, value, rf.raw, STATUS_EXTRACTED, source, note)


def compute_unit_price(price: FieldResult, area: FieldResult) -> FieldResult:
    """unit_tl_m2 = price_tl / area_m2. Eksik/geçersiz girdide hesaplanmaz."""
    if price.value is None or area.value is None:
        missing = [n for n, f in (("fiyat", price), ("alan", area)) if f.value is None]
        return _result("unit_tl_m2", None, None, STATUS_NOT_FOUND, SRC_CALCULATED,
                       f"Hesaplanamadı: {' ve '.join(missing)} yok")
    try:
        p, a = float(price.value), float(area.value)
    except (TypeError, ValueError):
        return _result("unit_tl_m2", None, None, STATUS_NEEDS_REVIEW, SRC_CALCULATED, "Girdiler sayısal değil")
    if a <= 0 or p <= 0:
        return _result("unit_tl_m2", None, None, STATUS_NEEDS_REVIEW, SRC_CALCULATED,
                       "Fiyat ve alan sıfırdan büyük olmalı")
    unit = round(p / a, 2)
    statuses = {price.status, area.status}
    if statuses & {STATUS_NEEDS_REVIEW, STATUS_AMBIGUOUS}:
        st, note = STATUS_NEEDS_REVIEW, "Girdilerden biri incelenmeli"
    elif statuses == {STATUS_VERIFIED}:
        st, note = STATUS_VERIFIED, "fiyat / alan (her ikisi onaylı)"
    else:
        st, note = STATUS_EXTRACTED, "fiyat / alan"
    return _result("unit_tl_m2", unit, None, st, SRC_CALCULATED, note)


def _merge_cadastral(fields: dict[str, FieldResult], raw: dict[str, RawField], description: Optional[str],
                     warnings: list[Warning_]) -> None:
    """Sayfa alanları + açıklama metni adaylarından ada/parsel/pafta/tapu alanını birleştirir."""
    text = redact_personal(description or "")
    cand = extract_cadastral(text)

    # ---- ada / parsel çifti
    ada_f, par_f = fields["ada"], fields["parsel"]
    page_pair = None
    if ada_f.value is not None and par_f.value is not None and ada_f.status not in (STATUS_AMBIGUOUS,):
        page_pair = (str(ada_f.value), str(par_f.value))
    pairs: dict[tuple[str, str], dict] = {}
    if page_pair:
        pairs[page_pair] = {"source": ada_f.source or SRC_PAGE, "snippet": None}
    for c in cand.ada_parsel:
        pairs.setdefault((c["ada"], c["parsel"]), {"source": SRC_DESCRIPTION, "snippet": c["snippet"]})
    user_fixed = any(raw.get(k) and (raw[k].user_edited or raw[k].confirmed) for k in ("ada", "parsel"))

    if user_fixed:
        pass  # kullanıcının girdiği/onayladığı değer ezilmez
    elif len(pairs) > 1:
        labels = [f"{a}/{p}" for a, p in pairs]
        for k in ("ada", "parsel"):
            fields[k] = _result(k, None, None, STATUS_AMBIGUOUS, None,
                                "Birden fazla ada/parsel çifti bulundu (ada/parsel): " + ", ".join(labels), labels)
        warnings.append(Warning_(code="AMBIGUOUS_ADA_PARSEL", field="ada",
                                 message="Birden fazla ada/parsel çifti bulundu; doğru olanı seçin veya elle girin."))
    elif len(pairs) == 1:
        (a, p), meta = next(iter(pairs.items()))
        in_desc = [c for c in cand.ada_parsel if (c["ada"], c["parsel"]) == (a, p)]
        if meta["snippet"] is not None:
            # yalnızca açıklama metninden geldi
            for k, v in (("ada", a), ("parsel", p)):
                fields[k] = _result(k, v, meta["snippet"], STATUS_EXTRACTED, SRC_DESCRIPTION,
                                    f"Açıklamadan: “{meta['snippet']}”")
        elif in_desc:
            for k in ("ada", "parsel"):
                fields[k] = fields[k].model_copy(update={"note": "Alan değeri ve açıklama metni tutarlı"})
        # aksi halde: çift zaten alan sonuçlarında; olduğu gibi bırak
    else:
        # tam çift yok: tek başına ada veya parsel varsa incelemeye gönder
        for k in ("ada", "parsel"):
            f = fields[k]
            if f.value is not None and f.status == STATUS_EXTRACTED and not (raw.get(k) and raw[k].confirmed):
                fields[k] = f.model_copy(update={"status": STATUS_NEEDS_REVIEW,
                                                 "note": "Eşi (ada/parsel) bulunamadı; kontrol edin"})

    # ---- pafta / parsel alanı
    for key, items, getter in (("pafta", cand.pafta, lambda c: c["value"]),
                               ("parcel_area_m2", cand.parcel_area, lambda c: c["value"])):
        f = fields[key]
        r = raw.get(key)
        if r and (r.user_edited or r.confirmed):
            continue
        if f.value is not None and f.status != STATUS_NOT_FOUND:
            continue
        if f.status == STATUS_AMBIGUOUS:
            continue
        if len(items) == 1:
            val = getter(items[0])
            fields[key] = _result(key, _fmt_number(val) if key == "parcel_area_m2" else val,
                                  items[0]["snippet"], STATUS_EXTRACTED, SRC_DESCRIPTION,
                                  f"Açıklamadan: “{items[0]['snippet']}”")
        elif len(items) > 1:
            cs = [str(getter(c)) for c in items]
            fields[key] = _result(key, None, None, STATUS_AMBIGUOUS, SRC_DESCRIPTION,
                                  "Açıklamada birden fazla farklı değer var", cs)


def _strip_place_prefixes(fields: dict[str, FieldResult], raw: dict[str, RawField]) -> None:
    """Breadcrumb'tan gelen 'Ankara Gölbaşı' -> 'Gölbaşı'; 'Gölbaşı Bahçelievler Mahallesi' -> 'Bahçelievler Mahallesi'.
    Yalnızca kullanıcı düzenlemediyse ve geriye anlamlı bir ad kalıyorsa uygulanır."""
    for child, parent in (("district", "province"), ("neighborhood", "district")):
        c, p = fields[child], fields[parent]
        if c.value is None or p.value is None or (raw.get(child) and raw[child].user_edited):
            continue
        cf, pf = fold(str(c.value)), fold(str(p.value))
        rest = str(c.value)[len(str(p.value)):].strip() if cf.startswith(pf + " ") else None
        if rest and fold(rest) not in ("mahallesi", "mah", "mah.", "koyu"):
            fields[child] = c.model_copy(update={
                "value": rest, "note": " · ".join(x for x in (c.note, f"“{p.value}” öneki çıkarıldı (özgün: {c.value})") if x)})


def validate_fields(raw: dict[str, RawField], description: Optional[str] = None) -> tuple[
        dict[str, FieldResult], list[Warning_], list[str], bool]:
    fields: dict[str, FieldResult] = {}
    for key in LISTING_FIELDS + CADASTRAL_FIELDS:
        fields[key] = normalize_field(key, raw.get(key))
    warnings: list[Warning_] = []
    _merge_cadastral(fields, raw, description, warnings)
    _strip_place_prefixes(fields, raw)
    fields["unit_tl_m2"] = compute_unit_price(fields["price_tl"], fields["area_m2"])

    # ---- uyarılar
    if fields["ilan_no"].status == STATUS_NOT_FOUND:
        warnings.append(Warning_(code="MISSING_LISTING_NO", field="ilan_no",
                                 message="İlan numarası bulunamadı; kayıtta NULL bırakılacak (varsayılan değer atanmaz). Elle girebilirsiniz."))
    for key in ("ilan_no", "price_tl", "area_m2", "listing_date", "kaks", "ada", "parsel", "parcel_area_m2"):
        f = fields[key]
        if f.status == STATUS_NEEDS_REVIEW and f.note:
            warnings.append(Warning_(code="NEEDS_REVIEW", field=key, message=f"{key}: {f.note}"))

    shared = mentions_shared_ownership(
        fields["title_deed"].raw if fields["title_deed"].raw else "",
        fields["zoning_status"].raw if fields["zoning_status"].raw else "",
        redact_personal(description or ""))
    if shared:
        warnings.append(Warning_(
            code="SHARED_OWNERSHIP", field="title_deed",
            message="Hisseli/paylı tapu ihtimali: ana parselin ağırlık merkezi, hissenin gerçek konumu DEĞİLDİR. "
                    "İlan alanı hisse alanı olabilir; parsel alanıyla karıştırmayın."))

    a, pa = fields["area_m2"].value, fields["parcel_area_m2"].value
    if a is not None and pa is not None and fields["area_m2"].status != STATUS_AMBIGUOUS:
        diff = abs(float(a) - float(pa)) / max(float(pa), 1e-9)
        if diff > AREA_MISMATCH_TOLERANCE:
            warnings.append(Warning_(
                code="AREA_MISMATCH", field="area_m2",
                message=f"İlan alanı ({a} m²) ile parsel alanı ({pa} m²) farklı. Bu bir hisse/bölünmüş satış "
                        f"olabilir; ilan alanı, tapu (parsel) alanı ve ana parsel alanı aynı şey değildir."))

    missing = [k for k in ALL_FIELDS if fields[k].status == STATUS_NOT_FOUND]
    return fields, warnings, missing, shared


def build_analysis(site, page_url, raw: dict[str, RawField], description: Optional[str]) -> AnalysisResponse:
    fields, warnings, missing, shared = validate_fields(raw, description)
    return AnalysisResponse(site=site, page_url=page_url, fields=fields, missing=missing, warnings=warnings,
                            shared_ownership_suspected=shared)
