# -*- coding: utf-8 -*-
"""📰 KAP veri toplama (1 Oca 2027). Yalnız okur; canlıya dokunmaz.
1) 2019 → bugün 'Yeni İş İlişkisi' ve 'İhale Süreci' bildirimleri + metindeki para tutarlarının kısa çevresi → raporlar/veri_kap_sozlesme.csv.gz
2) BIST 30/50/100 dönemsel ve ara dönem değişiklikleri (Borsa İstanbul duyuruları + ek tablolar) → raporlar/veri_kap_endeks.csv.gz
Süre sınırı: 5 saat; dolunca o ana kadarki veri kaydedilir (özet dosyasında yazar)."""
import datetime as dt
import io
import re
import sys
import time

import pandas as pd

BAS = dt.date(2019, 1, 1)
SURE = 5 * 3600
T0 = time.time()
OZET = []
PARA = re.compile(r"(?:\d[\d\.,]*\s*(?:milyon|milyar|bin)?\s*(?:\+\s*KDV\s*)?(?:TL|TRY|₺|Türk Lirası|USD|ABD Doları|ABD doları|Dolar|dolar|\$|EUR|Euro|EURO|Avro|avro|€|GBP|Sterlin))|(?:(?:TL|USD|EUR|\$|€)\s*\d[\d\.,]*)")
YUZDE = re.compile(r"%\s*\d[\d\.,]*|\d[\d\.,]*\s*%")


def kucuk(s):
    return (s or "").replace("İ", "i").replace("I", "ı").lower()


def yaz(s):
    print(s, flush=True)
    OZET.append(str(s))


def cevre(metin, desen, n, en=6):
    out = []
    for m in list(desen.finditer(metin))[:en]:
        out.append(re.sub(r"\s+", " ", metin[max(0, m.start() - n):m.end() + 30]).strip())
    return " ¦ ".join(out)


def tablo_oku(ad, ham):
    """Ek dosyadan satırlar (xlsx / xls / pdf / html)."""
    if ham[:4] == b"%PDF":
        import pdfplumber
        with pdfplumber.open(io.BytesIO(ham)) as p:
            return [l for s in p.pages for l in (s.extract_text() or "").split("\n")]
    if ham[:2] == b"PK" or ham[:4] == b"\xd0\xcf\x11\xe0":
        return ["|".join("" if pd.isna(x) else str(x).strip() for x in r) for d in pd.read_excel(io.BytesIO(ham), sheet_name=None, header=None).values() for r in d.to_numpy()]
    return [f"OKUNAMADI {ad} {len(ham)} bayt {ham[:8]!r}"]


def main():
    from kap_client import Kap
    from kap_client._endpoints import MEMBER_DISCLOSURE_QUERY_URL, MemberDisclosureQueryBody
    soz, end, hata = [], [], []
    with Kap(timeout=60) as k:
        def sor(a, b, **kw):
            for d in range(3):
                try:
                    return k._require_http().post(MEMBER_DISCLOSURE_QUERY_URL, MemberDisclosureQueryBody(fromDate=str(a), toDate=str(b), **kw)) or []
                except Exception as e:  # noqa: BLE001
                    son = e
                    time.sleep(5 * (d + 1))
            hata.append(f"{a} {type(son).__name__}")
            return []

        def detay(i):
            for d in range(3):
                try:
                    return k.fetch_disclosure_detail(i, as_text=True, use_export=True)
                except Exception:  # noqa: BLE001
                    time.sleep(4 * (d + 1))
            return ""

        # --- sorgular
        aday, duyuru, g, bugun, dolu = [], [], BAS, dt.date.today(), 0
        while g <= bugun:
            r = sor(g, g)
            dolu += len(r) >= 2000
            aday += [x for x in r if "yeni iş ilişkisi" in kucuk(x.get("subject")) or "ihale süreci" in kucuk(x.get("subject"))]
            duyuru += [x for x in r if kucuk(x.get("subject")).startswith(("bıst pay endeksleri", "endeks şirketlerinde değişiklik"))]
            if g.day == 1:
                print(g, len(aday), len(duyuru), f"{time.time() - T0:.0f} sn", flush=True)
            g += dt.timedelta(days=1)
        yaz(f"Sorgu bitti: {time.time() - T0:.0f} sn · sözleşme/ihale {len(aday)} · endeks duyurusu {len(duyuru)} · 2000 sınırına dayanan pencere {dolu} · hata {len(hata)}")

        # --- endeks
        ek_hata = 0
        for x in duyuru:
            i, yay, konu = x["disclosureIndex"], x.get("publishDate"), x.get("subject")
            m = detay(i)
            satir = [l for l in m.split("\n") if re.search(r"XU030|XU050|XU100|BIST ?30|BIST ?50|BIST ?100", l)]
            for l in satir[:60]:
                end.append(dict(idx=i, yayin=yay, konu=konu, kaynak="metin", satir=l.strip()[:400]))
            if kucuk(konu).startswith("bıst pay endeksleri"):
                try:
                    for a in k.fetch_attachments(i):
                        ad = a.filename or "adsız"
                        try:
                            for l in tablo_oku(ad, k.download_attachment(a)):
                                if l.strip(" |"):
                                    end.append(dict(idx=i, yayin=yay, konu=konu, kaynak=ad[:60], satir=l.strip()[:300]))
                        except Exception as e:  # noqa: BLE001
                            ek_hata += 1
                            end.append(dict(idx=i, yayin=yay, konu=konu, kaynak=ad[:60], satir=f"HATA {type(e).__name__}: {str(e)[:120]}"))
                except Exception as e:  # noqa: BLE001
                    ek_hata += 1
                    end.append(dict(idx=i, yayin=yay, konu=konu, kaynak="ek", satir=f"HATA {type(e).__name__}: {str(e)[:120]}"))
        pd.DataFrame(end).to_csv("raporlar/veri_kap_endeks.csv.gz", index=False, compression="gzip")
        yaz(f"Endeks: {len(end)} satır · ek hatası {ek_hata} · {time.time() - T0:.0f} sn")

        # --- sözleşme detayları (yeniden eskiye)
        bos = 0
        for n, x in enumerate(sorted(aday, key=lambda x: -x["disclosureIndex"])):
            if time.time() - T0 > SURE:
                yaz(f"⚠️ süre doldu: {n}/{len(aday)} detay çekildi (en eski {x.get('publishDate')})")
                break
            m = detay(x["disclosureIndex"])
            bos += not m
            soz.append(dict(idx=x["disclosureIndex"], yayin=x.get("publishDate"), kodlar=x.get("stockCodes"), konu=x.get("subject"), ozet=(x.get("summary") or "")[:120],
                            duzeltme="Düzeltme mi? | Evet" in m, harf=len(m), tutar=cevre(m, PARA, 90), yuzde=cevre(m, YUZDE, 60, 3)))
            if (n + 1) % 500 == 0:
                print(n + 1, f"{time.time() - T0:.0f} sn", flush=True)
                pd.DataFrame(soz).to_csv("raporlar/veri_kap_sozlesme.csv.gz", index=False, compression="gzip")
        d = pd.DataFrame(soz)
        d.to_csv("raporlar/veri_kap_sozlesme.csv.gz", index=False, compression="gzip")
        yaz(f"Sözleşme: {len(d)} bildirim · detayı boş {bos} · tutar bulunan {(d.tutar.str.len() > 0).sum()} · {d.yayin.iloc[-1]} → {d.yayin.iloc[0]} · toplam {time.time() - T0:.0f} sn")
        yaz("Hatalar: " + ", ".join(hata[:20]))


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001
        import traceback
        yaz("⚠️ HATA:\n" + traceback.format_exc())
        raise
    finally:
        open("raporlar/veri_kap_ozet.txt", "w", encoding="utf-8").write("\n".join(OZET) + "\n")
