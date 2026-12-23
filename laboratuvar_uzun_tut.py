# -*- coding: utf-8 -*-
"""
🧪⏳ lab-u2 (23 Aralık 2026) — KAZANANLARI DAHA UZUN TUTMA. Canlıya DOKUNMAZ.
━━━ ÖN KAYIT: raporlar/lab_u2_plan.txt (commit 3a08c37, 21:15, sonuç GÖRÜLMEDEN) ━━━
Çıkış kuralı aynı; yalnız en geç tutma 20 → 40 / 60 iş günü. Sinyaller lab-kk1 / lab-p1 ile aynı.
KARAR (her tür × varyant): ÜSTÜN = fark > 0 · t ≥ 3,0 · 3 dönemin en az 2'sinde > 0 · son 12 ay > 0; aksi GEÇMEDİ.
Çıktı: raporlar/lab_u2_ozet.txt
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
UFUK = (20, 40, 60)
SAT = []


def yaz(s=""):
    print(s, flush=True)
    SAT.append(str(s))


def v(x, b=2):
    return "—" if x is None or not np.isfinite(x) else f"{x:+.{b}f}".replace(".", ",")


def main():
    O, H, L, C, V = Z.veri()
    X = K.xu100(C)
    yaz("🧪⏳ lab-u2 · kazananları daha uzun tutma (23 Ara 2026)" + (" · ⚠️ SAHTE" if SAHTE else "") + (" + YAPAY ETKİ" if ETKI else ""))
    yaz(f"Veri: {C.shape[1]} hisse · {C.index[0].date()} → {C.index[-1].date()} · ön kayıt raporlar/lab_u2_plan.txt")
    N = len(C)
    r1 = C.pct_change(fill_method=None)
    bozuk = r1.abs() > 0.11
    evren = (V.rolling(20, min_periods=15).mean().shift(1) >= Z.LIK_MIN) & (C.notna().cumsum() >= 260) & C.notna()
    boz_ileri = bozuk.astype(float)[::-1].rolling(20, min_periods=1).max()[::-1].shift(-1).fillna(0).astype(bool)
    temiz = evren & ~boz_ileri & ~bozuk
    gg = (C / C.shift(126) - 1) * 100
    gg_rel = gg.sub(gg.where(evren).median(axis=1), axis=0)
    ggn = gg_rel.to_numpy()
    U = {k: ((C.shift(-k) / C - 1).where(temiz).mean(axis=1) * 100).to_numpy() for k in range(1, 61)}
    A = Z.atr(H, L, C, 14).to_numpy()
    Cn = pd.DataFrame(C.to_numpy()).ffill().to_numpy()
    Craw = C.to_numpy()
    kay = []

    def ekle(i, j, kosul, tur):
        if i + 60 >= N or not np.isfinite(Craw[i, j]) or not np.all(np.isfinite(Craw[i:i + 61, j])):
            return
        gir = Craw[i, j]
        d_cik = 61
        for d in range(1, 61):
            if kosul(d):
                d_cik = d
                break
        rec = dict(gun=C.index[i], i=i, j=j, tur=tur, guc=ggn[i, j] if np.isfinite(ggn[i, j]) else -999)
        for n in UFUK:
            kk = min(d_cik, n)
            x = (Craw[i + kk, j] / gir - 1) * 100 - U[kk][i] - MAL
            if ETKI and SAHTE and n > 20 and kk > 20:
                x += 3.0
            rec[f"X{n}"], rec[f"k{n}"], rec[f"e{n}"] = x, kk, i + kk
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
    yaz("Puan = getiri − aynı süre evren ortalaması − %0,3 (işlem başına). Fark = T40/T60 − T20, aynı işlemler.")
    son12 = C.index[-1] - pd.DateOffset(months=12) - pd.DateOffset(months=3)  # 60 iş günü ileri veri payı
    for tur, ad in (("⭐", "⭐ güçlü + NW destek (⏳ geçen)"), ("🏔", "🏔 zirve kırılımı (💪)"), ("📈", "📈 göreli zirve")):
        df = T[T.tur == tur].dropna(subset=["X20", "X40", "X60"])
        if len(df) < 30:
            yaz(f"\n{ad}: yalnız {len(df)} işlem → değerlendirilmedi")
            continue
        gs = sorted(df.gun.unique())
        p = np.array_split(gs, 3)
        dn = df.gun.map({g: k for k, a in enumerate(p) for g in a})
        yaz(f"\n{ad}: {len(df)} işlem · {df.gun.min().date()} → {df.gun.max().date()}")
        for n in UFUK:
            x = df[f"X{n}"]
            m, t = K.kume_ort(x, df.gun)
            gunluk = (x / df[f"k{n}"]).mean()
            kotu = np.sort(x.to_numpy())[: max(1, len(x) // 10)].mean()
            satir = (f"  T{n}: X {v(m)} (t {v(t, 1)}) · ort. tutma {df[f'k{n}'].mean():.1f} gün · kazanan %{(x > 0).mean() * 100:.0f}"
                     f" · gün başına {v(gunluk, 3)} · en kötü %10 ort {v(kotu, 1)}")
            if n > 20:
                f = x - df.X20
                mf, tf = K.kume_ort(f, df.gun)
                don = [f[dn == k].mean() for k in range(3)]
                kil = f[df.gun >= son12].mean()
                gec = mf > 0 and np.isfinite(tf) and tf >= T_ESIK and sum(d > 0 for d in don) >= 2 and np.isfinite(kil) and kil > 0
                satir += (f"\n       fark {v(mf)} (t {v(tf, 1)}) · dönemler " + " / ".join(v(d) for d in don)
                          + f" · son 12 ay {v(kil)} → " + ("✅ ÜSTÜN (canlı kural adayı)" if gec else "GEÇMEDİ"))
            yaz(satir)
    # bilgi: portföy simülasyonu (🏔 + 📈, 2019 →, N=10, canlı sıklığı)
    idx = C.index
    TT = T[T.tur != "⭐"]
    bas = int(np.searchsorted(idx, pd.Timestamp("2019-02-01")))
    bit = N - 62
    icinde = TT[(TT.i >= bas) & (TT.i <= bit)]
    gunde = len(icinde) / (bit - bas + 1)
    p = min(1.0, P.CANLI_GUN / gunde) if gunde > 0 else 1.0
    yaz(f"\nBilgi · portföy simülasyonu (🏔 + 📈, {idx[bas].date()} → {idx[bit].date()}, N=10, canlı sıklığı ~14/ay, 200 tekrar, ortanca):")
    for n in UFUK:
        rng = np.random.default_rng(11)
        S = []
        for _ in range(200):
            sec = icinde[rng.random(len(icinde)) < p][["i", "j", "guc", f"e{n}"]].rename(columns={f"e{n}": "e"})
            dg, dl = P.simule(sec, Cn, bas, bit, 10)
            m = P.olcu(dg, idx[bas:bit + 1], X)
            S.append((m["cagr"], m["dd"], m["ort"], dl))
        S = np.array(S)
        yaz(f"  T{n}: yıllık {v(np.median(S[:, 0]), 1)}% · ayda ort {v(np.median(S[:, 2]))}% · en büyük düşüş {v(np.median(S[:, 1]), 1)}% · ort. dolu {np.median(S[:, 3]):.1f}")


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
            open("raporlar/lab_u2_ozet.txt", "w", encoding="utf-8").write("\n".join(SAT) + "\n")
