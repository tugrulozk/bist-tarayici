# -*- coding: utf-8 -*-
"""
🧪🚀 Trend durumu laboratuvarı (lab-k4, 7 Aralık 2026) — canlı botlara DOKUNMAZ.

━━━ ÖNCEDEN KAYITLI KURALLAR (7 Ara 2026 19:25, kullanıcı onayı 19:20 "evet"; sonuç görüldükten sonra DEĞİŞTİRİLMEZ) ━━━
Soru    : kırılan hisse günlük grafikte trendin içindeyse kırılım daha mı iyi? (Kırılımda işe yarayan tek bilgi 💪 hisse
          gücüydü = trend içindeki hisse; aynı fikrin kullanıcının TradingView'de kullandığı iki ölçüsü.)
Bilgiler (her biri AYRI; ikisi birlikte → t eşiği 2,4):
  🟢 Supertrend (10, 3, hl2) günlük: sinyal gününden ÖNCEKİ gün kapanışında yön yukarı (yeşil).
  ☁️ Ichimoku (9, 26, 52, 26) günlük: sinyal gününden ÖNCEKİ gün kapanışı bulutun (Senkou A/B, 26 gün ileri kaydırılmış) üstünde.
  (Önceki gün kullanılır: sinyal anında bilinmeyen bilgi kullanılmasın.)
Sinyaller: lab_kirilim_sinyaller, 🚀 + 🔸, zayıf hisse hariç (lab-k3 ile aynı küme).
Ölçü    : fe_k5 = sinyal günü kapanışından 5. gün, tüm hisselere göre (puan).
Dönemler: geliştirme başı → 2025-11-30 iki yarı (Y1, Y2) · KİLİTLİ 2025-12-01 → sonu.
Geçme (dördü birden): Ö1 tüm dönemde VE üç dönemin ≥2'sinde bilgisi olan > olmayan · Ö2 gün bazlı t ≥ +2,4 ·
  Ö3 ≥ 100 sinyal bilgiyi taşıyor · Ö4 💪 güçlü hisselerin içinde de fark > 0 (canlı bot artık yalnız 💪 bildiriyor).
Karar   : geçen → kırılım mesajına BİLGİ satırı adayı (sinyal engellenmez). Geçmeyen ELENİR; parametreler değiştirilmez.
Boru hattı denemesi: aynı çalışmada önce bilgi KARIŞTIRILARAK sınanır (anlamlı çıkmamalı), sonra gerçek.
Yerel deneme: SAHTE=1 → rastgele fiyatlarla (internet yok).
Çıktı: raporlar/lab_trend_ozet.txt
"""
import datetime as dt
import os
import time

import numpy as np
import pandas as pd

import laboratuvar_kirilim3 as K3

K3.T_MIN = 2.4
_yaz0 = K3.yaz
K3.yaz = lambda x="": _yaz0(str(x).replace("≥ +2,5", "≥ +2,4"))   # rapor yazısı: eşik 2,4 (iki fikir)
RAPOR = "raporlar"
SAHTE = os.environ.get("SAHTE") == "1"


def rma(x, n):
    return x.ewm(alpha=1 / n, adjust=False).mean()


def supertrend_yukari(df, n=10, k=3.0):
    h, l, c = df["High"], df["Low"], df["Close"]
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    atr = rma(tr, n)
    hl2 = (h + l) / 2
    ust0, alt0 = (hl2 + k * atr).to_numpy(), (hl2 - k * atr).to_numpy()
    cc = c.to_numpy()
    ust, alt = ust0.copy(), alt0.copy()
    yon = np.ones(len(cc))
    for i in range(1, len(cc)):
        alt[i] = alt0[i] if (alt0[i] > alt[i - 1] or cc[i - 1] < alt[i - 1]) else alt[i - 1]
        ust[i] = ust0[i] if (ust0[i] < ust[i - 1] or cc[i - 1] > ust[i - 1]) else ust[i - 1]
        if yon[i - 1] == -1 and cc[i] > ust[i - 1]:
            yon[i] = 1
        elif yon[i - 1] == 1 and cc[i] < alt[i - 1]:
            yon[i] = -1
        else:
            yon[i] = yon[i - 1]
    s = pd.Series((yon == 1).astype(float), index=df.index)
    s.iloc[:n] = np.nan
    return s


def bulut_ustu(df, a=9, b=26, c=52, kay=26):
    h, l, k = df["High"], df["Low"], df["Close"]
    tenkan = (h.rolling(a).max() + l.rolling(a).min()) / 2
    kijun = (h.rolling(b).max() + l.rolling(b).min()) / 2
    spa = ((tenkan + kijun) / 2).shift(kay)
    spb = ((h.rolling(c).max() + l.rolling(c).min()) / 2).shift(kay)
    ust = pd.concat([spa, spb], axis=1).max(axis=1)
    s = (k > ust).astype(float)
    s[ust.isna()] = np.nan
    return s


def sahte_veri(semboller, bas):
    rng = np.random.default_rng(4)
    gunler = pd.bdate_range(bas, "2026-12-01")
    out = {}
    for s in semboller:
        c = 10 * np.exp(np.cumsum(rng.normal(0, 0.02, len(gunler))))
        h, l = c * (1 + rng.uniform(0, 0.02, len(c))), c * (1 - rng.uniform(0, 0.02, len(c)))
        out[s] = pd.DataFrame({"Open": c, "High": h, "Low": l, "Close": c, "Volume": 1e6}, index=gunler)
    return out


def main():
    t0 = time.time()
    ks = pd.read_csv(os.path.join(RAPOR, "lab_kirilim_sinyaller.csv.gz"), low_memory=False)
    ks = ks[ks["kademe"].isin(["guclu", "hacimsiz"]) & (ks["grup"] != "zayif")].copy()
    ks["gun"] = pd.to_datetime(ks["gun"])
    semboller = sorted(ks["sembol"].unique())
    bas = (ks["gun"].min() - pd.Timedelta(days=200)).date()
    if SAHTE:
        veri = sahte_veri(semboller, bas)
    else:
        from laboratuvar_sistem import fiyat_indir
        veri = fiyat_indir(semboller, bas)
    K3.yaz(f"Trend durumu laboratuvarı (lab-k4) — {dt.date.today()} · {len(ks)} kırılım sinyali (🚀 + 🔸, zayıf hariç) · "
           f"fiyat verisi {len(veri)}/{len(semboller)} hisse{' (SAHTE)' if SAHTE else ''}")
    K3.yaz("Ölçü: sinyal günü kapanışından 5. gün, tüm hisselere göre (puan). Her bilgi ayrı, t eşiği 2,4. Bilgi = önceki gün kapanışı.")
    st, ic = {}, {}
    for s, df in veri.items():
        if len(df) < 120:
            continue
        st[s] = supertrend_yukari(df).shift(1)       # önceki günün durumu sinyal gününe
        ic[s] = bulut_ustu(df).shift(1)
    def esle(tablo, d):
        v = []
        for s, g in zip(d["sembol"], d["gun"]):
            seri = tablo.get(s)
            if seri is None:
                v.append(np.nan); continue
            i = seri.index.searchsorted(g, side="right") - 1      # sinyal günü (ya da öncesi son gün)
            v.append(seri.iloc[i] if i >= 0 else np.nan)
        return pd.Series(v, index=d.index, dtype="float")
    ks["st_"] = esle(st, ks)
    ks["ic_"] = esle(ic, ks)
    K3.yaz(f"Eşleşen: Supertrend {ks['st_'].notna().sum()} · Ichimoku {ks['ic_'].notna().sum()} sinyal")
    rng = np.random.default_rng(11)
    sonuc = {}
    for ad, kol in (("🟢 Supertrend (10, 3) günlük yeşil", "st_"), ("☁️ Ichimoku: fiyat günlük bulutun üstünde", "ic_")):
        d = ks.dropna(subset=[kol]).copy()
        d["b_"] = rng.permutation(d[kol].to_numpy())
        K3.yaz("")
        K3.yaz(f"── KARIŞTIRILMIŞ DENEME (anlamlı çıkmamalı) · {ad}")
        K3.sina(ad + " [karışık]", d)
        d["b_"] = d[kol]
        K3.yaz("")
        K3.yaz(f"══ GERÇEK · {ad}")
        sonuc[ad] = K3.sina(ad, d)
    K3.yaz("")
    K3.yaz("SONUÇ: " + " · ".join(f"{a}: {'GEÇTİ' if g else 'GEÇMEDİ'}" for a, g in sonuc.items()))
    K3.yaz(f"Süre: {(time.time() - t0) / 60:.1f} dk")
    if not SAHTE:
        with open(os.path.join(RAPOR, "lab_trend_ozet.txt"), "w", encoding="utf-8") as fh:
            fh.write("\n".join(K3.SATIRLAR) + "\n")


if __name__ == "__main__":
    main()
