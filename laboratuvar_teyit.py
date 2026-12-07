# lab-t2 · Destek botu: 💪 güçlü hisse + 2+ teyit (7 Ara 2026). Kullanıcı onayı 19:17, kurallar TESTTEN ÖNCE yazıldı.
# Veri: raporlar/lab_destek_sinyaller.csv.gz (lab-d1, 2025-06-12 → 2026-11-27, internete gitmez).
# Fikir: 💪 (gg126 ≥ +10) destek sinyallerinde teyit_n ≥ 2 (RSI/MFI aşırı satım, Bollinger, WaveTrend, uyumsuzluk)
#        olanlar, teyit_n 0-1 olan 💪 sinyallerinden iyi mi?
# Ölçü: fk_k5 = 5. gün getirisi − aynı gün aynı kadar düşmüş likit hisselerin ortalaması (lab-d1 ile aynı).
# Fark: her gün (A ort − B ort), yalnız ikisinin de olduğu günler; t = gün farklarının ortalaması / standart hata.
# GEÇME (hepsi): Ö1 fark > 0 ve t ≥ 2,0 · Ö2 üç dönemin ≥2'sinde fark > 0 VE kilitli dönemde > 0
#   (G1 2025-06-12→2025-09-05, G2 2025-09-06→2025-11-30, kilitli 2025-12-01→son) · Ö3 A'nın gün-ortalamalı fk_k5'i,
#   💪 havuzundan aynı sayıda rastgele seçilen 20 grubun ≥18'inden yüksek · Ö4 n(A) ≥ 300.
# Geçerse: bilgi işareti (filtre değil) + canlı takip. Kalırsa elenir, ayar yok.
# Not: lab-d1'de "2+ teyit" genel sonucu (+0,62 fk) görülmüştü; 💪 alt kümesi görülmedi.
# KARISTIR=1 → teyit_n karıştırılır (boru hattı denemesi; anlamlı sonuç çıkmamalı).
import os, sys
import numpy as np, pandas as pd

RAPOR = "raporlar"
GG_ESIK = 10
KARISTIR = os.environ.get("KARISTIR") == "1"
DONEMLER = [("G1", "2025-06-12", "2025-09-05"), ("G2", "2025-09-06", "2025-11-30"), ("kilitli", "2025-12-01", "2099-01-01")]


def gun_farki(a, b):
    ga, gb = a.groupby("gun")["fk_k5"].mean(), b.groupby("gun")["fk_k5"].mean()
    ortak = ga.index.intersection(gb.index)
    f = ga[ortak] - gb[ortak]
    if len(f) < 3:
        return np.nan, np.nan, len(f)
    return f.mean(), f.mean() / (f.std(ddof=1) / np.sqrt(len(f))), len(f)


def gun_ort(x):
    return x.groupby("gun")["fk_k5"].mean().mean()


def main():
    d = pd.read_csv(os.path.join(RAPOR, "lab_destek_sinyaller.csv.gz"), low_memory=False,
                    usecols=["sembol", "gun", "gg126", "teyit_n", "fk_k5"])
    d = d.dropna(subset=["gg126", "teyit_n", "fk_k5"])
    g = d[d.gg126 >= GG_ESIK].copy()
    rng = np.random.default_rng(7)
    if KARISTIR:
        g["teyit_n"] = rng.permutation(g["teyit_n"].to_numpy())
    A, B = g[g.teyit_n >= 2], g[g.teyit_n <= 1]
    s = []
    s.append(f"🧪 lab-t2 · destek: 💪 güçlü + 2+ teyit {'(KARIŞTIRILMIŞ DENEME)' if KARISTIR else ''}")
    s.append(f"Veri: {d.gun.min()} → {d.gun.max()} · 💪 sinyal {len(g)} · A (2+ teyit) {len(A)} · B (0-1 teyit) {len(B)}")
    s.append(f"Ölçü: 5. gün, aynı kadar düşmüşlere göre (fk_k5, %). Gün ortalaması: A {gun_ort(A):+.2f} · B {gun_ort(B):+.2f}")
    m, t, n = gun_farki(A, B)
    s.append(f"TÜM DÖNEM: A − B {m:+.2f} puan · t {t:+.2f} · {n} ortak gün")
    don = {}
    for ad, b0, b1 in DONEMLER:
        a_, b_ = A[(A.gun >= b0) & (A.gun <= b1)], B[(B.gun >= b0) & (B.gun <= b1)]
        mm, tt, nn = gun_farki(a_, b_)
        don[ad] = mm
        s.append(f"  {ad:8} A {len(a_):5} · B {len(b_):5} · A − B {mm:+.2f} · t {tt:+.2f} · {nn} gün")
    ra = gun_ort(A)
    rast = [gun_ort(g.iloc[rng.choice(len(g), len(A), replace=False)]) for _ in range(20)]
    gecti_r = sum(ra > r for r in rast)
    s.append(f"🎲 rastgele 💪 grupları (20): medyan {np.median(rast):+.2f} · A {ra:+.2f} · A geçti {gecti_r}/20")
    o1 = m > 0 and t >= 2.0
    o2 = sum(v > 0 for v in don.values() if not np.isnan(v)) >= 2 and don.get("kilitli", -1) > 0
    o3 = gecti_r >= 18
    o4 = len(A) >= 300
    s.append(f"KARAR: Ö1 {'✅' if o1 else '❌'} · Ö2 {'✅' if o2 else '❌'} · Ö3 {'✅' if o3 else '❌'} · Ö4 {'✅' if o4 else '❌'} → "
             + ("GEÇTİ" if all([o1, o2, o3, o4]) else "GEÇMEDİ"))
    metin = "\n".join(s)
    print(metin)
    if not KARISTIR:
        open(os.path.join(RAPOR, "lab_teyit_ozet.txt"), "w").write(metin + "\n")


if __name__ == "__main__":
    main()
