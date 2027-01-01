# -*- coding: utf-8 -*-
"""🧪🏛️ lab-h1 Bölüm 2 (1 Oca 2027) — BIST 100'e dönemsel giriş. Canlıya DOKUNMAZ. Ön kayıt: raporlar/lab_h1_plan.txt"""
import os

import numpy as np
import pandas as pd

import laboratuvar_denetim as DN
import laboratuvar_endeks as E
import laboratuvar_gunici_stop as F
import laboratuvar_kk1 as K
import laboratuvar_zirve as Z

SAHTE = os.environ.get("SAHTE") == "1"
ETKI = os.environ.get("ETKI") == "1"
yaz, y = E.yaz, E.y


def main():
    O, H, L, C, V = Z.veri()
    if SAHTE:
        O, H, L, C = F.sahte_yol(C, False)
    X = K.xu100(C)
    idx, N, Cn, xn = C.index, len(C), C.to_numpy(), X.to_numpy()
    r = C.pct_change(fill_method=None).to_numpy()
    lik = (V.rolling(20, min_periods=15).mean().shift(1) >= Z.LIK_MIN).to_numpy()
    nema = np.cumprod(1 + E.nema_gunluk(idx))
    yaz("🧪🏛️ lab-h1 Bölüm 2 · BIST 100'e dönemsel giriş (1 Oca 2027) · ön kayıt raporlar/lab_h1_plan.txt" + (" · ⚠️ SAHTE" if SAHTE else "") + (" + YAPAY ETKİ" if ETKI else ""))
    yaz(f"Veri: {C.shape[1]} hisse · {idx[0].date()} → {idx[-1].date()}")
    D = pd.read_csv("raporlar/veri_endeks_degisim.csv")
    kol = {k: i for i, k in enumerate(C.columns)}
    if SAHTE:
        ad = list(C.columns)
        kol = {h: n % len(ad) for n, h in enumerate(sorted(D.hisse.unique()))}
    D["y"] = pd.to_datetime(D.yayin, format="%d.%m.%Y %H:%M:%S")
    D["yur"] = pd.to_datetime(D.yururluk)

    def gerial(t, j):                                       # tabandaysa en çok 5 gün ertele
        for _ in range(5):
            if t + 1 < N and np.isfinite(r[t, j]) and r[t, j] <= DN.TABAN and np.isfinite(Cn[t + 1, j]):
                t += 1
            else:
                break
        return t

    def sonuc(i, e, j):
        if not (np.isfinite(Cn[i, j]) and np.isfinite(Cn[e, j])) or np.nanmax(np.abs(r[i + 1:e + 1, j]), initial=0) > 0.11:
            return np.nan, np.nan, np.nan
        m = (Cn[e, j] / Cn[i, j] - 1) * 100 - 0.3
        return m, m - (xn[e] / xn[i] - 1) * 100, m - (nema[e] / nema[i] - 1) * 100

    out, neden = [], {}
    gunler = {}
    for x in D.itertuples():
        g = x.y.normalize()
        i = int(np.searchsorted(idx, g if x.y.hour < 18 else g + pd.Timedelta(days=1)))
        e0 = int(np.searchsorted(idx, x.yur)) - 1
        s = None
        if x.hisse not in kol:
            s = "fiyatı yok"
        elif i >= N or e0 <= i or idx[min(e0 + 1, N - 1)] < x.yur and e0 + 1 < N:
            s = "tarih"
        else:
            j = kol[x.hisse]
            if not lik[i, j]:
                s = "likit değil"
            elif x.yon == "gir" and r[i, j] >= DN.TAVAN:
                s = "tavanda"
            elif x.yon == "cik" and r[i, j] <= DN.TABAN:
                s = "tabanda"
        if s:
            if x.endeks == 100 and x.yon == "gir":
                neden[s] = neden.get(s, 0) + 1
            continue
        e = gerial(e0, j)
        m, xe, ne = sonuc(i, e, j)
        ilk = (Cn[i, j] / Cn[i - 1, j] - xn[i] / xn[i - 1]) * 100
        son = sonuc(e0, e0 + 20, j)[1] if e0 + 20 < N else np.nan
        once = ((Cn[i - 1, j] / Cn[i - 21, j]) - (xn[i - 1] / xn[i - 21])) * 100 if i > 21 else np.nan
        if SAHTE and ETKI and x.yon == "gir" and x.endeks == 100:
            m, xe = m + 3, xe + 3
        out.append(dict(ceyrek=x.ceyrek, endeks=x.endeks, yon=x.yon, hisse=x.hisse, i=i, e=e, gun=e - i, mut=m, xe=xe, nem=ne, ilk=ilk, son=son, once=once))
        gunler.setdefault(x.ceyrek, (i, e0))
    T = pd.DataFrame(out)

    def ozet(ad, d, a="xe"):
        d = d.dropna(subset=[a])
        m, t = K.kume_ort(d[a], d.ceyrek.to_numpy())
        q = np.array_split(sorted(d.ceyrek.unique()), 3)
        dn = [d[a][d.ceyrek.isin(g)].mean() for g in q]
        yaz(f"  {ad}: n {len(d)}, {d.ceyrek.nunique()} dönem · {y(m, 2)} puan (t {y(t)}) · ortanca {y(d[a].median(), 2)} · artıda %{(d[a] > 0).mean() * 100:.0f} · dönemler " + " / ".join(y(v, 2) for v in dn))
        return m, t, dn, len(d)

    yaz("\n━━ KARAR · BIST 100'e girenler: duyurudan sonraki ilk kapanışta al, yürürlükten önceki son kapanışta sat")
    yaz(f"  Dışarıda kalan: {neden} · ortalama tutma {T[(T.endeks == 100) & (T.yon == 'gir')].gun.mean():.1f} iş günü")
    G = T[(T.endeks == 100) & (T.yon == "gir")]
    m, t, dn, n = ozet("XE (BIST 100'e göre, maliyet dahil)", G)
    ozet("nemaya göre", G, "nem")
    ozet("mutlak", G, "mut")
    sart = [m >= 1, t >= 3, min(dn) > 0, n >= 100]
    yaz("  şartlar (≥ +1,0 · t ≥ 3 · 3/3 dönem · n ≥ 100): " + " ".join("✅" if s else "❌" for s in sart) + f" → {'✅ GEÇTİ' if all(sart) else '❌ GEÇMEDİ'}")
    yaz("  yıllar: " + " · ".join(f"{a} {y(v.mean())} (n {len(v)})" for a, v in G.dropna(subset=['xe']).groupby(G.ceyrek.str[:4]).xe))
    rng, pl = np.random.default_rng(5), []
    g2 = G.dropna(subset=["xe"])
    for _ in range(300):
        v = []
        for a in g2.itertuples():
            for _ in range(5):
                q = rng.choice(np.flatnonzero(lik[a.i] & np.isfinite(Cn[a.i])))
                z = sonuc(a.i, a.e, q)[1]
                if np.isfinite(z):
                    v.append(z)
                    break
        pl.append(np.mean(v))
    yaz(f"  Plasebo (aynı günler, rastgele likit hisse, 300 tekrar): ort {y(np.mean(pl), 2)} · %95 {y(np.percentile(pl, 95), 2)} → {'gerçek sonuç plasebodan iyi ✅' if m > np.percentile(pl, 95) else 'plasebodan ayrılmıyor ❌'}")
    yaz("\n━━ BİLGİ (karar değil)")
    ozet("Girenler, duyuru öncesi 20 gün (BIST 100'e göre)", G, "once")
    ozet("Girenler, duyurudan sonraki ilk gün (almadan önce kaçan)", G, "ilk")
    ozet("Girenler, yürürlükten sonraki 20 gün", G, "son")
    Q = T[(T.endeks == 100) & (T.yon == "cik")]
    ozet("Çıkanlar, aynı pencere", Q)
    ozet("Çıkanlar, duyurudan sonraki ilk gün", Q, "ilk")
    ozet("Çıkanlar, yürürlükten sonraki 20 gün", Q, "son")
    for b in (50, 30):
        d = T[(T.endeks == b) & (T.yon == "gir")]
        if len(d) > 15:
            ozet(f"BIST {b}'ye girenler, aynı pencere", d)
    a = T[(T.ceyrek == "2026-12") & (T.endeks == 100)]
    yaz("  Son dönem (19 Ara 2026 duyurusu): " + " · ".join(f"{q.hisse} {'+' if q.yon == 'gir' else '−'} {y(q.xe)}" for q in a.itertuples()))


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001
        import traceback
        yaz("⚠️ HATA:\n" + traceback.format_exc())
        raise
    finally:
        if not SAHTE:
            open("raporlar/lab_h1b_ozet.txt", "w", encoding="utf-8").write("\n".join(E.SAT) + "\n")
