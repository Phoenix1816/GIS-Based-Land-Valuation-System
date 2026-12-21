"""İlan açıklamasından ada / parsel / pafta / tapu alanı çıkarımı.

Hiçbir değer uydurulmaz: yalnızca metinde açıkça "ada" ve "parsel" ifadeleriyle yan yana geçen sayılar alınır.
Birden fazla farklı çift bulunursa sonuç AMBIGUOUS olarak işaretlenir (adaylar listelenir).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .textnorm import fold, norm_parcel_no, parse_tr_number, NumberParseError

_SEP = r"[\s,;/\-–:.]*"
_NO = r"(?:\s*(?:no|numara(?:si)?|nolu|no'lu|numarali))?"
_NUM = r"(\d{1,6})"

# 'ada: 123 parsel: 4', 'Ada No 123 / Parsel No 4'
_P_ADA_PARSEL = re.compile(rf"(?<![a-z0-9])ada{_NO}{_SEP}{_NUM}{_SEP}parsel{_NO}{_SEP}{_NUM}(?!\d)")
# '123 ada 4 parsel', '123 ada, 4 nolu parsel', '123 adada 4 parsel'
_P_NUM_ADA = re.compile(rf"(?<![a-z0-9]){_NUM}\s*(?:'?\s*)?ada(?:da|sinda|nin)?{_SEP}{_NUM}{_NO}\s*parsel")
# 'parsel 4 ada 123'
_P_PARSEL_ADA = re.compile(rf"(?<![a-z0-9])parsel{_NO}{_SEP}{_NUM}{_SEP}ada{_NO}{_SEP}{_NUM}(?!\d)")
# 'Ada/Parsel: 123/4'
_P_SLASH = re.compile(rf"(?<![a-z0-9])ada\s*/\s*parsel{_NO}{_SEP}{_NUM}\s*/\s*{_NUM}(?!\d)")

_P_PAFTA = re.compile(r"(?<![a-z0-9])pafta(?:\s*(?:no|numarasi))?\s*[:\-]?\s*([a-z0-9][a-z0-9\-/.]{1,24})")
_P_AREA = re.compile(r"(?<![a-z0-9])(?:tapu|parsel)\s+alan[i]?(?:\s*(?:da|si))?\s*[:\-]?\s*([\d.,]{1,15})\s*(?:m2|m²|metrekare|mt2)")


@dataclass
class TextCandidates:
    ada_parsel: list[dict] = field(default_factory=list)   # {"ada","parsel","snippet"}
    pafta: list[dict] = field(default_factory=list)        # {"value","snippet"}
    parcel_area: list[dict] = field(default_factory=list)  # {"value","snippet"}


def _clean_original_span(original: str, folded: str, start: int, end: int) -> str:
    # fold() 1:1 karakter eşlemesi kullandığı için ofsetler orijinal metinle aynıdır
    return original[start:end].strip()


def extract_cadastral(text: str | None) -> TextCandidates:
    original = text or ""
    # ofsetleri korumak için 1:1 fold (uzunluk değişmez). 'İ'.lower() 2 karakter üretir, bu yüzden translate tabanlı fold kullanılır.
    f = fold(original)
    if len(f) != len(original):  # beklenmedik uzunluk değişimi: güvenli tarafta kal, snippet'i folded metinden al
        original = f
    out = TextCandidates()
    seen: set[tuple[str, str]] = set()

    def add(ada: str, parsel: str, span: tuple[int, int]):
        key = (norm_parcel_no(ada), norm_parcel_no(parsel))
        if key in seen:
            return
        seen.add(key)
        out.ada_parsel.append({"ada": key[0], "parsel": key[1],
                               "snippet": _clean_original_span(original, f, *span)})

    for m in _P_SLASH.finditer(f):
        add(m.group(1), m.group(2), m.span())
    for m in _P_ADA_PARSEL.finditer(f):
        add(m.group(1), m.group(2), m.span())
    for m in _P_NUM_ADA.finditer(f):
        add(m.group(1), m.group(2), m.span())
    for m in _P_PARSEL_ADA.finditer(f):
        add(m.group(2), m.group(1), m.span())

    pafta_seen: set[str] = set()
    for m in _P_PAFTA.finditer(f):
        val = original[m.start(1):m.end(1)].strip(" .-/")
        if not any(c.isdigit() for c in val):
            continue
        k = fold(val)
        if k not in pafta_seen:
            pafta_seen.add(k)
            out.pafta.append({"value": val, "snippet": original[m.start():m.end()].strip()})

    area_seen: set[float] = set()
    for m in _P_AREA.finditer(f):
        try:
            v, _ = parse_tr_number(m.group(1))
        except NumberParseError:
            continue
        if v > 0 and v not in area_seen:
            area_seen.add(v)
            out.parcel_area.append({"value": v, "snippet": original[m.start():m.end()].strip()})
    return out


_SHARED_RE = re.compile(r"(?<![a-z0-9])(hisseli|hisse(?:\s|$)|hissesi(?!z)|paylı|payli|müşterek|musterek|ortak\s+tapu|kat\s+irtifaki?\s+hisse)")


def mentions_shared_ownership(*texts: str | None) -> bool:
    """'hisseli tapu', '1/2 hisse', 'müşterek' gibi ifadeler. 'tek tapu' ifadesi tek başına paylı olmadığı anlamına gelmez."""
    joined = " ".join(fold(t) for t in texts if t)
    if re.search(r"(?<![a-z0-9])\d+\s*/\s*\d+\s*hisse", joined):
        return True
    return bool(_SHARED_RE.search(joined))
