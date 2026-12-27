# -*- coding: utf-8 -*-
"""lab-n1b (27 Ara 2026): 👶 genç hisse zirvesi sağlamlık kontrolleri. Plan raporlar/lab_n1b_plan.txt. Canlıya DOKUNMAZ."""
import numpy as np
import pandas as pd

import laboratuvar_ekleme as E
import laboratuvar_yeni as Y
import laboratuvar_zirve as Z

yaz, v, MAXN, MAL = E.yaz, E.v, 20, 0.3


def main():
    D = Y.hazirla()
    C, H, idx, Cn, On = D["C"], D["H"], D["C"].index, D["Cn"], D["O"].to_numpy()
    N, T, yas, sag = len(C), D["temiz"].to_numpy(), D["yas"].to_numpy(), D["saglam"].to_numpy()
    tepe = H.cummax().shift(1)
    yeni = ~C.iloc[:5].notna().any().to_numpy()
    genc = (yas >= 40) & (yas <= 251) & yeni[None, :] & sag
    M = (C > tepe).to_numpy() & (C.shift(1) <= tepe.shift(1)).to_numpy() & genc & (D["r1"].abs() < Y.TAVAN).to_numpy()
    M = Z.soguma(pd.DataFrame(M, index=idx, columns=C.columns), 20).to_numpy()
    tn = tepe.to_numpy()
    g = lambda i, a, b: np.nanmean(Cn[b][T[i]] / a[T[i]] - 1) * 100  # noqa: E731
    R = []
    for i, j in np.argwhere(M):
        yol = Cn[i:i + MAXN + 1, j]
        if i + MAXN >= N or not np.isfinite(yol).all():
            continue
        kk = next((d for d in range(1, MAXN + 1) if yol[d] < tn[i, j]), MAXN)
        brut = (yol[kk] / yol[0] - 1) * 100
        x = brut - g(i, Cn[i], i + kk) - MAL
        ac = On[i + 1, j]
        xa = (yol[kk] / ac - 1) * 100 - g(i, On[i + 1], i + kk) - MAL if np.isfinite(ac) and ac > 0 else np.nan
        R.append(dict(i=i, j=j, h=C.columns[j], gun=idx[i], kk=kk, yas=yas[i, j], brut=brut, x=x, xa=xa))
    d = pd.DataFrame(R).dropna(subset=["x"]).reset_index(drop=True)   # teknik düzeltme: evren ortalaması olmayan 2 işlem (2018) lab-n1'deki gibi dışarıda
    yaz("lab-n1b · 👶 genç hisse zirvesi kontrolleri" + (" · SAHTE" if E.SAHTE else ""))
    m, t = E.temkinli_t(d.x, d.gun)
    yaz(f"Temel: {len(d)} işlem · {d.h.nunique()} hisse · X {v(m)} (t {v(t, 1)}) · ortanca {v(d.x.median())} · mutlak ort {v(d.brut.mean())} ortanca {v(d.brut.median())}")
    s = {}
    a = d.dropna(subset=["xa"])
    m1, t1 = E.temkinli_t(a.xa, a.gun)
    s["K1"] = m1 >= 1 and t1 >= 2
    yaz(f"K1 ertesi gün açılıştan: X {v(m1)} (t {v(t1, 1)}) → {'✅' if s['K1'] else '❌'}")
    rng, P = np.random.default_rng(7), []
    for r in d.itertuples():
        hv = np.flatnonzero(genc[r.i] & np.isfinite(Cn[r.i + r.kk]))
        hv = hv[hv != r.j]
        P.append(([(Cn[r.i + r.kk, q] / Cn[r.i, q] - 1) * 100 - g(r.i, Cn[r.i], r.i + r.kk) - MAL for q in rng.choice(hv, 300)] if len(hv) else [np.nan] * 300))
    pl = np.nanmean(np.array(P), axis=0)
    s["K2"] = m > np.percentile(pl, 95)
    yaz(f"K2 rastgele başka genç hisse: ort {v(pl.mean())} · %95 {v(np.percentile(pl, 95))} → {'✅' if s['K2'] else '❌'}")
    yl = d.gun.dt.year
    cik = {y: d.x[yl != y].mean() for y in sorted(yl.unique())}
    s["K3"] = min(cik.values()) >= 1
    yaz("K3 yıl çıkarınca: " + " · ".join(f"{y} hariç {v(z)}" for y, z in cik.items()) + f" → {'✅' if s['K3'] else '❌'}")
    m4, t4 = E.temkinli_t(d.x - 0.3, d.gun)
    s["K4"] = m4 >= 1 and t4 >= 2
    yaz(f"K4 maliyet iki katı: X {v(m4)} (t {v(t4, 1)}) → {'✅' if s['K4'] else '❌'}")
    e5 = d.x.sort_values().iloc[:-5].mean()
    enh = d.groupby("h").x.sum().idxmax()
    eh = d.x[d.h != enh].mean()
    s["K5"] = e5 > 0 and eh >= 1
    yaz(f"K5 en iyi 5 işlem hariç {v(e5)} · {enh} hariç {v(eh)} → {'✅' if s['K5'] else '❌'}")
    yaz("SONUÇ: " + (" ".join(f"{k}{'✅' if z else '❌'}" for k, z in s.items())) + (" → SAĞLAM" if all(s.values()) else " → TAM SAĞLAM DEĞİL"))
    yaz("\nYıllara göre: " + " · ".join(f"{y}: n {len(z)} {v(z.x.mean())}" for y, z in d.groupby(yl)))
    ay = pd.Series(genc.sum(axis=1), index=idx).resample("QE").mean()
    yaz("Taranabilen genç likit hisse (çeyrek ort.): " + " · ".join(f"{k:%Y-%m} {z:.0f}" for k, z in ay.iloc[-14:].items()))
    ilk = pd.Series({c: C[c].first_valid_index() for c in C.columns}).dropna().sort_values()
    yaz("En yeni hisseler: " + " · ".join(f"{k} {z.date()}" for k, z in ilk.iloc[-12:].items()))
    yaz("Son 15 işlemin borsaya geliş tarihi (yaş): " + " · ".join(f"{r.h} {ilk[r.h].date()} ({r.yas})" for r in d.sort_values("gun").tail(15).itertuples()))
    yaz("Son 15 işlem: " + " · ".join(f"{r.h} {r.gun.date()} {v(r.x, 1)}" for r in d.sort_values("gun").tail(15).itertuples()))


if __name__ == "__main__":
    main()
    if not E.SAHTE:
        open("raporlar/lab_n1b_ozet.txt", "w", encoding="utf-8").write("\n".join(E.SAT) + "\n")
