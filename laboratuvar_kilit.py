# -*- coding: utf-8 -*-
"""🧪🔓 lab-l1 (1 Oca 2027) — halka arzda ortak satış yasağı bitişi. Canlıya DOKUNMAZ. Ön kayıt: raporlar/lab_l1_plan.txt"""
import os

import numpy as np
import pandas as pd

import laboratuvar_denetim as DN
import laboratuvar_endeks as E
import laboratuvar_kk1 as K
import laboratuvar_zirve as Z

SAHTE = os.environ.get("SAHTE") == "1"
ETKI = os.environ.get("ETKI") == "1"
yaz, y = E.yaz, E.y


def main():
    O, H, L, C, V = Z.veri()
    if SAHTE:
        rng = np.random.default_rng(4)
        for j in range(50, C.shape[1]):
            C.iloc[:int(rng.integers(100, len(C) - 350)), j] = np.nan
        V = V.where(C.notna())
    X = K.xu100(C)
    idx, N, Cn, xn = C.index, len(C), C.to_numpy(), X.to_numpy()
    r = C.pct_change(fill_method=None).to_numpy()
    lik = (V.rolling(20, min_periods=15).mean().shift(1) >= Z.LIK_MIN).to_numpy()
    yaz("🧪🔓 lab-l1 · halka arzda ortak satış yasağı bitişi (1 Oca 2027) · ön kayıt raporlar/lab_l1_plan.txt" + (" · ⚠️ SAHTE" if SAHTE else "") + (" + YAPAY ETKİ" if ETKI else ""))
    ilk = {j: int(np.flatnonzero(np.isfinite(Cn[:, j]))[0]) for j in range(C.shape[1]) if np.isfinite(Cn[:, j]).any()}
    ilk = {j: i for j, i in ilk.items() if i > 10}
    yaz(f"Veri: {C.shape[1]} hisse · {idx[0].date()} → {idx[-1].date()} · sonradan işlem görmeye başlayan {len(ilk)} hisse")
    yy = pd.Series([idx[i].year for i in ilk.values()]).value_counts().sort_index()
    yaz("İlk gün yılları: " + " · ".join(f"{a}: {b}" for a, b in yy.items()))

    def topla(sure, kay, bas, ek=0.0):
        out = []
        for j, i0 in ilk.items():
            hedef = idx[i0] + pd.Timedelta(days=sure)
            if hedef > idx[-1]:
                continue
            i = int(np.searchsorted(idx, hedef)) + kay + bas
            if i < i0 + 25 or i + 20 >= N or not lik[i, j] or not np.isfinite(Cn[i:i + 21, j]).all():
                continue
            if r[i, j] >= DN.TAVAN or np.abs(r[i + 1:i + 21, j]).max() > 0.11:
                continue
            m = (Cn[i + 20, j] / Cn[i, j] - 1) * 100 - 0.3 + ek
            out.append((idx[i], C.columns[j], m, m - (xn[i + 20] / xn[i] - 1) * 100))
        return pd.DataFrame(out, columns=["gun", "s", "mut", "xe"])

    for sure in (365, 180):
        yaz(f"\n━━ İlk işlem gününden {sure} gün sonra")
        for ad, bas in (("ÖNCE (T−20 → T)", -20), ("SONRA (T+5 → T+25)", 5)):
            d = topla(sure, 0, bas, 8.0 if ETKI and bas > 0 else 0.0)
            k = pd.concat([topla(sure, -60, bas), topla(sure, 60, bas)])
            if len(d) < 60:
                yaz(f"  {ad}: n {len(d)} (az)")
                continue
            m, t = E.tkum(d.xe, d.gun)
            dn = [d.xe[d.gun.isin(g)].mean() for g in np.array_split(sorted(d.gun.unique()), 3)]
            f = m - k.xe.mean()
            kr = "✅ ALIM ADAYI" if m >= 1 and t >= 3 and min(dn) > 0 and f >= 1 else "⚠️ UZAK DUR ADAYI" if m <= -1 and t <= -3 and max(dn) < 0 and f <= -1 else "GEÇMEDİ"
            yaz(f"  {ad}: n {len(d)} · mutlak {y(d.mut.mean(), 2)}% · XE {y(m, 2)} (t {y(t)}) · ortanca {y(d.xe.median(), 2)} · endeksi geçen %{(d.xe > 0).mean() * 100:.0f} · dönemler "
                + " / ".join(y(v, 2) for v in dn) + f" · kıyas {y(k.xe.mean(), 2)} (ortanca {y(k.xe.median(), 2)}, n {len(k)}) → {kr}")
            yaz("     yıllar: " + " · ".join(f"{a} {y(b.mean())} (n {len(b)})" for a, b in d.xe.groupby(d.gun.dt.year)))


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001
        import traceback
        yaz("⚠️ HATA:\n" + traceback.format_exc())
        raise
    finally:
        if not SAHTE:
            open("raporlar/lab_l1_ozet.txt", "w", encoding="utf-8").write("\n".join(E.SAT) + "\n")
