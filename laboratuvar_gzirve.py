# -*- coding: utf-8 -*-
"""
🧪📈 lab-g2 ÖN SAYIM (20 Ara 2026) — "göreli zirve kırılımı" kaç sinyal verirdi? YALNIZ SAYIM: getiri HESAPLANMAZ, sonuç görülmez.
Canlı botlara DOKUNMAZ. Kullanıcı 21:30: "Tamam, yapalım" (önce sayı, sonra kurallı test).
Taslak tanım (sayım için): R = hisse kapanışı / XU100 kapanışı. Göreli zirve kırılımı: bugün R > önceki 252 günün R en yükseği,
dün değildi. Likit (önceki 20 gün ort. ≥ 10 mn TL), bozuk gün değil, 💪 (6 ay göreli güç, evren medyanına göre ≥ +10),
20 iş günü soğuma (🏔 ile aynı). Ayrıca: aynı gün fiyat da 52h zirvesini kırıyor mu (yani 🏔 ile çakışıyor mu)?
Çıktı: raporlar/lab_gzirve_sayim.txt — son 30 gün günlük sayılar, yıllara ve piyasa ortamına (XU100 200g ort. altı/üstü,
XU100 son 20 gün yönü) göre günlük ortalama sayı.
"""
import os

import numpy as np
import pandas as pd

import laboratuvar_zirve as Z

SAT = []


def yaz(s=""):
    print(s, flush=True)
    SAT.append(str(s))


def kaydet():
    os.makedirs("raporlar", exist_ok=True)
    open("raporlar/lab_gzirve_sayim.txt", "w", encoding="utf-8").write("\n".join(SAT) + "\n")


def main():
    O, H, L, C, V = Z.veri()
    from laboratuvar_sistem import fiyat_indir
    X = fiyat_indir(["XU100.IS"], Z.BAS)["XU100.IS"]["Close"].reindex(C.index).ffill()
    yaz("🧪📈 lab-g2 ÖN SAYIM · göreli zirve kırılımı (yalnız sinyal sayısı; getiri hesaplanmadı)")
    yaz(f"Veri: {C.shape[1]} hisse · {C.index[0].date()} → {C.index[-1].date()}")
    r1 = C.pct_change(fill_method=None)
    bozuk = r1.abs() > 0.11
    evren = (V.rolling(20, min_periods=15).mean().shift(1) >= Z.LIK_MIN) & (C.notna().cumsum() >= 260) & C.notna()
    temiz = evren & ~bozuk
    gg = (C / C.shift(126) - 1) * 100
    gg_rel = gg.sub(gg.where(evren).median(axis=1), axis=0)
    R = C.div(X, axis=0)
    rz = R.rolling(252, min_periods=240).max().shift(1)
    G1 = (R > rz) & (R.shift(1) <= rz.shift(1))
    G1 = Z.soguma((G1 & temiz & (gg_rel >= 10)).fillna(False), Z.SOGUMA)
    z252 = H.rolling(252, min_periods=240).max().shift(1)
    F1 = (C > z252) & (C.shift(1) <= z252.shift(1))
    F1 = Z.soguma((F1 & temiz & (gg_rel >= 10)).fillna(False), Z.SOGUMA)
    gs = G1.sum(axis=1)
    gs_yalniz = (G1 & ~(C >= z252)).sum(axis=1)   # fiyatı zirvede DEĞİLKEN göreli zirve
    fs = F1.sum(axis=1)
    df = pd.DataFrame({"goreli": gs, "goreli_fiyat_zirvesiz": gs_yalniz, "fiyat_zirve_💪🏔": fs}).loc["2019-01-01":]
    yaz("")
    yaz("Son 30 işlem günü (göreli zirve 💪 · bunların fiyatı zirvede olmayanları · 💪 🏔 fiyat zirvesi):")
    for g, r in df.tail(30).iterrows():
        yaz(f"  {g.date()}: {int(r.goreli)} · {int(r.goreli_fiyat_zirvesiz)} · {int(r['fiyat_zirve_💪🏔'])}")
    s30 = df.tail(30).sum()
    yaz(f"  TOPLAM son 30 gün: göreli {int(s30.goreli)} (fiyat zirvesiz {int(s30.goreli_fiyat_zirvesiz)}) · 💪 🏔 {int(s30['fiyat_zirve_💪🏔'])}")
    yaz("")
    yaz("Yıllara göre günlük ortalama (göreli · fiyat zirvesiz · 💪 🏔):")
    for y, g in df.groupby(df.index.year):
        yaz(f"  {y}: {g.goreli.mean():.2f} · {g.goreli_fiyat_zirvesiz.mean():.2f} · {g['fiyat_zirve_💪🏔'].mean():.2f}")
    ort200 = X.rolling(200).mean()
    alt = (X < ort200).reindex(df.index)
    dus20 = (X / X.shift(20) < 1).reindex(df.index)
    yaz("")
    yaz("Piyasa ortamına göre günlük ortalama (göreli · fiyat zirvesiz · 💪 🏔) ve gün sayısı:")
    for ad, m in (("XU100 200g ort. ALTINDA", alt), ("XU100 200g ort. üstünde", ~alt),
                  ("XU100 son 20 günde DÜŞÜŞTE", dus20), ("XU100 son 20 günde yükselişte", ~dus20)):
        g = df[m.fillna(False)]
        yaz(f"  {ad}: {g.goreli.mean():.2f} · {g.goreli_fiyat_zirvesiz.mean():.2f} · {g['fiyat_zirve_💪🏔'].mean():.2f} ({len(g)} gün)")
    yaz(f"Toplam (2019→): göreli {int(df.goreli.sum())} · fiyat zirvesiz {int(df.goreli_fiyat_zirvesiz.sum())} · 💪 🏔 {int(df['fiyat_zirve_💪🏔'].sum())}")


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001
        import traceback
        yaz("⚠️ HATA:\n" + traceback.format_exc())
        raise
    finally:
        kaydet()
