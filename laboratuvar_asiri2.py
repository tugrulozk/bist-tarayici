# -*- coding: utf-8 -*-
"""
🧪🎈 lab-as2 (28 Aralık 2026) — AŞIRILIKTA YARISINI SAT, AŞIRILIK BİTİNCE GERİ AL (6 gösterge). Canlıya DOKUNMAZ.
━━━ ÖN KAYIT: raporlar/lab_as2_plan.txt (sonuç GÖRÜLMEDEN commit edildi) ━━━
"""
import os

import numpy as np
import pandas as pd

import laboratuvar_asiri as S
import laboratuvar_ekleme as E
import laboratuvar_zirve as Z

SAHTE, ETKI = S.SAHTE, S.ETKI
MAL, MAXN = 0.3, 20
yaz, v = S.yaz, S.v
AD = dict(NW="Nadaraya-Watson üst bant", BB="Bollinger üst bant (20,2)", RSI="RSI > 70", MFI="MFI > 80", WT="WaveTrend > 60", SRSI="Stoch RSI > 80")


def main():
    ham = Z.veri()
    Z.veri = lambda: ham
    D = E.hazirla()
    C, Cn, Cf, temiz = D["C"], D["Cn"], D["Cf"], D["temiz"]
    N = len(C)
    c_, h_, l_ = (pd.DataFrame(x.to_numpy()).ffill() for x in (C, ham[1], ham[2]))
    para = pd.DataFrame(ham[4].to_numpy())
    yaz("🧪🎈 lab-as2 · aşırılıkta yarısını sat, bitince geri al (28 Ara 2026)" + (" · ⚠️ SAHTE" if SAHTE else "") + (" + YAPAY ETKİ" if ETKI else ""))
    yaz(f"Veri: {C.shape[1]} hisse · {C.index[0].date()} → {C.index[-1].date()} · günlük mum · ön kayıt raporlar/lab_as2_plan.txt")
    U = np.full((MAXN + 1, N), np.nan)
    U[0] = 0.0
    for k in range(1, MAXN + 1):
        U[k] = ((C.shift(-k) / C - 1).where(temiz).mean(axis=1) * 100).to_numpy()
    R = pd.DataFrame(S.rsi(Cf))
    tp = (h_ + l_ + c_) / 3
    dt = tp.diff()
    poz, neg = para.where(dt > 0, 0).rolling(14).sum(), para.where(dt < 0, 0).rolling(14).sum()
    mfi = 100 * poz / (poz + neg)
    esa = tp.ewm(span=10, adjust=False).mean()
    de = (tp - esa).abs().ewm(span=10, adjust=False).mean()
    wt = ((tp - esa) / (0.015 * de)).ewm(span=21, adjust=False).mean()
    rmin, rmax = R.rolling(14).min(), R.rolling(14).max()
    srsi = (100 * (R - rmin) / (rmax - rmin)).rolling(3).mean()
    bb = c_.rolling(20).mean() + 2 * c_.rolling(20).std(ddof=0)
    M = dict(BB=(c_ > bb).to_numpy(), RSI=(R > 70).to_numpy(), MFI=(mfi > 80).to_numpy(), WT=(wt > 60).to_numpy(), SRSI=(srsi > 80).to_numpy())
    T = E.sinyal_listesi(D)
    kay, tur_kay = [], []

    def seg(j, a, b):
        return (Cn[b, j] / Cn[a, j] - 1) * 100 - U[b - a][a]

    for j, G in T.groupby("j"):
        gun = sorted({g for i, kk in zip(G.i, G.kk) for g in range(i + 1, i + kk)})
        ust = S.nw_ust(Cf[:, j], gun)
        for i, tur, kk in zip(G.i, G.tur, G.kk):
            c, gir = Cn[:, j], Cn[i, j]
            temel = seg(j, i, i + kk) - MAL
            rec = dict(gun=C.index[i], tur=tur, temel=temel)
            for h in AD:
                icerde, bas, x, tn, nt = True, i, 0.0, 0, 0
                for g in range(i + 1, i + kk):
                    asiri = c[g] > ust.get(g, np.inf) if h == "NW" else bool(M[h][g, j])
                    if icerde and asiri and c[g] > gir:
                        x += seg(j, bas, g)
                        icerde, sat = False, g
                        nt += 1
                        if SAHTE and ETKI and h == "BB":
                            x += 4.0
                    elif not icerde and not asiri:
                        icerde, bas = True, g
                        tn += 1
                        tur_kay.append(dict(tur=tur, h=h, fark=(c[g] / c[sat] - 1) * 100, alindi=True))
                if icerde:
                    x += seg(j, bas, i + kk)
                else:
                    tur_kay.append(dict(tur=tur, h=h, fark=np.nan, alindi=False))
                rec[f"t{h}"] = nt > 0
                rec[f"M{h}"] = (0.5 * x + 0.5 * seg(j, i, i + kk) - MAL) if nt else temel   # ek maliyetsiz
                rec[h] = rec[f"M{h}"] - 0.5 * MAL * tn
            kay.append(rec)
    T2, TK = pd.DataFrame(kay), pd.DataFrame(tur_kay)
    yaz("Puan = piyasaya göre, maliyet dahil, işlem başına. Fark = varyant − bugünkü kural (aynı işlemler). t = gün/ay kümeli, küçük olanı.")
    son12 = C.index[-1] - pd.DateOffset(months=12)
    ozet = []
    for tur in ("⭐", "🏔", "📈"):
        df = T2[T2.tur == tur].dropna(subset=["temel"] + list(AD)).reset_index(drop=True)
        if len(df) < 30:
            yaz(f"\n{tur}: {len(df)} işlem → değerlendirilmedi")
            continue
        p = np.array_split(sorted(df.gun.unique()), 3)
        dn = df.gun.map({g: k for k, a in enumerate(p) for g in a})
        yaz(f"\n{tur}: {len(df)} işlem · {df.gun.min().date()} → {df.gun.max().date()} · TEMEL X {v(df.temel.mean())}")
        for h, ad in AD.items():
            f, nt = df[h] - df.temel, int(df[f"t{h}"].sum())
            m, t = E.temkinli_t(f, df.gun)
            don = [f[dn == k].mean() for k in range(3)]
            kil, tet = f[df.gun >= son12].mean(), f[df[f"t{h}"]].mean()
            if nt < 100:
                karar = "KARAR YOK (az)"
            elif m > 0 and np.isfinite(t) and t >= 3.0 and sum(x > 0 for x in don) >= 2 and kil > 0:
                karar = "✅ ÜSTÜN"
            elif m >= -0.25 and sum(x >= -0.25 for x in don) >= 2 and tet >= -0.5:
                karar = "🟡 ZARARSIZ"
            else:
                karar = "❌ ZARARLI"
            ozet.append(f"{tur} {h} {karar}")
            q = TK[(TK.tur == tur) & (TK.h == h)]
            a = q[q.alindi].fark
            yaz(f"  {ad}: tetiklenen %{nt / len(df) * 100:.0f} (n {nt}) · X {v(df[h].mean())} · fark {v(m)} (t {v(t, 1)}) · tetiklenenlerde {v(tet)}"
                f" · dönemler " + " / ".join(v(x) for x in don) + f" · son 12 ay {v(kil)} · ek maliyetsiz fark {v((df[f'M{h}'] - df.temel).mean())} → {karar}")
            if len(a):
                yaz(f"     turlar {len(q)}: geri alış satıştan UCUZ %{(a < 0).mean() * 100:.0f} · geri alış/satış farkı ort {v(a.mean())}% · ortanca {v(a.median())}%"
                    f" · ucuz olanlarda ort {v(a[a < 0].mean())}% · pahalı olanlarda ort {v(a[a >= 0].mean())}% · geri alınamayan %{(~q.alindi).mean() * 100:.0f}")
    yaz("\nÖZET: " + " · ".join(ozet))


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001
        import traceback
        yaz("⚠️ HATA:\n" + traceback.format_exc())
        raise
    finally:
        if not SAHTE:
            open("raporlar/lab_as2_ozet.txt", "w", encoding="utf-8").write("\n".join(S.SAT) + "\n")
