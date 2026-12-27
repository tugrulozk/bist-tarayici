# -*- coding: utf-8 -*-
"""🧪🆕 lab-n1 (27 Aralık 2026) — altı yeni bakış açısı. Canlıya DOKUNMAZ. ÖN KAYIT: raporlar/lab_n1_plan.txt. Çıktı: raporlar/lab_n1_ozet.txt"""
import os

import numpy as np
import pandas as pd

import laboratuvar_ekleme as E
import laboratuvar_kk1 as K
import laboratuvar_zirve as Z

SAHTE, ETKI, yaz, v = E.SAHTE, E.ETKI, E.yaz, E.v
MAL, MAXN, PL = 0.3, 20, 300
TAVAN = 0.05 if SAHTE else 0.095


def hazirla():
    O, H, L, C, V = Z.veri()
    if SAHTE:   # genç hisse: sütunların yarısı sonradan başlar
        rng = np.random.default_rng(4)
        for j in range(100, C.shape[1]):
            b = int(rng.integers(300, len(C) - 200))
            for M in (O, H, L, C, V):
                M.iloc[:b, j] = np.nan
    X = K.xu100(C)
    r1 = C.pct_change(fill_method=None)
    bozuk = r1.abs() > 0.11
    yas = C.notna().cumsum()
    lik = (V.rolling(20, min_periods=15).mean().shift(1) >= Z.LIK_MIN) & C.notna()
    boz_ileri = bozuk.astype(float)[::-1].rolling(20, min_periods=1).max()[::-1].shift(-1).fillna(0).astype(bool)
    saglam = lik & ~boz_ileri & ~bozuk
    temiz = saglam & (yas >= 260)
    gg = (C / C.shift(126) - 1) * 100
    gg = gg.sub(gg.where(lik & (yas >= 260)).median(axis=1), axis=0)
    return dict(O=O, H=H, C=C, V=V, X=X, r1=r1, yas=yas, saglam=saglam, temiz=temiz, gg=gg, A=Z.atr(H, L, C, 14).to_numpy(), Cn=C.to_numpy())


def main():
    D = hazirla()
    C, H, O, V, r1, idx, Cn, A = D["C"], D["H"], D["O"], D["V"], D["r1"], D["C"].index, D["Cn"], D["A"]
    N, T = len(C), D["temiz"].to_numpy()
    yaz("🧪🆕 lab-n1 · altı yeni bakış açısı (27 Ara 2026)" + (" · ⚠️ SAHTE" if SAHTE else "") + (" + YAPAY ETKİ" if ETKI else ""))
    yaz(f"Veri: {C.shape[1]} hisse · {idx[0].date()} → {idx[-1].date()} · ön kayıt raporlar/lab_n1_plan.txt")
    yaz("X = işlem başına, piyasaya göre puan, maliyet dahil. t = gün/ay kümeli, küçük olanı.")
    Uo = {}

    def ort(i, k):
        if (i, k) not in Uo:
            Uo[(i, k)] = np.nanmean(Cn[i + k][T[i]] / Cn[i][T[i]] - 1) * 100 if T[i].any() else np.nan
        return Uo[(i, k)]

    def islet(M, cikis):
        """M: gün×hisse sinyal; cikis: 'atr' | 'sabit' | seviye matrisi."""
        out = []
        for i, j in np.argwhere(M):
            if i + MAXN >= N:
                continue
            yol = Cn[i:i + MAXN + 1, j]
            if not np.isfinite(yol).all():
                continue
            if isinstance(cikis, str):
                s = yol[0] - 2 * A[i, j] if cikis == "atr" else -np.inf
            else:
                s = cikis[i, j]
            if np.isnan(s):
                continue
            kk = next((d for d in range(1, MAXN + 1) if yol[d] < s), MAXN)
            out.append((i, j, kk, (yol[kk] / yol[0] - 1) * 100 - ort(i, kk) - MAL))
        return pd.DataFrame(out, columns=["i", "j", "kk", "x"])

    mev = E.sinyal_listesi(D)
    mevset = {(int(i) + d, int(j)) for i, j in zip(mev.i, mev.j) for d in range(-5, 6)}
    rng = np.random.default_rng(7)
    ozet = {}

    def karar(ad, df):
        df = df.dropna().reset_index(drop=True)
        if ETKI and SAHTE:
            df["x"] += 3.0
        if len(df) < 30:
            yaz(f"\n{ad}: yalnız {len(df)} işlem → değerlendirilmedi")
            ozet[ad[:2]] = "az veri"
            return
        x, gun = df.x.to_numpy(), idx[df.i]
        m, t = E.temkinli_t(x, gun)
        don = [x[df.i.isin(p)].mean() for p in np.array_split(np.unique(df.i), 3)]
        kil = x[gun >= gun.max() - pd.DateOffset(months=12)].mean()
        hav = {i: np.flatnonzero(T[i]) for i in df.i.unique()}
        P = np.empty((PL, len(df)))
        for n, (i, k) in enumerate(zip(df.i, df.kk)):
            j = rng.choice(hav[i], PL) if len(hav[i]) else np.zeros(PL, int)
            P[:, n] = (Cn[i + k, j] / Cn[i, j] - 1) * 100 - ort(i, k) - MAL
        pl = np.nanmean(P, axis=1)
        p95 = np.percentile(pl, 95)
        s = [m >= 1, np.isfinite(t) and t >= 3, all(d > 0 for d in don), kil > 0, m > p95, len(x) >= 150]
        ay = len(x) / max(1, (gun.max() - gun.min()).days / 30.4)
        ayr = np.mean([(i, j) in mevset for i, j in zip(df.i, df.j)]) * 100
        ozet[ad[:2]] = "✅ GEÇTİ" if all(s) else "GEÇMEDİ"
        yaz(f"\n{ad}: {len(x)} işlem · {df.j.nunique()} hisse · {gun.min().date()} → {gun.max().date()} · ayda ~{ay:.0f}")
        yaz(f"  X {v(m)} (t {v(t, 1)}) · kazanan %{(x > 0).mean() * 100:.0f} · ort. tutma {df.kk.mean():.1f} gün · en kötü %10 {v(np.sort(x)[:max(1, len(x) // 10)].mean(), 1)}"
            f" · dönemler " + " / ".join(v(d) for d in don) + f" · son 12 ay {v(kil)} · plasebo ort {v(pl.mean())} (%95 {v(p95)}) · mevcut sinyallerle örtüşme %{ayr:.0f}")
        yaz("  şartlar (X ≥ 1 · t ≥ 3 · 3 dönem · son 12 ay · plasebo · n ≥ 150): " + " ".join("✅" if a else "❌" for a in s) + f" → {ozet[ad[:2]]}")

    normal = (r1.abs() < TAVAN).to_numpy()
    sag = D["saglam"].to_numpy()
    sog = lambda M: Z.soguma(pd.DataFrame(M, index=idx, columns=C.columns), 20).to_numpy()  # noqa: E731
    # N1
    tepe = H.cummax().shift(1)
    yeni = ~C.iloc[:5].notna().any().to_numpy()      # veri başında zaten işlem gören hisseler genç sayılmaz
    yas = D["yas"].to_numpy()
    M = (C > tepe).to_numpy() & (C.shift(1) <= tepe.shift(1)).to_numpy() & (yas >= 40) & (yas <= 251) & yeni[None, :] & sag & normal
    karar("N1 👶 genç hisse zirvesi", islet(sog(M), tepe.to_numpy()))
    # N2
    M = (V >= V.rolling(50, min_periods=50).max()).to_numpy() & T & normal
    karar("N2 📢 olağandışı hacim", islet(sog(M), "atr"))
    # N3
    tv = (r1 >= TAVAN)
    ilk = tv & (tv.astype(float).rolling(60, min_periods=1).sum() == 1)
    M = ilk.shift(1, fill_value=False).to_numpy() & (r1 > 0).to_numpy() & T & normal
    karar("N3 🔒 ilk tavan sonrası tutunma", islet(sog(M), "atr"))

    def sirala(S, gunler, k=10):
        M = np.zeros(C.shape, bool)
        for i in gunler:
            s = np.where(T[i] & normal[i], S[i], np.nan)
            if np.isfinite(s).sum() >= 50:
                M[i, np.argsort(np.where(np.isfinite(s), -s, np.inf))[:k]] = True
        return M
    # N4
    gece = np.log(O / C.shift(1)).where(lambda z: z.abs() < 0.11).rolling(20, min_periods=18).sum().to_numpy()
    ayb = [i for i in range(280, N) if idx[i].month != idx[i - 1].month]
    karar("N4 🌙 gece gücü (aylık ilk 10)", islet(sirala(gece, ayb), "sabit"))
    # N5
    if SAHTE:
        pay = pd.DataFrame(np.random.default_rng(8).normal(0, 1, C.shape), index=idx, columns=C.columns)
        pay.iloc[:-450] = np.nan
    else:
        d = pd.read_csv("raporlar/lab_yabanci_veri.csv.gz")
        d["tarih"] = pd.to_datetime(d.tarih)
        pay = d.pivot_table(index="tarih", columns="sembol", values="yabanci_pay").reindex(index=idx, columns=C.columns).ffill(limit=3)
    fark = (pay - pay.shift(20)).to_numpy()
    var = np.flatnonzero(np.isfinite(fark).sum(axis=1) >= 50)
    karar("N5 🌍 yabancı payı aylık", islet(sirala(fark, var[::5]), "sabit"))
    # N6
    t = mev[mev.tur != "⭐"].copy()
    t["x"] = [(Cn[i + k, j] / Cn[i, j] - 1) * 100 - ort(i, k) - MAL for i, j, k in zip(t.i, t.j, t.kk)]
    if SAHTE:
        t["b"] = np.random.default_rng(9).random(len(t)) < 0.5
    else:
        q = pd.read_csv("raporlar/lab_temel_veri.csv.gz")
        q["yayin"] = pd.to_datetime(q.yayin)
        on = q[["sembol", "yil", "c", "kar_q"]].assign(yil=q.yil + 1).rename(columns={"kar_q": "on"})
        q = q.merge(on, on=["sembol", "yil", "c"], how="left").sort_values("yayin")
        q["b"] = np.where(q.kar_q.notna() & q.on.notna(), ((q.kar_q > 0) & (q.kar_q > q.on)).astype(float), np.nan)
        G = {s: g for s, g in q.groupby("sembol")}
        def buyur(i, j):
            g = G.get(C.columns[j])
            if g is None:
                return np.nan
            g = g[g.yayin < idx[i]]
            return g.b.iloc[-1] if len(g) and (idx[i] - g.yayin.iloc[-1]).days <= 150 else np.nan
        t["b"] = [buyur(i, j) for i, j in zip(t.i, t.j)]
    t = t.dropna(subset=["b", "x"]).reset_index(drop=True)
    t["b"] = t.b.astype(bool)
    if ETKI and SAHTE:
        t.loc[t.b, "x"] += 3.0
    a, b = t[t.b], t[~t.b]
    if min(len(a), len(b)) >= 30:
        y = t.x.to_numpy() - np.where(t.b, a.x.mean(), b.x.mean())
        def kum(kod):
            w = np.where(t.b, y / len(a), -y / len(b))
            s = np.bincount(pd.factorize(kod)[0], weights=w)
            return (a.x.mean() - b.x.mean()) / np.sqrt((s ** 2).sum() * len(s) / (len(s) - 1))
        tt = min(kum(idx[t.i]), kum(idx[t.i].strftime("%Y-%m")), key=abs)
        don = []
        for p in np.array_split(np.unique(t.i), 3):
            u = t[t.i.isin(p)]
            don.append(u[u.b].x.mean() - u[~u.b].x.mean())
        f = a.x.mean() - b.x.mean()
        ok = f >= 1 and tt >= 3 and all(z > 0 for z in don) and min(len(a), len(b)) >= 100
        ozet["N6"] = "✅ GEÇTİ" if ok else "GEÇMEDİ"
        yaz(f"\nN6 📊 kârı büyüyen zirve (🏔 + 📈): büyüyen {v(a.x.mean())} (n {len(a)}) · diğer {v(b.x.mean())} (n {len(b)}) · fark {v(f)} (t {v(tt, 1)})"
            f" · dönemler " + " / ".join(v(z) for z in don) + f" · {idx[t.i.min()].date()} → {idx[t.i.max()].date()} → {ozet['N6']}")
    yaz("\nÖZET: " + " · ".join(f"{k} {s}" for k, s in ozet.items()))


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001
        import traceback
        yaz("⚠️ HATA:\n" + traceback.format_exc())
        raise
    finally:
        if not SAHTE:
            open("raporlar/lab_n1_ozet.txt", "w", encoding="utf-8").write("\n".join(E.SAT) + "\n")
