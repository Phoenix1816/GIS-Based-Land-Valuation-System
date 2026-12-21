"""Mevcut kayıtları İNCELER; varsayılan KURTARMA YOK (dry-run). Hiçbir satırı silmez.
Kullanım:  python tools\\repair_listing_no.py "C:\\...\\listings.db"            (yalnızca rapor)
           python tools\\repair_listing_no.py "C:\\...\\listings.db" --apply      (yedek alır, sonra düzeltir)
Düzeltmeler (yalnızca kanıt varsa):
  * listing_no NULL/kısa(<5 hane) ve listing_url '-<5+ hane>' ile bitiyorsa -> o sayı
  * district '<province> <ad>' biçimindeyse -> '<ad>'
"""
import re
import shutil
import sqlite3
import sys
from datetime import datetime

path = sys.argv[1]
apply = "--apply" in sys.argv
con = sqlite3.connect(path)
con.row_factory = sqlite3.Row
cols = {r["name"] for r in con.execute("PRAGMA table_info(listings)")}
print("listings sütunları:", sorted(cols))
no_col = "listing_no" if "listing_no" in cols else ("listing_id" if "listing_id" in cols else None)
if no_col is None:
    sys.exit("İlan numarası sütunu bulunamadı.")
changes = []
for r in con.execute("SELECT * FROM listings"):
    row = dict(r)
    cur = row.get(no_col)
    m = re.search(r"-(\d{5,})/?$", (row.get("listing_url") or "").split("?")[0])
    if m and (cur is None or not re.fullmatch(r"\d{5,}", str(cur))):
        changes.append((row["id"], no_col, cur, m.group(1)))
    prov, dist = row.get("province"), row.get("district")
    if prov and dist and dist.lower().startswith(prov.lower() + " ") and dist[len(prov):].strip():
        changes.append((row["id"], "district", dist, dist[len(prov):].strip()))
for c in changes:
    print(f"id={c[0]}: {c[1]}: {c[2]!r} -> {c[3]!r}")
if not changes:
    print("Düzeltilecek kayıt yok.")
elif apply:
    bak = f"{path}.bak-{datetime.now():%Y%m%d%H%M%S}"
    shutil.copy2(path, bak)
    print("Yedek:", bak)
    for rid, col, _, new in changes:
        con.execute(f"UPDATE listings SET {col} = ? WHERE id = ?", (new, rid))
    con.commit()
    print(len(changes), "alan güncellendi.")
else:
    print("Dry-run: değişiklik yapılmadı. Uygulamak için --apply ekleyin.")
