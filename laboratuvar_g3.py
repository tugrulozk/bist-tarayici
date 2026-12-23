# -*- coding: utf-8 -*-
"""🧪📈🥇 lab-g3 (23 Ara 2026) — 📈 içinde 🥇. ÖN KAYIT: raporlar/lab_g3_plan.txt (sonuç görülmeden). Canlıya dokunmaz."""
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
def fark_t(a, b):
    """iki grup ortalama farkı; gün kümeli varyanslarla t."""
    ma, ta = K.kume_ort(a.X, a.gun); mb, tb = K.kume_ort(b.X, b.gun)
    se = np.sqrt((ma / ta) ** 2 + (mb / tb) ** 2) if np.isfinite(ta) and np.isfinite(tb) and ta != 0 and tb != 0 else np.nan
    return ma - mb, (ma - mb) / se if se and np.isfinite(se) else np.nan
def main():
    O, H, L, C, V = Z.veri()
    X = K.xu100(C)
    yaz("🧪📈🥇 lab-g3 · göreli zirvede 🥇 (23 Ara 2026)" + (" · ⚠️ SAHTE" if SAHTE else "") + (" + YAPAY ETKİ" if ETKI else ""))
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
    Cn = C.to_numpy()
    z252 = H.rolling(252, min_periods=240).max().shift(1)
    R = C.div(X, axis=0)
    rz = R.rolling(252, min_periods=240).max().shift(1)
    G1 = (R > rz) & (R.shift(1) <= rz.shift(1)) & (C <= z252)
    G1 = Z.soguma((G1 & temiz & (gg_rel >= 10)).fillna(False), Z.SOGUMA)
    Rn, rzn, ggn = R.to_numpy(), rz.to_numpy(), gg_rel.to_numpy()
    kay = []
    for i, j in np.argwhere(G1.to_numpy()):
        if i + 20 >= N or i < 252 or not np.isfinite(rzn[i, j]):
            continue
        r = K.islem(i, j, Cn, A, U, lambda d, i=i, j=j, s=rzn[i, j]: Rn[i + d, j] < s)
        if r:
            kay.append(dict(gun=C.index[i], X=r["temel"], gg=ggn[i, j]))
    df = pd.DataFrame(kay).dropna()
    ogr = df[df.gun < "2023-01-01"]; tst = df[df.gun >= "2023-01-01"].copy()
    esik = ogr.gg.quantile(2 / 3)
    if ETKI and SAHTE:
        tst.loc[tst.gg >= esik, "X"] += 2.0
    yaz(f"📈 sinyal: {len(df)} · öğrenme (2019-2022) {len(ogr)} · test (2023 →) {len(tst)} · 🥇 eşiği (öğrenmeden) 6 ay göreli güç ≥ {esik:.1f}")
    for ad, d in (("ÖĞRENME (bilgi)", ogr), ("TEST (karar)", tst)):
        a, b = d[d.gg >= esik], d[d.gg < esik]
        f, t = fark_t(a, b)
        yaz(f"  {ad}: 🥇 n {len(a)} X {v(a.X.mean())} (kazanan %{(a.X > 0).mean()*100:.0f}) · diğer n {len(b)} X {v(b.X.mean())} (kazanan %{(b.X > 0).mean()*100:.0f}) · fark {v(f)} (t {v(t, 1)})")
    gs = sorted(tst.gun.unique()); yari = gs[len(gs) // 2]
    yf = []
    for p in (tst[tst.gun < yari], tst[tst.gun >= yari]):
        yf.append(p[p.gg >= esik].X.mean() - p[p.gg < esik].X.mean())
    a, b = tst[tst.gg >= esik], tst[tst.gg < esik]
    f, t = fark_t(a, b)
    sart = [f > 0, np.isfinite(t) and t >= 3.0, all(np.isfinite(x) and x > 0 for x in yf), len(a) >= 150]
    yaz(f"  test yarıları fark: {v(yf[0])} / {v(yf[1])}")
    yaz("  şartlar (fark > 0 · t ≥ 3,0 · iki yarı + · 🥇 n ≥ 150): " + " ".join("✅" if s else "❌" for s in sart)
        + (" → ✅ GEÇTİ (📈 mesajında 🥇 işareti adayı)" if all(sart) else " → GEÇMEDİ (elenir)"))
if __name__ == "__main__":
    try:
        main()
    except Exception:
        import traceback; yaz("⚠️ HATA:\n" + traceback.format_exc()); raise
    finally:
        if not SAHTE:
            os.makedirs("raporlar", exist_ok=True)
            open("raporlar/lab_g3_ozet.txt", "w", encoding="utf-8").write("\n".join(SAT) + "\n")
