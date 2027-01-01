# -*- coding: utf-8 -*-
"""🧪⚖️ lab-q1 (1 Oca 2027) — karar çizgisi: kaç canlı sinyalle hüküm verilebilir. Canlıya DOKUNMAZ. Ön kayıt: raporlar/lab_q1_plan.txt"""
import os
from math import erf, sqrt

import numpy as np
import pandas as pd

import laboratuvar_endeks as E

SAHTE = os.environ.get("SAHTE") == "1"
yaz, y = E.yaz, E.y
NLER = (30, 60, 100, 150, 200, 300)
SEN = (-2.0, 0.0, 1.0, 2.0)
TEKRAR, BLOK = 4000, 63
phi = lambda z: 0.5 * (1 + erf(z / sqrt(2)))


def havuz_gercek():
    import laboratuvar_denetim as DN
    import laboratuvar_gercekci as G
    import laboratuvar_kk1 as K
    import laboratuvar_zirve as Z
    O, H, L, C, V = Z.veri()
    X = K.xu100(C)
    idx = C.index
    yaz(f"Veri: {C.shape[1]} hisse · {idx[0].date()} → {idx[-1].date()}")
    D = DN.hazirla(C, H, L, V, X)
    A = Z.atr(H, L, C, 14).to_numpy()
    tav = D["r1"] >= DN.TAVAN
    canli = {t: Z.soguma((s & D["temiz"]).fillna(False), Z.SOGUMA) & ~tav & (D["gx"] >= 10) for t, s in D["S"].items()}
    T = pd.concat([G.yildiz_tablo(D, C, A), DN.tablo(D, lambda t: canli[t], True)], ignore_index=True)
    T = DN.xe(T, C.ffill().to_numpy(), X, idx)
    ng = np.cumprod(1 + E.nema_gunluk(idx))
    T["xn"] = T.mut - (ng[T.e] / ng[T.i] - 1) * 100
    for tur in ("⭐", "🏔", "📈"):
        d = T[T.tur == tur]
        m, t = E.tkum(d.xe, d.gun)
        yaz(f"  Kontrol {tur}: n {len(d)} · XE {y(m, 2)} (t {y(t)})")
    b = int(np.searchsorted(idx, pd.Timestamp("2019-02-01")))
    by = int(T[T.tur == "⭐"].i.min())
    sonu = int(T.i.max())
    return [("A · 🏔+📈, 2019 →", T[(T.tur != "⭐") & (T.i >= b)], b, sonu), ("B · ⭐+🏔+📈, 2025-06 → (kısa, bilgi)", T[T.i >= by], by, int(T[T.tur == "⭐"].i.max()))]


def havuz_sahte():
    rng = np.random.default_rng(3)
    n = 4600
    i = np.sort(rng.integers(0, 1900, n))
    x = rng.normal(0, 15, n)
    return [("SAHTE · bağımsız, yayılım 15", pd.DataFrame(dict(i=i, xe=x, xn=x + 0.0)), 0, 1899)]


def diz(T, bas, bit, rng, blok, nmax):
    """Döner: (TEKRAR × nmax) XE ve nemaya göre matrisleri, sinyal sırasıyla; blok=None → gerçek takvimde ardışık pencere."""
    T = T.sort_values("i", kind="stable")
    gi, xe, xn = T.i.to_numpy(), T.xe.to_numpy(), T.xn.to_numpy()
    gun = bit - bas + 1
    p = min(1.0, E.CANLI_GUN * gun / len(T))
    sira = {}
    A, B, son = np.full((TEKRAR, nmax), np.nan), np.full((TEKRAR, nmax), np.nan), []
    for r in range(TEKRAR):
        al, gecen = [], 0
        if blok is None:
            s0 = np.searchsorted(gi, bas + rng.integers(0, gun))
            k = np.arange(s0, len(gi))
            al = k[rng.random(len(k)) < p][:nmax]
        else:
            n = 0
            while n < nmax:
                s = bas + int(rng.integers(0, max(1, gun - blok + 1)))
                if s not in sira:
                    sira[s] = (np.searchsorted(gi, s), np.searchsorted(gi, s + blok))
                k = np.arange(*sira[s])
                k = k[rng.random(len(k)) < p]
                # aynı günün sinyalleri canlıda rastgele sırayla gelir
                k = k[np.lexsort((rng.random(len(k)), gi[k]))]
                al.append(k)
                n += len(k)
            al = np.concatenate(al)[:nmax]
        A[r, :len(al)], B[r, :len(al)] = xe[al], xn[al]
    return A, B


def main():
    yaz("🧪⚖️ lab-q1 · karar çizgisi: kaç canlı sinyal yeter (1 Oca 2027) · ön kayıt raporlar/lab_q1_plan.txt" + (" · ⚠️ SAHTE" if SAHTE else ""))
    for hno, (ad, T, bas, bit) in enumerate(havuz_sahte() if SAHTE else havuz_gercek()):
        rng = np.random.default_rng(71 + hno)
        ort = T.xe.mean()
        yaz(f"\n━━━━ HAVUZ {ad} · n {len(T)} · XE ort {y(ort, 2)}, yayılım {T.xe.std():.1f} puan · nemaya göre ort {y(T.xn.mean(), 2)}")
        A, B = diz(T, bas, bit, rng, BLOK, NLER[-1])
        KA, KB = (np.cumsum(M, axis=1) / np.arange(1, NLER[-1] + 1) for M in (A, B))
        W, WB = diz(T, bas, bit, rng, None, NLER[-1])
        yaz("  BÖLÜM 1 · tek kontrol")
        se = {}
        for n in NLER:
            a, b = KA[:, n - 1] - ort, KB[:, n - 1] - ort
            se[n] = a.std()
            g = {m: (a + m > 0).mean() * 100 for m in SEN}
            gb = {m: ((a + m > 0) & (b + m > 0)).mean() * 100 for m in SEN}
            hk = lambda q: "✅ GÜVENİLİR" if 100 - q[1.0] <= 20 and q[0.0] <= 20 else "🪙 YAZI TURA" if 100 - q[1.0] + q[0.0] >= 80 else "zayıf"
            dol = np.isfinite(W[:, :n]).all(axis=1)
            w = W[dol, :n].mean(axis=1) - ort
            den = f"takvim denetimi (+1/0 iken): %{(w + 1 > 0).mean() * 100:.0f}/%{(w > 0).mean() * 100:.0f}" if dol.mean() > .2 else "takvim denetimi: yetersiz"
            yaz(f"   {n} sinyal (~{n / E.CANLI_GUN / 21:.1f} ay) · ortalamanın yayılımı ±{se[n]:.1f} puan")
            yaz("      (a) endeksi geçme: gerçek −2/0/+1/+2 iken " + " / ".join(f"%{g[m]:.0f}" for m in SEN) + f" → {hk(g)} · {den}")
            yaz("      (b) endeks VE nema: " + " / ".join(f"%{gb[m]:.0f}" for m in SEN) + f" → {hk(gb)}")
            if SAHTE:
                yaz("      formül (a): " + " / ".join(f"%{phi((m) / (15 / sqrt(n))) * 100:.0f}" for m in SEN))
        yaz("  BÖLÜM 2 · aşamalı çizgi")
        K = KA[:, [n - 1 for n in NLER]] - ort
        y1, y2 = K[::2], K[1::2]

        def kalibre(M, alt):
            en = None
            for q in np.arange(0.2, 10.01, 0.1):
                s = np.percentile(M, q if alt else 100 - q, axis=0)
                if ((M < s) if alt else (M > s)).any(axis=1).mean() > 0.10:
                    break
                en = s
            return en
        alt, ust = kalibre(y1 + 1, True), kalibre(y1, False)
        yaz("   DUR sınırı (sinyal başına ort., endekse göre): " + " · ".join(f"{n}: {y(v)}" for n, v in zip(NLER, alt)))
        yaz("   aynı sınır, portföy puanı olarak (her pozisyon 1/10): " + " · ".join(f"{n}: {y(v * n / 10)}" for n, v in zip(NLER, alt)))
        yaz("   YÜKSELT sınırı: " + " · ".join(f"{n}: {y(v)}" for n, v in zip(NLER, ust)))
        o = {}
        for m in SEN:
            M = y2 + m
            d, u = M < alt, M > ust
            fd, fu = np.where(d.any(1), d.argmax(1), 99), np.where(u.any(1), u.argmax(1), 99)
            o[m] = ((fd < fu).mean() * 100, (fu < fd).mean() * 100, d.any(1).mean() * 100, u.any(1).mean() * 100)
            e = np.minimum(fd, fu)
            med = f"~{NLER[int(np.median(e[e < 99]))]}" if (e < 99).any() else "—"
            yaz(f"   gerçek {y(m, 0)}: önce DUR %{o[m][0]:.0f} · önce YÜKSELT %{o[m][1]:.0f} · 300'e kadar kararsız %{100 - o[m][0] - o[m][1]:.0f} · karar verilirse ortanca {med} sinyalde")
        ok = o[1.0][2] <= 13 and o[0.0][3] <= 13 and o[-2.0][2] >= 60
        yaz(f"   yanlış durma (+1) %{o[1.0][2]:.0f} · yanlış yükseltme (0) %{o[0.0][3]:.0f} · −2'yi durdurma %{o[-2.0][2]:.0f} · +2'yi yakalama %{o[2.0][3]:.0f} → " + ("✅ KULLANILABİLİR" if ok else "❌ KULLANILAMAZ")
            + (" · ⚠️ canlı veri tek başına üstünlüğü KANITLAYAMAZ" if o[2.0][3] < 50 else ""))
        yaz("  BÖLÜM 3 · (bilgi) geçmiş test + canlı: üstünlüğün gerçekten > 0 olma olasılığı (başlangıç %" + f"{phi(0.5) * 100:.0f})")
        for n in NLER:
            w = 1 / se[n] ** 2
            yaz(f"   {n} sinyal, canlı ort −4/−2/0/+2/+4: " + " / ".join(f"%{phi((0.5 + w * m) / (1 + w) * sqrt(1 + w)) * 100:.0f}" for m in (-4, -2, 0, 2, 4)))


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001
        import traceback
        yaz("⚠️ HATA:\n" + traceback.format_exc())
        raise
    finally:
        if not SAHTE:
            open("raporlar/lab_q1_ozet.txt", "w", encoding="utf-8").write("\n".join(E.SAT) + "\n")
