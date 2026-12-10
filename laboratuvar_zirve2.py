# -*- coding: utf-8 -*-
"""
🧪🏔⏱ lab-z2 (10 Aralık 2026) — 52 haftalık zirve kırılımında GİRİŞ ZAMANI. Canlı botlara DOKUNMAZ.

━━━ ÖNCEDEN KAYITLI KURALLAR (10 Ara 2026 14:40, veri İNMEDEN yazıldı) ━━━
Soru    : lab-z1'de 🏔 (kapanış 52h zirvenin üstünde) GEÇTİ, ama giriş = sinyal günü kapanışı. Gün içinde kırıldığı
          saatte almak daha mı iyi? (Erken alınca tutanlardan fazla kazanılır ama kapanışa kadar geri düşenler de alınır.)
Veri    : Yahoo saatlik (60 dk, son ~730 gün) + günlük (2022-06 →). hisseler.txt. Hayatta kalma yanlılığı var.
Evren   : önceki 20 gün ort. işlem tutarı ≥ 10 mn TL; ≥ 260 gün günlük geçmiş. |günlük getiri| > %11 = bedelsiz/hata:
          d..d+5 içinde böyle gün varsa olay atılır.
OLAY    : d günü, z = önceki 252 günün en yüksek (günlük H, d−252..d−1); dünkü kapanış ≤ dünkü z (zaten üstünde değil).
          Gün içinde KAPANIŞI z'yi geçen İLK saatlik mum = kırılım; giriş_erken = o mumun kapanışı.
          tuttu = günlük kapanış C[d] > z (= lab-z1 sinyali). Aynı hissede olaydan sonra 20 iş günü yeni olay yok.
İKİ YOL (olay başına, maliyet %0,3 her işlem):
  E1 erken    : her olayda giriş_erken'den al, d+5 kapanışında sat.  fazla = C[d+5]/giriş_erken − 1 − U − 0,3
  E2 kapanış  : yalnız tuttu ise C[d]'den al, d+5'te sat.             fazla = C[d+5]/C[d] − 1 − U − 0,3; tutmadıysa 0
  U = aynı gün evrenin ortalama 5 günlük getirisi (C[d+5]/C[d]−1). Fark = E1 − E2 (olay başına, puan).
GEÇME (erken giriş için; dördü birden): Ö1 ort fark ≥ +0,5 ve t ≥ 2,5 (gün bazında) · Ö2 iki yılın ikisinde > 0
          · Ö3 n ≥ 200 olay. Geçmezse: KAPANIŞ girişi kalır (canlıda 🏔 sinyali 17:30 civarı).
Bilgi   : tutma oranı; yalnız tutanlarda erken − kapanış; kırılım saatine göre; tutmayanların 5 günü; lab-z1 bu 2 yılda.
Deneme  : SAHTE=1 rastgele yürüyüş (fark ≈ −maliyet farkı, yani küçük eksi çıkmalı).
Çıktı   : raporlar/lab_zirve2_ozet.txt
DÜZELTME (10 Ara 15:15, ilk sonuç GÖRÜLDÜKTEN sonra, yalnız veri tutarlılığı; kural/eşik DEĞİŞMEDİ):
          Yahoo saatlik veri temettü/bedelsize göre düzeltilmemiş, günlük veri düzeltilmiş → saatlik fiyat düzeltilmiş
          52h zirvenin üstünde görünüp sahte "kırılım" üretti (olayların %60'ı 10:00'da; tutmayanlar −9,5 puan).
          Çözüm: her günün saatlik fiyatları, o günün günlük kapanışı / son saatlik kapanış oranıyla ölçeklenir.
"""
import os
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd

RAPOR = "raporlar"
MALIYET = 0.3
SAT = []


def yaz(s=""):
    print(s, flush=True)
    SAT.append(str(s))


def v(x, b=2):
    return "—" if x is None or not np.isfinite(x) else f"{x:+.{b}f}".replace(".", ",")


def indir(semboller):
    import yfinance as yf

    def tek(s):
        for deneme in range(3):
            try:
                t = yf.Ticker(s + ".IS")
                g = t.history(start="2022-06-01", interval="1d", auto_adjust=True)
                h = t.history(period="730d", interval="60m", auto_adjust=True)
                if g is None or h is None or len(g) < 300 or len(h) < 100:
                    return s, None, None
                g = g[["Open", "High", "Low", "Close", "Volume"]].dropna()
                g.index = (g.index.tz_localize(None) if g.index.tz is not None else g.index).normalize()
                h = h[["Close"]].dropna()
                h.index = h.index.tz_convert("Europe/Istanbul").tz_localize(None) if h.index.tz is not None else h.index
                return s, g[~g.index.duplicated(keep="last")], h[~h.index.duplicated(keep="last")]
            except Exception:  # noqa: BLE001
                time.sleep(2 * (deneme + 1))
        return s, None, None

    with ThreadPoolExecutor(8) as ex:
        sonuc = list(ex.map(tek, semboller))
    return {s: (g, h) for s, g, h in sonuc if g is not None}


def sahte():
    rng = np.random.default_rng(5)
    gunler = pd.bdate_range("2022-06-01", "2026-12-09")
    out = {}
    for i in range(200):
        saat = rng.normal(0, 0.009, (len(gunler), 8))
        yol = 10 * np.exp(np.cumsum(saat.ravel())).reshape(saat.shape)
        C = pd.Series(yol[:, -1], gunler)
        H = pd.Series(yol.max(axis=1) * 1.002, gunler)
        g = pd.DataFrame({"Open": yol[:, 0], "High": H, "Low": yol.min(axis=1), "Close": C,
                          "Volume": rng.uniform(5e6, 5e7, len(gunler))}, index=gunler)
        idx = [d + pd.Timedelta(hours=10 + k) for d in gunler for k in range(8)]
        h = pd.DataFrame({"Close": yol.ravel()}, index=pd.DatetimeIndex(idx))
        h = h[h.index >= gunler[-500]]
        out[f"S{i}"] = (g, h)
    return out


def olaylar(veri):
    C = pd.DataFrame({s: g.Close for s, (g, _) in veri.items()})
    H = pd.DataFrame({s: g.High for s, (g, _) in veri.items()})
    V = pd.DataFrame({s: g.Volume * g.Close for s, (g, _) in veri.items()})
    r1 = C.pct_change(fill_method=None)
    bozuk = (r1.abs() > 0.11).astype(float)
    bozuk_ileri = bozuk[::-1].rolling(6, min_periods=1).max()[::-1].fillna(0).astype(bool)   # d..d+5
    evren = (V.rolling(20, min_periods=15).mean().shift(1) >= 10e6) & (C.notna().cumsum() >= 260) & ~bozuk_ileri
    z = H.rolling(252, min_periods=240).max().shift(1)
    g5 = (C.shift(-5) / C - 1).where(evren)
    U = g5.mean(axis=1) * 100
    kayit = []
    for s, (g, h) in veri.items():
        if s not in C:
            continue
        hs = h.Close
        hgun = hs.index.normalize()
        # 15:15 düzeltme: saatliği günlük (düzeltilmiş) kapanışa ölçekle
        son = hs.groupby(hgun).transform("last")
        gk = pd.Series(hgun, index=hs.index).map(C[s])
        hs = (hs * (gk / son)).dropna()
        hgun = hs.index.normalize()
        son_olay = None
        gun_index = {d: i for i, d in enumerate(C.index)}
        for d, grup in hs.groupby(hgun):
            if d not in gun_index:
                continue
            i = gun_index[d]
            if i < 1 or i + 5 >= len(C.index):
                continue
            if not evren.at[d, s] or not np.isfinite(z.at[d, s]):
                continue
            dun = C.index[i - 1]
            if not (C.at[dun, s] <= z.at[dun, s]):
                continue
            zz = z.at[d, s]
            ust = grup[grup > zz]
            if ust.empty:
                continue
            if son_olay is not None and i - son_olay <= 20:
                continue
            son_olay = i
            t0 = ust.index[0]
            gir = float(ust.iloc[0])
            c0, c5 = C.at[d, s], C.at[C.index[i + 5], s]
            if not (np.isfinite(c0) and np.isfinite(c5)):
                continue
            u = U.at[d]
            tuttu = c0 > zz
            e1 = (c5 / gir - 1) * 100 - u - MALIYET
            e2 = ((c5 / c0 - 1) * 100 - u - MALIYET) if tuttu else 0.0
            kayit.append(dict(gun=d, sembol=s, saat=t0.hour, tuttu=tuttu, e1=e1, e2=e2,
                              erken_vs_kap=((c0 / gir - 1) * 100) if tuttu else np.nan,
                              z1=((c5 / c0 - 1) * 100 - u) if tuttu else np.nan,
                              tutmayan5=((c5 / gir - 1) * 100 - u) if not tuttu else np.nan))
    return pd.DataFrame(kayit)


def tst(s):
    s = s.dropna()
    return s.mean(), (s.mean() / (s.std(ddof=1) / np.sqrt(len(s))) if len(s) > 2 else np.nan), len(s)


def main():
    yaz("🧪🏔⏱ lab-z2 · 52h zirve kırılımında giriş zamanı: kırıldığı saat mi, kapanış mı? (10 Ara 2026)")
    if os.environ.get("SAHTE") == "1":
        veri = sahte()
        yaz("⚠️ SAHTE VERİ")
    else:
        veri = indir(open("hisseler.txt", encoding="utf-8").read().split())
    yaz(f"Veri: {len(veri)} hisse (saatlik + günlük)")
    df = olaylar(veri)
    if df.empty:
        yaz("olay yok")
    else:
        df["fark"] = df.e1 - df.e2
        gs = df.groupby("gun").fark.mean()
        m, t, n = tst(gs)
        gun = sorted(gs.index)
        yari = len(gun) // 2
        y1, y2 = gs.loc[gun[:yari]].mean(), gs.loc[gun[yari:]].mean()
        o1, o2, o3 = (m >= 0.5 and t >= 2.5), (y1 > 0 and y2 > 0), (len(df) >= 200)
        yaz(f"Olay: {len(df)} · {df.gun.min().date()} → {df.gun.max().date()} · kapanışa kadar tutan %{df.tuttu.mean() * 100:.0f}")
        yaz(f"E1 erken (her olay): ort {v(df.e1.mean())} · E2 kapanış (yalnız tutanlar, tutmayan 0): ort {v(df.e2.mean())}")
        yaz(f"Fark E1 − E2: {v(m)} puan (t {v(t, 1)}, {n} gün) · 1. yıl {v(y1)} / 2. yıl {v(y2)}")
        yaz(f"Ö1 ≥ +0,5 ve t ≥ 2,5: {'✅' if o1 else '❌'} · Ö2 iki yıl > 0: {'✅' if o2 else '❌'} · Ö3 n ≥ 200: {'✅' if o3 else '❌'}")
        yaz("SONUÇ: " + ("✅ ERKEN GİRİŞ daha iyi → canlıda kırıldığı saatte sinyal" if (o1 and o2 and o3)
                         else "❌ erken giriş üstün değil → KAPANIŞ girişi kalır (🏔 sinyali kapanışa yakın)"))
        yaz("")
        yaz(f"· bilgi: tutanlarda kırılım anından kapanışa getiri ort %{v(df.erken_vs_kap.mean())} (erken girenin tutanlardaki avantajı)")
        yaz(f"· bilgi: tutmayanlar (erken girip kapanışta zirve altında kalan) 5 gün: {v(df.tutmayan5.mean())} puan (maliyet hariç)")
        a, ta, na = tst(df.dropna(subset=["z1"]).groupby("gun").z1.mean())
        yaz(f"· bilgi: lab-z1 kuralı bu 2 yılda (kapanış girişi, maliyet hariç): {v(a)} puan (t {v(ta, 1)}, n {int(df.tuttu.sum())})")
        for sa, gr in df.groupby(df.saat.clip(10, 17)):
            yaz(f"· bilgi: kırılım saati {sa}:00 · n {len(gr)} · tutma %{gr.tuttu.mean() * 100:.0f} · E1−E2 {v(gr.fark.mean())}")
    os.makedirs(RAPOR, exist_ok=True)
    ad = "lab_zirve2_sahte.txt" if os.environ.get("SAHTE") == "1" else "lab_zirve2_ozet.txt"
    with open(f"{RAPOR}/{ad}", "w", encoding="utf-8") as f:
        f.write("\n".join(SAT) + "\n")


if __name__ == "__main__":
    main()
