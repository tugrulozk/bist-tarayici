# -*- coding: utf-8 -*-
"""
🔎 Temel veri denemesi (5 Aralık 2026) — canlı botlara DOKUNMAZ, test DEĞİL (yalnız veri erişimi).

Soru: temel bilgi satırı (ucuzluk, kâr büyümesi) fikrini geçmiş veride sınayabilmek için GitHub Actions'tan
İş Yatırım çeyreklik mali tablolarını (2023Q1 → 2026Q3) bütün hisseler için çekebiliyor muyuz?
Ölçülenler: başarı oranı, hisse başına süre (tüm liste için tahmin), kaç çeyrek geliyor, son çeyrek hangisi,
gerekli satırlar var mı (dönem kârı, ana ortaklık payı, özkaynak, ödenmiş sermaye), bankalar için hangi grup kodu.
Not: İş Yatırım gelir tablosu yılbaşından KÜMÜLATİF verir (Q2 = 6 aylık) → çeyreklik kâr için fark alınacak (kontrol edilir).
Çıktı: raporlar/veri_deneme_temel.txt (+ Telegram'a kısa "bitti").
"""
import os
import random
import time
import traceback

from borsapy._providers.isyatirim import IsYatirimProvider

RAPOR = "raporlar"
ORNEK_N = 40
SABIT = ["ASELS", "THYAO", "AKBNK", "GARAN", "AGESA", "EKGYO", "KCHOL", "SOKM", "METEN", "KRTEK"]
DONEMLER = [(y, p) for y in range(2026, 2022, -1) for p in (12, 9, 6, 3) if (y, p) <= (2026, 9)]   # 2026Q3 → 2023Q1 (15)
GRUPLAR = ["XI_29", "UFRS", "UFRS_K"]
ARANAN = {
    "dönem kârı": ("GELIR_TABLOSU", ["DÖNEM KARI (ZARARI)", "Dönem Net Kar/Zararı", "DÖNEM KARI"]),
    "ana ortaklık payı": ("GELIR_TABLOSU", ["Ana Ortaklık Payları", "Ana Ortaklığa Ait"]),
    "satış": ("GELIR_TABLOSU", ["Satış Gelirleri", "Hasılat"]),
    "özkaynak": ("BILANCO_PASIF", ["Özkaynaklar", "ÖZKAYNAKLAR", "Ana Ortaklığa Ait Özkaynaklar"]),
    "ödenmiş sermaye": ("BILANCO_PASIF", ["Ödenmiş Sermaye", "Sermaye"]),
}
SATIRLAR = []


def yaz(s=""):
    print(s, flush=True)
    SATIRLAR.append(str(s))


def tablo(p, sembol, ad, grup):
    parcalar = []
    for i in range(0, len(DONEMLER), 5):
        donem = DONEMLER[i:i + 5]
        df = p._fetch_financial_table(symbol=sembol, table_name=ad, financial_group=grup, periods=donem)
        if df is not None and not df.empty:
            parcalar.append(df)
    if not parcalar:
        return None
    import pandas as pd
    df = pd.concat(parcalar, axis=1)
    df = df.loc[:, ~df.columns.duplicated()]
    return df


def satir_bul(df, adlar):
    if df is None:
        return None
    for a in adlar:
        m = [i for i in df.index if isinstance(i, str) and i.strip().lower().startswith(a.lower())]
        if m:
            return m[0]
    return None


def hisse(p, sembol):
    t0 = time.time()
    for grup in GRUPLAR:
        try:
            gt = tablo(p, sembol, "GELIR_TABLOSU", grup)
        except Exception as e:  # noqa: BLE001
            gt = None
            hata = f"{type(e).__name__}: {str(e)[:80]}"
        if gt is not None and gt.notna().sum().sum() > 0:
            try:
                bp = tablo(p, sembol, "BILANCO_PASIF", grup)
            except Exception:  # noqa: BLE001
                bp = None
            return dict(sembol=sembol, grup=grup, gt=gt, bp=bp, sure=time.time() - t0)
    return dict(sembol=sembol, grup=None, sure=time.time() - t0, hata=locals().get("hata", "veri yok"))


def main():
    t0 = time.time()
    p = IsYatirimProvider()
    hepsi = sorted(set(open("hisseler.txt", encoding="utf-8").read().split()))
    random.seed(5)
    ornek = SABIT + random.sample([h for h in hepsi if h not in SABIT], ORNEK_N)
    yaz(f"Temel veri denemesi — {time.strftime('%Y-%m-%d %H:%M')} · {len(ornek)} hisse (listede toplam {len(hepsi)})")
    yaz(f"Dönemler: {DONEMLER[-1][0]}Q{DONEMLER[-1][1] // 3} → {DONEMLER[0][0]}Q{DONEMLER[0][1] // 3} ({len(DONEMLER)} çeyrek), grup sırası {GRUPLAR}")
    sonuc = []
    for s in ornek:
        try:
            r = hisse(p, s)
        except Exception as e:  # noqa: BLE001
            r = dict(sembol=s, grup=None, sure=0, hata=f"{type(e).__name__}: {str(e)[:80]}")
        sonuc.append(r)
        if r["grup"] is None:
            yaz(f"  ❌ {s}: {r.get('hata')}")
            continue
        gt, bp = r["gt"], r["bp"]
        dolu = [c for c in gt.columns if gt[c].notna().sum() >= 2]
        bul = {k: satir_bul(gt if tb == "GELIR_TABLOSU" else bp, adlar) for k, (tb, adlar) in ARANAN.items()}
        kar = bul["dönem kârı"]
        kar_s = ""
        if kar:
            seri = gt.loc[kar, [c for c in ("2026Q3", "2026Q2", "2026Q1", "2025Q4") if c in gt.columns]]
            kar_s = " · kâr " + ", ".join(f"{c} {v / 1e6:,.0f} mn" for c, v in seri.items() if v == v)
        eksik = [k for k, v in bul.items() if v is None]
        r.update(dolu=len(dolu), son=max(dolu) if dolu else None, eksik=eksik)
        yaz(f"  ✅ {s} [{r['grup']}] {r['sure']:.1f} sn · {len(dolu)} çeyrek dolu, son {r['son']} · eksik satır: {', '.join(eksik) or 'yok'}{kar_s}")
    ok = [r for r in sonuc if r["grup"]]
    yaz("")
    yaz(f"ÖZET: {len(ok)}/{len(sonuc)} hissede veri geldi · ort. {sum(r['sure'] for r in sonuc) / len(sonuc):.1f} sn/hisse"
        f" → {len(hepsi)} hisse için tek sırada ~{sum(r['sure'] for r in sonuc) / len(sonuc) * len(hepsi) / 60:.0f} dk")
    from collections import Counter
    yaz("  grup: " + str(Counter(r["grup"] for r in ok)))
    yaz("  son çeyrek: " + str(Counter(r.get("son") for r in ok)))
    yaz("  çeyrek sayısı: " + str(Counter(r.get("dolu") for r in ok)))
    yaz("  eksik satırlar: " + str(Counter(e for r in ok for e in r.get("eksik", []))))
    # satır adları örneği (sanayi + banka) — eşleşme kurallarını yazmak için
    for ornek_s in ("ASELS", "AKBNK"):
        r = next((x for x in ok if x["sembol"] == ornek_s), None)
        if r:
            yaz("")
            yaz(f"{ornek_s} [{r['grup']}] gelir tablosu satırları: " + " | ".join(str(i) for i in r["gt"].index[:60]))
            if r["bp"] is not None:
                yaz(f"{ornek_s} bilanço (pasif) satırları: " + " | ".join(str(i) for i in r["bp"].index[:60]))
    # kümülatif mi? ASELS satış: Q4 > Q3 > Q2 > Q1 aynı yıl içinde artıyorsa kümülatif
    r = next((x for x in ok if x["sembol"] == "ASELS"), None)
    if r:
        sat = satir_bul(r["gt"], ARANAN["satış"][1])
        if sat:
            v = r["gt"].loc[sat, [c for c in ("2025Q1", "2025Q2", "2025Q3", "2025Q4") if c in r["gt"].columns]]
            yaz("")
            yaz("ASELS 2025 satış (kümülatif mi?): " + ", ".join(f"{c} {x / 1e9:,.1f} mr" for c, x in v.items()))
    yaz("")
    yaz(f"Süre: {(time.time() - t0) / 60:.1f} dk")
    os.makedirs(RAPOR, exist_ok=True)
    with open(os.path.join(RAPOR, "veri_deneme_temel.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(SATIRLAR) + "\n")
    tok, sohbet = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if tok and sohbet:
        try:
            import requests
            requests.post(f"https://api.telegram.org/bot{tok}/sendMessage",
                          data={"chat_id": sohbet, "text": "🔎 Temel veri denemesi bitti. Ayrıntı: raporlar/veri_deneme_temel.txt"}, timeout=20)
        except Exception as e:  # noqa: BLE001
            print("telegram hatası:", e)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        raise
