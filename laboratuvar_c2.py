# -*- coding: utf-8 -*-
"""🧪🛡 lab-c2 (24 Ara 2026) — 🏔 / 📈 çıkışında 2×ATR stop. ÖN KAYIT: raporlar/lab_c2_plan.txt. Canlıya dokunmaz."""
import os
import numpy as np
import pandas as pd
import laboratuvar_kk1 as K
import laboratuvar_zirve as Z
SAHTE = os.environ.get("SAHTE") == "1"
SAT = []
def yaz(s=""):
    print(s, flush=True); SAT.append(str(s))
def v(x, b=2):
    return "—" if x is None or not np.isfinite(x) else f"{x:+.{b}f}".replace(".", ",")
def main():
    O, H, L, C, V = Z.veri()
    X = K.xu100(C)
    yaz("🧪🛡 lab-c2 · 🏔/📈 çıkışında 2×ATR (24 Ara 2026)" + (" · ⚠️ SAHTE" if SAHTE else ""))
    N = len(C)
    r1 = C.pct_change(fill_method=None)
    bozuk = r1.abs() > 0.11
    evren = (V.rolling(20, min_periods=15).mean().shift(1) >= Z.LIK_MIN) & (C.notna().cumsum() >= 260) & C.notna()
    boz_ileri = bozuk.astype(float)[::-1].rolling(20, min_periods=1).max()[::-1].shift(-1).fillna(0).astype(bool)
    temiz = evren & ~boz_ileri & ~bozuk
    gg = (C / C.shift(126) - 1) * 100
    gg_rel = gg.sub(gg.where(evren).median(axis=1), axis=0)
    U = {k: ((C.shift(-k) / C - 1).where(temiz).mean(axis=1) * 100).to_numpy() for k in range(1, 21)}
    A = Z.atr(H, L, C, 14).to_numpy()
    Cn = C.to_numpy(); Xn = X.to_numpy()
    z252 = H.rolling(252, min_periods=240).max().shift(1); zn = z252.to_numpy()
    Z1 = Z.soguma((((C > z252) & (C.shift(1) <= z252.shift(1))) & temiz & (gg_rel >= 10)).fillna(False), Z.SOGUMA)
    R = C.div(X, axis=0); rz = R.rolling(252, min_periods=240).max().shift(1)
    G1 = Z.soguma((((R > rz) & (R.shift(1) <= rz.shift(1)) & (C <= z252)) & temiz & (gg_rel >= 10)).fillna(False), Z.SOGUMA)
    Rn, rzn = R.to_numpy(), rz.to_numpy()
    son12 = C.index[-1] - pd.DateOffset(months=13)
    for ad, M, tem, tol in (
        ("🏔 zirve kırılımı", Z1, lambda i, j, d: Cn[i + d, j] < zn[i, j], lambda i, j, d: Cn[i + d, j] < zn[i, j] - A[i, j]),
        ("📈 göreli zirve", G1, lambda i, j, d: Rn[i + d, j] < rzn[i, j], lambda i, j, d: Cn[i + d, j] < rzn[i, j] * Xn[i + d] - A[i, j])):
        kay = []
        for i, j in np.argwhere(M.to_numpy()):
            if i < 252 or i + 20 >= N or not np.isfinite(zn[i, j]) or not np.isfinite(rzn[i, j]) or not np.isfinite(A[i, j]):
                continue
            st = Cn[i, j] - 2 * A[i, j]
            r0 = K.islem(i, j, Cn, A, U, lambda d, i=i, j=j: tem(i, j, d))
            r1_ = K.islem(i, j, Cn, A, U, lambda d, i=i, j=j, s=st: Cn[i + d, j] < s)
            r2 = K.islem(i, j, Cn, A, U, lambda d, i=i, j=j: tol(i, j, d))
            if r0 and r1_ and r2:
                kay.append(dict(gun=C.index[i], TEM=r0["temel"], H1=r1_["temel"], H2=r2["temel"], k0=r0["kk"], k1=r1_["kk"], k2=r2["kk"]))
        df = pd.DataFrame(kay)
        gs = sorted(df.gun.unique()); p = np.array_split(gs, 3)
        dn = df.gun.map({g: k for k, a in enumerate(p) for g in a})
        def bil(x, k):
            return f"X {v(x.mean())} · kazanan %{(x > 0).mean()*100:.0f} · ort. tutma {k.mean():.1f} gün · en kötü %10 {v(np.sort(x.to_numpy())[:max(1, len(x)//10)].mean(), 1)}"
        yaz(f"\n{ad}: {len(df)} işlem")
        yaz(f"  TEMEL (seviye altı): {bil(df.TEM, df.k0)}")
        for h, ac, kk in (("H1", "2×ATR sabit stop", "k1"), ("H2", "seviye − 1×ATR tolerans", "k2")):
            f = df[h] - df.TEM
            m, t = K.kume_ort(f, df.gun)
            don = [f[dn == k].mean() for k in range(3)]
            kil = f[df.gun >= son12].mean()
            gec = m > 0 and np.isfinite(t) and t >= 3.0 and sum(d > 0 for d in don) >= 2 and kil > 0
            yaz(f"  {h} {ac}: {bil(df[h], df[kk])}")
            yaz(f"     fark {v(m)} (t {v(t, 1)}) · dönemler " + " / ".join(v(d) for d in don) + f" · son 12 ay {v(kil)} → " + ("✅ ÜSTÜN" if gec else "GEÇMEDİ"))
if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback; yaz("⚠️ HATA:\n" + traceback.format_exc()); raise
    finally:
        if not SAHTE:
            os.makedirs("raporlar", exist_ok=True)
            open("raporlar/lab_c2_ozet.txt", "w", encoding="utf-8").write("\n".join(SAT) + "\n")
