# -*- coding: utf-8 -*-
"""lab-ys1 (27 Ara 2026): ⭐ ertesi sabah açılıştan alınır mı? Canlıya DOKUNMAZ. ÖN KAYIT: raporlar/lab_ys1_plan.txt"""
import numpy as np
import pandas as pd

import laboratuvar_ekleme as E
import laboratuvar_kk1 as K
import laboratuvar_yeni as Y

yaz, v, MAXN, MAL = E.yaz, E.v, 20, 0.3


def main():
    D = Y.hazirla()
    C, idx, Cn, On, A, T = D["C"], D["C"].index, D["Cn"], D["O"].to_numpy(), D["A"], D["temiz"].to_numpy()
    ort = lambda i, taban, son: np.nanmean(Cn[son][T[i]] / taban[T[i]] - 1) * 100  # noqa: E731
    R, atla = [], 0
    for i, j in K.yildiz_sinyaller(C, None, list(C.columns)):
        if i + MAXN >= len(C) or not T[i].any() or not np.isfinite(A[i, j]) or A[i, j] <= 0 or not np.isfinite(Cn[i:i + MAXN + 1, j]).all():
            continue
        yol, a2, ac = Cn[i:i + MAXN + 1, j], 2 * A[i, j], On[i + 1, j]
        cik = lambda s: next((d for d in range(1, MAXN + 1) if yol[d] < s), MAXN)  # noqa: E731
        k0 = cik(yol[0] - a2)
        x0 = (yol[k0] / yol[0] - 1) * 100 - ort(i, Cn[i], i + k0) - MAL
        if not np.isfinite(ac) or ac >= yol[0] * 1.095 or ac < yol[0] - a2:
            atla += 1
            R.append((idx[i], i, x0, np.nan, np.nan))
            continue
        k1 = cik(ac - a2)
        x1 = (yol[k1] / ac - 1) * 100 - ort(i, On[i + 1], i + k1) - MAL + (3 if E.ETKI and E.SAHTE else 0)
        R.append((idx[i], i, x0, x1, (ac / yol[0] - 1) * 100))
    d = pd.DataFrame(R, columns=["gun", "i", "x0", "x1", "bos"]).dropna(subset=["x0"])
    g = d.dropna(subset=["x1"]).reset_index(drop=True)
    yaz("🧪⭐🌅 lab-ys1 · ⭐ ertesi sabah açılıştan" + (" · SAHTE" if E.SAHTE else "") + (" + ETKİ" if E.ETKI else ""))
    m0, t0 = E.temkinli_t(d.x0, d.gun)
    m, t = E.temkinli_t(g.x1, g.gun)
    don = [g.x1[g.i.isin(p)].mean() for p in np.array_split(np.unique(g.i), 3)]
    d0 = [g.x0[g.i.isin(p)].mean() for p in np.array_split(np.unique(g.i), 3)]
    kil = g.x1[g.gun >= g.gun.max() - pd.DateOffset(months=12)].mean()
    ok = m >= 1 and np.isfinite(t) and t >= 3 and all(q > 0 for q in don) and kil > 0
    yaz(f"Kapanıştan: X {v(m0)} (t {v(t0, 1)}, n {len(d)}) · {d.gun.min().date()} → {d.gun.max().date()}")
    yaz(f"Sabah açılıştan: X {v(m)} (t {v(t, 1)}, n {len(g)}, alınamayan {atla}) · kazanan %{(g.x1 > 0).mean() * 100:.0f} · dönemler " + " / ".join(v(q) for q in don)
        + " (kapanıştan " + " / ".join(v(q) for q in d0) + f") · son 12 ay {v(kil)} → {'✅ ALINABİLİR' if ok else 'ALINMAZ (geçmedi)'}")
    mf, tf = E.temkinli_t(g.x1 - g.x0, g.gun)
    yaz(f"Bilgi · aynı işlemlerde sabah − kapanış: {v(mf)} (t {v(tf, 1)}) · ortalama açılış boşluğu {v(g.bos.mean())}%")
    for ad, s in (("açılış ≤ kapanış", g.bos <= 0), ("boşluk %0-2", (g.bos > 0) & (g.bos <= 2)), ("boşluk > %2", g.bos > 2)):
        if s.sum():
            yaz(f"  {ad}: n {int(s.sum())} · sabah {v(g.x1[s].mean())} · kapanıştan {v(g.x0[s].mean())}")


if __name__ == "__main__":
    main()
    if not E.SAHTE:
        open("raporlar/lab_ys1_ozet.txt", "w", encoding="utf-8").write("\n".join(E.SAT) + "\n")
