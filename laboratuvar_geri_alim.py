# -*- coding: utf-8 -*-
"""
🧪🟢 lab-ga1 (27 Aralık 2026) — GERİ ALIM AYRI SİNYAL OLUR MU? Canlıya DOKUNMAZ.
━━━ ÖN KAYIT: raporlar/lab_ga1_plan.txt (sonuç GÖRÜLMEDEN commit edildi) ━━━
Çıktı: raporlar/lab_ga1_ozet.txt
"""
import os

import numpy as np
import pandas as pd

import laboratuvar_ekleme as E
import laboratuvar_zirve as Z

SAHTE, ETKI = E.SAHTE, E.ETKI
yaz, v = E.yaz, E.v
MAL, MAXN = 0.3, 20
PLASEBO_N = 300


def olaylar(D):
    """gün × hisse: o gün fiyatlanan geri alım haberi var mı."""
    C = D["C"]
    M = np.zeros(C.shape, bool)
    if SAHTE:
        rng = np.random.default_rng(21)
        M[-520:] = rng.random((520, C.shape[1])) < 0.03
        return M
    d = pd.read_csv("raporlar/lab_kap_olaylar.csv.gz", low_memory=False, usecols=["hisse", "tur", "r"])
    d = d[d.tur == "geri_alim"].dropna(subset=["r"])
    gi = {g: k for k, g in enumerate(C.index)}
    hj = {h: k for k, h in enumerate(C.columns)}
    atla = 0
    for h, r in zip(d.hisse, pd.to_datetime(d.r)):
        i, j = gi.get(pd.Timestamp(r)), hj.get(h)
        if i is None or j is None:
            atla += 1
            continue
        M[i, j] = True
    yaz(f"Geri alım haberi: {len(d)} · gün×hisse {int(M.sum())} · eşleşmeyen {atla} · {d.r.min()} → {d.r.max()}")
    return M


def gun_sonuc(D, i):
    """i. günün bütün hisseleri için ⭐ çıkışıyla X ve çıkış günü (temiz olmayanlar NaN)."""
    Cn, A, m = D["Cn"], D["A"], D["temiz"].to_numpy()[i]
    yol = Cn[i:i + MAXN + 1]
    ok = m & np.isfinite(yol).all(axis=0) & np.isfinite(A[i]) & (A[i] > 0)
    alt = yol[1:] < yol[0] - 2 * A[i]
    kk = np.where(alt.any(axis=0), alt.argmax(axis=0) + 1, MAXN)
    U = np.array([0.0] + [np.nanmean(yol[k][m] / yol[0][m] - 1) * 100 for k in range(1, MAXN + 1)])
    x = (yol[kk, np.arange(yol.shape[1])] / yol[0] - 1) * 100 - U[kk] - MAL
    return np.where(ok, x, np.nan), kk


def main():
    D = E.hazirla()
    C, idx, N = D["C"], D["C"].index, len(D["C"])
    yaz("🧪🟢 lab-ga1 · geri alım ayrı sinyal (27 Ara 2026)" + (" · ⚠️ SAHTE" if SAHTE else "") + (" + YAPAY ETKİ" if ETKI else ""))
    yaz(f"Fiyat: {C.shape[1]} hisse · → {idx[-1].date()} · ön kayıt raporlar/lab_ga1_plan.txt")
    M = olaylar(D)
    temiz, guc = D["temiz"].to_numpy(), D["gg"].to_numpy() >= 10
    cok = pd.DataFrame(M.astype(float)).rolling(10, min_periods=1).sum().to_numpy() >= 3
    gunler = np.flatnonzero(M.any(axis=1))
    gunler = gunler[gunler + MAXN < N]
    G = {i: gun_sonuc(D, i) for i in gunler}
    rng = np.random.default_rng(7)
    son12 = idx[gunler[-1]] - pd.DateOffset(months=12)
    yaz("X = işlem başına, piyasaya göre puan, maliyet dahil. t = gün/ay kümeli, küçük olanı.")
    for ad, mask, havuz_guc in (("H1 geri alım (hepsi)", M & temiz, False), ("H2 geri alım + 💪", M & temiz & guc, True),
                                ("H3 ısrarlı alım (10 günde ≥3)", M & temiz & cok, False)):
        S = Z.soguma(pd.DataFrame(mask, index=idx, columns=C.columns), 20).to_numpy()
        ii, jj = np.nonzero(S)
        s = np.isin(ii, gunler)
        ii, jj = ii[s], jj[s]
        x = np.array([G[i][0][j] for i, j in zip(ii, jj)]) + (3.0 if ETKI and SAHTE else 0.0)
        kk = np.array([G[i][1][j] for i, j in zip(ii, jj)])
        ok = np.isfinite(x)
        ii, jj, x, kk = ii[ok], jj[ok], x[ok], kk[ok]
        if len(x) < 30:
            yaz(f"\n{ad}: yalnız {len(x)} işlem → değerlendirilmedi")
            continue
        gun = idx[ii]
        m, t = E.temkinli_t(x, gun)
        parca = np.array_split(np.unique(ii), 3)
        don = [x[np.isin(ii, p)].mean() for p in parca]
        kil = x[gun >= son12].mean()
        say = pd.Series(ii).value_counts()
        havuz = {i: G[i][0][np.isfinite(G[i][0]) & (guc[i] if havuz_guc else True)] for i in say.index}
        pl = np.array([np.concatenate([rng.choice(havuz[i], n) for i, n in say.items() if len(havuz[i])]).mean() for _ in range(PLASEBO_N)])
        p95 = np.percentile(pl, 95)
        sart = [m >= 1.0, np.isfinite(t) and t >= 3.0, all(d > 0 for d in don), kil > 0, m > p95, len(x) >= 200]
        ay = len(x) / max(1, (gun.max() - gun.min()).days / 30.4)
        kotu = np.sort(x)[: max(1, len(x) // 10)].mean()
        yaz(f"\n{ad}: {len(x)} işlem · {len(np.unique(jj))} hisse · {gun.min().date()} → {gun.max().date()} · ayda ~{ay:.0f}")
        yaz(f"  X {v(m)} (t {v(t, 1)}) · kazanan %{(x > 0).mean() * 100:.0f} · ort. tutma {kk.mean():.1f} gün · en kötü %10 {v(kotu, 1)}"
            f" · dönemler " + " / ".join(v(d) for d in don) + f" · son 12 ay {v(kil)} · plasebo ort {v(pl.mean())} (%95 {v(p95)})")
        yaz("  şartlar (X ≥ 1 · t ≥ 3 · 3 dönem + · son 12 ay + · plasebo · n ≥ 200): " + " ".join("✅" if a else "❌" for a in sart)
            + " → " + ("✅ GEÇTİ" if all(sart) else "GEÇMEDİ"))
    # bilgi: mevcut sinyallerde geri alım var / yok
    T = E.sinyal_listesi(D)
    T = T[(T.i >= gunler[0] + 5) & (T.i <= gunler[-1])]
    son5 = pd.DataFrame(M.astype(float)).rolling(5, min_periods=1).sum().to_numpy() > 0
    yaz("\nBilgi (karar vermez) · mevcut sinyallerde son 5 iş gününde geri alım VAR / YOK:")
    for tur in ("⭐", "🏔", "📈"):
        d = T[T.tur == tur]
        x = np.array([(D["Cn"][i + k, j] / D["Cn"][i, j] - 1) * 100 - E.evren_ort(D, i, i, i + k) - MAL for i, j, k in zip(d.i, d.j, d.kk)])
        var = son5[d.i.to_numpy(), d.j.to_numpy()] if len(d) else np.array([], bool)
        if var.sum() and (~var).sum():
            yaz(f"  {tur}: VAR {v(np.nanmean(x[var]))} (n {var.sum()}) · YOK {v(np.nanmean(x[~var]))} (n {(~var).sum()})")


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001
        import traceback
        yaz("⚠️ HATA:\n" + traceback.format_exc())
        raise
    finally:
        if not SAHTE:
            os.makedirs("raporlar", exist_ok=True)
            open("raporlar/lab_ga1_ozet.txt", "w", encoding="utf-8").write("\n".join(E.SAT) + "\n")
