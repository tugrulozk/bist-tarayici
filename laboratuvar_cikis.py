# -*- coding: utf-8 -*-
"""
# SONUÇ (12 Ara ~21:32): GEÇMEDİ — 20 gün (canlı) en iyi: Sharpe 2,21 / toplam +%128; 10 gün 0,87 / +%34; 5 gün 1,68 / +%82. Fikir 12 elendi, canlı kural kalır.
🧪⏱ ⭐ tutma süresi laboratuvarı (lab-c1, 12 Aralık 2026) — canlı botlara DOKUNMAZ.

━━━ ÖNCEDEN KAYITLI KURALLAR (12 Ara 2026 ~21:28 yazıldı [saat düzeltmesi: commit ea2f1ee 21:30], sonuç görülmeden; sonradan DEĞİŞTİRİLMEZ) ━━━
Soru    : ⭐ avantajı çoğunlukla ilk 5-10 günde geliyor (lab-d3 bilgi: 5g +0,85 · 10g +0,94). Canlı çıkış kuralı "sabit 2×ATR stop,
          en geç 20. gün". Daha kısa tutmak (5 ya da 10 gün) portföy sonucunu iyileştirir mi? (fikir havuzu 12; kullanıcı 11 Ara:
          "önümüzdeki 5 gün hangi stopu izleyeyim?")
Sinyal  : ⭐ = 💪 güçlü (gg126 ≥ +10, grup 'guclu') + 🌊 NW alt bant ana destekte + 🚨 DEĞİL (gün getirisi − günün medyanı > −5;
          lab-d3 ile aynı). Kaynak: raporlar/lab_destek_sinyaller.csv.gz.
Ortak   : lab-a1 simülatörü (laboratuvar_atr.simule): giriş sinyal günü KAPANIŞI, öncelik 6 ay göreli güç, en çok 10 hisse, eşit TL,
          maliyet %0,15 tek yön, tavan/taban kilidi, nakit faizsiz. Stop hepsinde aynı: alış − 2×ATR, sabit; gün içi değerse stoptan,
          boşlukla altında açılırsa açılıştan.
Kurallar (yalnız bu üçü):
  B    kıyas (CANLI)   : en geç 20. gün kapanışında çık
  C10  10 gün          : en geç 10. gün kapanışında çık
  C5   5 gün           : en geç 5. gün kapanışında çık
Dönemler: lab-a1 ile aynı — geliştirme iki yarı (Y1, Y2) · KİLİTLİ 2025-12-01 → sonu (en sonda okunur). "Tüm dönem" tek portföy.
Geçme (C5 ya da C10 için dördü birden):
  Ö1 tüm dönem Sharpe > B
  Ö2 üç dönemin (Y1, Y2, kilitli) en az ikisinde Sharpe > B
  Ö3 tüm dönem getirisi ≥ B − 5 puan
  Ö4 aynı kural, aynı günlerde aynı sayıda RASTGELE güçlü likit hisseyle 20 kez: gerçek tüm dönem getirisi en az 18'ini geçer
Karar   : ikisi geçerse tüm dönem Sharpe'ı yüksek olan hafta sonu kural adayı olur (canlıya kullanıcı onayıyla). Hiçbiri geçmezse canlı
          kural (20 gün) kalır, "süreyi kısalt" fikri (fikir 12) ELENİR; 3/7/15 gün gibi başka süreler denenmez.
Uyarı   : lab-a1 aynı dönemleri gördü (B orada da vardı) → kilitli dönem tam "görülmemiş" değil. Bugünkü hisse listesi (borsadan
          çıkanlar yok) → biraz iyimser. Bu haftanın 2. testi.
Çıktı   : raporlar/lab_cikis_ozet.txt (+ Telegram'a kısa "bitti").
"""
import datetime as dt
import os
import time

import numpy as np
import pandas as pd

import laboratuvar_atr as LA
import laboratuvar_sistem as LS

RAPOR = "raporlar"
KURALLAR = {
    "B":   dict(ad="20 gün (canlı)", gun=20, atr=2.0),
    "C10": dict(ad="10 gün", gun=10, atr=2.0),
    "C5":  dict(ad="5 gün", gun=5, atr=2.0),
}
ADAYLAR = ("C10", "C5")
RASTGELE_N, RASTGELE_GEC, GETIRI_TOLERANS = 20, 18, 5.0
KILIT_BAS, GELISTIRME_BIT = pd.Timestamp("2025-12-01"), pd.Timestamp("2025-11-30")
SATIRLAR = []


def yaz(s=""):
    print(s, flush=True)
    SATIRLAR.append(str(s))


def satir(kod, m):
    yz = LA.yz
    if m is None:
        return f"    {kod:<4} {KURALLAR[kod]['ad']:<15}: veri az"
    return (f"    {kod:<4} {KURALLAR[kod]['ad']:<15}: toplam %{yz(m['top'])} · en büyük düşüş %{yz(m['dd'])} · Sharpe {yz(m['sharpe'], 2)}"
            f" · işlem {m['isl']} · kazanan %{yz(m['kazan'], 0).lstrip('+')} (ort {yz(m['ort_kaz'])} / {yz(m['ort_kay'])})"
            f" · ort {yz(m['ort_gun'], 0).lstrip('+')} gün · stopla çıkış {m['stop_n']}")


def yildiz(d):
    rel = d["gun_get"] - d.groupby("gun")["gun_get"].transform("median")
    return d[(d["grup"] == "guclu") & (d["a_NW_alt_bant"] == True) & ~(rel <= -5)].copy()  # noqa: E712


def main(veri_fonk=None):
    t0 = time.time()
    d = LS.sinyaller_oku(os.path.join(RAPOR, "lab_destek_sinyaller.csv.gz"))
    s = yildiz(d)
    aday = s[["gun", "sembol", "oncelik"]]
    semboller = sorted(set(open("hisseler.txt", encoding="utf-8").read().split()) | set(d["sembol"]))
    veri = (veri_fonk or LS.fiyat_indir)(semboller + ["XU100.IS"], dt.date(2024, 1, 1))
    xu_df = veri.pop("XU100.IS", None)
    O, H, L, C, V, ATR = LS.matrisle(veri)
    XU = xu_df["Close"].reindex(C.index).ffill() if xu_df is not None else C.mean(axis=1)
    lik = (V.rolling(20, min_periods=10).mean().shift(1) >= 5e6)
    gg_mat = ((C / C.shift(126) - 1).sub((XU / XU.shift(126) - 1), axis=0) * 100).shift(1)
    bas, bit = max(s["gun"].min(), C.index[0]), C.index[-1]
    orta = bas + (GELISTIRME_BIT - bas) / 2
    yaz(f"⭐ tutma süresi laboratuvarı (lab-c1) — {dt.date.today()} · {C.shape[1]} hisse · veri {time.time() - t0:.0f} sn")
    yaz(f"Sinyal: ⭐ (💪 + 🌊 NW, 🚨 değil) · {len(s)} sinyal, {s['gun'].nunique()} gün · {bas:%Y-%m-%d} → {bit:%Y-%m-%d}")
    yaz("Ortak: en çok 10 hisse, eşit TL, giriş sinyal günü kapanışı, stop alış − 2×ATR sabit, maliyet %0,15 tek yön, tavan/taban kilidi")

    donemler = {"Y1": (bas, orta), "Y2": (orta + pd.Timedelta(days=1), GELISTIRME_BIT), "KL": (KILIT_BAS, bit)}
    sonuc = {}
    for dn, baslik in (("Y1", "GELİŞTİRME 1. yarı"), ("Y2", "GELİŞTİRME 2. yarı")):
        a = aday[(aday["gun"] >= donemler[dn][0]) & (aday["gun"] <= donemler[dn][1])]
        yaz("")
        yaz(f"━━━ {baslik} {donemler[dn][0]:%Y-%m-%d} → {donemler[dn][1]:%Y-%m-%d} · sinyal {len(a)} ━━━")
        sonuc[dn] = {k: LA.ozet(*LA.simule(a, O, H, L, C, ATR, r, *donemler[dn])) for k, r in KURALLAR.items()}
        for k in KURALLAR:
            yaz(satir(k, sonuc[dn][k]))

    yaz("")
    yaz(f"━━━ TÜM DÖNEM {bas:%Y-%m-%d} → {bit:%Y-%m-%d} (tek portföy) + 🎲 rastgele güçlü hisse ({RASTGELE_N} kez) ━━━")
    tum, rast = {}, {}
    for k, r in KURALLAR.items():
        tum[k] = LA.ozet(*LA.simule(aday, O, H, L, C, ATR, r, bas, bit))
        g = tum[k]["top"] if tum[k] else np.nan
        pl = []
        for i in range(RASTGELE_N):
            pa = LS.plasebo_adaylar(s, C, gg_mat, lik, True, 2000 + i)
            m = LS.olc(LA.simule(pa, O, H, L, C, ATR, r, bas, bit)[0])
            if m is not None:
                pl.append(m["top"])
        pl = np.array(pl)
        rast[k] = (int((pl < g).sum()), len(pl), np.median(pl) if len(pl) else np.nan)
        yaz(satir(k, tum[k]))
        yaz(f"         🎲 rastgele medyan %{LA.yz(rast[k][2])} · gerçek, {rast[k][1]} rastgele koşudan {rast[k][0]} tanesini geçti")

    a = aday[aday["gun"] >= KILIT_BAS]
    yaz("")
    yaz(f"━━━ 🔒 KİLİTLİ DÖNEM {KILIT_BAS:%Y-%m-%d} → {bit:%Y-%m-%d} · sinyal {len(a)} (en sonda okunur) ━━━")
    sonuc["KL"] = {k: LA.ozet(*LA.simule(a, O, H, L, C, ATR, r, KILIT_BAS, bit)) for k, r in KURALLAR.items()}
    for k in KURALLAR:
        yaz(satir(k, sonuc["KL"][k]))

    yaz("")
    yaz("━━━ KARAR (önceden yazılan ölçütler) ━━━")
    B = tum["B"]
    gecen = []
    for k in ADAYLAR:
        x = tum[k]
        o1 = bool(x and B and x["sharpe"] > B["sharpe"])
        donem = [bool(sonuc[dn][k] and sonuc[dn]["B"] and sonuc[dn][k]["sharpe"] > sonuc[dn]["B"]["sharpe"]) for dn in ("Y1", "Y2", "KL")]
        o2 = sum(donem) >= 2
        o3 = bool(x and B and x["top"] >= B["top"] - GETIRI_TOLERANS)
        o4 = rast[k][0] >= RASTGELE_GEC
        ok = o1 and o2 and o3 and o4
        if ok:
            gecen.append(k)
        e = lambda b: "✅" if b else "❌"
        yaz(f"  {k} {KURALLAR[k]['ad']}: Ö1 Sharpe {LA.yz(x['sharpe'] if x else np.nan, 2)} > B {LA.yz(B['sharpe'] if B else np.nan, 2)} {e(o1)} · "
            f"Ö2 dönem {sum(donem)}/3 (Y1 {e(donem[0])} Y2 {e(donem[1])} kilitli {e(donem[2])}) {e(o2)} · "
            f"Ö3 getiri {LA.yz(x['top'] if x else np.nan)} ≥ B−5 {e(o3)} · Ö4 rastgele {rast[k][0]}/{rast[k][1]} {e(o4)} → {'GEÇTİ' if ok else 'GEÇMEDİ'}")
    if gecen:
        sec = max(gecen, key=lambda k: tum[k]["sharpe"])
        yaz(f"  SONUÇ: geçen {', '.join(gecen)} · aday: {sec} {KURALLAR[sec]['ad']} → hafta sonu kural adayı (kullanıcı onayıyla)")
    else:
        yaz("  SONUÇ: hiçbiri geçmedi → canlı kural (2×ATR, en geç 20 gün) kalır; fikir 12 ELENDİ")
    yaz(f"Süre: {(time.time() - t0) / 60:.1f} dk")
    os.makedirs(RAPOR, exist_ok=True)
    with open(os.path.join(RAPOR, "lab_cikis_ozet.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(SATIRLAR) + "\n")
    tok, sohbet = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if tok and sohbet:
        try:
            import requests
            requests.post(f"https://api.telegram.org/bot{tok}/sendMessage",
                          data={"chat_id": sohbet, "text": "🧪⏱ ⭐ tutma süresi laboratuvarı bitti. Ayrıntı: raporlar/lab_cikis_ozet.txt"}, timeout=20)
        except Exception as e:  # noqa: BLE001
            print("telegram hatası:", e)


if __name__ == "__main__":
    main()
