# -*- coding: utf-8 -*-
"""🧪⚖️ lab-e3 (31 Ara 2026) — gerçekçi ölçüyle ⭐ denetimi ve süzgeçler. Canlıya DOKUNMAZ. Ön kayıt: raporlar/lab_e3_plan.txt"""
import os

import numpy as np
import pandas as pd

import laboratuvar_denetim as DN
import laboratuvar_endeks as E
import laboratuvar_kk1 as K
import laboratuvar_portfoy as P
import laboratuvar_zirve as Z

SAHTE = os.environ.get("SAHTE") == "1"
ETKI = os.environ.get("ETKI") == "1"
yaz, y = E.yaz, E.y


def yildiz_tablo(D, C, A, taban=True, tavan_ele=True):
    Cn, r = D["Cn"], D["r1"].to_numpy()
    N, out = len(Cn), []
    for i, j in K.yildiz_sinyaller(C, None, list(C.columns)):
        if i + 20 >= N or not np.isfinite(A[i, j]) or not np.all(np.isfinite(Cn[i:i + 21, j])):
            continue
        if tavan_ele and np.isfinite(r[i, j]) and r[i, j] >= DN.TAVAN:
            continue
        s = Cn[i, j] - 2 * A[i, j]
        e = i + P.cikis_gunu(lambda d: Cn[i + d, j] < s)
        if taban:
            for _ in range(5):
                if e + 1 < N and np.isfinite(r[e, j]) and r[e, j] <= DN.TABAN and np.isfinite(Cn[e + 1, j]):
                    e += 1
                else:
                    break
        g = D["gm"].iat[i, j]
        out.append((i, j, e, g if np.isfinite(g) else -999, "⭐"))
    return pd.DataFrame(out, columns=["i", "j", "e", "guc", "tur"])


def main():
    O, H, L, C, V = Z.veri()
    X = K.xu100(C)
    idx = C.index
    yaz("🧪⚖️ lab-e3 · gerçekçi ölçü: ⭐ denetimi + süzgeçler (31 Ara 2026) · ön kayıt raporlar/lab_e3_plan.txt" + (" · ⚠️ SAHTE" if SAHTE else "") + (" + YAPAY ETKİ" if ETKI else ""))
    yaz(f"Veri: {C.shape[1]} hisse · {idx[0].date()} → {idx[-1].date()}")
    D = DN.hazirla(C, H, L, V, X)
    CF = C.ffill().to_numpy()
    A = Z.atr(H, L, C, 14).to_numpy()
    tav = D["r1"] >= DN.TAVAN
    canli = {t: Z.soguma((s & D["temiz"]).fillna(False), Z.SOGUMA) & ~tav & (D["gx"] >= 10) for t, s in D["S"].items()}
    ZT = DN.tablo(D, lambda t: canli[t], True)
    yaz("\n━━ BÖLÜM 1 · ⭐ (XE, işlem başına BIST100'e göre)")
    DN.satir("eski ölçü", DN.xe(yildiz_tablo(D, C, A, False, False), CF, X, idx))
    DN.satir("tavanda giriş yok", DN.xe(yildiz_tablo(D, C, A, False, True), CF, X, idx))
    YT = yildiz_tablo(D, C, A)
    DN.satir("GERÇEKÇİ (tabanda satılamaz)", DN.xe(YT, CF, X, idx), True, True)

    T = DN.xe(pd.concat([YT, ZT], ignore_index=True), CF, X, idx)
    i, j = T.i.to_numpy(), T.j.to_numpy()
    sira = V.rolling(20, min_periods=15).mean().shift(1).rank(axis=1, ascending=False).to_numpy()
    zar = tav.astype(float).rolling(21, min_periods=1).max().shift(1).fillna(0).to_numpy()
    ust = (X > X.rolling(200, min_periods=200).mean()).to_numpy()
    gx = D["gx"].to_numpy()
    T["S1"] = sira[i, j] <= 100
    T["S2"] = zar[i, j] < 0.5
    T["S3"] = ust[i]
    T["S4"] = gx[i, j] >= np.where(T.tur == "⭐", 66, 79)
    if SAHTE and ETKI:
        T.loc[T.S1, "xe"] += 3
    yaz("\n━━ BÖLÜM 2 · süzgeçler (kalan − elenen)")
    aday = []
    for s, ad in (("S1", "büyük hisse (ilk 100)"), ("S2", "🎰 değil"), ("S3", "BIST100 200 gün üstünde"), ("S4", "çok güçlü 🥇")):
        yaz(f"  {s} {ad}")
        for tur in ("⭐", "🏔", "📈"):
            d = T[T.tur == tur]
            a, b = d[d[s]], d[~d[s]]
            if min(len(a), len(b)) < 50:
                yaz(f"    {tur}: az örnek ({len(a)} / {len(b)})")
                continue
            ma, mb = a.xe.mean(), b.xe.mean()
            z = np.where(d[s], (d.xe - ma) * len(d) / len(a), -(d.xe - mb) * len(d) / len(b)) + (ma - mb)
            m, t = E.tkum(z, d.gun)
            gs = np.array_split(sorted(d.gun.unique()), 3)
            dn = [a.xe[a.gun.isin(g)].mean() - b.xe[b.gun.isin(g)].mean() for g in gs]
            ok = m >= 1 and t >= 3 and np.nanmin(dn) > 0 and ma >= 1
            ters = m <= -1 and t <= -3
            if ok:
                aday.append((s, tur))
            yaz(f"    {tur}: kalan n {len(a)} XE {y(ma, 2)} · elenen n {len(b)} XE {y(mb, 2)} · fark {y(m, 2)} (t {y(t)}) · dönemler " + " / ".join(y(v, 2) for v in dn)
                + f" → {'✅ KURAL ADAYI' if ok else '↩️ ters yön (bilgi)' if ters else '❌'}")
    yaz("  Aday: " + (", ".join(f"{s} {t}" for s, t in aday) or "yok"))

    yaz("\n━━ BÖLÜM 3 · tabanda kalan çıkışlar ve portföy (bilgi)")
    for tur, a0, b0 in (("⭐", yildiz_tablo(D, C, A, False, True), YT), ("🏔", None, None), ("📈", None, None)):
        if a0 is None:
            a0 = DN.tablo(D, lambda t: canli[t] if t == tur else canli[t] & False, False)
            b0 = ZT[ZT.tur == tur]
        fark = a0.set_index(["i", "j"]).e != b0.set_index(["i", "j"]).e.reindex(a0.set_index(["i", "j"]).index)
        yaz(f"  {tur}: çıkışı tabanda yakalanan işlem %{fark.mean() * 100:.1f} · işlem başına maliyeti {y(DN.xe(b0, CF, X, idx).mut.mean() - DN.xe(a0, CF, X, idx).mut.mean(), 2)} puan")
    if not SAHTE:
        nema = E.nema_gunluk(idx)
        hic = np.zeros(len(idx), bool)
        bas, bit = int(np.searchsorted(idx, pd.Timestamp("2025-06-12"))), min(len(idx) - 27, int(YT.i.max()))
        gi, xd = idx[bas:bit + 1], X.to_numpy()[bas:bit + 1]
        nd = np.cumprod(np.r_[1, 1 + nema[bas + 1:bit + 1]])
        yaz(f"  {gi[0].date()} → {gi[-1].date()} · BIST100 yıllık {y(E.yillik(xd, gi))}% · nema {y(E.yillik(nd, gi))}%")
        for ad, t in (("⭐+🏔+📈", T), ("yalnız ⭐", T[T.tur == "⭐"]), ("yalnız 🏔+📈", T[T.tur != "⭐"])):
            t = t[(t.i >= bas) & (t.i <= bit)].reset_index(drop=True)
            p = min(1.0, E.CANLI_GUN * (bit - bas + 1) / len(t))
            rng = np.random.default_rng(31)
            S = np.array([E.simule(E.gunluk_sozluk(t, rng.random(len(t)) < p), CF, bas, bit, nema, hic) for _ in range(E.TEKRAR)])
            yl = np.array([E.yillik(d, gi) for d in S])
            yaz(f"  {ad}: 0,87/gün: yıllık {y(np.median(yl))}% [{y(np.percentile(yl, 10))} – {y(np.percentile(yl, 90))}] · en büyük düşüş {y(np.median([E.dusus(d) for d in S]))}%"
                f" · endeksi geçen tekrar %{(yl > E.yillik(xd, gi)).mean() * 100:.0f} · nemayı geçen %{(yl > E.yillik(nd, gi)).mean() * 100:.0f}")


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001
        import traceback
        yaz("⚠️ HATA:\n" + traceback.format_exc())
        raise
    finally:
        if not SAHTE:
            open("raporlar/lab_e3_ozet.txt", "w", encoding="utf-8").write("\n".join(E.SAT) + "\n")
