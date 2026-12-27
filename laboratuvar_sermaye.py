# -*- coding: utf-8 -*-
"""lab-p3 (27 Ara 2026): para bütün sinyallere yeter mi? Bilgi hesabı; plan raporlar/lab_p3_plan.txt. Canlıya DOKUNMAZ."""
import os

import numpy as np
import pandas as pd

import laboratuvar_ekleme as E
import laboratuvar_portfoy as P


def simule(T, Cn, bas, bit, N):
    gunluk = {}
    for r in T.itertuples(index=False):
        gunluk.setdefault(r.i, []).append(r)
    nakit, acik, deger, dolu = 100.0, [], [], []
    al = para = ayni = 0
    for t in range(bas, bit + 1):
        kalan = []
        for p in acik:
            if p[1] == t:
                nakit += p[2] * Cn[t, p[0]] * (1 - P.MAL1)
            else:
                kalan.append(p)
        acik = kalan
        top = nakit + sum(p[2] * Cn[t, p[0]] for p in acik)
        for r in sorted(gunluk.get(t, []), key=lambda r: -r.guc):
            if any(p[0] == r.j for p in acik):
                ayni += 1
                continue
            tutar = min(top / N, nakit)
            if len(acik) >= N or tutar < top / N * 0.5:
                para += 1
                continue
            nakit -= tutar
            acik.append((r.j, r.e, tutar * (1 - P.MAL1) / Cn[t, r.j]))
            al += 1
        deger.append(nakit + sum(p[2] * Cn[t, p[0]] for p in acik))
        dolu.append(len(acik))
    n = max(1, al + para + ayni)
    return np.array(deger), al / n * 100, para / n * 100, ayni / n * 100, np.mean(dolu), np.mean(np.array(dolu) >= N) * 100


def main():
    D = E.hazirla()
    idx = D["C"].index
    T = E.sinyal_listesi(D)
    T["e"] = T.i + T.kk
    bas, bit = int(np.searchsorted(idx, pd.Timestamp("2025-06-12"))), len(idx) - 22
    T = T[(T.i >= bas) & (T.i <= bit)]
    gun = bit - bas + 1
    E.yaz(f"lab-p3 · para bütün sinyallere yeter mi? (bilgi) · {idx[bas].date()} → {idx[bit].date()} · ⭐ payı %70 · 200 tekrar, ortanca" + (" · SAHTE" if E.SAHTE else ""))
    yil, dig = T[T.tur == "⭐"], T[T.tur != "⭐"]
    for ay in (14, 20, 28):
        E.yaz(f"\nAyda ~{ay} sinyal:")
        n = ay / 21 * gun
        p1, p2 = min(1, .7 * n / max(1, len(yil))), min(1, .3 * n / max(1, len(dig)))
        for N in (6, 8, 10, 15):
            rng, S = np.random.default_rng(11), []
            for _ in range(200):
                s = pd.concat([yil[rng.random(len(yil)) < p1], dig[rng.random(len(dig)) < p2]])
                dg, *k = simule(s, D["Cf"], bas, bit, N)
                m = P.olcu(dg, idx[bas:bit + 1], D["X"])
                S.append((*k, m["cagr"], m["dd"]))
            a, pr, ay_, dl, tam, c, dd = np.median(np.array(S), axis=0)
            E.yaz(f"  {N} parça: alınan %{a:.0f} · para/yer yok %{pr:.0f} · hisse zaten elde %{ay_:.0f} · ort. dolu {dl:.1f} · tamamı dolu gün %{tam:.0f}"
                  f" · yıllık {E.v(c, 1)}% · en büyük düşüş {E.v(dd, 1)}%")


if __name__ == "__main__":
    main()
    if not E.SAHTE:
        open("raporlar/lab_p3_ozet.txt", "w", encoding="utf-8").write("\n".join(E.SAT) + "\n")
