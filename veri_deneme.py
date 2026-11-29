# -*- coding: utf-8 -*-
"""
🔎 Veri deneme (29 Kasım 2026) — canlı botlara DOKUNMAZ.

Amaç: GitHub Actions'tan şu kaynaklara ulaşılabiliyor mu?
  1) KAP bildirimleri (kap-client): tek hisse son 30 gün, tüm şirketler tek gün,
     geçmiş tarih (laboratuvar için), uzun aralık sınırı.
  2) İş Yatırım / KAP üzerinden temel veriler (borsapy): F/K, PD/DD, sektör,
     bilanço takvimi, çeyreklik gelir tablosu, analist hedef fiyatı.

Her deneme ayrı ayrı çalışır; biri bozulursa diğerleri devam eder.
Sonuç: raporlar/veri_deneme.txt (+ raporlar/veri_deneme_kap_konular.csv) ve Telegram'a kısa "bitti".
"""
import os
import time
import traceback
from collections import Counter
from datetime import date, timedelta

import requests

HISSELER = ["ASELS", "THYAO", "ETILR"]
BUGUN = date.today()
SATIRLAR = []


def yaz(s=""):
    print(s, flush=True)
    SATIRLAR.append(str(s))


def dene(ad, fonk):
    """Bir denemeyi çalıştırır; süreyi ve hatayı rapora yazar."""
    yaz("")
    yaz(f"=== {ad} ===")
    t0 = time.time()
    try:
        fonk()
        yaz(f"✅ çalıştı ({time.time() - t0:.1f} sn)")
        return True
    except Exception as e:  # noqa: BLE001 — deneme: her hatayı raporla
        yaz(f"❌ HATA ({time.time() - t0:.1f} sn): {type(e).__name__}: {str(e)[:300]}")
        yaz("   " + traceback.format_exc().strip().splitlines()[-1][:300])
        return False


SONUC = {}

# ---------------------------------------------------------------- 1) KAP
from kap_client import Kap  # noqa: E402
from kap_client._endpoints import MEMBER_DISCLOSURE_QUERY_URL, MemberDisclosureQueryBody  # noqa: E402
from kap_client._models import Disclosure  # noqa: E402
from kap_client._endpoints import DisclosureRow  # noqa: E402

kap = Kap(timeout=60)
kap.__enter__()


def tum_sirketler(bas, bit):
    """Tüm şirketlerin bildirimleri (şirket filtresi boş)."""
    govde = MemberDisclosureQueryBody(fromDate=str(bas), toDate=str(bit))
    satirlar = kap._require_http().post(MEMBER_DISCLOSURE_QUERY_URL, govde)
    return [Disclosure.from_row(DisclosureRow.model_validate(r)) for r in (satirlar or [])]


def k_sirket_listesi():
    s = kap.fetch_companies()
    kodlu = [c for c in s if c.ticker]
    yaz(f"KAP şirket sayısı: {len(s)} (hisse kodu olan: {len(kodlu)})")
    if not kodlu:
        raise RuntimeError("şirket listesi boş geldi")


def k_hisse_30gun():
    for h in HISSELER:
        b = kap.fetch_disclosures(h, BUGUN - timedelta(days=30), BUGUN)
        yaz(f"{h}: son 30 günde {len(b)} bildirim")
        for d in b[:8]:
            ozet = (d.summary or "")[:90].replace("\n", " ")
            yaz(f"   {d.publish_datetime:%d.%m %H:%M} | {d.subject[:60]} | {ozet}")


def k_tum_tek_gun():
    gun = BUGUN - timedelta(days=2)  # cuma
    b = tum_sirketler(gun, gun)
    SONUC["tek_gun"] = b
    yaz(f"Tüm şirketler {gun}: {len(b)} bildirim")
    for konu, n in Counter(d.subject for d in b).most_common(30):
        yaz(f"   {n:4d}  {konu}")


def k_gecmis():
    gun = date(2025, 1, 15)
    b = tum_sirketler(gun, gun)
    yaz(f"Geçmiş tarih {gun}: {len(b)} bildirim (laboratuvar için geçmişe gidilebiliyor mu?)")
    for d in b[:5]:
        yaz(f"   {d.publish_datetime:%d.%m.%Y %H:%M} | {d.stock_codes} | {d.subject[:60]}")


def k_aralik_siniri():
    tamam = 0
    for gun_sayi in (7, 30, 90):
        bas = BUGUN - timedelta(days=gun_sayi)
        try:
            b = tum_sirketler(bas, BUGUN)
            yaz(f"Tüm şirketler son {gun_sayi} gün: {len(b)} bildirim")
            tamam += 1
        except Exception as e:  # noqa: BLE001
            yaz(f"Tüm şirketler son {gun_sayi} gün: HATA {type(e).__name__}: {str(e)[:150]}")
        time.sleep(2)
    if tamam == 0:
        raise RuntimeError("hiçbir aralık çalışmadı")


SONUC["kap_liste"] = dene("KAP 1: şirket listesi", k_sirket_listesi)
SONUC["kap_hisse"] = dene("KAP 2: hisse bazında son 30 gün (konu + özet)", k_hisse_30gun)
SONUC["kap_tekgun"] = dene("KAP 3: tüm şirketler tek gün + en sık konular", k_tum_tek_gun)
SONUC["kap_gecmis"] = dene("KAP 4: geçmiş tarih (Ocak 2025)", k_gecmis)
SONUC["kap_aralik"] = dene("KAP 5: uzun aralık sınırı (7/30/90 gün)", k_aralik_siniri)

# En sık konuları dosyaya da yaz (haber türü sınıflaması için)
try:
    import csv
    os.makedirs("raporlar", exist_ok=True)
    with open("raporlar/veri_deneme_kap_konular.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["zaman", "hisse", "konu", "ozet"])
        for d in SONUC.get("tek_gun", []):
            w.writerow([f"{d.publish_datetime:%Y-%m-%d %H:%M}", d.stock_codes, d.subject, (d.summary or "")[:200]])
except Exception as e:  # noqa: BLE001
    yaz(f"konu dosyası yazılamadı: {e}")

# ---------------------------------------------------------------- 2) borsapy
try:
    import borsapy as bp
except Exception as e:  # noqa: BLE001
    bp = None
    yaz(f"❌ borsapy yüklenemedi: {e}")


def b_oranlar():
    dolu = 0
    for h in HISSELER:
        t = bp.Ticker(h)
        fi = t.fast_info
        bilgi = {}
        for k in ("market_cap", "pe_ratio", "pb_ratio"):
            try:
                bilgi[k] = fi[k]
            except Exception:  # noqa: BLE001
                bilgi[k] = "?"
        try:
            inf = t.info
            bilgi["sektor"] = inf.get("sector")
            bilgi["FD/FAVÖK"] = inf.get("enterpriseToEbitda")
        except Exception as e:  # noqa: BLE001
            bilgi["sektor"] = f"HATA {type(e).__name__}"
        yaz(f"{h}: {bilgi}")
        if bilgi.get("pe_ratio") not in ("?", None) or bilgi.get("pb_ratio") not in ("?", None):
            dolu += 1
        time.sleep(1)
    if dolu == 0:
        raise RuntimeError("hiçbir hisse için oran gelmedi")


def b_takvim():
    dolu = 0
    for h in HISSELER:
        t = bp.Ticker(h)
        cal = t.calendar
        yaz(f"{h} beklenen bildirim takvimi ({len(cal)} satır):")
        for _, r in cal.head(4).iterrows():
            yaz("   " + " | ".join(str(x) for x in r.values))
        dolu += len(cal) > 0
        time.sleep(1)
    if dolu == 0:
        raise RuntimeError("takvim boş geldi")


def b_bilanco():
    for h in HISSELER:
        t = bp.Ticker(h)
        g = t.quarterly_income_stmt
        yaz(f"{h} çeyreklik gelir tablosu: {g.shape[0]} satır × {g.shape[1]} dönem; dönemler: {list(g.columns)[:5]}")
        satir = [i for i in g.index if any(s in str(i) for s in ("Satış Gelirleri", "Net Dönem Karı", "DÖNEM KARI"))][:3]
        for s in satir:
            yaz(f"   {str(s)[:45]}: " + ", ".join(str(v) for v in g.loc[s].values[:4]))
        time.sleep(1)


def b_analist():
    dolu = 0
    for h in HISSELER:
        t = bp.Ticker(h)
        a = t.analyst_price_targets
        yaz(f"{h} analist hedef: {a}")
        dolu += any(v is not None for v in (a or {}).values())
        time.sleep(1)
    if dolu == 0:
        raise RuntimeError("analist verisi boş geldi")


def b_haber():
    t = bp.Ticker("ASELS")
    n = t.news
    yaz(f"ASELS borsapy haber: {len(n)} satır")
    for _, r in n.head(5).iterrows():
        yaz("   " + " | ".join(str(x)[:70] for x in r.values))
    if len(n) == 0:
        raise RuntimeError("haber listesi boş geldi")


if bp is not None:
    SONUC["bp_oran"] = dene("borsapy 1: F/K, PD/DD, piyasa değeri, sektör", b_oranlar)
    SONUC["bp_takvim"] = dene("borsapy 2: bilanço takvimi (KAP)", b_takvim)
    SONUC["bp_bilanco"] = dene("borsapy 3: çeyreklik gelir tablosu (İş Yatırım)", b_bilanco)
    SONUC["bp_analist"] = dene("borsapy 4: analist hedef fiyat", b_analist)
    SONUC["bp_haber"] = dene("borsapy 5: KAP haber listesi", b_haber)

kap.__exit__(None, None, None)

# ---------------------------------------------------------------- özet
basarili = [k for k, v in SONUC.items() if v is True]
basarisiz = [k for k, v in SONUC.items() if v is False]
ozet = f"🔎 Veri denemesi bitti: {len(basarili)} çalıştı, {len(basarisiz)} hata" + (f" ({', '.join(basarisiz)})" if basarisiz else "")
SATIRLAR.insert(0, f"Veri deneme raporu — {BUGUN}\n{ozet}\n")
yaz("")
yaz(ozet)

os.makedirs("raporlar", exist_ok=True)
with open("raporlar/veri_deneme.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(SATIRLAR) + "\n")

tok, sohbet = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
if tok and sohbet:
    try:
        requests.post(f"https://api.telegram.org/bot{tok}/sendMessage",
                      data={"chat_id": sohbet, "text": ozet + "\nAyrıntı: raporlar/veri_deneme.txt"}, timeout=20)
    except Exception as e:  # noqa: BLE001
        print("telegram hatası:", e)
