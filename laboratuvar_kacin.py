# -*- coding: utf-8 -*-
"""🧪🚫 lab-k2 (1 Oca 2027) — modelin en düşük bulduğu sinyalleri almamak. Canlıya DOKUNMAZ. Ön kayıt: raporlar/lab_k2_plan.txt"""
import os

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge

import laboratuvar_denetim as DN
import laboratuvar_endeks as E
import laboratuvar_gercekci as G
import laboratuvar_gunici_stop as F
import laboratuvar_kk1 as K
import laboratuvar_siralama as KS
import laboratuvar_zirve as Z

SAHTE = os.environ.get("SAHTE") == "1"
ETKI = os.environ.get("ETKI") == "1"
yaz, y = E.yaz, E.y
ALT = 0.20


def skorlar(C, H, V, X, D, gunler):
    """gunler: skor istenen günler. Döner: {t: skor sırası (0-1) dizisi, likit olmayan NaN} — lab-k1 ile aynı model."""
    Cn, r, temiz, N, idx = D["Cn"], D["r1"].to_numpy(), D["temiz"].to_numpy(), len(C), C.index
    oz = KS.ozellikler(C, H, V, X)
    ad = list(oz)
    oz = np.stack([oz[a].to_numpy() for a in ad], axis=2)
    evren = ((V.rolling(20, min_periods=15).mean().shift(1) >= Z.LIK_MIN) & (C.notna().cumsum() >= 260) & C.notna()).to_numpy()

    def tab(t, j):
        return pd.DataFrame(oz[t, j], columns=ad).rank(pct=True).fillna(0.5) - 0.5

    egit = []
    for t in range(260, N - KS.UFUK - 6, KS.ADIM):
        j = np.flatnonzero(temiz[t] & (r[t] < DN.TAVAN) & np.isfinite(Cn[t:t + KS.UFUK + 1]).all(axis=0) & (np.isfinite(oz[t]).sum(axis=1) >= 15))
        if len(j) < 50:
            continue
        e = np.full(len(j), t + KS.UFUK)
        for _ in range(5):
            e = e + ((r[e, j] <= DN.TABAN) & np.isfinite(Cn[np.minimum(e + 1, N - 1), j]))
        g = (Cn[e, j] / Cn[t, j] - 1) * 100
        d = tab(t, j)
        if SAHTE and ETKI:
            g = g - 4 * (d.getiri63.to_numpy() < -0.3)
        d["t"], d["hedef"] = t, pd.Series(g).rank(pct=True).to_numpy() - 0.5
        egit.append(d)
    T = pd.concat(egit, ignore_index=True)
    out, model = {}, {}
    for t in gunler:
        q = idx[t].year
        if q < 2021:
            continue
        if q not in model:
            t0 = int(np.searchsorted(idx, pd.Timestamp(f"{q}-01-01")))
            m = T.t + KS.UFUK + 6 <= t0
            model[q] = (HistGradientBoostingRegressor(max_depth=4, learning_rate=0.05, max_iter=200, min_samples_leaf=200, l2_regularization=1.0, early_stopping=False, random_state=1).fit(T.loc[m, ad], T.hedef[m]),
                        Ridge(alpha=10).fit(T.loc[m, ad], T.hedef[m]))
        j = np.flatnonzero(evren[t] & (np.isfinite(oz[t]).sum(axis=1) >= 15))      # ileriye bakan şart yok
        d = tab(t, j)
        s = (pd.Series(model[q][0].predict(d)).rank(pct=True) + pd.Series(model[q][1].predict(d)).rank(pct=True)) / 2
        a = np.full(C.shape[1], np.nan)
        a[j] = s.rank(pct=True).to_numpy()
        out[t] = a
    return out


def main():
    O, H, L, C, V = Z.veri()
    if SAHTE:
        O, H, L, C = F.sahte_yol(C, False)
    X = K.xu100(C)
    idx, N = C.index, len(C)
    yaz("🧪🚫 lab-k2 · kötü hisseyi eleme (1 Oca 2027) · ön kayıt raporlar/lab_k2_plan.txt" + (" · ⚠️ SAHTE" if SAHTE else "") + (" + YAPAY ETKİ" if ETKI else ""))
    yaz(f"Veri: {C.shape[1]} hisse · {idx[0].date()} → {idx[-1].date()}")
    D = DN.hazirla(C, H, L, V, X)
    CF = C.ffill().to_numpy()
    tav = D["r1"] >= DN.TAVAN
    canli = {t: Z.soguma((s & D["temiz"]).fillna(False), Z.SOGUMA) & ~tav & (D["gx"] >= 10) for t, s in D["S"].items()}
    A = Z.atr(H, L, C, 14).to_numpy()
    T = pd.concat([DN.tablo(D, lambda t: canli[t], True), G.yildiz_tablo(D, C, A)], ignore_index=True)
    T = T[idx[T.i.to_numpy()] >= pd.Timestamp("2021-01-01")].reset_index(drop=True)
    sk = skorlar(C, H, V, X, D, sorted(T.i.unique()))
    T["skor"] = [sk[i][j] for i, j in zip(T.i, T.j)]
    T = DN.xe(T, CF, X, idx)
    yaz(f"Sinyal: {len(T)} · skoru olmayan {T.skor.isna().sum()} (alınır sayılır) · skor ortancası {T.skor.median():.2f}")
    if SAHTE and ETKI:
        g63 = (C / C.shift(63) - 1).rank(axis=1, pct=True).to_numpy()
        T["xe"] -= 4 * (g63[T.i, T.j] < 0.2)
    T["kal"] = ~(T.skor <= ALT)

    def kiyas(ad, d, karar=False):
        a, b = d[d.kal], d[~d.kal]
        if min(len(a), len(b)) < 30:
            yaz(f"  {ad}: az örnek (kalan {len(a)} / elenen {len(b)})")
            return False
        ma, mb = a.xe.mean(), b.xe.mean()
        z = np.where(d.kal, (d.xe - ma) * len(d) / len(a), -(d.xe - mb) * len(d) / len(b)) + (ma - mb)
        m, t = E.tkum(z, d.gun)
        gs = np.array_split(sorted(d.gun.unique()), 3)
        dn = [a.xe[a.gun.isin(g)].mean() - b.xe[b.gun.isin(g)].mean() for g in gs]
        ka, kt = E.tkum(a.xe, a.gun)
        kd = [a.xe[a.gun.isin(g)].mean() for g in gs]
        ok = m >= 1 and t >= 3 and np.nanmin(dn) > 0 and len(b) >= 0.05 * len(d)
        yaz(f"  {ad}: bugün n {len(d)} XE {y(d.xe.mean(), 2)} · KALAN n {len(a)} XE {y(ka, 2)} (t {y(kt)}; dönemler {' / '.join(y(v, 2) for v in kd)}; endeksi geçiyor {'✅' if ka >= 1 and kt >= 3 and min(kd) > 0 else '❌'})"
            f" · ELENEN n {len(b)} (%{len(b) / len(d) * 100:.0f}) XE {y(mb, 2)} · fark {y(m, 2)} (t {y(t)}) · dönemler " + " / ".join(y(v, 2) for v in dn)
            + f" · ≤−%20 kapanan işlem: kalan %{(a.mut <= -20).mean() * 100:.1f}, elenen %{(b.mut <= -20).mean() * 100:.1f}" + ((" → " + ("✅" if ok else "❌")) if karar else ""))
        return ok

    yaz("\n━━ İşlem başına (XE, BIST100'e göre)")
    k1 = kiyas("ÜÇÜ BİRLİKTE (KARAR)", T, True)
    for tur in ("⭐", "🏔", "📈"):
        kiyas(tur, T[T.tur == tur])
    yaz("  yıllar (kalan / elenen): " + " · ".join(f"{q} {y(a[a.kal].xe.mean())} / {y(a[~a.kal].xe.mean())}" for q, a in T.groupby(T.gun.dt.year)))
    b = pd.cut(T.skor, [0, .2, .4, .6, .8, 1])
    yaz("  (bilgi) skor beşte birlerine göre XE: " + " · ".join(f"{q}: {y(a.xe.mean(), 2)} (n {len(a)})" for q, a in T.groupby(b, observed=True)))

    yaz("\n━━ Portföy (N=10, 0,87 sinyal/gün, boş para nemada, 200 tekrar)")
    nema = E.nema_gunluk(idx)
    hic = np.zeros(N, bool)
    sonuc = {}

    def port(ad, bas, bit):
        gi, xd = idx[bas:bit + 1], X.to_numpy()[bas:bit + 1]
        nd = np.cumprod(np.r_[1, 1 + nema[bas + 1:bit + 1]])
        yaz(f"  {ad} · {gi[0].date()} → {gi[-1].date()} · BIST100 {y(E.yillik(xd, gi))}% · nema {y(E.yillik(nd, gi))}%")
        t = T[(T.i >= bas) & (T.i <= bit)].reset_index(drop=True)
        p = min(1.0, E.CANLI_GUN * (bit - bas + 1) / len(t))
        for q, m in (("bugünkü", np.ones(len(t), bool)), ("elemeli", t.kal.to_numpy())):
            rng = np.random.default_rng(31)
            S = []
            for _ in range(E.TEKRAR):
                s = rng.random(len(t)) < p
                S.append(E.simule(E.gunluk_sozluk(t, s & m), CF, bas, bit, nema, hic))
            yl = np.array([E.yillik(d, gi) for d in S])
            dd = np.median([E.dusus(d) for d in S])
            sonuc[(ad[0], q)] = (np.median(yl), dd)
            yaz(f"    {q}: yıllık {y(np.median(yl))}% [{y(np.percentile(yl, 10))} – {y(np.percentile(yl, 90))}] · en büyük düşüş {y(dd)}% · endeksi geçen tekrar %{(yl > E.yillik(xd, gi)).mean() * 100:.0f} · nemayı geçen %{(yl > E.yillik(nd, gi)).mean() * 100:.0f}")

    port("1) 2021 → hepsi", int(np.searchsorted(idx, pd.Timestamp("2021-01-04"))), N - 28)
    if not SAHTE:
        port("2) son dönem, ⭐ dahil", int(np.searchsorted(idx, pd.Timestamp("2025-06-12"))), min(N - 28, int(T.i[T.tur == "⭐"].max())))
    a, b = sonuc[("1", "bugünkü")], sonuc[("1", "elemeli")]
    k2 = b[0] >= a[0] and b[1] >= a[1]
    yaz(f"\nKARAR: işlem şartı {'✅' if k1 else '❌'} · portföy şartı {'✅' if k2 else '❌'} → {'✅ KURAL ADAYI' if k1 and k2 else '❌ GEÇMEDİ'}")


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001
        import traceback
        yaz("⚠️ HATA:\n" + traceback.format_exc())
        raise
    finally:
        if not SAHTE:
            open("raporlar/lab_k2_ozet.txt", "w", encoding="utf-8").write("\n".join(E.SAT) + "\n")
