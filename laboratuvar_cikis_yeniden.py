# -*- coding: utf-8 -*-
"""🧪🚪 lab-m1 (1 Oca 2027) — çıkış kuralları ve 👶 gerçekçi ölçüyle yeniden. Canlıya DOKUNMAZ. Ön kayıt: raporlar/lab_m1_plan.txt"""
import os

import numpy as np
import pandas as pd

import laboratuvar_denetim as DN
import laboratuvar_endeks as E
import laboratuvar_gercekci as G
import laboratuvar_gunici_stop as F
import laboratuvar_kk1 as K
import laboratuvar_zirve as Z

SAHTE = os.environ.get("SAHTE") == "1"
ETKI = os.environ.get("ETKI") == "1"
yaz, y = E.yaz, E.y
UFUK = 25


def main():
    O, H, L, C, V = Z.veri()
    if SAHTE:
        O, H, L, C = F.sahte_yol(C, False)
        rng = np.random.default_rng(4)
        for j in range(125, C.shape[1]):                          # 👶 için sonradan başlayan hisseler
            b = int(rng.integers(300, len(C) - 300))
            for M in (O, H, L, C, V):
                M.iloc[:b, j] = np.nan
    X = K.xu100(C)
    idx, N = C.index, len(C)
    yaz("🧪🚪 lab-m1 · çıkış kuralları ve 👶, gerçekçi ölçüyle (1 Oca 2027) · ön kayıt raporlar/lab_m1_plan.txt" + (" · ⚠️ SAHTE" if SAHTE else "") + (" + YAPAY ETKİ" if ETKI else ""))
    yaz(f"Veri: {C.shape[1]} hisse · {idx[0].date()} → {idx[-1].date()}")
    D = DN.hazirla(C, H, L, V, X)
    Cn, r, R, xn = D["Cn"], D["r1"].to_numpy(), D["R"], X.to_numpy()
    A = Z.atr(H, L, C, 14).to_numpy()
    tav = D["r1"] >= DN.TAVAN
    canli = {t: Z.soguma((s & D["temiz"]).fillna(False), Z.SOGUMA) & ~tav & (D["gx"] >= 10) for t, s in D["S"].items()}
    nema = E.nema_gunluk(idx)
    ng = np.cumprod(1 + nema)

    # --- 👶
    bozuk = D["r1"].abs() > 0.11
    bi = bozuk.astype(float)[::-1].rolling(20, min_periods=1).max()[::-1].shift(-1).fillna(0).astype(bool)
    lik = (V.rolling(20, min_periods=15).mean().shift(1) >= Z.LIK_MIN) & C.notna()
    yas = C.notna().cumsum()
    tepe = H.cummax().shift(1)
    sonradan = ~C.iloc[:5].notna().any()
    M = (C > tepe) & (C.shift(1) <= tepe.shift(1)) & (yas >= 40) & (yas <= 251) & lik & ~bi & ~bozuk & sonradan
    M = Z.soguma(M.fillna(False), Z.SOGUMA) & ~tav
    satir = []
    for i, j in np.argwhere(M.to_numpy()):
        if i + 26 >= N or not np.isfinite(Cn[i:i + 21, j]).all():
            continue
        s = tepe.iat[i, j]
        e = next((i + d for d in range(1, 21) if Cn[i + d, j] < s), i + 20)
        for _ in range(5):
            if r[e, j] <= DN.TABAN and np.isfinite(Cn[e + 1, j]):
                e += 1
            else:
                break
        satir.append((i, j, e, 0.0, "👶"))
    yaz("\n━━ BÖLÜM 1 · 👶 genç zirve (XE, BIST100'e göre)")
    if satir:
        Y = DN.xe(pd.DataFrame(satir, columns=["i", "j", "e", "guc", "tur"]), C.ffill().to_numpy(), X, idx)
        DN.satir("👶 gerçekçi", Y, True, True)
        if len(Y):
            yaz(f"       nemaya göre {y((Y.mut - (ng[Y.e] / ng[Y.i] - 1) * 100).mean(), 2)} · kazanan %{(Y.mut > 0).mean() * 100:.0f} · en iyi 5 işlem hariç XE {y(Y.xe.sort_values()[:-5].mean(), 2)}")

    # --- çıkış seçenekleri
    T = pd.concat([G.yildiz_tablo(D, C, A), DN.tablo(D, lambda t: canli[t], True)], ignore_index=True)
    T = T[(T.i + UFUK + 1 < N)].reset_index(drop=True)
    T = T[[np.isfinite(Cn[i:i + UFUK + 1, j]).all() and np.abs(r[i + 1:i + UFUK + 1, j]).max() <= 0.11 for i, j in zip(T.i, T.j)]].reset_index(drop=True)
    yolek = np.ones(UFUK + 1)
    if SAHTE and ETKI:
        yolek = np.cumprod(np.r_[np.ones(11), np.full(10, 1.004), np.ones(UFUK - 20)])

    def cik(i, j, tur, sec, n):
        a = A[i, j]
        for d in range(1, n + 1):
            c = Cn[i + d, j]
            if sec == "S0":
                alt = False
            elif sec == "S1" or tur == "⭐":
                alt = c < Cn[i, j] - 2 * a
            elif tur == "🏔":
                alt = c < D["z"][i, j] - (a if sec == "S2" else 0)
            elif sec == "S2":
                alt = c < D["rz"][i, j] * xn[i + d] - a
            else:
                alt = R[i + d, j] < D["rz"][i, j]
            if alt:
                break
        for _ in range(5):
            if d < UFUK and r[i + d, j] <= DN.TABAN:
                d += 1
            else:
                break
        return d

    sec = {"bugün": ("S", 20), "5 gün": ("S", 5), "7 gün": ("S", 7), "10 gün": ("S", 10), "15 gün": ("S", 15), "S1 2×ATR": ("S1", 20), "S2 seviye−1×ATR": ("S2", 20), "S0 stop yok": ("S0", 20)}
    for ad, (s, n) in sec.items():
        d = np.array([cik(i, j, t, s, n) for i, j, t in zip(T.i, T.j, T.tur)])
        e = T.i.to_numpy() + d
        T[ad + "|e"] = e
        T[ad + "|p"] = Cn[e, T.j] * yolek[d]
        T[ad + "|m"] = (T[ad + "|p"] / Cn[T.i, T.j] - 1) * 100 - 0.3
        T[ad] = ((1 + T[ad + "|m"] / 100) * ng[T.i + UFUK] / ng[e] - 1) * 100
        T[ad + "|xe"] = T[ad + "|m"] - (xn[e] / xn[T.i] - 1) * 100
    T["gun"] = idx[T.i.to_numpy()]
    yaz(f"Kontrol: 'bugün' çıkışı lab-e3 ile aynı %{(T['bugün|e'] == T.e).mean() * 100:.2f}")

    CF = C.ffill().to_numpy()
    port = {}

    def portfoy(tur, ad):
        t = T[T.tur == tur]
        bas = int(np.searchsorted(idx, pd.Timestamp("2025-06-12" if tur == "⭐" else "2019-02-01")))
        bit = min(N - UFUK - 3, int(t.i.max()))
        t = t[(t.i >= bas) & (t.i <= bit)].sort_values(["i", "guc"], ascending=[True, False])
        p = min(1.0, E.CANLI_GUN * (bit - bas + 1) / len(t))
        rng = np.random.default_rng(31)
        S = []
        for _ in range(E.TEKRAR // (4 if SAHTE else 1)):
            g = {}
            for i, j, e, px in t.loc[rng.random(len(t)) < p, ["i", "j", ad + "|e", ad + "|p"]].itertuples(index=False, name=None):
                g.setdefault(i, []).append((j, e, px))
            S.append(F.simule(g, CF, bas, bit, nema))
        gi = idx[bas:bit + 1]
        return np.median([E.yillik(d, gi) for d in S]), np.median([E.dusus(d) for d in S])

    for bol, adlar in (("BÖLÜM 2 · en geç kaçıncı gün (stop aynı)", ["5 gün", "7 gün", "10 gün", "15 gün"]), ("BÖLÜM 3 · stop nerede (en geç 20. gün)", ["S1 2×ATR", "S2 seviye−1×ATR", "S0 stop yok"])):
        yaz(f"\n━━ {bol} — eşit süre (25 gün, satıştan sonra nemada), puan")
        for tur in ("⭐", "🏔", "📈"):
            d = T[T.tur == tur]
            if len(d) < 60:
                continue
            gs = np.array_split(sorted(d.gun.unique()), 3)
            if (tur, "bugün") not in port:
                port[(tur, "bugün")] = portfoy(tur, "bugün")
            b = port[(tur, "bugün")]
            yaz(f"  {tur} (n {len(d)}) bugünkü: eşit süre {y(d['bugün'].mean(), 2)}% · XE {y(d['bugün|xe'].mean(), 2)} · en kötü %10 {y(np.sort(d['bugün|m'])[:len(d) // 10].mean())}% · portföy yıllık {y(b[0])}%, düşüş {y(b[1])}%")
            for ad in adlar:
                if tur == "⭐" and ad[:2] in ("S1", "S2"):
                    continue
                f = d[ad] - d["bugün"]
                m, t = E.tkum(f, d.gun)
                dn = [f[d.gun.isin(g)].mean() for g in gs]
                q = portfoy(tur, ad)
                ok = m >= 0.3 and t >= 3 and min(dn) > 0 and q[0] >= b[0] and q[1] >= b[1]
                kr = "✅ DEĞİŞİKLİK ADAYI" if ok else "❌ ZARARLI" if m <= -0.3 and t <= -3 else "BELİRSİZ"
                yaz(f"    {ad}: fark {y(m, 2)} (t {y(t)}) · dönemler " + " / ".join(y(v, 2) for v in dn) + f" · XE {y(d[ad + '|xe'].mean(), 2)} · en kötü %10 {y(np.sort(d[ad + '|m'])[:len(d) // 10].mean())}% · portföy {y(q[0])}%, düşüş {y(q[1])}% → {kr}")


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001
        import traceback
        yaz("⚠️ HATA:\n" + traceback.format_exc())
        raise
    finally:
        if not SAHTE:
            open("raporlar/lab_m1_ozet.txt", "w", encoding="utf-8").write("\n".join(E.SAT) + "\n")
