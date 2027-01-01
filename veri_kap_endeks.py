# -*- coding: utf-8 -*-
"""📰 BIST dönemsel endeks değişiklikleri (1 Oca 2027): duyuru eki PDF'ler. Yavaş tempo (istek arası 4 sn); KAP art arda 4 kez bağlantıyı koparırsa DURUR, ısrar etmez.
Kaldığı yerden devam eder → raporlar/veri_kap_endeks2.csv.gz. Yalnız okur; canlıya dokunmaz."""
import datetime as dt
import io
import time

import pandas as pd

from veri_kap_topla import kucuk, oku

T0, SURE, ARA = time.time(), 70 * 60, 4
YOL = "raporlar/veri_kap_endeks2.csv.gz"
OZET, arka = [], [0]


class Dur(Exception):
    pass


def yaz(s):
    print(s, flush=True)
    OZET.append(str(s))


def dene(f, *a, **k):
    if time.time() - T0 > SURE:
        raise Dur("süre doldu")
    time.sleep(ARA)
    try:
        r = f(*a, **k)
        arka[0] = 0
        return r
    except Exception as e:  # noqa: BLE001
        arka[0] += 1
        OZET.append(f"  hata {a[:1]} {type(e).__name__}: {str(e)[:80]}")
        if arka[0] >= 4:
            raise Dur("KAP art arda 4 kez yanıt vermedi") from e
        time.sleep(45 * arka[0])
        return None


def pdf_satir(ham):
    """KAP eki Java paketinde geliyor (ac ed 00 05 …): içindeki PDF'yi ayıkla."""
    import pdfplumber
    i = ham.find(b"%PDF")
    if i < 0:
        return [f"OKUNAMADI {len(ham)} bayt {ham[:12]!r}"]
    with pdfplumber.open(io.BytesIO(ham[i:])) as p:
        return [f"{n}|{l}" for n, s in enumerate(p.pages) for l in (s.extract_text() or "").split("\n")]


def main():
    from kap_client import Kap
    from kap_client._endpoints import MEMBER_DISCLOSURE_QUERY_URL, MemberDisclosureQueryBody
    eski = oku("raporlar/veri_kap_endeks.csv.gz", ["ceyrek", "idx", "yayin", "kaynak"])
    E = oku(YOL, ["ceyrek", "idx", "yayin", "kaynak", "satir"])
    var, yeni = set(E.ceyrek.astype(str)), []
    bugun = dt.date.today()

    def kaydet():
        if yeni:
            pd.concat([E, pd.DataFrame(yeni)], ignore_index=True).to_csv(YOL, index=False, compression="gzip")

    with Kap(timeout=40) as k:
        def ekler(ad, i, yay):
            a = dene(k.fetch_attachments, int(i))
            if a is None:
                return False
            a = [x for x in a if "donemsel" in kucuk(x.filename).replace("ö", "o") and "katılım" not in kucuk(x.filename)] or [x for x in a if "periodic" in kucuk(x.filename) and "particip" not in kucuk(x.filename)]
            for x in a[:1]:
                h = dene(k.download_attachment, x)
                if h is None:
                    return False
                yeni.extend(dict(ceyrek=ad, idx=i, yayin=yay, kaynak=x.filename, satir=l[:300]) for l in pdf_satir(h))
            return bool(a)

        try:
            for r in eski[eski.kaynak.astype(str).str.contains("onemsel_Deg")].drop_duplicates("idx").sort_values("idx", ascending=False).itertuples():
                if r.ceyrek not in var and ekler(r.ceyrek, r.idx, r.yayin):
                    var.add(r.ceyrek)
                    kaydet()
            for yy, mm in [(y, m) for y in range(2026, 2018, -1) for m in (12, 9, 6, 3)]:
                ad = f"{yy}-{mm:02d}"
                if ad in var or dt.date(yy, mm, 28) > bugun:
                    continue
                for g in [*range(15, 27), 14, 13, 12, 11, 10, 27, 28]:
                    if dt.date(yy, mm, g).weekday() == 6:
                        continue
                    q = dene(k._require_http().post, MEMBER_DISCLOSURE_QUERY_URL, MemberDisclosureQueryBody(fromDate=f"{yy}-{mm:02d}-{g:02d}", toDate=f"{yy}-{mm:02d}-{g:02d}"))
                    ad_ = [x for x in (q or []) if kucuk(x.get("subject")).startswith("bıst pay endeksleri")]
                    if any([ekler(ad, x["disclosureIndex"], x.get("publishDate")) for x in ad_]):
                        var.add(ad)
                        kaydet()
                        break
        except Dur as e:
            yaz(f"DURDU: {e}")
        finally:
            kaydet()
    E = oku(YOL, ["ceyrek"])
    yaz(f"{E.ceyrek.nunique()} çeyrek: {', '.join(sorted(E.ceyrek.unique()))} · {len(E)} satır · {time.time() - T0:.0f} sn")


if __name__ == "__main__":
    try:
        main()
    finally:
        open("raporlar/veri_kap_endeks2_ozet.txt", "w", encoding="utf-8").write("\n".join(OZET) + "\n")
