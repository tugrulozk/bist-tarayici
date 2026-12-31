# -*- coding: utf-8 -*-
"""🧪🛑 lab-f1 (31 Ara 2026) — stopu gün içinde çalıştırmak. Canlıya DOKUNMAZ. Ön kayıt: raporlar/lab_f1_plan.txt"""
import os

import numpy as np
import pandas as pd

import laboratuvar_denetim as DN
import laboratuvar_endeks as E
import laboratuvar_gercekci as G
import laboratuvar_kk1 as K
import laboratuvar_zirve as Z

SAHTE = os.environ.get("SAHTE") == "1"
ETKI = os.environ.get("ETKI") == "1"
yaz, y = E.yaz, E.y
KAYMA, ACIL = 0.003, 0.07


def sahte_yol(C, kilitli):
    """Gerçek gün içi rastgele yürüyüş (96 adım) → tutarlı O/H/L/C. Boş hipotezde stopun adil fiyatlanmasını sınar.
    kilitli=True: rastgele günler %0,8 olasılıkla gün içinde düşüp −%10'da kilitlenir, ertesi gün −%6."""
    rng = np.random.default_rng(9)
    n, k = C.shape
    adim = 96
    O, H, L, K_ = (np.empty((n, k)) for _ in range(4))
    son = np.full(k, 10.0)
    dun = np.zeros(k, bool)
    for t in range(n):
        yol = np.cumsum(rng.normal(-0.5 * (0.025 ** 2) / adim, 0.025 / np.sqrt(adim), (adim, k)), axis=0)
        m = (rng.random(k) < 0.008) & ~dun if kilitli else np.zeros(k, bool)
        ek = np.where(m, -0.105, np.where(dun, -0.06, 0.0)) if kilitli else 0.0
        yol = yol + np.linspace(1 / adim, 1, adim)[:, None] * ek
        f = np.clip(np.exp(yol), 0.90, 1.10)
        if kilitli and m.any():                                   # kilitlenince gün sonuna kadar tabanda
            v = np.minimum.accumulate(f, axis=0) <= 0.9001
            f = np.where(m & v, 0.90, f)
            f[-1] = np.where(m, 0.90, f[-1])
        O[t], H[t], L[t], K_[t] = son, son * np.maximum(1, f.max(axis=0)), son * np.minimum(1, f.min(axis=0)), son * f[-1]
        son, dun = K_[t].copy(), m
    return tuple(pd.DataFrame(z, index=C.index, columns=C.columns) for z in (O, H, L, K_))


def cikis(i, j, tur, m, a, s, N):
    """Döner: (çıkış günü, fiyat, gün içi mi, tetik türü). a: diziler sözlüğü, s: seviye (📈'de göreli)."""
    O, H, L, C, r, X, R = a["O"], a["H"], a["L"], a["C"], a["r"], a["X"], a["R"]
    d, bekleyen = 1, False
    while i + d < N and d <= 25:
        t = i + d
        if not np.isfinite(C[t, j]) or not np.isfinite(O[t, j]):
            return t - 1, C[t - 1, j], False, "veri"
        onc = C[t - 1, j]
        kilit = O[t, j] / onc - 1 <= DN.TABAN and H[t, j] <= O[t, j] * 1.001
        if bekleyen:                                              # dün satılamadı → bugün açılıştan
            if not kilit:
                return t, O[t, j], True, "gecikmeli"
            d += 1
            continue
        if m != "C0" and d <= 20:
            sev = (s * X[t - 1] if tur == "📈" else s) if m == "C1" else onc * (1 - ACIL)
            if O[t, j] <= sev:
                if kilit:
                    bekleyen = True
                    d += 1
                    continue
                return t, O[t, j], True, "stop"
            if L[t, j] <= sev:
                return t, sev * (1 - KAYMA), True, "stop"
        alti = (R[t, j] < s) if tur == "📈" else (C[t, j] < s)
        if (alti and m != "C1") or d >= 20:
            k = t
            for _ in range(5):                                    # tabanda kapandı → ilk tabanda olmayan kapanış
                if np.isfinite(r[k, j]) and r[k, j] <= DN.TABAN and k + 1 < N and np.isfinite(C[k + 1, j]):
                    k += 1
                else:
                    break
            return k, C[k, j], False, "kapanis" if alti else "sure"
        d += 1
    t = min(i + d, N - 1)
    return t, C[t, j], False, "son"


def simule(gunluk, Cn, bas, bit, nema):
    bos, acik, deger = 100.0, [], np.empty(bit - bas + 1)
    for t in range(bas, bit + 1):
        if t > bas:
            bos *= 1 + nema[t]
        kalan = []
        for p in acik:
            if p[1] == t:
                bos += p[2] * p[3] * (1 - E.MAL1)
            else:
                kalan.append(p)
        acik = kalan
        if t in gunluk:
            top = bos + sum(p[2] * Cn[t, p[0]] for p in acik)
            var = {p[0] for p in acik}
            for j, e, px in gunluk[t]:
                if len(acik) >= E.NMAX or j in var or e > bit:
                    continue
                tutar = min(top / E.NMAX, bos)
                if tutar < top / E.NMAX * 0.5:
                    continue
                bos -= tutar
                acik.append((j, e, tutar * (1 - E.MAL1) / Cn[t, j], px))
                var.add(j)
        deger[t - bas] = bos + sum(p[2] * Cn[t, p[0]] for p in acik)
    return deger


def main():
    O, H, L, C, V = Z.veri()
    if SAHTE:
        O, H, L, C = sahte_yol(C, ETKI)
    X = K.xu100(C)
    idx = C.index
    yaz("🧪🛑 lab-f1 · stopu gün içinde çalıştırmak (31 Ara 2026) · ön kayıt raporlar/lab_f1_plan.txt" + (" · ⚠️ SAHTE" if SAHTE else "") + (" + YAPAY ETKİ" if ETKI else ""))
    yaz(f"Veri: {C.shape[1]} hisse · {idx[0].date()} → {idx[-1].date()}")
    D = DN.hazirla(C, H, L, V, X)
    A = Z.atr(H, L, C, 14).to_numpy()
    tav = D["r1"] >= DN.TAVAN
    canli = {t: Z.soguma((s & D["temiz"]).fillna(False), Z.SOGUMA) & ~tav & (D["gx"] >= 10) for t, s in D["S"].items()}
    T = pd.concat([G.yildiz_tablo(D, C, A), DN.tablo(D, lambda t: canli[t], True)], ignore_index=True)
    a = dict(O=O.to_numpy(), H=H.to_numpy(), L=L.to_numpy(), C=D["Cn"], r=D["r1"].to_numpy(), X=X.to_numpy(), R=D["R"])
    N = len(idx)
    T = T[T.i + 26 < N].reset_index(drop=True)
    xo = np.r_[np.nan, (a["X"][1:] + a["X"][:-1]) / 2]
    for m in ("C0", "C1", "C2"):
        k = []
        for i, j, tur in zip(T.i, T.j, T.tur):
            s = a["C"][i, j] - 2 * A[i, j] if tur == "⭐" else D["z" if tur == "🏔" else "rz"][i, j]
            k.append(cikis(i, j, tur, m, a, s, N))
        T[m + "e"], T[m + "p"], T[m + "g"], T[m + "n"] = zip(*k)
        gir = a["C"][T.i, T.j]
        xc = np.where(T[m + "g"], xo[T[m + "e"]], a["X"][T[m + "e"]])
        T[m + "mut"] = (T[m + "p"] / gir - 1) * 100 - 0.3
        T[m] = T[m + "mut"] - (xc / a["X"][T.i] - 1) * 100
    T["gun"] = idx[T.i.to_numpy()]
    T = T.dropna(subset=["C0", "C1", "C2"]).reset_index(drop=True)
    yaz(f"Kontrol: C0 lab-e3 gerçekçi çıkışla aynı mı? aynı gün %{(T.C0e == T.e).mean() * 100:.2f}")

    # portföy
    CF = C.ffill().to_numpy()
    nema = E.nema_gunluk(idx)
    port = {}

    def portfoy(ad, TT, bas, bit):
        gi, xd = idx[bas:bit + 1], a["X"][bas:bit + 1]
        nd = np.cumprod(np.r_[1, 1 + nema[bas + 1:bit + 1]])
        t = TT[(TT.i >= bas) & (TT.i <= bit)].sort_values(["i", "guc"], ascending=[True, False]).reset_index(drop=True)
        p = min(1.0, E.CANLI_GUN * (bit - bas + 1) / len(t))
        yaz(f"  {ad} · {gi[0].date()} → {gi[-1].date()} · BIST100 {y(E.yillik(xd, gi))}% · nema {y(E.yillik(nd, gi))}%")
        for m in ("C0", "C1", "C2"):
            rng = np.random.default_rng(31)
            S = []
            for _ in range(E.TEKRAR):
                g = {}
                for i, j, e, px in t.loc[rng.random(len(t)) < p, ["i", "j", m + "e", m + "p"]].itertuples(index=False, name=None):
                    g.setdefault(i, []).append((j, e, px))
                S.append(simule(g, CF, bas, bit, nema))
            yl = np.array([E.yillik(d, gi) for d in S])
            dd = np.median([E.dusus(d) for d in S])
            port[(ad, m)] = (np.median(yl), dd)
            yaz(f"    {m}: yıllık {y(np.median(yl))}% [{y(np.percentile(yl, 10))} – {y(np.percentile(yl, 90))}] · en büyük düşüş {y(dd)}% · endeksi geçen tekrar %{(yl > E.yillik(xd, gi)).mean() * 100:.0f} · nemayı geçen %{(yl > E.yillik(nd, gi)).mean() * 100:.0f}")

    yaz("\n━━ Portföy (N=10, 0,87 sinyal/gün, boş para nemada)")
    portfoy("A) 🏔+📈", T[T.tur != "⭐"], int(np.searchsorted(idx, pd.Timestamp("2019-02-01"))), N - 28)
    if not SAHTE:
        portfoy("B) ⭐+🏔+📈", T, int(np.searchsorted(idx, pd.Timestamp("2025-06-12"))), min(N - 28, int(T.i[T.tur == "⭐"].max())))

    yaz("\n━━ İşlem başına (XE, BIST100'e göre)")
    for tur in ("⭐", "🏔", "📈", "hepsi"):
        d = T if tur == "hepsi" else T[T.tur == tur]
        gs = np.array_split(sorted(d.gun.unique()), 3)
        yaz(f"  {tur}: n {len(d)}")
        for m in ("C0", "C1", "C2"):
            o, t = E.tkum(d[m], d.gun)
            dn = [d[m][d.gun.isin(g)].mean() for g in gs]
            s = f"    {m}: XE {y(o, 2)} (t {y(t)}) · mutlak {y(d[m + 'mut'].mean(), 2)}% · kazanan %{(d[m + 'mut'] > 0).mean() * 100:.0f} · ort. tutma {(d[m + 'e'] - d.i).mean():.1f} gün · dönemler " + " / ".join(y(v, 2) for v in dn)
            s += f" · endeksi geçiyor mu {'✅' if o >= 1 and t >= 3 and min(dn) > 0 else '❌'}"
            if m != "C0":
                f = d[m] - d["C0"]
                fo, ft = E.tkum(f, d.gun)
                fd = [f[d.gun.isin(g)].mean() for g in gs]
                st = d[d[m + "n"] == "stop"]
                bos = (a["C"][st[m + "e"], st.j] > st[m + "p"]).mean() * 100 if len(st) else np.nan
                p0, p1 = port[("A) 🏔+📈", "C0")], port[("A) 🏔+📈", m)]
                mf = (d[m + 'mut'] - d['C0mut']).mean()
                ok = mf >= 0 and fo >= 0.3 and ft >= 3 and min(fd) > 0 and p1[0] >= p0[0] and p1[1] >= p0[1]
                kr = "" if tur == "hepsi" else (" → ✅ KURAL ADAYI" if ok else " → ❌ ZARARLI" if fo <= -0.3 and ft <= -3 else " → BELİRSİZ")
                s += f"\n        fark {y(fo, 2)} (t {y(ft)}) · mutlak fark {y(mf, 2)} · dönemler " + " / ".join(y(v, 2) for v in fd) + f" · stop çalışan %{len(st) / len(d) * 100:.0f} · bunların %{bos:.0f}'inde kapanış daha yukarıda{kr}"
            yaz(s)


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001
        import traceback
        yaz("⚠️ HATA:\n" + traceback.format_exc())
        raise
    finally:
        if not SAHTE:
            open("raporlar/lab_f1_ozet.txt", "w", encoding="utf-8").write("\n".join(E.SAT) + "\n")
