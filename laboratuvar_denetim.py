# -*- coding: utf-8 -*-
"""🧪🔎 lab-e2 (31 Ara 2026) — laboratuvar / canlı kural denetimi. Canlıya DOKUNMAZ. Ön kayıt: raporlar/lab_e2_plan.txt"""
import os

import numpy as np
import pandas as pd

import laboratuvar_endeks as E
import laboratuvar_kk1 as K
import laboratuvar_portfoy as P
import laboratuvar_zirve as Z

SAHTE = os.environ.get("SAHTE") == "1"
yaz, y = E.yaz, E.y
TAVAN, TABAN = 0.095, -0.095


def hazirla(C, H, L, V, X):
    r1 = C.pct_change(fill_method=None)
    bozuk = r1.abs() > 0.11
    evren = (V.rolling(20, min_periods=15).mean().shift(1) >= Z.LIK_MIN) & (C.notna().cumsum() >= 260) & C.notna()
    boz_ileri = bozuk.astype(float)[::-1].rolling(20, min_periods=1).max()[::-1].shift(-1).fillna(0).astype(bool)
    temiz = evren & ~boz_ileri & ~bozuk
    g = (C / C.shift(126) - 1) * 100
    gm = g.sub(g.where(evren).median(axis=1), axis=0)
    gx = g.sub((X / X.shift(126) - 1) * 100, axis=0)
    z = H.rolling(252, min_periods=240).max().shift(1)
    R = C.div(X, axis=0)
    rz = R.rolling(252, min_periods=240).max().shift(1)
    S = {"🏔": (C > z) & (C.shift(1) <= z.shift(1)), "📈": (R > rz) & (R.shift(1) <= rz.shift(1)) & (C <= z)}
    return dict(r1=r1, temiz=temiz, gm=gm, gx=gx, z=z.to_numpy(), rz=rz.to_numpy(), R=R.to_numpy(), S=S, Cn=C.to_numpy())


def tablo(D, sec, taban=False):
    """sec(tur) → sinyal matrisi. Döner: i, j, e, guc, tur."""
    Cn, r = D["Cn"], D["r1"].to_numpy()
    N, out = len(Cn), []
    for tur in ("🏔", "📈"):
        for i, j in np.argwhere(sec(tur).to_numpy()):
            if i < 252 or i + 20 >= N or not np.all(np.isfinite(Cn[i:i + 21, j])):
                continue
            if tur == "🏔":
                s = D["z"][i, j]
                kos = lambda d: Cn[i + d, j] < s
            else:
                s = D["rz"][i, j]
                if not np.isfinite(s):
                    continue
                kos = lambda d: D["R"][i + d, j] < s
            e = i + P.cikis_gunu(kos)
            if taban:
                for _ in range(5):
                    if e + 1 < N and np.isfinite(r[e, j]) and r[e, j] <= TABAN and np.isfinite(Cn[e + 1, j]):
                        e += 1
                    else:
                        break
            g = D["gm"].iat[i, j]
            out.append((i, j, e, g if np.isfinite(g) else -999, tur))
    return pd.DataFrame(out, columns=["i", "j", "e", "guc", "tur"])


def xe(T, Cn, X, idx):
    xn = X.to_numpy()
    T = T.copy()
    T["gun"] = idx[T.i.to_numpy()]
    T["mut"] = (Cn[T.e, T.j] / Cn[T.i, T.j] - 1) * 100 - 0.3
    T["xe"] = T.mut - (xn[T.e] / xn[T.i] - 1) * 100
    return T.dropna(subset=["xe"])


def satir(ad, d, karar=False, yil=False):
    if len(d) < 60:
        yaz(f"    {ad}: n {len(d)} (az)")
        return None
    m, t = E.tkum(d.xe, d.gun)
    gs = np.array_split(sorted(d.gun.unique()), 3)
    dn = [d.xe[d.gun.isin(g)].mean() for g in gs]
    ok = m >= 1 and t >= 3 and min(dn) > 0
    yaz(f"    {ad}: n {len(d)} · mutlak {y(d.mut.mean(), 2)}% · XE {y(m, 2)} (t {y(t)}) · ortanca {y(d.xe.median(), 2)} · endeksi geçen %{(d.xe > 0).mean() * 100:.0f} · dönemler "
        + " / ".join(y(v, 2) for v in dn) + (f" → {'✅' if ok else '❌'}" if karar else ""))
    if yil:
        yaz("       yıllar: " + " · ".join(f"{yy} {y(a.mean(), 1)} (n {len(a)})" for yy, a in d.xe.groupby(d.gun.dt.year)))
    return ok


def main():
    O, H, L, C, V = Z.veri()
    X = K.xu100(C)
    idx = C.index
    yaz("🧪🔎 lab-e2 · laboratuvar / canlı kural denetimi (31 Ara 2026) · ön kayıt raporlar/lab_e2_plan.txt" + (" · ⚠️ SAHTE" if SAHTE else ""))
    yaz(f"Veri: {C.shape[1]} hisse · {idx[0].date()} → {idx[-1].date()}")
    D = hazirla(C, H, L, V, X)
    CF = C.ffill().to_numpy()
    tav = D["r1"] >= TAVAN
    gucm, gucx = (D["gm"] >= 10), (D["gx"] >= 10)
    lab = {t: Z.soguma((s & D["temiz"] & gucm).fillna(False), Z.SOGUMA) for t, s in D["S"].items()}
    canli = {t: Z.soguma((s & D["temiz"]).fillna(False), Z.SOGUMA) for t, s in D["S"].items()}
    T = {"V0 eski laboratuvar": tablo(D, lambda t: lab[t]),
         "V1 tavanda giriş yok": tablo(D, lambda t: lab[t] & ~tav),
         "V2 + canlı 💪 ve soğuma": tablo(D, lambda t: canli[t] & ~tav & gucx),
         "V3 + tabanda satılamaz (GERÇEKÇİ)": tablo(D, lambda t: canli[t] & ~tav & gucx, True)}
    eski = P.islemler(C, H, L, V, X)
    eski = eski[eski.tur != "⭐"]
    v0 = T["V0 eski laboratuvar"]
    yaz(f"Kontrol: V0 eski kodla aynı mı? {len(v0)} / {len(eski)} işlem → " + ("✅" if set(map(tuple, v0[['i', 'j', 'e']].to_numpy())) == set(map(tuple, eski[['i', 'j', 'e']].to_numpy())) else "❌ FARKLI"))
    yaz("\n━━ İşlem başına BIST100'e göre (XE)")
    for tur in ("🏔", "📈"):
        yaz(f"  {tur}")
        for ad, t in T.items():
            son = ad.startswith("V3")
            satir(ad, xe(t[t.tur == tur], CF, X, idx), son, son)
        t = tablo(D, lambda q: lab[q] & tav)
        satir("(bilgi) yalnız tavanda girişler", xe(t[t.tur == tur], CF, X, idx))
    yaz("\n━━ KARAR 2 · medyana göre güçlü ama BIST100'e göre değil (canlıda elenenler, V1 kuralları)")
    for tur in ("🏔", "📈"):
        t = tablo(D, lambda q: lab[q] & ~tav & ~gucx)
        satir(tur, xe(t[t.tur == tur], CF, X, idx), True)
    yaz("\n━━ Portföy (N=10, boş para nemada)")
    nema = E.nema_gunluk(idx)
    hic = np.zeros(len(idx), bool)
    bas, bit = int(np.searchsorted(idx, pd.Timestamp("2019-02-01"))), len(idx) - 27
    gi, xd = idx[bas:bit + 1], X.to_numpy()[bas:bit + 1]
    parca = np.array_split(np.arange(len(gi)), 3)
    yaz(f"  {gi[0].date()} → {gi[-1].date()} · BIST100 yıllık {y(E.yillik(xd, gi))}% · üç dilim " + " / ".join(y(E.yillik(xd[q], gi[q])) for q in parca))
    for ad, t in T.items():
        t = t[(t.i >= bas) & (t.i <= bit)].reset_index(drop=True)
        p = min(1.0, E.CANLI_GUN * (bit - bas + 1) / len(t))
        rng = np.random.default_rng(31)
        S = np.array([E.simule(E.gunluk_sozluk(t, rng.random(len(t)) < p), CF, bas, bit, nema, hic) for _ in range(E.TEKRAR)])
        yl = [E.yillik(d, gi) for d in S]
        h = E.simule(E.gunluk_sozluk(t), CF, bas, bit, nema, hic)
        s, xs = pd.Series(h, gi), pd.Series(xd, gi)
        yaz(f"  {ad}: günde {len(t) / (bit - bas + 1):.2f} sinyal · 0,87/gün: yıllık {y(np.median(yl))}% [{y(np.percentile(yl, 10))} – {y(np.percentile(yl, 90))}] · en büyük düşüş {y(np.median([E.dusus(d) for d in S]))}%"
            f" · üç dilim " + " / ".join(y(np.median([E.yillik(d[q], gi[q]) for d in S])) for q in parca) + f" · endeksi geçen tekrar %{(np.array(yl) > E.yillik(xd, gi)).mean() * 100:.0f}"
            f" · hepsi: yıllık {y(E.yillik(h, gi))}%, düşüş {y(E.dusus(h))}%")
        if ad.startswith("V3"):
            yaz("     hepsi, yıllara göre: " + " · ".join(f"{yy} {y((a.iloc[-1] / a.iloc[0] - 1) * 100, 0)}% (XU {y((xs[a.index].iloc[-1] / xs[a.index].iloc[0] - 1) * 100, 0)}%)" for yy, a in s.groupby(s.index.year)))
            f15 = lambda A: (A[..., 15:] / A[..., :-15] - 1) * 100
            x15, s15 = f15(xd), f15(S)
            for a, b, q in ((-99, -3, "endeks < −%3"), (-3, 3, "−%3…+%3"), (3, 8, "+%3…+%8"), (8, 999, "≥ +%8")):
                m = (x15 > a) & (x15 <= b)
                if m.any():
                    yaz(f"     15 günlük pencere, {q}: BIST100 {y(x15[m].mean())}% · sistem {y(s15[:, m].mean())}% · endeksi geçme %{(s15[:, m] > x15[m]).mean() * 100:.0f}")
            for k, q in ((21, "1 ay"), (63, "3 ay"), (126, "6 ay"), (252, "12 ay")):
                g = lambda A: A[..., k:] / A[..., :-k]
                nd = np.cumprod(np.r_[1, 1 + nema[bas + 1:bit + 1]])
                yaz(f"     {q}: ort {y((g(S).mean() - 1) * 100)}% · endeksi geçme %{(g(S) > g(xd)).mean() * 100:.0f} · nemayı geçme %{(g(S) > g(nd)).mean() * 100:.0f}")
    v2 = {t: canli[t] & ~tav & gucx for t in canli}
    ay = pd.DataFrame({t: s.sum(axis=1) for t, s in v2.items()}).groupby(idx.to_period("M")).sum()
    yaz("\nCanlı kuralla aylık sinyal (🏔/📈; son ay ileri şart nedeniyle eksik olabilir): " + " · ".join(f"{k} {r['🏔']}/{r['📈']}" for k, r in ay.tail(24).iterrows()))


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001
        import traceback
        yaz("⚠️ HATA:\n" + traceback.format_exc())
        raise
    finally:
        if not SAHTE:
            open("raporlar/lab_e2_ozet.txt", "w", encoding="utf-8").write("\n".join(E.SAT) + "\n")
