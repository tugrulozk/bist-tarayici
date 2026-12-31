# -*- coding: utf-8 -*-
"""🧪🏆 lab-k1 (1 Oca 2027) — büyük kazananlar önceden seçilebilir mi? Canlıya DOKUNMAZ. Ön kayıt: raporlar/lab_k1_plan.txt"""
import os

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge

import laboratuvar_denetim as DN
import laboratuvar_endeks as E
import laboratuvar_gercekci as G
import laboratuvar_gunici_stop as F
import laboratuvar_kk1 as K
import laboratuvar_zirve as Z

SAHTE = os.environ.get("SAHTE") == "1"
ETKI = os.environ.get("ETKI") == "1"
yaz, y = E.yaz, E.y
ADIM, UFUK, SEC = 5, 20, 10


def ozellikler(C, H, V, X):
    r = C.pct_change(fill_method=None)
    xr = X.pct_change(fill_method=None)
    f = {}
    for k in (1, 5, 21, 63, 126):
        f[f"getiri{k}"] = C / C.shift(k) - 1
    f["getiri252_21"] = C.shift(21) / C.shift(252) - 1
    f["zirve52"] = C / H.rolling(252, min_periods=240).max()
    f["oynaklik21"], f["oynaklik63"] = r.rolling(21).std(), r.rolling(63).std()
    f["enbuyuk21"] = r.rolling(21).max()
    f["tavan21"] = (r >= 0.095).astype(float).rolling(21).sum()
    f["hacim5_63"] = V.rolling(5).mean() / V.rolling(63).mean()
    f["tutar63"] = V.rolling(63).mean()
    f["amihud21"] = (r.abs() / V.where(V > 0)).rolling(21, min_periods=15).mean()
    f["ort50"], f["ort200"] = C / C.rolling(50).mean(), C / C.rolling(200).mean()
    kov = r.mul(xr, axis=0).rolling(126).mean() - r.rolling(126).mean().mul(xr.rolling(126).mean(), axis=0)
    f["beta126"] = kov.div(xr.rolling(126).var(), axis=0)
    return f


def main():
    O, H, L, C, V = Z.veri()
    if SAHTE:
        O, H, L, C = F.sahte_yol(C, False)
    X = K.xu100(C)
    idx, N = C.index, len(C)
    yaz("🧪🏆 lab-k1 · büyük kazananlar önceden seçilebilir mi (1 Oca 2027) · ön kayıt raporlar/lab_k1_plan.txt" + (" · ⚠️ SAHTE" if SAHTE else "") + (" + YAPAY ETKİ" if ETKI else ""))
    yaz(f"Veri: {C.shape[1]} hisse · {idx[0].date()} → {idx[-1].date()}")
    D = DN.hazirla(C, H, L, V, X)
    Cn, r, xn, temiz = D["Cn"], D["r1"].to_numpy(), X.to_numpy(), D["temiz"].to_numpy()
    oz = ozellikler(C, H, V, X)
    ad = list(oz)
    oz = np.stack([oz[a].to_numpy() for a in ad], axis=2)
    satir = []
    for t in range(260, N - UFUK - 6, ADIM):
        m = temiz[t] & (r[t] < DN.TAVAN) & np.isfinite(Cn[t:t + UFUK + 1]).all(axis=0) & (np.isfinite(oz[t]).sum(axis=1) >= 15)
        j = np.flatnonzero(m)
        if len(j) < 50:
            continue
        e = np.full(len(j), t + UFUK)
        for _ in range(5):
            kil = (r[e, j] <= DN.TABAN) & np.isfinite(Cn[np.minimum(e + 1, N - 1), j])
            e = e + kil
        g = (Cn[e, j] / Cn[t, j] - 1) * 100
        if SAHTE and ETKI:
            q = pd.Series(oz[t, j, ad.index("getiri63")]).rank(pct=True).to_numpy()
            g = g + 4 * (q > 0.8)
        d = pd.DataFrame(oz[t, j], columns=ad).rank(pct=True).fillna(0.5) - 0.5
        d["t"], d["j"], d["e"], d["kaz"] = t, j, e, g
        d["xe"] = g - (xn[e] / xn[t] - 1) * 100 - 0.3
        d["hedef"] = pd.Series(g).rank(pct=True).to_numpy() - 0.5
        satir.append(d)
    T = pd.concat(satir, ignore_index=True)
    T["gun"] = idx[T.t.to_numpy()]
    T["yil"] = T.gun.dt.year
    yaz(f"Örnek: {len(T)} hisse×gün · {T.t.nunique()} gün · {T.gun.min().date()} → {T.gun.max().date()}")

    # --- yürüyen eğitim
    T["m1"] = np.nan
    T["m2"] = np.nan
    kat = []
    yillar = [q for q in range(2021, 2027) if (T.yil == q).any()]
    for q in yillar:
        te = T.yil == q
        t0 = T.t[te].min()
        eg = T.t + UFUK + 6 <= t0
        m1 = HistGradientBoostingRegressor(max_depth=4, learning_rate=0.05, max_iter=200, min_samples_leaf=200, l2_regularization=1.0, early_stopping=False, random_state=1).fit(T.loc[eg, ad], T.hedef[eg])
        m2 = Ridge(alpha=10).fit(T.loc[eg, ad], T.hedef[eg])
        T.loc[te, "m1"], T.loc[te, "m2"] = m1.predict(T.loc[te, ad]), m2.predict(T.loc[te, ad])
        kat.append(m2.coef_)
    S = T[T.m1.notna()].copy()
    for m in ("m1", "m2"):
        S[m] = S.groupby("t")[m].rank(pct=True)
    S["skor"] = S[["m1", "m2"]].mean(axis=1)

    def ay_t(x, gun):
        return K.kume_ort(x, pd.DatetimeIndex(gun).to_period("M").astype(str))

    def ozet(ad_, d):
        m, t = ay_t(d.xe, d.gun)
        gs = np.array_split(sorted(d.gun.unique()), 3)
        dn = [d.xe[d.gun.isin(g)].mean() for g in gs]
        yl = d.groupby("yil").xe.mean()
        yaz(f"  {ad_}: n {len(d)} · 20 günde ort {y(d.kaz.mean(), 2)}% · XE {y(m, 2)} (t {y(t)}) · ortanca {y(d.xe.median(), 2)} · endeksi geçen %{(d.xe > 0).mean() * 100:.0f} · ≥+%30 %{(d.kaz >= 30).mean() * 100:.1f} · ≤−%20 %{(d.kaz <= -20).mean() * 100:.1f}"
            f" · dönemler " + " / ".join(y(v, 2) for v in dn) + " · yıllar " + " ".join(f"{a}:{y(v)}" for a, v in yl.items()))
        return m, t, dn, yl

    yaz("\n━━ BÖLÜM A · 20 iş gününde ≥ +%30 yapanlar")
    d = T.assign(b=T.kaz >= 30, k=T.kaz <= -20)
    yaz("  Yıl yıl, likit hisselerin ≥+%30 / ≤−%20 yapanı: " + " · ".join(f"{q} %{a.b.mean() * 100:.1f} / %{a.k.mean() * 100:.1f}" for q, a in d.groupby("yil")))
    yaz(f"  Tümü: ≥+%30 %{d.b.mean() * 100:.1f} · ≥+%40 %{(d.kaz >= 40).mean() * 100:.1f} · ≤−%20 %{d.k.mean() * 100:.1f} · herhangi bir günde likit hisse ort. {len(T) / T.t.nunique():.0f}, bunlardan ≥+%30 yapan ort. {d.groupby('t').b.sum().mean():.1f}")
    tav = D["r1"] >= DN.TAVAN
    canli = {t: Z.soguma((s & D["temiz"]).fillna(False), Z.SOGUMA) & ~tav & (D["gx"] >= 10) for t, s in D["S"].items()}
    A = Z.atr(H, L, C, 14).to_numpy()
    SG = pd.concat([DN.tablo(D, lambda t: canli[t], True), G.yildiz_tablo(D, C, A)], ignore_index=True)
    SG = SG[SG.i + UFUK < N]
    SG["g20"] = (Cn[SG.i + UFUK, SG.j] / Cn[SG.i, SG.j] - 1) * 100
    SG["gk"] = (C.ffill().to_numpy()[SG.e, SG.j] / Cn[SG.i, SG.j] - 1) * 100
    for tur, a in SG.groupby("tur"):
        yaz(f"  {tur} sinyali (n {len(a)}): 20. günde ≥+%30 olan %{(a.g20 >= 30).mean() * 100:.1f} · bizim çıkış kuralıyla ≥+%30 kazanan %{(a.gk >= 30).mean() * 100:.1f} · 20. günde ≤−%20 %{(a.g20 <= -20).mean() * 100:.1f}")

    yaz("\n━━ BÖLÜM B · model (test 2021 →, yalnız geçmişten öğrenir)")
    ozet("Bütün likit hisseler", S)
    s = S.sort_values(["t", "skor"], ascending=[True, False])
    ust, alt = s.groupby("t").head(SEC), s.groupby("t").tail(SEC)
    m, t, dn, yl = ozet("En yüksek 10 (ASIL)", ust)
    ozet("En düşük 10", alt)
    fark = (ust.groupby("t").xe.mean() - alt.groupby("t").xe.mean()).dropna()
    fm, ft = ay_t(fark.to_numpy(), idx[fark.index.to_numpy()])
    yaz(f"  Fark (en yüksek − en düşük): {y(fm, 2)} (t {y(ft)})")
    sart = [m >= 1, t >= 3, min(dn) > 0, (yl > 0).sum() >= 4, fm > 0 and ft >= 3]
    yaz("  şartlar (XE ≥ 1 · t ≥ 3 · 3/3 dönem · ≥ 4 yıl + · en düşükten iyi): " + " ".join("✅" if q else "❌" for q in sart) + f" → {'✅ GEÇTİ' if all(sart) else '❌ GEÇMEDİ'}")
    for mm, q in (("m1", "yalnız M1 ağaç"), ("m2", "yalnız M2 doğrusal")):
        ozet(q + " en yüksek 10 (bilgi)", S.sort_values(["t", mm], ascending=[True, False]).groupby("t").head(SEC))
    k = pd.Series(np.mean(kat, axis=0), ad).sort_values(key=abs, ascending=False)
    yaz("  Doğrusal modelde ağırlıklar (+ iyi, − kötü): " + " · ".join(f"{a} {y(v * 100)}" for a, v in k.items()))
    P = s.groupby("t").head(30)
    g = {}
    for a in P.itertuples(index=False):
        g.setdefault(a.t, []).append((a.j, a.e, Cn[a.e, a.j]))
    nema = E.nema_gunluk(idx)
    bas, bit = int(P.t.min()), N - 1
    dv = F.simule(g, C.ffill().to_numpy(), bas, bit, nema)
    gi, xd = idx[bas:bit + 1], xn[bas:bit + 1]
    nd = np.cumprod(np.r_[1, 1 + nema[bas + 1:bit + 1]])
    yaz(f"  Portföy (N=10): yıllık {y(E.yillik(dv, gi))}% · en büyük düşüş {y(E.dusus(dv))}% · BIST100 {y(E.yillik(xd, gi))}% (düşüş {y(E.dusus(xd))}%) · nema {y(E.yillik(nd, gi))}%")
    sr, xs = pd.Series(dv, gi), pd.Series(xd, gi)
    yaz("    yıllar: " + " · ".join(f"{q} {y((a.iloc[-1] / a.iloc[0] - 1) * 100, 0)}% (XU {y((xs[a.index].iloc[-1] / xs[a.index].iloc[0] - 1) * 100, 0)}%)" for q, a in sr.groupby(sr.index.year)))
    if not SAHTE:
        t = T.t.max()
        son = S[S.t == S.t.max()].nlargest(10, "skor")
        yaz(f"  Son örnek gün {idx[S.t.max()].date()} en yüksek 10 (bilgi): " + ", ".join(f"{C.columns[j]} ({y(gg, 0)}%)" for j, gg in zip(son.j, son.kaz)))


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001
        import traceback
        yaz("⚠️ HATA:\n" + traceback.format_exc())
        raise
    finally:
        if not SAHTE:
            open("raporlar/lab_k1_ozet.txt", "w", encoding="utf-8").write("\n".join(E.SAT) + "\n")
