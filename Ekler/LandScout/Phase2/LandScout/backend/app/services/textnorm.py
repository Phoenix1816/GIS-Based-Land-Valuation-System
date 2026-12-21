"""Türkçe metin normalizasyonu, sayı/tarih ayrıştırma ve gizlilik temizliği."""
from __future__ import annotations

import math
import re
from datetime import date

_TR_FOLD = str.maketrans({
    "ç": "c", "Ç": "c", "ğ": "g", "Ğ": "g", "ı": "i", "İ": "i", "I": "i",
    "ö": "o", "Ö": "o", "ş": "s", "Ş": "s", "ü": "u", "Ü": "u", "â": "a", "Â": "a",
    "î": "i", "Î": "i", "û": "u", "Û": "u",
})


def fold(text: str | None) -> str:
    """Küçük harf + Türkçe karakterleri ASCII'ye indirger ('İSTANBUL' -> 'istanbul')."""
    if text is None:
        return ""
    return str(text).translate(_TR_FOLD).lower().strip()


def key_fold(text: str | None) -> str:
    """Alan adı karşılaştırması için: yalnızca [a-z0-9]."""
    return re.sub(r"[^a-z0-9]", "", fold(text))


_PLACE_SUFFIXES = ("mahallesi", "mahalle", "mah", "mh", "koyu", "koy", "mevkii", "mevki", "belediyesi")


def norm_place(text: str | None) -> str:
    """İl/ilçe/mahalle adı karşılaştırması: 'Yunus Emre Mah.' == 'YUNUS EMRE MAHALLESİ'."""
    s = re.sub(r"[.,;()\-/]", " ", fold(text))
    tokens = [t for t in s.split() if t]
    while tokens and tokens[-1] in _PLACE_SUFFIXES:
        tokens.pop()
    return " ".join(tokens)


def norm_parcel_no(text) -> str:
    """Ada/parsel numarası: baştaki sıfırlar atılır, boş/0 -> '0'. Sayı olmayanlar olduğu gibi (folded) kalır."""
    if text is None:
        return "0"
    s = str(text).strip()
    if s.endswith(".0"):  # shapefile/pandas float artığı
        s = s[:-2]
    s = fold(s).replace(" ", "")
    if s == "":
        return "0"
    if s.isdigit():
        return str(int(s))
    return s


_PLACEHOLDERS = {"", "-", "--", "yok", "belirtilmemis", "belirtilmemiş", "bilinmiyor", "bilgi yok", "null", "none", "n/a"}


def is_placeholder(text: str | None) -> bool:
    return fold(text) in {fold(p) for p in _PLACEHOLDERS}


def clean_text(text: str | None) -> str:
    return re.sub(r"\s+", " ", (text or "").replace(" ", " ")).strip()


# --------------------------------------------------------------------------- sayılar
class NumberParseError(ValueError):
    pass


_NUM_RE = re.compile(r"[-+]?\d[\d.,\s]*")


def parse_tr_number(text) -> tuple[float, str | None]:
    """Türkçe biçimli sayıyı float'a çevirir. (değer, not) döner; geçersizse NumberParseError.

    Kurallar: '1.250.000' -> 1250000; '1.250,75' -> 1250.75; '1,250.75' -> 1250.75 (İngilizce biçim);
    '125,5' -> 125.5; '1.250' -> 1250 (üç haneli grup = binlik ayraç).
    Belirsiz '1,250' Türkçe kuralıyla 1.25 kabul edilir ve not düşülür.
    """
    if text is None:
        raise NumberParseError("boş değer")
    if isinstance(text, bool):
        raise NumberParseError("geçersiz değer")
    if isinstance(text, (int, float)):
        v = float(text)
        if not math.isfinite(v):
            raise NumberParseError("sayı sonlu değil")
        return v, None
    s = str(text).replace(" ", " ")
    m = _NUM_RE.search(s)
    if not m:
        raise NumberParseError(f"sayı bulunamadı: {clean_text(s)!r}")
    token = re.sub(r"\s", "", m.group(0)).rstrip(".,")
    if token.startswith(("-", "+")):
        if token[0] == "-":
            raise NumberParseError("negatif değer")
        token = token[1:]
    note = None
    has_dot, has_comma = "." in token, "," in token
    if has_dot and has_comma:
        dec = "." if token.rfind(".") > token.rfind(",") else ","
        thou = "," if dec == "." else "."
        if token.count(dec) > 1:
            raise NumberParseError(f"geçersiz sayı biçimi: {token!r}")
        token = token.replace(thou, "").replace(dec, ".")
    elif has_dot:
        if re.fullmatch(r"\d{1,3}(\.\d{3})+", token):
            token = token.replace(".", "")
        elif token.count(".") > 1:
            raise NumberParseError(f"geçersiz sayı biçimi: {token!r}")
    elif has_comma:
        if token.count(",") > 1:
            if re.fullmatch(r"\d{1,3}(,\d{3})+", token):
                token = token.replace(",", "")
            else:
                raise NumberParseError(f"geçersiz sayı biçimi: {token!r}")
        else:
            if re.fullmatch(r"\d{1,3},\d{3}", token):
                note = f"'{token}' belirsiz: Türkçe ondalık ayraç kabul edildi"
            token = token.replace(",", ".")
    try:
        v = float(token)
    except ValueError as e:  # pragma: no cover
        raise NumberParseError(f"geçersiz sayı: {token!r}") from e
    if not math.isfinite(v):
        raise NumberParseError("sayı sonlu değil")
    return v, note


def detect_currency(text: str | None) -> str | None:
    s = (text or "")
    f = fold(s)
    if "₺" in s or re.search(r"\b(tl|try)\b", f):
        return "TRY"
    if "$" in s or re.search(r"\b(usd|dolar)\b", f):
        return "USD"
    if "€" in s or re.search(r"\b(eur|euro|avro)\b", f):
        return "EUR"
    if "£" in s or re.search(r"\b(gbp|sterlin)\b", f):
        return "GBP"
    return None


# --------------------------------------------------------------------------- tarih
_MONTHS = {"ocak": 1, "subat": 2, "mart": 3, "nisan": 4, "mayis": 5, "haziran": 6, "temmuz": 7,
           "agustos": 8, "eylul": 9, "ekim": 10, "kasim": 11, "aralik": 12}


def parse_tr_date(text: str | None) -> str | None:
    """'12 Aralık 2025', '12.12.2025', '2025-12-12' -> 'YYYY-MM-DD'. Bulunamazsa None."""
    s = fold(text)
    if not s:
        return None
    patterns = [
        (r"(\d{4})-(\d{1,2})-(\d{1,2})", lambda m: (m[1], m[2], m[3])),
        (r"(\d{1,2})[./-](\d{1,2})[./-](\d{4})", lambda m: (m[3], m[2], m[1])),
        (r"(\d{1,2})\s+([a-z]+)\s+(\d{4})", lambda m: (m[3], _MONTHS.get(m[2]), m[1])),
    ]
    for pat, getter in patterns:
        m = re.search(pat, s)
        if not m:
            continue
        y, mo, d = getter(m)
        if mo is None:
            continue
        try:
            return date(int(y), int(mo), int(d)).isoformat()
        except ValueError:
            continue
    return None


# --------------------------------------------------------------------------- gizlilik
# Telefon (10 hane, isteğe bağlı +90/0) ve e-posta; ilan açıklamasından kişisel veriyi atar.
_PHONE_RE = re.compile(r"(?<![\d.,])(?:\+?90[\s\-.]*)?\(?0?[2-5]\d{2}\)?[\s\-.]*\d{3}[\s\-.]*\d{2}[\s\-.]*\d{2}(?![\d])")
_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def redact_personal(text: str | None) -> str:
    s = _EMAIL_RE.sub("[e-posta]", text or "")
    return _PHONE_RE.sub("[telefon]", s)
