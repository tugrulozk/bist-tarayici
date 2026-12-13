# -*- coding: utf-8 -*-
"""
🧪🏔 lab-z5 (13 Aralık 2026) — 🏔 zirve kırılımını güçlendirme: 4 fikir tek pakette. Canlı botlara (🏔 dahil) DOKUNMAZ.

━━━ ÖNCEDEN KAYITLI KURALLAR (13 Ara 2026, veri İNMEDEN ve sonuç GÖRÜLMEDEN yazıldı; geçerli saat = commit saati) ━━━
Sinyal  : lab-z1/z3 ile birebir aynı 🏔 (kapanış > önceki 252 günün en yükseği, dün değildi; 20 iş günü soğuma; ≥10 mn TL
          likidite; bozuk gün (|getiri| > %11) d..d+20 içinde olan atılır) VE 💪 (6 ay göreli güç, evren medyanına göre ≥ +10)
          = canlıda gönderilenlere en yakın küme. Giriş = sinyal günü kapanışı.
Sonuç   : X5 = canlı çıkış kuralı (kapanış sinyaldeki 52h zirve seviyesinin altına inerse o kapanışta, en geç 20. gün),
          tutma süresindeki evren ortalama getirisi düşülür, %0,3 maliyet düşülür (puan). = canlı 📏 ölçütündeki ölçü.
Fikirler (A grubu B grubundan İYİ olmalı; yön önceden yazıldı):
  H1 💪 güç derecesi : A = 6 ay göreli güç en üst üçte bir (tüm 💪 🏔 havuzunda) · B = diğerleri
  H2 piyasa ortamı   : A = BIST100 (XU100.IS) DÜNKÜ kapanışı 200 günlük ortalamasının üstünde · B = altında
  H3 uzun taban      : A = önceki 52h zirve en az 63 iş günü (≈3 ay) önce oluşmuş · B = daha yakın
  H4 📅 aynı ay       : A = hissenin geçmiş yıllarda (en fazla 5, en az 2 yıl) AYNI takvim ayındaki ortalama fazla getirisi
                       en üst üçte bir (havuzda) · B = diğerleri. Aylık fazla getiri = hisse aylık − evren ortalaması;
                       bozuk günlü ay sayılmaz. (Veri 2018'de başladığı için H4 ~2020 sonrası sinyallerle.)
KARAR (her fikir ayrı; hepsi gerekli):
  1) fark (A − B) ≥ +1,0 puan
  2) t ≥ 2,8  (gün bazında kümelenmiş standart hata; bu hafta 6 test yapıldı + bu 4 → eşik 2,8)
  3) üç dönemde (zaman üçte birleri) de fark > 0
  4) plasebo: 300 rastgele etiket karıştırmada (H2'de günler karıştırılır) gerçek t, plasebo t'lerin %95'inden büyük
  5) A ve B en az 100'er sinyal
Geçen fikir yalnız ÖNERİ olur: 🏔 kuralı ilk 30 canlı 💪 🏔 ölçütü dolana kadar DEĞİŞMEZ (kullanıcı 12 Ara); sonra birlikte karar.
Bilgi (karar vermez): X1 (5 gün) farkları, kazanan oranı, ortalama tutma günü.
Deneme  : SAHTE=1 rastgele yürüyüş (farklar ≈ 0) · ETKI=1 sahte veride H1-A'ya +3 puan (kod H1'i bulmalı).
Çıktı   : raporlar/lab_zirve5_ozet.txt
"""
import os

import numpy as np
import pandas as pd

import laboratuvar_zirve as Z

RAPOR = "raporlar"
MAL = 0.3
T_ESIK, FARK_ESIK, N_MIN = 2.8, 1.0, 100
SAHTE = os.environ.get("SAHTE") == "1"
ETKI = os.environ.get("ETKI") == "1"
SAT = []


def yaz(s=""):
    print(s, flush=True)
    SAT.append(str(s))


def v(x, b=2):
    return "—" if x is None or not np.isfinite(x) else f"{x:+.{b}f}".replace(".", ",")


def kume_t(y, a, gun):
    """A−B farkı ve gün bazında kümelenmiş t (y = c + b·A regresyonu)."""
    y, a = np.asarray(y, float), np.asarray(a, float)
    X = np.column_stack([np.ones_like(a), a])
    XtX_inv = np.linalg.inv(X.T @ X)
    beta = XtX_inv @ X.T @ y
    e = y - X @ beta
    kod = pd.factorize(np.asarray(gun))[0]
    s0 = np.bincount(kod, weights=X[:, 0] * e)
    s1 = np.bincount(kod, weights=X[:, 1] * e)
    Sg = np.column_stack([s0, s1])
    G = len(Sg)
    meat = Sg.T @ Sg * (G / (G - 1))
    V = XtX_inv @ meat @ XtX_inv
    return beta[1], beta[1] / np.sqrt(V[1, 1])


def xu100(C):
    if SAHTE:
        r = np.random.default_rng(3).normal(0, 0.015, len(C))
        return pd.Series(100 * np.exp(np.cumsum(r)), index=C.index)
    from laboratuvar_sistem import fiyat_indir
    d = fiyat_indir(["XU100.IS"], Z.BAS)
    return d["XU100.IS"]["Close"].reindex(C.index).ffill()


def main():
    O, H, L, C, V = Z.veri()
    yaz("🧪🏔 lab-z5 · 🏔 zirve kırılımını güçlendirme: 4 fikir (13 Ara 2026)" + (" · ⚠️ SAHTE" if SAHTE else "") + (" + YAPAY ETKİ" if ETKI else ""))
    yaz(f"Veri: {C.shape[1]} hisse · {C.index[0].date()} → {C.index[-1].date()}")
    r1 = C.pct_change(fill_method=None)
    bozuk = (r1.abs() > 0.11)
    boz20 = bozuk.astype(float)[::-1].rolling(21, min_periods=1).max()[::-1].fillna(0).astype(bool)
    evren = (V.rolling(20, min_periods=15).mean().shift(1) >= Z.LIK_MIN) & (C.notna().cumsum() >= 260) & C.notna()
    temiz = evren & ~boz20
    z252 = H.rolling(252, min_periods=240).max().shift(1)
    Z1 = (C > z252) & (C.shift(1) <= z252.shift(1))
    Z1 = Z.soguma(Z1.fillna(False) & temiz, Z.SOGUMA)
    U = {k: ((C.shift(-k) / C - 1).where(temiz).mean(axis=1) * 100).to_numpy() for k in range(1, 21)}
    gg = (C / C.shift(126) - 1) * 100
    gg_rel = gg.sub(gg.where(temiz).median(axis=1), axis=0)
    # H2: endeks dünkü kapanış vs 200g ortalama
    X = xu100(C)
    yukselen = (X > X.rolling(200, min_periods=180).mean()).shift(1)
    # H4: aylık fazla getiri (bozuk günlü ay hariç)
    ay_C = C.resample("ME").last()
    ay_r = ay_C.pct_change(fill_method=None)
    ay_boz = bozuk.resample("ME").max().reindex(ay_r.index).fillna(False).astype(bool)
    ay_r = ay_r.where(~ay_boz)
    ay_ex = ay_r.sub(ay_r.mean(axis=1), axis=0) * 100
    ay_idx = {(t.year, t.month): k for k, t in enumerate(ay_ex.index)}
    ayA = ay_ex.to_numpy()
    Cn, Hn = C.to_numpy(), H.to_numpy()
    kay = []
    for i, j in np.argwhere(Z1.to_numpy()):
        if i + 20 >= len(C) or i < 252:
            continue
        gir = Cn[i, j]
        g = gg_rel.iat[i, j]
        if not (np.isfinite(gir) and np.isfinite(g)) or g < 10:
            continue
        zz = z252.iat[i, j]
        cik, kk = None, 20
        for d in range(1, 21):
            if Cn[i + d, j] < zz:
                cik, kk = Cn[i + d, j], d
                break
        if cik is None:
            cik = Cn[i + 20, j]
        x5 = (cik / gir - 1) * 100 - U[kk][i] - MAL
        x1 = (Cn[i + 5, j] / gir - 1) * 100 - U[5][i] - MAL
        pen = Hn[i - 252:i, j]
        taban = 252 - int(np.nanargmax(pen)) if np.isfinite(pen).any() else np.nan
        t = C.index[i]
        ger = []
        for yil in range(1, 6):
            k = ay_idx.get((t.year - yil, t.month))
            if k is not None and np.isfinite(ayA[k, j]):
                ger.append(ayA[k, j])
        mevsim = np.mean(ger) if len(ger) >= 2 else np.nan
        yk = yukselen.iat[i]
        kay.append(dict(gun=t, sembol=C.columns[j], X5=x5, X5_gun=kk, X1=x1, gg=g, taban=taban, mevsim=mevsim,
                        yukselen=(bool(yk) if pd.notna(yk) else np.nan)))
    df = pd.DataFrame(kay).dropna(subset=["X5", "X1"])
    if ETKI:
        df.loc[df.gg >= df.gg.quantile(2 / 3), "X5"] += 3.0
    gs = sorted(df.gun.unique())
    p = np.array_split(gs, 3)
    df["dn"] = df.gun.map({g: k for k, a in enumerate(p) for g in a})
    yaz(f"💪 🏔 sinyal: {len(df)} · {df.gun.nunique()} gün · {df.gun.min().date()} → {df.gun.max().date()}")
    yaz(f"Hepsi: X5 işlem başına {v(df.X5.mean())} puan · kazanan %{(df.X5 > 0).mean() * 100:.0f} · ort tutma {df.X5_gun.mean():.1f} gün · X1 {v(df.X1.mean())}")
    yaz("")
    fikirler = (
        ("H1 💪 güç derecesi (en üst üçte bir)", lambda d: d.gg >= d.gg.quantile(2 / 3), "gg", False),
        ("H2 piyasa ortamı (BIST100 200g ortalama üstü)", lambda d: d.yukselen.astype(bool), "yukselen", True),
        ("H3 uzun taban (önceki zirve ≥ 63 iş günü önce)", lambda d: d.taban >= 63, "taban", False),
        ("H4 📅 aynı ay (geçmiş aynı ay en üst üçte bir)", lambda d: d.mevsim >= d.mevsim.quantile(2 / 3), "mevsim", False),
    )
    ozet = []
    for ad, fn, kol, gun_duzeyi in fikirler:
        d = df.dropna(subset=[kol]).copy()
        a = fn(d).to_numpy()
        nA, nB = int(a.sum()), int((~a).sum())
        if nA < 2 or nB < 2:
            yaz(f"{ad}: yetersiz veri (A {nA} / B {nB}) → GEÇMEDİ")
            ozet.append((ad, False))
            continue
        f, t = kume_t(d.X5, a, d.gun)
        don = []
        for k in range(3):
            m = (d.dn == k).to_numpy()
            don.append(d.X5[m & a].mean() - d.X5[m & ~a].mean() if (m & a).any() and (m & ~a).any() else np.nan)
        rng = np.random.default_rng(13)
        pl = []
        if gun_duzeyi:
            gl = d.groupby("gun")[kol].first()
            for _ in range(300):
                kar = pd.Series(rng.permutation(gl.to_numpy()), index=gl.index)
                pl.append(kume_t(d.X5, d.gun.map(kar).astype(bool).to_numpy(), d.gun)[1])
        else:
            for _ in range(300):
                pl.append(kume_t(d.X5, rng.permutation(a), d.gun)[1])
        p95 = np.nanpercentile(pl, 95)
        f1, t1 = kume_t(d.X1, a, d.gun)
        sart = [f >= FARK_ESIK, t >= T_ESIK, all(np.isfinite(x) and x > 0 for x in don), t > p95, nA >= N_MIN and nB >= N_MIN]
        gec = all(sart)
        ozet.append((ad, gec))
        A, B = d[a], d[~a]
        yaz(f"{ad}")
        yaz(f"  A n {nA}: X5 {v(A.X5.mean())} (kazanan %{(A.X5 > 0).mean() * 100:.0f}, {A.X5_gun.mean():.1f} gün) | "
            f"B n {nB}: X5 {v(B.X5.mean())} (kazanan %{(B.X5 > 0).mean() * 100:.0f}, {B.X5_gun.mean():.1f} gün)")
        yaz(f"  fark {v(f)} (t {v(t, 1)}) · dönemler " + " / ".join(v(x) for x in don) + f" · plasebo %95 {v(p95, 2)}")
        yaz("  şartlar (fark ≥ +1 · t ≥ 2,8 · 3 dönem + · plasebo · n ≥ 100): " + " ".join("✅" if s else "❌" for s in sart)
            + (" → ✅ GEÇTİ (öneri; 🏔 kuralı 30 canlı sinyalden önce değişmez)" if gec else " → GEÇMEDİ"))
        yaz(f"  bilgi X1 (5 gün): fark {v(f1)} (t {v(t1, 1)})")
        yaz("")
    yaz("ÖZET: " + " · ".join(f"{ad.split(' ')[0]} {'GEÇTİ' if g else 'geçmedi'}" for ad, g in ozet))
    if not SAHTE:
        os.makedirs(RAPOR, exist_ok=True)
        open(f"{RAPOR}/lab_zirve5_ozet.txt", "w", encoding="utf-8").write("\n".join(SAT) + "\n")


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001  (teknik: çökse de satırlar + hata dosyaya yazılsın)
        import traceback
        yaz("⚠️ HATA:\n" + traceback.format_exc())
        if not SAHTE:
            os.makedirs(RAPOR, exist_ok=True)
            open(f"{RAPOR}/lab_zirve5_ozet.txt", "w", encoding="utf-8").write("\n".join(SAT) + "\n")
        raise
