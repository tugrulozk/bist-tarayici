# -*- coding: utf-8 -*-
"""
🧪⏳ lab-t1 (25 Aralık 2026) — EN GEÇ KAÇINCI GÜN SATMALI? 5 / 7 / 10 / 15 / 20. Canlıya DOKUNMAZ.
━━━ ÖN KAYIT: raporlar/lab_t1_plan.txt (sonuç GÖRÜLMEDEN commit edildi) ━━━
Çıkış kuralı aynı; yalnız en geç tutma sınırı değişir. Sinyaller lab-kk1 / lab-u2 ile aynı.
KARAR (tür × varyant, fark = Tn − T20): ÜSTÜN = fark > 0 · t ≥ 3 · 3 dönemin ≥ 2'si > 0 · son 12 ay > 0;
  KÖTÜ = fark < 0 · t ≤ −3 · 3 dönemin ≥ 2'si < 0; aksi BELİRSİZ. t = gün ve ay kümeli t'nin mutlak değerce küçüğü.
Çıktı: raporlar/lab_t1_ozet.txt
"""
import os

import numpy as np
import pandas as pd

import laboratuvar_kk1 as K
import laboratuvar_portfoy as P
import laboratuvar_zirve as Z

SAHTE = os.environ.get("SAHTE") == "1"
ETKI = os.environ.get("ETKI") == "1"
T_ESIK = 3.0
MAL = 0.3
UFUK = (5, 7, 10, 15, 20)
MAXN = 20
SAT = []


def yaz(s=""):
    print(s, flush=True)
    SAT.append(str(s))


def v(x, b=2):
    return "—" if x is None or not np.isfinite(x) else f"{x:+.{b}f}".replace(".", ",")


def temkinli_t(f, gun):
    """Ortalama ve gün / ay kümeli t'nin mutlak değerce küçüğü."""
    m, tg = K.kume_ort(f, gun)
    _, ta = K.kume_ort(f, pd.DatetimeIndex(gun).strftime("%Y-%m"))
    if not (np.isfinite(tg) and np.isfinite(ta)):
        return m, np.nan, tg, ta
    return m, (tg if abs(tg) <= abs(ta) else ta), tg, ta


def main():
    O, H, L, C, V = Z.veri()
    X = K.xu100(C)
    yaz("🧪⏳ lab-t1 · en geç kaçıncı gün satmalı? (25 Ara 2026)" + (" · ⚠️ SAHTE" if SAHTE else "") + (" + YAPAY ETKİ" if ETKI else ""))
    yaz(f"Veri: {C.shape[1]} hisse · {C.index[0].date()} → {C.index[-1].date()} · ön kayıt raporlar/lab_t1_plan.txt")
    N = len(C)
    r1 = C.pct_change(fill_method=None)
    bozuk = r1.abs() > 0.11
    evren = (V.rolling(20, min_periods=15).mean().shift(1) >= Z.LIK_MIN) & (C.notna().cumsum() >= 260) & C.notna()
    boz_ileri = bozuk.astype(float)[::-1].rolling(20, min_periods=1).max()[::-1].shift(-1).fillna(0).astype(bool)
    temiz = evren & ~boz_ileri & ~bozuk
    gg = (C / C.shift(126) - 1) * 100
    gg_rel = gg.sub(gg.where(evren).median(axis=1), axis=0)
    ggn = gg_rel.to_numpy()
    U = {k: ((C.shift(-k) / C - 1).where(temiz).mean(axis=1) * 100).to_numpy() for k in range(1, MAXN + 1)}
    A = Z.atr(H, L, C, 14).to_numpy()
    Cn = pd.DataFrame(C.to_numpy()).ffill().to_numpy()
    Craw = C.to_numpy()
    kay = []

    def ekle(i, j, kosul, tur):
        if i + MAXN >= N or not np.all(np.isfinite(Craw[i:i + MAXN + 1, j])):
            return
        gir = Craw[i, j]
        d_cik = MAXN + 1
        for d in range(1, MAXN + 1):
            if kosul(d):
                d_cik = d
                break
        rec = dict(gun=C.index[i], i=i, j=j, tur=tur, guc=ggn[i, j] if np.isfinite(ggn[i, j]) else -999)
        for n in UFUK:
            kk = min(d_cik, n)
            x = (Craw[i + kk, j] / gir - 1) * 100 - U[kk][i] - MAL
            if ETKI and SAHTE and kk > 10:
                x -= 3.0
            rec[f"X{n}"], rec[f"k{n}"], rec[f"e{n}"], rec[f"s{n}"] = x, kk, i + kk, d_cik > n
        kay.append(rec)

    for i, j in K.yildiz_sinyaller(C, None, list(C.columns)):
        if np.isfinite(A[i, j]):
            s = Craw[i, j] - 2 * A[i, j]
            ekle(i, j, lambda d, i=i, j=j, s=s: Craw[i + d, j] < s, "⭐")
    z252 = H.rolling(252, min_periods=240).max().shift(1)
    Z1 = (C > z252) & (C.shift(1) <= z252.shift(1))
    Z1 = Z.soguma((Z1 & temiz & (gg_rel >= 10)).fillna(False), Z.SOGUMA)
    zn = z252.to_numpy()
    for i, j in np.argwhere(Z1.to_numpy()):
        if i >= 252:
            ekle(i, j, lambda d, i=i, j=j, s=zn[i, j]: Craw[i + d, j] < s, "🏔")
    R = C.div(X, axis=0)
    rz = R.rolling(252, min_periods=240).max().shift(1)
    G1 = (R > rz) & (R.shift(1) <= rz.shift(1)) & (C <= z252)
    G1 = Z.soguma((G1 & temiz & (gg_rel >= 10)).fillna(False), Z.SOGUMA)
    Rn, rzn = R.to_numpy(), rz.to_numpy()
    for i, j in np.argwhere(G1.to_numpy()):
        if i >= 252 and np.isfinite(rzn[i, j]):
            ekle(i, j, lambda d, i=i, j=j, s=rzn[i, j]: Rn[i + d, j] < s, "📈")
    T = pd.DataFrame(kay)
    yaz("Puan = getiri − aynı süre evren ortalaması − %0,3 (işlem başına). Fark = Tn − T20, aynı işlemler. t = gün/ay kümeli, küçük olanı.")
    son12 = C.index[-1] - pd.DateOffset(months=12)
    ozet = {}
    for tur, ad in (("⭐", "⭐ güçlü + NW destek (⏳ geçen)"), ("🏔", "🏔 zirve kırılımı (💪)"), ("📈", "📈 göreli zirve")):
        df = T[T.tur == tur].dropna(subset=[f"X{n}" for n in UFUK]).reset_index(drop=True)
        if len(df) < 30:
            yaz(f"\n{ad}: yalnız {len(df)} işlem → değerlendirilmedi")
            continue
        gs = sorted(df.gun.unique())
        p = np.array_split(gs, 3)
        dn = df.gun.map({g: k for k, a in enumerate(p) for g in a})
        yaz(f"\n{ad}: {len(df)} işlem · {df.gun.min().date()} → {df.gun.max().date()} · dönem başları "
            + " / ".join(str(pd.Timestamp(a[0]).date()) for a in p))
        for n in UFUK:
            x = df[f"X{n}"]
            m, t = K.kume_ort(x, df.gun)
            kotu = np.sort(x.to_numpy())[: max(1, len(x) // 10)].mean()
            satir = (f"  T{n}: X {v(m)} (t {v(t, 1)}) · ort. tutma {df[f'k{n}'].mean():.1f} gün · kazanan %{(x > 0).mean() * 100:.0f}"
                     f" · en kötü %10 ort {v(kotu, 1)} · {n}. güne kadar açık kalan %{df[f's{n}'].mean() * 100:.0f}"
                     f" · dönemlere göre X " + " / ".join(v(x[dn == k].mean()) for k in range(3)))
            if n != 20:
                f = x - df.X20
                mf, tf, tg, ta = temkinli_t(f, df.gun)
                don = [f[dn == k].mean() for k in range(3)]
                kil = f[df.gun >= son12].mean()
                gec = np.isfinite(tf)
                ust = gec and mf > 0 and tf >= T_ESIK and sum(d > 0 for d in don) >= 2 and np.isfinite(kil) and kil > 0
                kot = gec and mf < 0 and tf <= -T_ESIK and sum(d < 0 for d in don) >= 2
                karar = "✅ ÜSTÜN" if ust else ("❌ KÖTÜ" if kot else "BELİRSİZ")
                ozet[(tur, n)] = karar
                satir += (f"\n       fark {v(mf)} (t {v(tf, 1)}; gün {v(tg, 1)} / ay {v(ta, 1)}) · dönemler " + " / ".join(v(d) for d in don)
                          + f" · son 12 ay {v(kil)} → {karar}")
            yaz(satir)
        ilk = {n: df.loc[dn < 2, f"X{n}"].mean() for n in UFUK}
        son = {n: df.loc[dn == 2, f"X{n}"].mean() for n in UFUK}
        e1, e2 = max(ilk, key=ilk.get), max(son, key=son.get)
        yaz(f"  Örnek dışı (bilgi): ilk 2 dönemin en iyisi T{e1} ({v(ilk[e1])}) → 3. dönemde {v(son[e1])}; 3. dönemin en iyisi T{e2} ({v(son[e2])}), T20 {v(son[20])}")
    yaz("\nÖZET: " + " · ".join(f"{t} T{n} {k}" for (t, n), k in ozet.items()))

    # bilgi: portföy simülasyonu
    idx = C.index
    bit = N - MAXN - 2
    nema31 = 1.31 ** (1 / 252) - 1
    for ad, TT, bg, nemalar in (("A) 🏔 + 📈", T[T.tur != "⭐"], "2019-02-01", (0.0,)), ("B) ⭐ + 🏔 + 📈", T, "2025-06-12", (0.0, nema31))):
        bas = int(np.searchsorted(idx, pd.Timestamp(bg)))
        icinde = TT[(TT.i >= bas) & (TT.i <= bit)]
        if len(icinde) < 30 or bit - bas < 60:
            continue
        p = min(1.0, P.CANLI_GUN / (len(icinde) / (bit - bas + 1)))
        for nm in nemalar:
            yaz(f"\nBilgi · portföy {ad} ({idx[bas].date()} → {idx[bit].date()}, N=10, canlı sıklığı, 200 tekrar, ortanca"
                + (", boş para %31 nemada" if nm else ", boş para getirisiz") + "):")
            for n in UFUK:
                rng = np.random.default_rng(11)
                S = []
                for _ in range(200):
                    sec = icinde[rng.random(len(icinde)) < p][["i", "j", "guc", f"e{n}"]].rename(columns={f"e{n}": "e"})
                    dg, dl = P.simule(sec, Cn, bas, bit, 10, nema=nm)
                    m = P.olcu(dg, idx[bas:bit + 1], X)
                    S.append((m["cagr"], m["dd"], m["ort"], dl))
                S = np.array(S)
                yaz(f"  T{n}: yıllık {v(np.median(S[:, 0]), 1)}% [{v(np.percentile(S[:, 0], 10), 0)} – {v(np.percentile(S[:, 0], 90), 0)}]"
                    f" · ayda ort {v(np.median(S[:, 2]))}% · en büyük düşüş {v(np.median(S[:, 1]), 1)}% · ort. dolu {np.median(S[:, 3]):.1f}")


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
            open("raporlar/lab_t1_ozet.txt", "w", encoding="utf-8").write("\n".join(SAT) + "\n")
