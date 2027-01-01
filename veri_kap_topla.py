# -*- coding: utf-8 -*-
"""📰 KAP veri toplama (1 Oca 2027). Yalnız okur; canlıya dokunmaz.
1) 2019 → bugün 'Yeni İş İlişkisi' ve 'İhale Süreci' bildirimleri + metindeki para tutarlarının kısa çevresi → raporlar/veri_kap_sozlesme.csv.gz
2) BIST 30/50/100 dönemsel ve ara dönem değişiklikleri (Borsa İstanbul duyuruları + ek tablolar) → raporlar/veri_kap_endeks.csv.gz
Her çalışma 75 dk ile sınırlı, ara kayıtlı; yeniden tetiklenince kaldığı yerden devam eder."""
import datetime as dt
import io
import logging
import re
import sys
import time

import pandas as pd

BAS = dt.date(2019, 1, 1)
SURE = 75 * 60                       # her çalışma en çok 75 dk; kaldığı yerden devam eder
T0 = time.time()
OZET = []
HATA = []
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


def oku(yol, kol):
    try:
        return pd.read_csv(yol)
    except Exception:  # noqa: BLE001
        return pd.DataFrame(columns=kol)


def doldu(pay=0):
    return time.time() - T0 > SURE - pay


class Sayac(logging.Handler):
    """KAP'ın 'yavaşla' (429), zaman aşımı ve ağ uyarılarını sayar → ne kadar yüklendiğimizi görelim."""
    n = {"sinir": 0, "zaman": 0, "ag": 0}

    def emit(self, r):
        m = r.getMessage().lower()
        k = "sinir" if "rate" in m or "429" in m else "zaman" if "timed out" in m else "ag" if "network" in m else None
        if k:
            self.n[k] += 1


def main():
    """Aşamalı ve kaldığı yerden devam eder (1 Oca 06:15: ilk sürüm süre sınırını yalnız son aşamada denetlediği için 5 sa 45 dk sonra kesildi, hiçbir şey kaydedemedi)."""
    from kap_client import Kap
    from kap_client._endpoints import MEMBER_DISCLOSURE_QUERY_URL, MemberDisclosureQueryBody
    logging.getLogger().addHandler(Sayac())
    bugun = dt.date.today()
    with Kap(timeout=30) as k:
        def sor(a, b, **kw):
            time.sleep(0.7)
            try:
                return k._require_http().post(MEMBER_DISCLOSURE_QUERY_URL, MemberDisclosureQueryBody(fromDate=str(a), toDate=str(b), **kw)) or []
            except Exception as e:  # noqa: BLE001
                HATA.append(f"{a} {type(e).__name__}: {str(e)[:60]}")
                time.sleep(20)
                return None

        def detay(i):
            time.sleep(0.5)
            try:
                return k.fetch_disclosure_detail(i, as_text=True, use_export=True)
            except Exception as e:  # noqa: BLE001
                HATA.append(f"detay {i} {type(e).__name__}: {str(e)[:60]}")
                time.sleep(20)
                return None

        # --- 1) endeks: yalnız çeyrek sonu aylarının 14-28'i
        yol_e = "raporlar/veri_kap_endeks.csv.gz"
        E_ = oku(yol_e, ["ceyrek", "idx", "yayin", "konu", "kaynak", "satir"])
        var, yeni = set(E_.ceyrek.astype(str)), []
        for q in [(yy, mm) for yy in range(bugun.year, BAS.year - 1, -1) for mm in (12, 9, 6, 3)]:
            ad = f"{q[0]}-{q[1]:02d}"
            if ad in var or dt.date(q[0], q[1], 28) > bugun or doldu(600) or len(HATA) > 40:
                continue
            tam, sat = True, []
            for g in range(14, 29):
                r = sor(dt.date(q[0], q[1], g), dt.date(q[0], q[1], g))
                if r is None:
                    tam = False
                    continue
                for x in r:
                    if not kucuk(x.get("subject")).startswith(("bıst pay endeksleri", "endeks şirketlerinde değişiklik")):
                        continue
                    i, yay, konu = x["disclosureIndex"], x.get("publishDate"), x.get("subject")
                    for l in [l for l in (detay(i) or "").split("\n") if re.search(r"XU030|XU050|XU100|BIST ?30|BIST ?50|BIST ?100", l)][:60]:
                        sat.append(dict(ceyrek=ad, idx=i, yayin=yay, konu=konu, kaynak="metin", satir=l.strip()[:400]))
                    if kucuk(konu).startswith("bıst pay endeksleri"):
                        try:
                            for a in k.fetch_attachments(i):
                                for l in tablo_oku(a.filename or "adsiz", k.download_attachment(a)):
                                    if l.strip(" |"):
                                        sat.append(dict(ceyrek=ad, idx=i, yayin=yay, konu=konu, kaynak=(a.filename or "adsiz")[:60], satir=l.strip()[:300]))
                        except Exception as e:  # noqa: BLE001
                            tam = False
                            HATA.append(f"ek {i} {type(e).__name__}: {str(e)[:60]}")
            if tam:                                                  # yarım çeyrek kaydedilmez, sonraki çalışmada yeniden denenir
                yeni += sat or [dict(ceyrek=ad, idx=0, yayin="", konu="", kaynak="bos", satir="")]
                pd.concat([E_, pd.DataFrame(yeni)], ignore_index=True).to_csv(yol_e, index=False, compression="gzip")
            print("endeks", ad, len(sat), tam, f"{time.time() - T0:.0f} sn", flush=True)
        E_ = oku(yol_e, ["ceyrek"])
        yaz(f"1) Endeks: {E_.ceyrek.nunique()} çeyrek, {len(E_)} satır · {time.time() - T0:.0f} sn")

        # --- 2) sözleşme listesi: 5 günlük pencereler, yalnız özel durum açıklamaları
        yol_l = "raporlar/veri_kap_liste.csv.gz"
        L_ = oku(yol_l, ["pencere", "idx", "yayin", "kodlar", "konu", "ozet"])
        var, yeni = set(L_.pencere.astype(str)), []
        g = bugun - dt.timedelta(days=(bugun - BAS).days % 5)
        while g >= BAS and not doldu(300) and len(HATA) <= 80:
            b = min(g + dt.timedelta(days=4), bugun)
            if str(g) not in var:
                r = sor(g, b, disclosureClass="ODA")
                if r is not None and len(r) >= 2000:
                    p = [sor(g + dt.timedelta(days=i), g + dt.timedelta(days=i), disclosureClass="ODA") for i in range((b - g).days + 1)]
                    r = None if any(x is None for x in p) else [x for q in p for x in q]
                if r is not None:
                    u = [x for x in r if "yeni iş ilişkisi" in kucuk(x.get("subject")) or "ihale süreci" in kucuk(x.get("subject"))]
                    yeni += [dict(pencere=str(g), idx=x["disclosureIndex"], yayin=x.get("publishDate"), kodlar=x.get("stockCodes"), konu=x.get("subject"), ozet=(x.get("summary") or "")[:120]) for x in u] \
                        or [dict(pencere=str(g), idx=0, yayin="", kodlar="", konu="", ozet="")]
                    if len(yeni) % 20 == 0:
                        pd.concat([L_, pd.DataFrame(yeni)], ignore_index=True).to_csv(yol_l, index=False, compression="gzip")
            g -= dt.timedelta(days=5)
        if yeni:
            pd.concat([L_, pd.DataFrame(yeni)], ignore_index=True).to_csv(yol_l, index=False, compression="gzip")
        L_ = oku(yol_l, ["pencere", "idx"])
        yaz(f"2) Liste: {L_.pencere.nunique()} pencere (en eski {L_.pencere.min()}), {(L_.idx > 0).sum()} sözleşme/ihale · {time.time() - T0:.0f} sn")

        # --- 3) sözleşme metinleri: yeniden eskiye
        yol_s = "raporlar/veri_kap_sozlesme.csv.gz"
        S_ = oku(yol_s, ["idx"])
        var, yeni = set(S_.idx), []
        for x in L_[L_.idx > 0].drop_duplicates("idx").sort_values("idx", ascending=False).itertuples():
            if doldu(60) or len(HATA) > 120:
                break
            if x.idx in var:
                continue
            m = detay(int(x.idx))
            if m is None:
                continue
            yeni.append(dict(idx=x.idx, yayin=x.yayin, kodlar=x.kodlar, konu=x.konu, ozet=x.ozet, duzeltme="Düzeltme mi? | Evet" in m, harf=len(m), tutar=cevre(m, PARA, 90), yuzde=cevre(m, YUZDE, 60, 3)))
            if len(yeni) % 100 == 0:
                pd.concat([S_, pd.DataFrame(yeni)], ignore_index=True).to_csv(yol_s, index=False, compression="gzip")
        if yeni:
            pd.concat([S_, pd.DataFrame(yeni)], ignore_index=True).to_csv(yol_s, index=False, compression="gzip")
        S_ = oku(yol_s, ["idx", "yayin", "tutar"])
        kalan = (L_.idx > 0).sum() - len(S_)
        yaz(f"3) Metin: {len(S_)} çekildi, {kalan} kaldı · tutar bulunan {(S_.tutar.fillna('').str.len() > 0).sum()} · {time.time() - T0:.0f} sn")
    yaz(f"KAP uyarıları: {Sayac.n} · hata {len(HATA)}: " + " | ".join(HATA[:8]))


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001
        import traceback
        yaz("⚠️ HATA:\n" + traceback.format_exc())
        raise
    finally:
        open("raporlar/veri_kap_ozet.txt", "w", encoding="utf-8").write("\n".join(OZET) + "\n")
