# -*- coding: utf-8 -*-
"""
🧪🎈 lab-as1 (28 Aralık 2026) — GÖSTERGE AŞIRILIĞINDA KÂR ALMA (NW üst bant ▼ / içeri dönüş / RSI 70). Canlıya DOKUNMAZ.
━━━ ÖN KAYIT: raporlar/lab_as1_plan.txt (sonuç GÖRÜLMEDEN commit edildi) ━━━
Çıktı: raporlar/lab_as1_ozet.txt
"""
import os

import numpy as np
import pandas as pd

import laboratuvar_ekleme as E

SAHTE = os.environ.get("SAHTE") == "1"
ETKI = os.environ.get("ETKI") == "1"
MAL, MAXN, T_ESIK, ZARARSIZ = 0.3, 20, 3.0, -0.25
H_NW, KAT_NW, PENCERE = 8.0, 3.0, 500
SAT = []


def yaz(s=""):
    print(s, flush=True)
    SAT.append(str(s))


def v(x, b=2):
    return "—" if x is None or not np.isfinite(x) else f"{x:+.{b}f}".replace(".", ",")


def _w(n):
    i = np.arange(n)
    w = np.exp(-((i[:, None] - i[None, :]) ** 2) / (2 * H_NW * H_NW))
    return w / w.sum(axis=1, keepdims=True)


W500 = _w(PENCERE)


def nw_ust(seri, gunler):
    """Her gün için, yalnız o güne kadarki kapanışlarla son mumun NW üst bandı (destek_bot.nw_zarf ile aynı hesap)."""
    ilk = int(np.argmax(np.isfinite(seri)))
    ust = {}
    dolu = [g for g in gunler if g - ilk + 1 >= PENCERE]
    for a in range(0, len(dolu), 256):
        p = dolu[a:a + 256]
        k = np.stack([seri[g - PENCERE + 1:g + 1][::-1] for g in p], axis=1)
        y = W500 @ k
        u = y[0] + np.abs(k - y).sum(axis=0) / (PENCERE - 1) * KAT_NW
        ust.update(zip(p, u))
    for g in gunler:
        n = g - ilk + 1
        if g not in ust and n >= 30:
            k = seri[ilk:g + 1][::-1]
            y = _w(n) @ k
            ust[g] = y[0] + np.abs(k - y).sum() / (n - 1) * KAT_NW
    return ust


def rsi(Cf, n=14):
    d = pd.DataFrame(Cf).diff()
    a = d.clip(lower=0).ewm(alpha=1 / n, adjust=False, min_periods=n * 3).mean()
    b = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False, min_periods=n * 3).mean()
    return (100 - 100 / (1 + a / b)).to_numpy()


def main():
    D = E.hazirla()
    C, Cn, Cf, A, temiz = D["C"], D["Cn"], D["Cf"], D["A"], D["temiz"]
    N = len(C)
    yaz("🧪🎈 lab-as1 · gösterge aşırılığında kâr alma (28 Ara 2026)" + (" · ⚠️ SAHTE" if SAHTE else "") + (" + YAPAY ETKİ" if ETKI else ""))
    yaz(f"Veri: {C.shape[1]} hisse · {C.index[0].date()} → {C.index[-1].date()} · günlük mum · ön kayıt raporlar/lab_as1_plan.txt")
    U = np.full((MAXN + 1, N), np.nan)
    U[0] = 0.0
    for k in range(1, MAXN + 1):
        U[k] = ((C.shift(-k) / C - 1).where(temiz).mean(axis=1) * 100).to_numpy()
    T = E.sinyal_listesi(D)
    RS = rsi(Cf)
    kay, tetik_bilgi, kontrol = [], [], []

    def seg(j, a, b):   # a → b kapanışları arası piyasaya göre getiri
        return (Cn[b, j] / Cn[a, j] - 1) * 100 - U[b - a][a]

    def ileri(i, d, j, atr):
        g = i + d
        if g + 10 >= N or not np.all(np.isfinite(Cn[g:g + 11, j])):
            return None
        y = Cn[g + 1:g + 11, j]
        asa, yuk = np.flatnonzero(y <= Cn[g, j] - atr), np.flatnonzero(y >= Cn[g, j] + atr)
        ia, iy = (asa[0] if len(asa) else 99), (yuk[0] if len(yuk) else 99)
        return dict(f5=seg(j, g, g + 5), f10=seg(j, g, g + 10), asagi=len(asa) > 0, yukari=len(yuk) > 0, once_asagi=ia < iy, once_yukari=iy < ia)

    for j, G in T.groupby("j"):
        gun = sorted({g for i, kk in zip(G.i, G.kk) for g in range(i, i + kk)})
        ust = nw_ust(Cf[:, j], gun)
        for i, tur, kk in zip(G.i, G.tur, G.kk):
            c, atr, gir = Cn[:, j], A[i, j], Cn[i, j]
            temel = seg(j, i, i + kk) - MAL
            ilk = {}
            for d in range(1, kk):
                g = i + d
                if c[g] <= gir:
                    continue
                u1, u0 = ust.get(g, np.nan), ust.get(g - 1, np.nan)
                a = c[g - 1] > u1 and c[g - 2] < u1
                b = c[g - 1] >= u0 and c[g] < u1
                r = RS[g - 1, j] >= 70 and RS[g, j] < 70
                asiri = {"A": a, "B": b, "C": r}
                for h, x in asiri.items():
                    if x and h not in ilk:
                        ilk[h] = d
                if c[g] >= gir + 2 * atr and "H" not in ilk:
                    ilk["H"] = d
                if not (a or b or r):
                    f = ileri(i, d, j, atr)
                    if f:
                        kontrol.append(dict(gun=C.index[g], tur=tur, **f))
            rec = dict(gun=C.index[i], tur=tur, temel=temel)
            for h in "ABCH":
                d = ilk.get(h)
                rec[f"t{h}"] = d is not None
                rec[f"{h}1"] = rec[f"{h}2"] = temel
                rec[f"g{h}"] = False
                if d is None:
                    continue
                ek = 4.0 if (SAHTE and ETKI and h == "A") else 0.0
                sat = seg(j, i, i + d) + ek
                rec[f"{h}1"] = 0.5 * sat + 0.5 * seg(j, i, i + kk) - MAL
                rec[f"{h}2"] = rec[f"{h}1"]
                geri = next((e for e in range(d + 1, kk) if c[i + e] <= c[i + d] - atr), None)
                if geri:
                    rec[f"{h}2"] += 0.5 * (seg(j, i + geri, i + kk) - MAL)
                    rec[f"g{h}"] = True
                if h != "H":
                    f = ileri(i, d, j, atr)
                    if f:
                        tetik_bilgi.append(dict(gun=C.index[i + d], tur=tur, h=h, **f))
            kay.append(rec)
    T2, TB, KO = pd.DataFrame(kay), pd.DataFrame(tetik_bilgi), pd.DataFrame(kontrol)
    yaz("Puan = piyasaya (evren ortalamasına) göre, maliyet dahil, işlem başına. Fark = varyant − bugünkü kural (aynı işlemler). t = gün/ay kümeli, küçük olanı.")
    son12 = C.index[-1] - pd.DateOffset(months=12)
    adlar = dict(A="NW ▼ (üst bant aşıldı)", B="NW üst banttan içeri dönüş", C="RSI 70 altına dönüş", H="karşılaştırma: +2×ATR kâr")
    ozet = []
    for tur in ("⭐", "🏔", "📈"):
        df = T2[T2.tur == tur].dropna(subset=["temel", "A1", "B1", "C1", "A2", "B2", "C2"]).reset_index(drop=True)
        if len(df) < 30:
            yaz(f"\n{tur}: {len(df)} işlem → değerlendirilmedi")
            continue
        p = np.array_split(sorted(df.gun.unique()), 3)
        dn = df.gun.map({g: k for k, a in enumerate(p) for g in a})
        yaz(f"\n{tur}: {len(df)} işlem · {df.gun.min().date()} → {df.gun.max().date()} · TEMEL X {v(df.temel.mean())}")
        for h in "ABCH":
            nt = int(df[f"t{h}"].sum())
            yaz(f"  {h} {adlar[h]}: tetiklenen {nt} (%{nt / len(df) * 100:.0f}) · geri alınabilen %{df.loc[df[f't{h}'], f'g{h}'].mean() * 100 if nt else 0:.0f}")
            for e, ea in ((1, "yarısını sat"), (2, "yarısını sat + 1×ATR alttan geri al")):
                f = df[f"{h}{e}"] - df.temel
                m, t = E.temkinli_t(f, df.gun)
                don = [f[dn == k].mean() for k in range(3)]
                kil = f[df.gun >= son12].mean()
                if h == "H":
                    karar = "(bilgi)"
                elif nt < 100:
                    karar = "KARAR YOK (az)"
                elif m > 0 and np.isfinite(t) and t >= T_ESIK and sum(x > 0 for x in don) >= 2 and kil > 0:
                    karar = "✅ ÜSTÜN"
                elif m >= ZARARSIZ and sum(x >= ZARARSIZ for x in don) >= 2 and f[df[f't{h}']].mean() >= -0.5:
                    karar = "🟡 ZARARSIZ"
                else:
                    karar = "❌ ZARARLI"
                if h != "H":
                    ozet.append(f"{tur} {h}{e} {karar}")
                yaz(f"     {ea}: X {v(df[f'{h}{e}'].mean())} · fark {v(m)} (t {v(t, 1)}) · yalnız tetiklenenlerde {v(f[df[f't{h}']].mean())} · dönemler "
                    + " / ".join(v(x) for x in don) + f" · son 12 ay {v(kil)} → {karar}")
    yaz("\nBİLGİ · tetikten SONRA ne oluyor? (pozisyon kuralından bağımsız; f5/f10 = sonraki 5/10 gün piyasaya göre, %)")

    def satir(ad, x):
        if len(x) < 30:
            return yaz(f"  {ad}: n {len(x)} (az)")
        m5, t5 = E.temkinli_t(x.f5, x.gun)
        m10, t10 = E.temkinli_t(x.f10, x.gun)
        yaz(f"  {ad}: n {len(x)} · 5 gün {v(m5)} (t {v(t5, 1)}) · 10 gün {v(m10)} (t {v(t10, 1)}) · 10 günde 1×ATR aşağı kapanış gören %{x.asagi.mean() * 100:.0f}"
            f" · yukarı gören %{x.yukari.mean() * 100:.0f} · önce aşağı %{x.once_asagi.mean() * 100:.0f} / önce yukarı %{x.once_yukari.mean() * 100:.0f}")

    for tur in ("⭐", "🏔", "📈"):
        for h in "ABC":
            satir(f"{tur} {h} {adlar[h]}", TB[(TB.tur == tur) & (TB.h == h)])
        satir(f"{tur} tetiksiz kârlı günler (karşılaştırma)", KO[KO.tur == tur])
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
            os.makedirs("raporlar", exist_ok=True)
            open("raporlar/lab_as1_ozet.txt", "w", encoding="utf-8").write("\n".join(SAT) + "\n")
