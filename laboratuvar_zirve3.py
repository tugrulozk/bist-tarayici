# -*- coding: utf-8 -*-
"""
🧪🏔🚪 lab-z3 (10 Aralık 2026) — 52h zirve kırılımında ÇIKIŞ kuralı. Canlı botlara DOKUNMAZ.

━━━ ÖNCEDEN KAYITLI KURALLAR (10 Ara 2026 15:55, veri İNMEDEN yazıldı) ━━━
Sinyal  : lab-z1 Z1 (kapanış > önceki 252 günün en yükseği, dün değildi; 20 iş günü soğuma; ≥10 mn TL likidite;
          bedelsiz/hata günü (|getiri| > %11) d..d+20 içinde olan sinyal atılır). Giriş = sinyal günü kapanışı.
Çıkışlar (hepsi aynı sinyaller):
  X1 5 gün sonra kapanışta · X2 10 gün · X3 20 gün
  X4 stop = giriş − 2×ATR14 (gün içi en düşük değerse stop fiyatından; stopun altında açılırsa açılıştan), en fazla 20 gün
  X5 kapanış, sinyaldeki 52h zirve seviyesinin altına inerse o kapanışta, en fazla 20 gün
Ölçü    : işlem başına fazla getiri = (çıkış/giriş − 1) − (aynı tutma süresinde evren ortalama getirisi) − %0,3 maliyet (puan).
          Eldeki süre dışında nakit = fazla getiri 0. t-değeri gün bazında (sinyal günü ortalaması).
KARAR   : en yüksek ortalamalı çıkış, X1'den (aynı sinyaller, eşleştirilmiş) en az +0,5 puan iyi VE t ≥ 2,5 VE iki yarıda
          da > X1 ise seçilir; değilse X1 (5 gün) kalır.
Bilgi   : ortalama tutma günü; kazanan oranı; işlem başına mutlak getiri; 💪 içinde aynı tablo.
Deneme  : SAHTE=1 (rastgele yürüyüş; hepsi ≈ −0,3 maliyet çıkmalı).
Çıktı   : raporlar/lab_zirve3_ozet.txt
"""
import os

import numpy as np
import pandas as pd

import laboratuvar_zirve as Z

RAPOR = "raporlar"
MAL = 0.3
SAT = []


def yaz(s=""):
    print(s, flush=True)
    SAT.append(str(s))


def v(x, b=2):
    return "—" if x is None or not np.isfinite(x) else f"{x:+.{b}f}".replace(".", ",")


def main():
    O, H, L, C, V = Z.veri()
    yaz("🧪🏔🚪 lab-z3 · 52h zirve kırılımında çıkış kuralı (10 Ara 2026)" + (" · ⚠️ SAHTE" if os.environ.get("SAHTE") == "1" else ""))
    r1 = C.pct_change(fill_method=None)
    bozuk = (r1.abs() > 0.11).astype(float)
    boz20 = bozuk[::-1].rolling(21, min_periods=1).max()[::-1].fillna(0).astype(bool)
    evren = (V.rolling(20, min_periods=15).mean().shift(1) >= Z.LIK_MIN) & (C.notna().cumsum() >= 260) & C.notna()
    temiz = evren & ~boz20
    z252 = H.rolling(252, min_periods=240).max().shift(1)
    Z1 = (C > z252) & (C.shift(1) <= z252.shift(1))
    Z1 = Z.soguma(Z1.fillna(False) & temiz, Z.SOGUMA)
    a14 = Z.atr(H, L, C, 14)
    Cn, Ln, On = C.to_numpy(), L.to_numpy(), O.to_numpy()
    # evren ortalama birikimli getiri: ort(C[t+k]/C[t]) − 1, k=1..20
    U = {k: ((C.shift(-k) / C - 1).where(temiz).mean(axis=1) * 100).to_numpy() for k in range(1, 21)}
    gg = (C / C.shift(126) - 1) * 100
    gg_rel = gg.sub(gg.where(temiz).median(axis=1), axis=0)
    kay = []
    idx = np.argwhere(Z1.to_numpy())
    for i, j in idx:
        if i + 20 >= len(C):
            continue
        gir = Cn[i, j]
        if not np.isfinite(gir):
            continue
        sonuc = {}
        for ad, k in (("X1", 5), ("X2", 10), ("X3", 20)):
            sonuc[ad] = ((Cn[i + k, j] / gir - 1) * 100 - U[k][i] - MAL, k)
        a = a14.iat[i, j]
        stop = gir - 2 * a if np.isfinite(a) else -np.inf
        cik, kk = None, 20
        for d in range(1, 21):
            if Ln[i + d, j] <= stop:
                ac = On[i + d, j]
                cik, kk = (min(stop, ac) if np.isfinite(ac) else stop), d   # stopun altında açılırsa açılıştan
                break
        if cik is None:
            cik = Cn[i + 20, j]
        sonuc["X4"] = ((cik / gir - 1) * 100 - U[kk][i] - MAL, kk)
        zz = z252.iat[i, j]
        cik, kk = None, 20
        for d in range(1, 21):
            if Cn[i + d, j] < zz:
                cik, kk = Cn[i + d, j], d
                break
        if cik is None:
            cik = Cn[i + 20, j]
        sonuc["X5"] = ((cik / gir - 1) * 100 - U[kk][i] - MAL, kk)
        sat = dict(gun=C.index[i], sembol=C.columns[j], gg=gg_rel.iat[i, j])
        for ad, (f, k) in sonuc.items():
            sat[ad], sat[ad + "_gun"] = f, k
        kay.append(sat)
    df = pd.DataFrame(kay).dropna(subset=["X1", "X2", "X3", "X4", "X5"])
    yaz(f"Sinyal: {len(df)} · {df.gun.min().date()} → {df.gun.max().date()}")
    gunler = sorted(df.gun.unique())
    yari = set(gunler[: len(gunler) // 2])

    def tablo(d, baslik):
        yaz(f"\n{baslik} (n {len(d)})")
        en_iyi, en_m = "X1", -1e9
        for ad, ac in (("X1", "5 gün"), ("X2", "10 gün"), ("X3", "20 gün"), ("X4", "2×ATR stop, ≤20 gün"), ("X5", "zirve altına kapanışta çık, ≤20 gün")):
            g = d.groupby("gun")[ad].mean()
            m, t = g.mean(), g.mean() / (g.std(ddof=1) / np.sqrt(len(g)))
            yaz(f"  {ad} {ac}: işlem başına {v(m)} puan (t {v(t, 1)}) · kazanan %{(d[ad] > 0).mean() * 100:.0f} · ort tutma {d[ad + '_gun'].mean():.1f} gün")
            if m > en_m:
                en_iyi, en_m = ad, m
        return en_iyi

    en = tablo(df, "Tüm 🏔 sinyaller")
    if en == "X1":
        yaz("\nKARAR: en iyi X1 → 5 gün kuralı kalır")
    else:
        fark = df.groupby("gun").apply(lambda g: (g[en] - g.X1).mean())
        m, t = fark.mean(), fark.mean() / (fark.std(ddof=1) / np.sqrt(len(fark)))
        y1 = fark[[g in yari for g in fark.index]].mean()
        y2 = fark[[g not in yari for g in fark.index]].mean()
        gec = m >= 0.5 and t >= 2.5 and y1 > 0 and y2 > 0
        yaz(f"\nKARAR: en iyi {en} · X1'e göre {v(m)} puan (t {v(t, 1)}) · 1. yarı {v(y1)} / 2. yarı {v(y2)} → "
            + (f"✅ {en} SEÇİLDİ" if gec else "❌ yeterince üstün değil → X1 (5 gün) kalır"))
    tablo(df[df.gg >= 10], "Bilgi: yalnız 💪 (6 ay göreli güç ≥ +10)")
    os.makedirs(RAPOR, exist_ok=True)
    ad = "lab_zirve3_sahte.txt" if os.environ.get("SAHTE") == "1" else "lab_zirve3_ozet.txt"
    with open(f"{RAPOR}/{ad}", "w", encoding="utf-8") as f:
        f.write("\n".join(SAT) + "\n")


if __name__ == "__main__":
    main()
