# -*- coding: utf-8 -*-
"""
🧪🏔😱 lab-z4 (10 Aralık 2026) — Zirve kırılımında FOMO süzgeci. Canlı botlara DOKUNMAZ.

━━━ ÖNCEDEN KAYITLI KURALLAR (10 Ara 2026 17:10, veri İNMEDEN yazıldı; kullanıcı sorusu: "zirve kırılımı FOMO'yu satın almak mı?") ━━━
Kapsam  : lab-z1/z3 ile aynı 🏔 sinyalleri, YALNIZ 💪 (6 ay göreli güç, evren medyanına göre ≥ +10) = canlıda gidenler.
Ölçü    : gerçek sistemin işlem sonucu (lab-z3 X5): giriş kapanış; kapanış kırılan zirvenin altına inerse o kapanışta çık,
          en çok 20 iş günü; (çıkış/giriş − 1) − aynı süredeki evren ortalaması − %0,3 maliyet (puan). t gün bazında.
FOMO belirtileri (sinyal günü, bilgi o gün bilinir):
  F1 hacim (TL) ≥ 2× önceki 20 gün ortalaması · F2 günlük değişim ≥ +%6 · F3 🎰 son 21 günde (bugün dahil) bir gün ≥ +%9,5
  F4 F1 veya F2 veya F3
ELEME   : (4 test → t eşiği 2,5) FOMO grubu − diğerleri ≤ −1,0 puan VE t ≤ −2,5 VE iki zaman yarısında da < 0 VE FOMO n ≥ 100
          → o belirti canlı 🏔 sinyalinden çıkarılır (sessiz kayıt). Geçmeyen belirti elenmez; eşik değiştirilip denenmez.
Bilgi   : tüm 🏔 (💪 dahil olmayan) içinde aynı tablo; her grubun kazanan oranı ve ort. tutma süresi.
Deneme  : SAHTE=1 (rastgele yürüyüş; fark ≈ 0 çıkmalı).
Çıktı   : raporlar/lab_zirve4_ozet.txt
"""
import os

import numpy as np
import pandas as pd

import laboratuvar_zirve as Z

RAPOR = "raporlar"
MAL = 0.3
SAT = []


def yaz(s=""):
    print(s, flush=True)
    SAT.append(str(s))


def v(x, b=2):
    return "—" if x is None or not np.isfinite(x) else f"{x:+.{b}f}".replace(".", ",")


def main():
    O, H, L, C, V = Z.veri()     # V: TL işlem tutarı (gerçek veride), sahte veride hacim
    yaz("🧪🏔😱 lab-z4 · Zirve kırılımında FOMO süzgeci (10 Ara 2026)" + (" · ⚠️ SAHTE" if os.environ.get("SAHTE") == "1" else ""))
    r1 = C.pct_change(fill_method=None)
    bozuk = (r1.abs() > 0.11).astype(float)
    boz20 = bozuk[::-1].rolling(21, min_periods=1).max()[::-1].fillna(0).astype(bool)
    evren = (V.rolling(20, min_periods=15).mean().shift(1) >= Z.LIK_MIN) & (C.notna().cumsum() >= 260) & C.notna()
    temiz = evren & ~boz20
    z252 = H.rolling(252, min_periods=240).max().shift(1)
    Z1 = Z.soguma(((C > z252) & (C.shift(1) <= z252.shift(1))).fillna(False) & temiz, Z.SOGUMA)
    U = {k: ((C.shift(-k) / C - 1).where(temiz).mean(axis=1) * 100).to_numpy() for k in range(1, 21)}
    gg = (C / C.shift(126) - 1) * 100
    gg_rel = gg.sub(gg.where(temiz).median(axis=1), axis=0)
    hacim_x = V / V.rolling(20, min_periods=15).mean().shift(1)
    gun = r1 * 100
    mx21 = (r1 * 100).rolling(21, min_periods=15).max()
    Cn = C.to_numpy()
    kay = []
    for i, j in np.argwhere(Z1.to_numpy()):
        if i + 20 >= len(C):
            continue
        gir, zz = Cn[i, j], z252.iat[i, j]
        if not np.isfinite(gir):
            continue
        cik, kk = None, 20
        for d in range(1, 21):
            if Cn[i + d, j] < zz:
                cik, kk = Cn[i + d, j], d
                break
        if cik is None:
            cik = Cn[i + 20, j]
        if not np.isfinite(cik):
            continue
        kay.append(dict(gun=C.index[i], x5=(cik / gir - 1) * 100 - U[kk][i] - MAL, tutma=kk, gg=gg_rel.iat[i, j],
                        F1=hacim_x.iat[i, j] >= 2, F2=gun.iat[i, j] >= 6, F3=mx21.iat[i, j] >= 9.5))
    df = pd.DataFrame(kay).dropna(subset=["x5", "gg"])
    df["F4"] = df.F1 | df.F2 | df.F3
    gunler = sorted(df.gun.unique())
    yari = set(gunler[: len(gunler) // 2])

    def karsi(a, b):
        ga, gb = a.groupby("gun").x5.mean(), b.groupby("gun").x5.mean()
        f = ga.mean() - gb.mean()
        se = np.sqrt(ga.var(ddof=1) / len(ga) + gb.var(ddof=1) / len(gb))
        return f, f / se

    def tablo(d, baslik, karar):
        yaz(f"\n{baslik}: {len(d)} sinyal · tümü işlem başına {v(d.x5.mean())} puan · kazanan %{(d.x5 > 0).mean() * 100:.0f}")
        sonuc = {}
        for f_, ad in (("F1", "hacim ≥ 2×"), ("F2", "gün ≥ +%6"), ("F3", "🎰 21 günde ≥ %9,5 gün"), ("F4", "herhangi FOMO belirtisi")):
            a, b = d[d[f_]], d[~d[f_]]
            if len(a) < 20 or len(b) < 20:
                yaz(f"  {f_} {ad}: n {len(a)} — az")
                continue
            fk, t = karsi(a, b)
            h1 = karsi(a[a.gun.isin(yari)], b[b.gun.isin(yari)])[0]
            h2 = karsi(a[~a.gun.isin(yari)], b[~b.gun.isin(yari)])[0]
            elen = karar and fk <= -1.0 and t <= -2.5 and h1 < 0 and h2 < 0 and len(a) >= 100
            sonuc[f_] = elen
            yaz(f"  {f_} {ad}: var n {len(a)} {v(a.x5.mean())} (kazanan %{(a.x5 > 0).mean() * 100:.0f}, {a.tutma.mean():.1f} gün) | "
                f"yok n {len(b)} {v(b.x5.mean())} | fark {v(fk)} (t {v(t, 1)}) · yarılar {v(h1)} / {v(h2)}"
                + ((" → ✅ ELENİR (🏔'dan çıkar)" if elen else " → kalır") if karar else ""))
        return sonuc

    s = tablo(df[df.gg >= 10], "KARAR · 💪 🏔 sinyaller (canlıda gidenler)", True)
    yaz("\nÖZET: " + (", ".join(k for k, e in s.items() if e) + " elenir" if any(s.values()) else "hiçbir FOMO belirtisi elenmez"))
    tablo(df, "Bilgi · tüm 🏔 sinyaller", False)
    os.makedirs(RAPOR, exist_ok=True)
    ad = "lab_zirve4_sahte.txt" if os.environ.get("SAHTE") == "1" else "lab_zirve4_ozet.txt"
    with open(f"{RAPOR}/{ad}", "w", encoding="utf-8") as f:
        f.write("\n".join(SAT) + "\n")


if __name__ == "__main__":
    main()
