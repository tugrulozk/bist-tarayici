# -*- coding: utf-8 -*-
"""🧪🌆 lab-ks1 (27 Aralık 2026) — kapanışta geçen zirveler, ertesi açılıştan giriş. Canlıya DOKUNMAZ. ÖN KAYIT: raporlar/lab_ks1_plan.txt"""
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd

import laboratuvar_ekleme as E
import laboratuvar_yeni as Y
import laboratuvar_zirve as Z

SAHTE, ETKI, yaz, v, MAXN, MAL = E.SAHTE, E.ETKI, E.yaz, E.v, 20, 0.3


def gunici(kodlar, period, interval):
    import yfinance as yf

    def tek(s):
        for k in range(3):
            try:
                h = yf.Ticker(s + ".IS").history(period=period, interval=interval, auto_adjust=True)
                if h is not None and len(h):
                    h = h["Close"].dropna()
                    h.index = h.index.tz_convert("Europe/Istanbul").tz_localize(None)
                    return s, h[~h.index.duplicated(keep="last")]
            except Exception:  # noqa: BLE001
                pass
            time.sleep(2 * (k + 1))
        return s, None

    with ThreadPoolExecutor(8) as ex:
        return {s: h for s, h in ex.map(tek, kodlar) if h is not None}


def saat_fiyati(seri, sinir, dakika):
    """Her gün: `sinir` saatine kadar BİTMİŞ son mumun kapanışı / günün son mumunun kapanışı (oran; günlük kapanışla çarpılır)."""
    g = seri.index.normalize()
    bitis = seri.index + pd.Timedelta(minutes=dakika)
    once = seri[bitis <= g + pd.Timedelta(sinir)]
    return (once.groupby(once.index.normalize()).last() / seri.groupby(g).last()).dropna()


def main():
    D = Y.hazirla()
    C, H, X, idx, Cn, On = D["C"], D["H"], D["X"], D["C"].index, D["Cn"], D["O"].to_numpy()
    N, T, Xn = len(C), D["temiz"].to_numpy(), D["X"].to_numpy()
    yaz("🧪🌆 lab-ks1 · kapanışta geçen zirveler, ertesi açılıştan giriş (27 Ara 2026)" + (" · ⚠️ SAHTE" if SAHTE else "") + (" + YAPAY ETKİ" if ETKI else ""))
    yaz(f"Veri: {C.shape[1]} hisse · {idx[0].date()} → {idx[-1].date()} · ön kayıt raporlar/lab_ks1_plan.txt")
    z252 = H.rolling(252, min_periods=240).max().shift(1)
    R = C.div(X, axis=0)
    rz = R.rolling(252, min_periods=240).max().shift(1)
    tut = D["temiz"] & (D["gg"] >= 10)
    Z1 = Z.soguma(((C > z252) & (C.shift(1) <= z252.shift(1)) & tut).fillna(False), Z.SOGUMA).to_numpy()
    G1 = Z.soguma(((R > rz) & (R.shift(1) <= rz.shift(1)) & (C <= z252) & tut).fillna(False), Z.SOGUMA).to_numpy()
    zn, rzn, Rn = z252.to_numpy(), rz.to_numpy(), R.to_numpy()
    ort = lambda i, taban, son: np.nanmean(Cn[son][T[i]] / taban[T[i]] - 1) * 100  # noqa: E731
    ks = []
    for tur, M in (("🏔", Z1), ("📈", G1)):
        for i, j in np.argwhere(M):
            if i < 252 or i + MAXN >= N or not np.isfinite(Cn[i:i + MAXN + 1, j]).all():
                continue
            s = zn[i, j] if tur == "🏔" else rzn[i, j]
            if not np.isfinite(s):
                continue
            yol = Cn[i:i + MAXN + 1, j] if tur == "🏔" else Rn[i:i + MAXN + 1, j]
            kk = next((d for d in range(1, MAXN + 1) if yol[d] < s), MAXN)
            ac = On[i + 1, j]
            olur = np.isfinite(ac) and ac < Cn[i, j] * 1.095 and (ac if tur == "🏔" else ac / Xn[i]) >= s
            xk = (Cn[i + kk, j] / Cn[i, j] - 1) * 100 - ort(i, Cn[i], i + kk) - MAL
            xa = (Cn[i + kk, j] / ac - 1) * 100 - ort(i, On[i + 1], i + kk) - MAL + (3.0 if ETKI and SAHTE else 0) if olur else np.nan
            ks.append((tur, i, j, s, xk, xa))
    d = pd.DataFrame(ks, columns=["tur", "i", "j", "s", "xk", "xa"])
    d["gun"] = idx[d.i]
    A = {}
    yaz("\nA) Bütün sinyaller, ertesi açılıştan giriş (X, işlem başına puan):")
    for tur in ("🏔", "📈"):
        t0 = d[d.tur == tur]
        g = t0.dropna(subset=["xa"])
        m, t = E.temkinli_t(g.xa, g.gun)
        don = [g.xa[g.i.isin(p)].mean() for p in np.array_split(np.unique(g.i), 3)]
        kil = g.xa[g.gun >= g.gun.max() - pd.DateOffset(months=12)].mean()
        A[tur] = m >= 1 and np.isfinite(t) and t >= 3 and all(q > 0 for q in don) and kil > 0
        yaz(f"  {tur}: açılıştan {v(m)} (t {v(t, 1)}) · kapanıştan {v(t0.xk.mean())} · n {len(g)} (alınamayan %{(1 - len(g) / len(t0)) * 100:.0f}: açılış tavan ya da seviye altı)"
            f" · dönemler " + " / ".join(v(q) for q in don) + f" · son 12 ay {v(kil)} → {'✅' if A[tur] else '❌'}")
    # B) saatlik
    if SAHTE:
        rng = np.random.default_rng(3)
        O17 = pd.DataFrame(1 + rng.normal(0, 0.006, C.shape), index=idx, columns=C.columns)
        O17.iloc[:-480] = np.nan
        x17 = pd.Series(1 + rng.normal(0, 0.002, N), index=idx)
    else:
        hs = gunici(sorted(C.columns[np.unique(d.j)]) + ["XU100"], "730d", "60m")
        yaz(f"\nSaatlik veri: {len(hs)} seri · mum saatleri {sorted(set(hs['XU100'].index.hour))}")
        x17 = saat_fiyati(hs.pop("XU100"), "17:00:00", 60).reindex(idx)
        O17 = pd.DataFrame({s: saat_fiyati(h, "17:00:00", 60) for s, h in hs.items()}).reindex(index=idx, columns=C.columns)
    p17 = np.array([O17.iat[i, j] * Cn[i, j] / (1 if t == "🏔" else x17.iat[i] * Xn[i]) for t, i, j in zip(d.tur, d.i, d.j)])
    d["grup"] = np.where(~np.isfinite(p17), "", np.where(p17 > d.s, "ERKEN", "GEÇ"))
    b = d[(d.grup != "") & d.xa.notna()]
    yaz("\nB) 17:00'deki duruma göre (ertesi açılıştan giriş):")
    for tur in ("🏔", "📈"):
        for gr in ("ERKEN", "GEÇ"):
            q = b[(b.tur == tur) & (b.grup == gr)]
            if len(q):
                yaz(f"  {tur} {gr}: {v(q.xa.mean())} (n {len(q)}, kazanan %{(q.xa > 0).mean() * 100:.0f}) · kapanıştan alınsaydı {v(q.xk.mean())}")
    e, g = b[b.grup == "ERKEN"], b[b.grup == "GEÇ"]
    m, t = E.temkinli_t(g.xa, g.gun)
    y = np.where(b.grup == "GEÇ", (b.xa - g.xa.mean()) / len(g), -(b.xa - e.xa.mean()) / len(e))
    c = np.bincount(pd.factorize(b.gun)[0], weights=y)
    f = g.xa.mean() - e.xa.mean()
    tf = f / np.sqrt((c ** 2).sum() * len(c) / (len(c) - 1))
    B = m > 0 and len(g) >= 30 and tf > -2
    yaz(f"  GEÇ toplam: {v(m)} (t {v(t, 1)}, n {len(g)}) · GEÇ payı %{len(g) / len(b) * 100:.0f} · GEÇ − ERKEN {v(f)} (t {v(tf, 1)}) → {'✅' if B else '❌'}")
    yaz("\nKARAR: " + " · ".join(f"{t} {'✅ GEÇTİ (akşam taraması önerilir)' if A[t] and B else 'GEÇMEDİ'}" for t in A))
    # C) 5 dakikalık bilgi
    if not SAHTE:
        try:
            h5 = gunici(list(C.columns) + ["XU100"], "60d", "5m")
            xs = saat_fiyati(h5.pop("XU100"), "17:40:00", 5).reindex(idx)
            P5 = pd.DataFrame({s: saat_fiyati(h, "17:40:00", 5) for s, h in h5.items()}).reindex(index=idx, columns=C.columns) * C
            gv = P5.notna().any(axis=1) & xs.notna()
            bas = tut & (D["r1"].abs() < 0.095)
            lim = {"🏔": (P5 > z252, C > z252, (C.shift(1) <= z252.shift(1)) & bas),
                   "📈": (P5.div(xs * X, axis=0) > rz, R > rz, (R.shift(1) <= rz.shift(1)) & (C <= z252) & bas)}
            yaz(f"\nC) Bilgi · 5 dakikalık veri, {int(gv.sum())} gün ({idx[gv.to_numpy()][0].date()} → {idx[gv.to_numpy()][-1].date()}), soğuma öncesi:")
            for tur, (a, k, on) in lim.items():
                on = on & P5.notna()
                gec, iki, bos = (~a & k & on), (a & k & on), (a & ~k & on)
                ad = [f"{C.columns[j]} {idx[i]:%d.%m}" for i, j in np.argwhere(gec.to_numpy())]
                yaz(f"  {tur}: 17:40'ta ve kapanışta üstte {int(iki.to_numpy().sum())} · yalnız kapanışta geçen {len(ad)} · 17:40'ta üstte, kapanışta altta {int(bos.to_numpy().sum())}")
                yaz("     yalnız kapanışta: " + ", ".join(ad[-25:]))
        except Exception as ex:  # noqa: BLE001
            yaz(f"C) 5 dakikalık veri alınamadı: {type(ex).__name__}: {ex}")


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001
        import traceback
        yaz("⚠️ HATA:\n" + traceback.format_exc())
        raise
    finally:
        if not SAHTE:
            open("raporlar/lab_ks1_ozet.txt", "w", encoding="utf-8").write("\n".join(E.SAT) + "\n")
