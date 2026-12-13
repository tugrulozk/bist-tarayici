# -*- coding: utf-8 -*-
"""
🧪🏔🥇 lab-z5 ek (13 Ara 2026) — 🥇 sınırını CANLI ölçüye çevirme (teknik; karar lab-z5 H1'de verildi, GEÇTİ).
Canlı 💪 = hisse 6 ay getirisi − BIST100 (XU100.IS) 6 ay getirisi ≥ +10. Lab = evren medyanına göre.
ÖNCEDEN SABİT: canlı 🥇 eşiği = canlı tanımla 💪 olan 🏔 havuzunda (lab-z1/z5 sinyalleri) BIST100'e göre gücün
2/3 yüzdeliği, tam sayıya yuvarlanır. Bilgi: bu eşikle X5 A/B (doğrulama, karar vermez), lab sınıflamasıyla örtüşme.
Çıktı: raporlar/lab_zirve5_esik.txt
"""
import os

import numpy as np
import pandas as pd

import laboratuvar_zirve as Z

MAL = 0.3
SAT = []


def yaz(s=""):
    print(s, flush=True)
    SAT.append(str(s))


def main():
    from laboratuvar_sistem import fiyat_indir
    O, H, L, C, V = Z.veri()
    X = fiyat_indir(["XU100.IS"], Z.BAS)["XU100.IS"]["Close"].reindex(C.index).ffill()
    r1 = C.pct_change(fill_method=None)
    boz20 = (r1.abs() > 0.11).astype(float)[::-1].rolling(21, min_periods=1).max()[::-1].fillna(0).astype(bool)
    evren = (V.rolling(20, min_periods=15).mean().shift(1) >= Z.LIK_MIN) & (C.notna().cumsum() >= 260) & C.notna()
    temiz = evren & ~boz20
    z252 = H.rolling(252, min_periods=240).max().shift(1)
    Z1 = Z.soguma(((C > z252) & (C.shift(1) <= z252.shift(1))).fillna(False) & temiz, Z.SOGUMA)
    U = {k: ((C.shift(-k) / C - 1).where(temiz).mean(axis=1) * 100).to_numpy() for k in range(1, 21)}
    gg = (C / C.shift(126) - 1) * 100
    gg_rel = gg.sub(gg.where(temiz).median(axis=1), axis=0)
    gg_xu = gg.sub((X / X.shift(126) - 1) * 100, axis=0)
    Cn = C.to_numpy()
    kay = []
    for i, j in np.argwhere(Z1.to_numpy()):
        if i + 20 >= len(C) or not np.isfinite(Cn[i, j]):
            continue
        gir, zz = Cn[i, j], z252.iat[i, j]
        cik, kk = None, 20
        for d in range(1, 21):
            if Cn[i + d, j] < zz:
                cik, kk = Cn[i + d, j], d
                break
        if cik is None:
            cik = Cn[i + 20, j]
        kay.append(dict(gun=C.index[i], rel=gg_rel.iat[i, j], xu=gg_xu.iat[i, j], X5=(cik / gir - 1) * 100 - U[kk][i] - MAL))
    df = pd.DataFrame(kay).dropna()
    yaz("🧪🏔🥇 lab-z5 ek · 🥇 sınırının canlı ölçüye (BIST100'e göre) çevrilmesi (13 Ara 2026)")
    lab = df[df.rel >= 10]
    q_lab = lab.rel.quantile(2 / 3)
    canli = df[df.xu >= 10]
    q = canli.xu.quantile(2 / 3)
    esik = int(round(q))
    yaz(f"Lab 💪 🏔 (medyana göre ≥10): n {len(lab)} · en üst üçte bir sınırı (medyana göre) {q_lab:.1f}")
    yaz(f"Canlı 💪 🏔 (BIST100'e göre ≥10): n {len(canli)} · en üst üçte bir sınırı (BIST100'e göre) {q:.1f} → 🥇 EŞİK = {esik}")
    a = canli.xu >= esik
    yaz(f"Doğrulama (bilgi): 🥇 n {a.sum()} X5 {canli.X5[a].mean():+.2f} · diğer n {(~a).sum()} X5 {canli.X5[~a].mean():+.2f}".replace(".", ","))
    ort = lab.assign(A_lab=lab.rel >= q_lab, A_xu=lab.xu >= esik)
    yaz(f"Örtüşme (lab havuzunda iki sınıflama aynı): %{(ort.A_lab == ort.A_xu).mean() * 100:.0f}")
    os.makedirs("raporlar", exist_ok=True)
    open("raporlar/lab_zirve5_esik.txt", "w", encoding="utf-8").write("\n".join(SAT) + "\n")


if __name__ == "__main__":
    main()
