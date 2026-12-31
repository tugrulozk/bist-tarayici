# -*- coding: utf-8 -*-
"""
🧪🏁 lab-e1 (31 Aralık 2026) — ENDEKSİ GEÇME testi. Canlı botlara DOKUNMAZ. Ön kayıt: raporlar/lab_e1_plan.txt (kurallar orada, sonuçtan önce yazıldı).
"""
import os

import numpy as np
import pandas as pd

import laboratuvar_kk1 as K
import laboratuvar_portfoy as P
import laboratuvar_zirve as Z

SAHTE = os.environ.get("SAHTE") == "1"
ETKI = os.environ.get("ETKI") == "1"
MAL1 = 0.0015
CANLI_GUN = 0.87
TEKRAR = 200
NMAX = 10
SAT = []
FAIZ = """2017-12-14 12.75;2018-04-25 13.5;2018-06-01 17.75;2018-09-13 24;2019-07-25 19.75;2019-09-12 16.5;2019-10-24 14;2019-12-12 12;2020-01-16 11.25;2020-02-19 10.75;
2020-03-17 9.75;2020-04-22 8.75;2020-05-21 8.25;2020-09-24 10.25;2020-11-19 15;2020-12-24 17;2021-03-18 19;2021-09-23 18;2021-10-21 16;2021-11-18 15;2021-12-16 14;
2022-08-18 13;2022-09-22 12;2022-10-20 10.5;2022-11-24 9;2023-02-23 8.5;2023-06-22 15;2023-07-20 17.5;2023-08-24 25;2023-09-21 30;2023-10-26 35;2023-11-23 40;2023-12-21 42.5;
2024-01-25 45;2024-03-21 50;2024-12-26 47.5;2025-01-23 45;2025-03-06 42.5;2025-04-17 46;2025-07-24 43;2025-09-11 40.5;2025-10-23 39.5;2025-12-11 38;2026-01-22 37;2026-10-22 36"""
NEMA_ORAN = 0.71


def yaz(s=""):
    print(s, flush=True)
    SAT.append(str(s))


def y(x, b=1):
    return "—" if x is None or not np.isfinite(x) else f"{x:+.{b}f}".replace(".", ",")


def nema_gunluk(idx):
    f = {pd.Timestamp(a.split()[0]): float(a.split()[1]) for a in FAIZ.replace("\n", "").split(";")}
    s = pd.Series(f).sort_index()
    oran = s.reindex(s.index.union(idx)).ffill().reindex(idx).to_numpy() * NEMA_ORAN / 100
    gun = np.r_[1, np.diff(idx.values).astype("timedelta64[D]").astype(int)]      # hafta sonu ve tatil de işler
    return oran / 365 * gun


def simule(gunluk, Cn, bas, bit, bos_get, endeks_mi):
    """bos_get[t]: boş paranın t günündeki getirisi · endeks_mi[t]: t kapanışında boş para endeks fonunda mı (giriş-çıkış maliyeti)."""
    bos, acik, deger = 100.0, [], np.empty(bit - bas + 1)
    onceki = bool(endeks_mi[bas])
    for t in range(bas, bit + 1):
        if t > bas:
            bos *= 1 + bos_get[t]
        simdi = bool(endeks_mi[t])
        if simdi != onceki:
            bos *= 1 - MAL1
            onceki = simdi
        c = MAL1 if simdi else 0.0
        kalan = []
        for p in acik:
            if p[1] == t:
                bos += p[2] * Cn[t, p[0]] * (1 - MAL1) * (1 - c)
            else:
                kalan.append(p)
        acik = kalan
        if t in gunluk:
            top = bos + sum(p[2] * Cn[t, p[0]] for p in acik)
            var = {p[0] for p in acik}
            for j, e in gunluk[t]:
                if len(acik) >= NMAX or j in var or e > bit:
                    continue
                tutar = min(top / NMAX, bos)
                if tutar < top / NMAX * 0.5:
                    continue
                bos -= tutar
                acik.append((j, e, tutar * (1 - c) * (1 - MAL1) / Cn[t, j]))
                var.add(j)
        deger[t - bas] = bos + sum(p[2] * Cn[t, p[0]] for p in acik)
    return deger


def yillik(d, idx):
    return ((d[-1] / d[0]) ** (365.25 / (idx[-1] - idx[0]).days) - 1) * 100


def dusus(d):
    return (d / np.maximum.accumulate(d) - 1).min() * 100


def gunluk_sozluk(T, mask=None):
    TT = T if mask is None else T[mask]
    s = {}
    for r in TT.sort_values(["i", "guc"], ascending=[True, False]).itertuples(index=False):
        s.setdefault(r.i, []).append((r.j, r.e))
    return s


def secenekler(X, idx, nema):
    xg = X.pct_change(fill_method=None).fillna(0).to_numpy()
    ust = (X > X.rolling(200, min_periods=200).mean()).to_numpy()
    dun_ust = np.r_[False, ust[:-1]]                    # t günündeki karar dünkü kapanıştan
    n = len(idx)
    hep, hic = np.ones(n, bool), np.zeros(n, bool)
    kon = dun_ust                                       # t kapanışında bulunulan yer; t+1 getirisi buna göre
    b2 = np.where(np.r_[False, kon[:-1]], xg, nema)
    return {"B0": (nema, hic), "B1": (xg, hep), "B2": (b2, kon)}


def donem_calis(ad, T, Cn, X, idx, bas, bit, nema, rng, pencere=False):
    sec = secenekler(X, idx, nema)
    gi = idx[bas:bit + 1]
    xd = X.to_numpy()[bas:bit + 1]
    xd = xd / xd[0] * 100
    nd = 100 * np.cumprod(np.r_[1, 1 + nema[bas + 1:bit + 1]])
    icinde = T[(T.i >= bas) & (T.i <= bit)].reset_index(drop=True)
    gunde = len(icinde) / (bit - bas + 1)
    p = min(1.0, CANLI_GUN / gunde)
    yaz(f"\n━━ {ad} · {gi[0].date()} → {gi[-1].date()} · laboratuvarda günde {gunde:.2f} sinyal → canlı hızı {CANLI_GUN} (alınma olasılığı %{p * 100:.0f})")
    zam = simule({}, Cn, bas, bit, *sec["B2"])
    for a, d in (("hep BIST100", xd), ("hep nema (net)", nd), ("sinyalsiz B2 (yalnız zamanlama)", zam)):
        yaz(f"  Kıyas · {a}: yıllık {y(yillik(d, gi))}% · en büyük düşüş {y(dusus(d))}%")
    parca = np.array_split(np.arange(len(gi)), 3)
    seriler = {k: [] for k in sec}
    for r in range(TEKRAR):
        g = gunluk_sozluk(icinde, rng.random(len(icinde)) < p)
        for k, v in sec.items():
            seriler[k].append(simule(g, Cn, bas, bit, *v))
    son = {}
    for k in sec:
        D = np.array(seriler[k])
        yl = np.array([yillik(d, gi) for d in D])
        dd = np.array([dusus(d) for d in D])
        dl = [np.median([yillik(d[q], gi[q]) for d in D]) for q in parca]
        son[k] = dict(yl=yl, dd=dd, dl=dl, oran=np.median(yl / -dd), gec=(yl > yillik(xd, gi)).mean() * 100)
        yaz(f"  {k} · N=10 canlı hızı: yıllık {y(np.median(yl))}% [{y(np.percentile(yl, 10))} – {y(np.percentile(yl, 90))}] · en büyük düşüş {y(np.median(dd))}%"
            f" · getiri/düşüş {np.median(yl / -dd):.2f} · endeksi geçen tekrar %{son[k]['gec']:.0f} · üç dilim " + " / ".join(y(v) for v in dl))
    xl = [yillik(xd[q], gi[q]) for q in parca]
    yaz("  BIST100 üç dilim " + " / ".join(y(v) for v in xl) + " · nema " + " / ".join(y(yillik(nd[q], gi[q])) for q in parca))
    g = gunluk_sozluk(icinde)
    for k, v in sec.items():
        d = simule(g, Cn, bas, bit, *v)
        yaz(f"  {k} · bütün laboratuvar sinyalleri (bilgi): yıllık {y(yillik(d, gi))}% · en büyük düşüş {y(dusus(d))}%")
        if k == "B0":
            s, xs = pd.Series(d, gi), pd.Series(xd, gi)
            yaz("     yıllara göre: " + " · ".join(f"{yy} {y((a.iloc[-1] / a.iloc[0] - 1) * 100, 0)}% (XU {y((xs[a.index].iloc[-1] / xs[a.index].iloc[0] - 1) * 100, 0)}%)" for yy, a in s.groupby(s.index.year)))
    if pencere:
        bolum1(seriler, xd, nd)
    son["xl"] = xl
    return son


def bolum1(seriler, xd, nd):
    yaz("\n  BÖLÜM 1 · 15 iş günlük pencereler, BIST100 getirisine göre (canlı hızı, 200 tekrarın ortalaması)")
    f = lambda A, k: (A[..., k:] / A[..., :-k] - 1) * 100
    x15 = f(xd, 15)
    kenar = [(-99, -8, "endeks ≤ −%8"), (-8, -3, "−%8…−%3"), (-3, 3, "−%3…+%3"), (3, 8, "+%3…+%8"), (8, 999, "≥ +%8")]
    for a, b, ad in kenar:
        m = (x15 > a) & (x15 <= b)
        if not m.any():
            continue
        s = f"   {ad}: pencerelerin %{m.mean() * 100:.0f}'i · BIST100 ort {y(x15[m].mean())}%"
        for k in ("B0", "B1", "B2"):
            S = f(np.array(seriler[k]), 15)[:, m]
            s += f" · {k} {y(S.mean())}% (endeksi geçme %{(S > x15[m]).mean() * 100:.0f})"
        yaz(s)
    for k, ad in ((21, "1 ay"), (63, "3 ay"), (126, "6 ay"), (252, "12 ay")):
        xk, nk = f(xd, k), f(nd, k)
        s = f"   {ad}: "
        for kk in ("B0", "B1", "B2"):
            S = f(np.array(seriler[kk]), k)
            s += f"{kk} endeksi geçme %{(S > xk).mean() * 100:.0f}, nemayı geçme %{(S > nk).mean() * 100:.0f} · "
        yaz(s + f"BIST100'ün nemayı geçmesi %{(xk > nk).mean() * 100:.0f}")
    gx = f(xd, 1)
    for kk in ("B0", "B1", "B2"):
        S = f(np.array(seriler[kk]), 1)
        yaz(f"   {kk} günlük: endeks yükselirken {y(S[:, gx > 0].mean(), 2)}% (endeks {y(gx[gx > 0].mean(), 2)}%) · düşerken {y(S[:, gx < 0].mean(), 2)}% (endeks {y(gx[gx < 0].mean(), 2)}%)")


def tkum(x, gun):
    m, t1 = K.kume_ort(x, gun)
    _, t2 = K.kume_ort(x, pd.DatetimeIndex(gun).to_period("M").astype(str))
    return m, (min(t1, t2, key=abs) if np.isfinite(t1) and np.isfinite(t2) else np.nan)


def islem_bolumleri(T, Cn, X, V, idx):
    xn = X.to_numpy()
    sira = V.rolling(20, min_periods=15).mean().shift(1).rank(axis=1, ascending=False).to_numpy()
    T = T.copy()
    T["gun"] = idx[T.i.to_numpy()]
    T["mut"] = (Cn[T.e, T.j] / Cn[T.i, T.j] - 1) * 100 - 0.3
    T["xe"] = T.mut - (xn[T.e] / xn[T.i] - 1) * 100
    T["buyuk"] = sira[T.i, T.j] <= 100
    if SAHTE and ETKI:
        T.loc[T.buyuk, "xe"] += 3
    yaz("\n━━ BÖLÜM 3 · işlem başına BIST100'e göre (XE, puan, maliyet dahil)")
    for tur in ("⭐", "🏔", "📈"):
        d = T[T.tur == tur].dropna(subset=["xe"])
        if len(d) < 100:
            continue
        m, t = tkum(d.xe, d.gun)
        gs = np.array_split(sorted(d.gun.unique()), 3)
        dn = [d.xe[d.gun.isin(g)].mean() for g in gs]
        ok = m >= 1 and t >= 3 and min(dn) > 0
        yaz(f"  {tur}: n {len(d)} · mutlak ort {y(d.mut.mean(), 2)}% · XE {y(m, 2)} (t {y(t)}) · ortanca {y(d.xe.median(), 2)} · endeksi geçen işlem %{(d.xe > 0).mean() * 100:.0f}"
            f" · dönemler " + " / ".join(y(v, 2) for v in dn) + f" → {'✅ GEÇİYOR' if ok else '❌ KANITLANMADI'}")
        yaz("     yıllar: " + " · ".join(f"{yy} {y(a.mean(), 1)} (n {len(a)})" for yy, a in d.xe.groupby(d.gun.dt.year)))
    yaz("\n━━ BÖLÜM 4 · büyük hisse (işlem tutarı ilk 100) − diğerleri")
    for tur in ("⭐", "🏔", "📈"):
        d = T[T.tur == tur].dropna(subset=["xe"])
        a, b = d[d.buyuk], d[~d.buyuk]
        if min(len(a), len(b)) < 50:
            continue
        ma, mb = a.xe.mean(), b.xe.mean()
        z = np.where(d.buyuk, (d.xe - ma) * len(d) / len(a), -(d.xe - mb) * len(d) / len(b)) + (ma - mb)   # farkın etki fonksiyonu
        m, t = tkum(z, d.gun)
        gs = np.array_split(sorted(d.gun.unique()), 3)
        dn = [a.xe[a.gun.isin(g)].mean() - b.xe[b.gun.isin(g)].mean() for g in gs]
        ok = m >= 1 and t >= 3 and min(dn) > 0
        yaz(f"  {tur}: büyük n {len(a)} XE {y(ma, 2)} · diğer n {len(b)} XE {y(mb, 2)} · fark {y(m, 2)} (t {y(t)}) · dönemler " + " / ".join(y(v, 2) for v in dn)
            + f" → {'✅ KURAL ADAYI' if ok else '❌ GEÇMEDİ'}")


def bolum5(C, H, V, X, idx):
    r1 = C.pct_change(fill_method=None)
    evren = (V.rolling(20, min_periods=15).mean().shift(1) >= Z.LIK_MIN) & (C.notna().cumsum() >= 260) & C.notna() & ~(r1.abs() > 0.11)
    gg = (C / C.shift(126) - 1) * 100
    gg = gg.sub(gg.where(evren).median(axis=1), axis=0)
    z = H.rolling(252, min_periods=240).max().shift(1)
    R = C.div(X, axis=0)
    rz = R.rolling(252, min_periods=240).max().shift(1)
    S1 = Z.soguma(((C > z) & (C.shift(1) <= z.shift(1)) & evren & (gg >= 10)).fillna(False), Z.SOGUMA)
    S2 = Z.soguma(((R > rz) & (R.shift(1) <= rz.shift(1)) & (C <= z) & evren & (gg >= 10)).fillna(False), Z.SOGUMA)
    yaz("\n━━ BÖLÜM 5 · laboratuvar kuralı bugün ne diyor (ileriye bakan hiçbir şart yok)")
    ay = pd.DataFrame({"🏔": S1.sum(axis=1), "📈": S2.sum(axis=1)}).groupby(idx.to_period("M")).sum()
    yaz("  Aylık sinyal (🏔/📈): " + " · ".join(f"{k} {r['🏔']}/{r['📈']}" for k, r in ay.tail(24).iterrows()))
    for ad, S in (("🏔", S1), ("📈", S2)):
        t = S[S.index >= "2026-12-10"]
        yaz(f"  {ad} 10 Ara 2026 →: " + (", ".join(f"{t.index[a].strftime('%d.%m')} {t.columns[b]} (%{r1.at[t.index[a], t.columns[b]] * 100:.1f})" for a, b in np.argwhere(t.to_numpy())) or "yok"))


def main():
    O, H, L, C, V = Z.veri()
    X = K.xu100(C)
    idx = C.index
    yaz("🧪🏁 lab-e1 · endeksi ve nemayı geçme (31 Ara 2026) · ön kayıt raporlar/lab_e1_plan.txt" + (" · ⚠️ SAHTE" if SAHTE else "") + (" + YAPAY ETKİ" if ETKI else ""))
    yaz(f"Veri: {C.shape[1]} hisse · {idx[0].date()} → {idx[-1].date()}")
    T = P.islemler(C, H, L, V, X)
    Cn = C.ffill().to_numpy()
    nema = nema_gunluk(idx)
    rng = np.random.default_rng(31)
    son = len(idx) - 22
    A = donem_calis("DÖNEM A (🏔 + 📈)", T[T.tur != "⭐"], Cn, X, idx, int(np.searchsorted(idx, pd.Timestamp("2019-02-01"))), son, nema, rng, True)
    B = None
    if not SAHTE:
        sonB = int(T[T.tur == "⭐"].i.max())
        B = donem_calis("DÖNEM B (⭐ + 🏔 + 📈)", T, Cn, X, idx, int(np.searchsorted(idx, pd.Timestamp("2025-06-12"))), min(son, sonB), nema, rng, True)
    yaz("\n━━ BÖLÜM 2 KARARI (boş para)")
    for k in ("B1", "B2"):
        s = [np.median(A[k]["yl"]) >= np.median(A["B0"]["yl"]) + 3, A[k]["oran"] >= A["B0"]["oran"], A[k]["gec"] >= 95,
             sum(a > b for a, b in zip(A[k]["dl"], A["B0"]["dl"])) >= 2 and all(a > b for a, b in zip(A[k]["dl"], A["xl"])),
             B is not None and np.median(B[k]["yl"]) >= np.median(B["B0"]["yl"])]
        yaz(f"  {k}: " + " ".join("✅" if q else "❌" for q in s) + f" → {'✅ ÖNERİLİR' if all(s) else '❌ GEÇMEDİ'}  (getiri +3 · getiri/düşüş · endeksi geçme %95 · üç dilim · B dönemi)")
    islem_bolumleri(T, Cn, X, V, idx)
    bolum5(C, H, V, X, idx)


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
            open("raporlar/lab_e1_ozet.txt", "w", encoding="utf-8").write("\n".join(SAT) + "\n")
