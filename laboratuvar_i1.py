# -*- coding: utf-8 -*-
"""🧪☁️ lab-i1 (24 Ara 2026) — Supertrend al / Ichimoku bulut kırılımı ayrı yöntem. ÖN KAYIT: raporlar/lab_i1_plan.txt. Canlıya dokunmaz."""
import os
import numpy as np
import pandas as pd
import laboratuvar_kk1 as K
import laboratuvar_zirve as Z
SAHTE = os.environ.get("SAHTE") == "1"
ETKI = os.environ.get("ETKI") == "1"
SAT = []
def yaz(s=""):
    print(s, flush=True); SAT.append(str(s))
def v(x, b=2):
    return "—" if x is None or not np.isfinite(x) else f"{x:+.{b}f}".replace(".", ",")
def supertrend(H, L, C, n=10, k=3.0):
    A = Z.atr(H, L, C, n).to_numpy()
    h, l, c = H.to_numpy(), L.to_numpy(), C.to_numpy()
    hl2 = (h + l) / 2
    ub, lb = hl2 + k * A, hl2 - k * A
    T, M = c.shape
    fub, flb = np.full((T, M), np.nan), np.full((T, M), np.nan)
    yon = np.zeros((T, M))          # +1 yeşil, -1 kırmızı
    st = np.full((T, M), np.nan)
    for t in range(1, T):
        pu, pl = fub[t - 1], flb[t - 1]
        cu = np.where(np.isnan(pu) | (ub[t] < pu) | (c[t - 1] > pu), ub[t], pu)
        cl = np.where(np.isnan(pl) | (lb[t] > pl) | (c[t - 1] < pl), lb[t], pl)
        fub[t], flb[t] = cu, cl
        py = yon[t - 1]
        y = np.where(py >= 0, np.where(c[t] < cl, -1, 1), np.where(c[t] > cu, 1, -1))
        y = np.where(np.isnan(c[t]) | np.isnan(cu), 0, y)
        yon[t] = y
        st[t] = np.where(y > 0, cl, cu)
    return pd.DataFrame(yon, index=C.index, columns=C.columns), pd.DataFrame(st, index=C.index, columns=C.columns)
def ichimoku_tepe(H, L):
    t9 = (H.rolling(9).max() + L.rolling(9).min()) / 2
    k26 = (H.rolling(26).max() + L.rolling(26).min()) / 2
    a = ((t9 + k26) / 2).shift(26)
    b = ((H.rolling(52).max() + L.rolling(52).min()) / 2).shift(26)
    return np.maximum(a, b)
def main():
    O, H, L, C, V = Z.veri()
    yaz("🧪☁️ lab-i1 · Supertrend al / Ichimoku bulut kırılımı (24 Ara 2026)" + (" · ⚠️ SAHTE" if SAHTE else "") + (" + YAPAY ETKİ" if ETKI else ""))
    X = K.xu100(C)
    N = len(C)
    r1 = C.pct_change(fill_method=None)
    bozuk = r1.abs() > 0.11
    evren = (V.rolling(20, min_periods=15).mean().shift(1) >= Z.LIK_MIN) & (C.notna().cumsum() >= 260) & C.notna()
    boz_ileri = bozuk.astype(float)[::-1].rolling(20, min_periods=1).max()[::-1].shift(-1).fillna(0).astype(bool)
    temiz = evren & ~boz_ileri & ~bozuk
    gg = (C / C.shift(126) - 1) * 100
    gg_rel = gg.sub(gg.where(evren).median(axis=1), axis=0)
    guclu = temiz & (gg_rel >= 10)
    U = {k: ((C.shift(-k) / C - 1).where(temiz).mean(axis=1) * 100).to_numpy() for k in range(1, 21)}
    yon, st = supertrend(H, L, C)
    tepe = ichimoku_tepe(H, L)
    s1 = (yon > 0) & (yon.shift(1) < 0)
    ust = C > tepe
    s2 = ust & ~ust.shift(1, fill_value=False)
    s1r = s1.astype(float).rolling(3, min_periods=1).max().astype(bool)
    s2r = s2.astype(float).rolling(3, min_periods=1).max().astype(bool)
    s3 = (s1 & s2r) | (s2 & s1r)
    Cn, stn, tpn, yn = C.to_numpy(), st.to_numpy(), tepe.to_numpy(), yon.to_numpy()
    # 🏔 / 📈 (çakışma bilgisi)
    z252 = H.rolling(252, min_periods=240).max().shift(1)
    zk = ((C > z252) & (C.shift(1) <= z252.shift(1))) & guclu
    R = C.div(X, axis=0); rz = R.rolling(252, min_periods=240).max().shift(1)
    gk = ((R > rz) & (R.shift(1) <= rz.shift(1))) & guclu
    mevcut = (zk | gk).astype(float).rolling(6, min_periods=1).max().astype(bool).to_numpy()   # yalnız geçmiş/aynı gün (ileriye bakmaz)
    gpos = np.argwhere(guclu.to_numpy())
    gpos = gpos[gpos[:, 0] + 20 < N]
    rng = np.random.default_rng(13)
    son12 = C.index[-1] - pd.DateOffset(months=13)
    sonuc = {}
    for ad, S, cik in (("H1 Supertrend yeşile döndü", s1, lambda i, j, d: yn[i + d, j] < 0),
                       ("H2 Ichimoku bulut kırılımı", s2, lambda i, j, d: Cn[i + d, j] < tpn[i + d, j]),
                       ("H3 ikisi birden (3 gün içinde)", s3, lambda i, j, d: yn[i + d, j] < 0 or Cn[i + d, j] < tpn[i + d, j])):
        M = Z.soguma((S & guclu).fillna(False), Z.SOGUMA).to_numpy()
        kay = []
        for i, j in np.argwhere(M):
            if i < 260 or i + 20 >= N:
                continue
            r = K.islem(i, j, Cn, np.ones_like(Cn), U, lambda d, i=i, j=j: cik(i, j, d))
            if r:
                x = r["temel"] + (2.0 if ETKI and SAHTE else 0.0)
                kay.append(dict(gun=C.index[i], X=x, kk=r["kk"], cak=bool(mevcut[i, j])))
        df = pd.DataFrame(kay)
        if len(df) < 50:
            yaz(f"\n{ad}: yalnız {len(df)} işlem"); continue
        m, t = K.kume_ort(df.X, df.gun)
        gs = sorted(df.gun.unique()); p = np.array_split(gs, 3)
        dn = df.gun.map({g: k for k, a in enumerate(p) for g in a})
        don = [df.X[dn == k].mean() for k in range(3)]
        kil = df.X[df.gun >= son12].mean()
        # plasebo: rastgele 💪 hisse-gün, aynı tutma süreleri
        kks = df.kk.to_numpy()
        pl = []
        for _ in range(300):
            sec = gpos[rng.integers(0, len(gpos), len(kks))]
            xs = (Cn[sec[:, 0] + kks, sec[:, 1]] / Cn[sec[:, 0], sec[:, 1]] - 1) * 100 - np.array([U[k][i] for k, i in zip(kks, sec[:, 0])]) - 0.3
            pl.append(np.nanmean(xs))
        p95 = np.nanpercentile(pl, 95)
        aylik = len(df) / max(1, (df.gun.max() - df.gun.min()).days / 30.4)
        sart = [m > 0, np.isfinite(t) and t >= 3.0, sum(d > 0 for d in don) >= 2, np.isfinite(kil) and kil > 0, m > p95]
        karar = "✅ GEÇTİ (ayrı yöntem adayı)" if all(sart) else "GEÇMEDİ"
        sonuc[ad] = karar
        yaz(f"\n{ad}: {len(df)} işlem ({df.gun.min().date()} → {df.gun.max().date()}, ayda ~{aylik:.0f})")
        yaz(f"  X {v(m)} puan (t {v(t, 1)}) · kazanan %{(df.X > 0).mean()*100:.0f} · ort. tutma {df.kk.mean():.1f} gün · dönemler "
            + " / ".join(v(d) for d in don) + f" · son 12 ay {v(kil)} · plasebo ort {v(np.nanmean(pl))} (%95 {v(p95)})")
        yaz(f"  bilgi: 🏔/📈 ile çakışan %{df.cak.mean()*100:.0f} → çakışmayan {int((~df.cak).sum())} işlem X {v(df.X[~df.cak].mean())} · çakışan X {v(df.X[df.cak].mean())}")
        yaz("  şartlar (X>0 · t≥3,0 · 2/3 dönem · son 12 ay · plasebo %95): " + " ".join("✅" if s else "❌" for s in sart) + f" → {karar}")
    yaz("\nÖZET: " + " · ".join(f"{a}: {k}" for a, k in sonuc.items()))
if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback; yaz("⚠️ HATA:\n" + traceback.format_exc()); raise
    finally:
        if not SAHTE:
            os.makedirs("raporlar", exist_ok=True)
            open("raporlar/lab_i1_ozet.txt", "w", encoding="utf-8").write("\n".join(SAT) + "\n")
