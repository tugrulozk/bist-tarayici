# -*- coding: utf-8 -*-
"""
🧪➕ lab-ek1 (27 Aralık 2026) — AÇIK POZİSYONA EKLEME. Canlıya DOKUNMAZ.
━━━ ÖN KAYIT: raporlar/lab_ek1_plan.txt (sonuç GÖRÜLMEDEN commit edildi) ━━━
hazirla() ve sinyal_listesi() kütüphane olarak lab-ga1 tarafından da kullanılır.
Çıktı: raporlar/lab_ek1_ozet.txt
"""
import os

import numpy as np
import pandas as pd

import laboratuvar_kk1 as K
import laboratuvar_portfoy as P
import laboratuvar_zirve as Z

SAHTE = os.environ.get("SAHTE") == "1"
ETKI = os.environ.get("ETKI") == "1"
T_ESIK, MAL, MAXN, SON_EK = 3.0, 0.3, 20, 15
EKLER = {"E1": "+1×ATR'de ekle", "E2": "+2×ATR'de ekle", "E3": "ertesi gün artıdaysa ekle", "E4": "−1×ATR'de ekle (düşene)"}
SAT = []


def yaz(s=""):
    print(s, flush=True)
    SAT.append(str(s))


def v(x, b=2):
    return "—" if x is None or not np.isfinite(x) else f"{x:+.{b}f}".replace(".", ",")


def temkinli_t(f, gun):
    m, tg = K.kume_ort(f, gun)
    _, ta = K.kume_ort(f, pd.DatetimeIndex(gun).strftime("%Y-%m"))
    if not (np.isfinite(tg) and np.isfinite(ta)):
        return m, np.nan
    return m, (tg if abs(tg) <= abs(ta) else ta)


def hazirla():
    O, H, L, C, V = Z.veri()
    X = K.xu100(C)
    r1 = C.pct_change(fill_method=None)
    bozuk = r1.abs() > 0.11
    evren = (V.rolling(20, min_periods=15).mean().shift(1) >= Z.LIK_MIN) & (C.notna().cumsum() >= 260) & C.notna()
    boz_ileri = bozuk.astype(float)[::-1].rolling(20, min_periods=1).max()[::-1].shift(-1).fillna(0).astype(bool)
    temiz = evren & ~boz_ileri & ~bozuk
    gg = (C / C.shift(126) - 1) * 100
    gg_rel = gg.sub(gg.where(evren).median(axis=1), axis=0)
    A = Z.atr(H, L, C, 14).to_numpy()
    return dict(H=H, C=C, X=X, temiz=temiz, gg=gg_rel, A=A, Cn=C.to_numpy(), Cf=pd.DataFrame(C.to_numpy()).ffill().to_numpy())


def evren_ort(D, i, a, b):
    """i. günün temiz hisselerinin a. günden b. güne ortalama getirisi (%), i'ye göre indeks."""
    m = D["temiz"].to_numpy()[i]
    x = D["Cn"][b][m] / D["Cn"][a][m] - 1
    return np.nanmean(x) * 100


def sinyal_listesi(D):
    """Canlı kurallarla ⭐/🏔/📈 işlemleri: i, j, tur, kk (çıkış günü 1..20), guc."""
    C, H, X, temiz, gg_rel, A, Cn = D["C"], D["H"], D["X"], D["temiz"], D["gg"], D["A"], D["Cn"]
    N, ggn, out = len(C), gg_rel.to_numpy(), []

    def ekle(i, j, kosul, tur):
        if i + MAXN >= N or not np.all(np.isfinite(Cn[i:i + MAXN + 1, j])) or not np.isfinite(A[i, j]) or A[i, j] <= 0:
            return
        kk = next((d for d in range(1, MAXN + 1) if kosul(d)), MAXN)
        out.append((i, j, tur, kk, ggn[i, j] if np.isfinite(ggn[i, j]) else -999))

    for i, j in K.yildiz_sinyaller(C, None, list(C.columns)):
        s = Cn[i, j] - 2 * A[i, j]
        ekle(i, j, lambda d, i=i, j=j, s=s: Cn[i + d, j] < s, "⭐")
    z252 = H.rolling(252, min_periods=240).max().shift(1)
    Z1 = (C > z252) & (C.shift(1) <= z252.shift(1))
    Z1 = Z.soguma((Z1 & temiz & (gg_rel >= 10)).fillna(False), Z.SOGUMA)
    zn = z252.to_numpy()
    for i, j in np.argwhere(Z1.to_numpy()):
        if i >= 252:
            ekle(i, j, lambda d, i=i, j=j, s=zn[i, j]: Cn[i + d, j] < s, "🏔")
    R = C.div(X, axis=0)
    rz = R.rolling(252, min_periods=240).max().shift(1)
    G1 = (R > rz) & (R.shift(1) <= rz.shift(1)) & (C <= z252)
    G1 = Z.soguma((G1 & temiz & (gg_rel >= 10)).fillna(False), Z.SOGUMA)
    Rn, rzn = R.to_numpy(), rz.to_numpy()
    for i, j in np.argwhere(G1.to_numpy()):
        if i >= 252 and np.isfinite(rzn[i, j]):
            ekle(i, j, lambda d, i=i, j=j, s=rzn[i, j]: Rn[i + d, j] < s, "📈")
    return pd.DataFrame(out, columns=["i", "j", "tur", "kk", "guc"])


def simule_ek(T, Cn, bas, bit, Nmax, ek=None):
    """P.simule ile aynı; ek sütunu verilirse o gün aynı büyüklükte (o günkü toplam / N) ekleme (nakit yeterse)."""
    gunluk = {}
    for r in T.itertuples(index=False):
        if bas <= r.i <= bit:
            gunluk.setdefault(r.i, []).append(r)
    nakit, acik, deger = 100.0, [], []
    for t in range(bas, bit + 1):
        kalan = []
        for p in acik:
            if p["e"] == t:
                nakit += p["lot"] * Cn[t, p["j"]] * (1 - P.MAL1)
            else:
                kalan.append(p)
        acik = kalan
        top = nakit + sum(p["lot"] * Cn[t, p["j"]] for p in acik)
        aciklar = {p["j"] for p in acik}
        for r in sorted(gunluk.get(t, []), key=lambda r: -r.guc):
            if len(acik) >= Nmax or r.j in aciklar or r.e > bit:
                continue
            tutar = min(top / Nmax, nakit)
            if tutar < top / Nmax * 0.5:
                continue
            nakit -= tutar
            acik.append({"j": r.j, "e": r.e, "lot": tutar * (1 - P.MAL1) / Cn[t, r.j], "a": getattr(r, ek) if ek else -1})
            aciklar.add(r.j)
        for p in acik:   # eklemeler yeni sinyallerden SONRA (nakit önce yeni sinyale)
            if p["a"] == t:
                tutar = min(top / Nmax, nakit)
                if tutar >= top / Nmax * 0.5:
                    nakit -= tutar
                    p["lot"] += tutar * (1 - P.MAL1) / Cn[t, p["j"]]
        deger.append(nakit + sum(p["lot"] * Cn[t, p["j"]] for p in acik))
    return np.array(deger)


def main():
    D = hazirla()
    C, Cn, A, idx = D["C"], D["Cn"], D["A"], D["C"].index
    yaz("🧪➕ lab-ek1 · açık pozisyona ekleme (27 Ara 2026)" + (" · ⚠️ SAHTE" if SAHTE else "") + (" + YAPAY ETKİ" if ETKI else ""))
    yaz(f"Veri: {C.shape[1]} hisse · {idx[0].date()} → {idx[-1].date()} · ön kayıt raporlar/lab_ek1_plan.txt")
    yaz("XE = EKLENEN parçanın kendi sonucu (ekleme günü → çıkış; piyasaya göre puan, maliyet dahil). t = gün/ay kümeli, küçük olanı.")
    T = sinyal_listesi(D)
    T["gun"] = idx[T.i]
    T["e"] = T.i + T.kk
    kay = {k: [] for k in EKLER}
    temel = []
    for r in T.itertuples(index=False):
        i, j, kk = r.i, r.j, r.kk
        yol, atr = Cn[i:i + MAXN + 1, j], A[i, j]
        temel.append((yol[kk] / yol[0] - 1) * 100 - evren_ort(D, i, i, i + kk) - MAL)
        son = min(kk - 1, SON_EK)
        kosul = {"E1": lambda d: yol[d] >= yol[0] + atr, "E2": lambda d: yol[d] >= yol[0] + 2 * atr,
                 "E3": lambda d: d == 1 and yol[1] > yol[0], "E4": lambda d: yol[d] <= yol[0] - atr}
        for k, f in kosul.items():
            d = next((d for d in range(1, son + 1) if f(d)), None)
            if d is None:
                kay[k].append((-1, np.nan))
                continue
            x = (yol[kk] / yol[d] - 1) * 100 - evren_ort(D, i, i + d, i + kk) - MAL + (3.0 if ETKI and SAHTE and k == "E1" else 0.0)
            kay[k].append((i + d, x))
    T["temel"] = temel
    for k in EKLER:
        T[f"a{k}"] = [a for a, _ in kay[k]]
        T[f"X{k}"] = [x for _, x in kay[k]]
    son12 = idx[-1] - pd.DateOffset(months=12)
    ozet = {}
    for tur, ad in (("⭐", "⭐ güçlü + NW destek"), ("🏔", "🏔 zirve kırılımı"), ("📈", "📈 göreli zirve")):
        df = T[(T.tur == tur) & T.temel.notna()].reset_index(drop=True)
        if len(df) < 30:
            continue
        m, t = temkinli_t(df.temel, df.gun)
        yaz(f"\n{ad}: {len(df)} işlem · {df.gun.min().date()} → {df.gun.max().date()} · ilk alım X {v(m)} (t {v(t, 1)})")
        parca = np.array_split(sorted(df.gun.unique()), 3)
        dn = df.gun.map({g: k for k, a in enumerate(parca) for g in a})
        for k, ac in EKLER.items():
            s = df[f"X{k}"].notna()
            x, g = df.loc[s, f"X{k}"], df.loc[s, "gun"]
            if len(x) < 30:
                yaz(f"  {k} {ac}: yalnız {len(x)} ekleme → değerlendirilmedi")
                continue
            m, t = temkinli_t(x, g)
            don = [x[dn[s] == q].mean() for q in range(3)]
            kil = x[g >= son12].mean()
            yar = m > 0 and t >= T_ESIK and sum(d > 0 for d in don) >= 2 and kil > 0
            zar = m < 0 and t <= -T_ESIK and sum(d < 0 for d in don) >= 2
            ozet[(tur, k)] = "✅ YARARLI" if yar else ("❌ ZARARLI" if zar else "BELİRSİZ")
            yaz(f"  {k} {ac}: XE {v(m)} (t {v(t, 1)}) · ekleme yapılan %{s.mean() * 100:.0f} (n {len(x)}) · kazanan %{(x > 0).mean() * 100:.0f}"
                f" · ilk parça bu işlemlerde {v(df.loc[s, 'temel'].mean())} · dönemler " + " / ".join(v(d) for d in don)
                + f" · son 12 ay {v(kil)} → {ozet[(tur, k)]}")
    yaz("\nÖZET: " + " · ".join(f"{t} {k} {s}" for (t, k), s in ozet.items()))
    bit = len(C) - MAXN - 2
    for ad, TT, bg in (("A) 🏔 + 📈", T[T.tur != "⭐"], "2019-02-01"), ("B) ⭐ + 🏔 + 📈", T, "2025-06-12")):
        bas = int(np.searchsorted(idx, pd.Timestamp(bg)))
        ic = TT[(TT.i >= bas) & (TT.i <= bit)]
        if len(ic) < 30:
            continue
        p = min(1.0, P.CANLI_GUN / (len(ic) / (bit - bas + 1)))
        yaz(f"\nPortföy {ad} ({idx[bas].date()} → {idx[bit].date()}, canlı sıklığı, 200 tekrar, ortanca, boş para getirisiz):")
        for et, N, ek in [("ekleme yok N=10", 10, None), ("ekleme yok N=8", 8, None)] + [(f"{k} {EKLER[k]} N=10", 10, f"a{k}") for k in EKLER]:
            rng, S = np.random.default_rng(11), []
            for _ in range(200):
                dg = simule_ek(ic[rng.random(len(ic)) < p], D["Cf"], bas, bit, N, ek)
                m = P.olcu(dg, idx[bas:bit + 1], D["X"])
                S.append((m["cagr"], m["dd"]))
            S = np.array(S)
            c, dd = np.median(S[:, 0]), np.median(S[:, 1])
            yaz(f"  {et}: yıllık {v(c, 1)}% · en büyük düşüş {v(dd, 1)}% · getiri/düşüş {c / -dd if dd < 0 else np.nan:.2f}")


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
            open("raporlar/lab_ek1_ozet.txt", "w", encoding="utf-8").write("\n".join(SAT) + "\n")
