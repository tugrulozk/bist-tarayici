# -*- coding: utf-8 -*-
"""
🧪🏔 lab-z6 (16 Aralık 2026) — 🏔 zirve kırılımında 🥇'ye EK bilgi: 2 fikir tek pakette. Canlı botlara (🏔 dahil) DOKUNMAZ.
━━━ ÖNCEDEN KAYITLI KURALLAR (16 Ara 2026 ~14:30, veri İNMEDEN ve sonuç GÖRÜLMEDEN yazıldı; geçerli saat = commit saati) ━━━
Kullanıcı 14:09: "şimdi bile baksak olur".
Sinyal  : lab-z5 ile birebir aynı 💪 🏔 havuzu (kapanış > önceki 252 günün en yükseği, dün değildi; 20 iş günü soğuma;
          ≥10 mn TL likidite; bozuk gün (|getiri| > %11) d..d+20 içinde olan atılır; 6 ay göreli güç, evren medyanına göre ≥ +10).
          Giriş = sinyal günü kapanışı.
Sonuç   : X5 = canlı çıkış kuralı (kapanış sinyaldeki 52h zirve seviyesinin altına inerse o kapanışta, en geç 20. gün),
          tutma süresindeki evren ortalama getirisi düşülür, %0,3 maliyet düşülür (puan). (lab-z5 ile aynı.)
Piyasa modeli (her sinyal için, yalnız sinyal gününe kadarki veriyle; t−251..t günlük getiriler, bozuk gün (|r| > %11) hariç,
          en az 200 geçerli gün): r_hisse = a + b · r_XU100 + e  (XU100.IS, canlı 💪 ile aynı endeks).
Fikirler (A grubu B grubundan İYİ olmalı; yön önceden yazıldı). Soru: 🥇'nin (lab-z5 H1 = ham güç en üst üçte bir)
          ÜSTÜNE bir şey katıyor mu? Bu yüzden karar ölçüsü, 🥇 etkisi sabit tutulunca A'nın katkısıdır:
          X5 = c + b1 · 🥇 + b2 · A   →   fark = b2.
  H1 arındırılmış güç (Blitz-Huij-Martens 2011): skor = son 126 gündeki e'lerin toplamı / son 126 gündeki e'lerin std'si
                       (en az 100 geçerli gün). A = skor en üst üçte bir (havuzda) · B = diğerleri.
  H2 belirsizlik (Burghof-Prothmann 2011; hisseye özgü oynaklık, Ang vd. 2006 tanımı): IVOL = son 63 gündeki e'lerin std'si
                       (en az 50 geçerli gün). A = IVOL en üst üçte bir · B = diğerleri.
          ⚠️ AÇIK NOT: lab-z4'te (10 Ara) "son 21 günde ≥ %9,5'lik gün" ve "sinyal günü ≥ +%6" olan 🏔'lerin daha iyi gittiği
          GÖRÜLMÜŞTÜ. Bu oynaklıkla ilişkili; H2 tamamen kör test değildir. Rapor bunu yazar.
KARAR (her fikir ayrı; hepsi gerekli):
  1) fark (b2) ≥ +1,0 puan
  2) t ≥ 2,8 (gün bazında kümelenmiş standart hata; 12-13 Ara'da 10 test yapıldı → eşik en az 2,8)
  3) üç dönemde (zaman üçte birleri) de b2 > 0 (her dönemde aynı regresyon)
  4) plasebo: A etiketi 🥇 grupları İÇİNDE 300 kez karıştırılır; gerçek t, plasebo t'lerin %95'inden büyük
  5) A ve B en az 100'er sinyal
Geçen fikir yalnız ÖNERİ olur: 🏔 kuralı ilk 30 canlı 💪 🏔 ölçütü dolana kadar DEĞİŞMEZ (kullanıcı 12 Ara); sonra birlikte karar.
Bilgi (karar vermez): 🥇 kontrolsüz A − B farkı; 🥇 içinde ve dışında A − B; H1'de "arındırılmış üst üçte bir" ile
          "ham üst üçte bir" (🥇) baş başa; skorların ham güçle sıra korelasyonu; X1 (5 gün) farkları; ortalama beta.
Deneme  : SAHTE=1 rastgele yürüyüş (farklar ≈ 0) · ETKI=1 sahte veride H1-A'ya +3 puan (kod H1'i bulmalı, H2'yi bulmamalı).
Çıktı   : raporlar/lab_zirve6_ozet.txt
"""
import os

import numpy as np
import pandas as pd

import laboratuvar_zirve as Z

RAPOR = "raporlar"
MAL = 0.3
T_ESIK, FARK_ESIK, N_MIN = 2.8, 1.0, 100
SAHTE = os.environ.get("SAHTE") == "1"
ETKI = os.environ.get("ETKI") == "1"
SAT = []


def yaz(s=""):
    print(s, flush=True)
    SAT.append(str(s))


def v(x, b=2):
    return "—" if x is None or not np.isfinite(x) else f"{x:+.{b}f}".replace(".", ",")


def kume_reg(y, Xcols, gun):
    """OLS y = c + Σ b·x; SON sütunun katsayısı ve gün bazında kümelenmiş t."""
    y = np.asarray(y, float)
    X = np.column_stack([np.ones(len(y))] + [np.asarray(c, float) for c in Xcols])
    XtX_inv = np.linalg.inv(X.T @ X)
    beta = XtX_inv @ X.T @ y
    e = y - X @ beta
    kod = pd.factorize(np.asarray(gun))[0]
    Sg = np.column_stack([np.bincount(kod, weights=X[:, k] * e) for k in range(X.shape[1])])
    G = len(Sg)
    V = XtX_inv @ (Sg.T @ Sg * (G / (G - 1))) @ XtX_inv
    return beta[-1], beta[-1] / np.sqrt(V[-1, -1])


def xu100(C):
    if SAHTE:
        r = np.random.default_rng(3).normal(0, 0.015, len(C))
        return pd.Series(100 * np.exp(np.cumsum(r)), index=C.index)
    from laboratuvar_sistem import fiyat_indir
    d = fiyat_indir(["XU100.IS"], Z.BAS)
    return d["XU100.IS"]["Close"].reindex(C.index).ffill()


def piyasa_modeli(ri, rm):
    """ri, rm: t−251..t. Döner (skor126, ivol63, beta) ya da NaN."""
    ok = np.isfinite(ri) & np.isfinite(rm)
    if ok.sum() < 200:
        return np.nan, np.nan, np.nan
    b, a = np.polyfit(rm[ok], ri[ok], 1)
    e = np.where(ok, ri - a - b * rm, np.nan)
    e126, e63 = e[-126:], e[-63:]
    skor = np.nan
    if np.isfinite(e126).sum() >= 100:
        s = np.nanstd(e126, ddof=1)
        skor = np.nansum(e126) / s if s > 0 else np.nan
    ivol = np.nanstd(e63, ddof=1) * 100 if np.isfinite(e63).sum() >= 50 else np.nan
    return skor, ivol, b


def main():
    O, H, L, C, V = Z.veri()
    yaz("🧪🏔 lab-z6 · 🏔'de 🥇'ye ek bilgi: arındırılmış güç + belirsizlik (16 Ara 2026)" + (" · ⚠️ SAHTE" if SAHTE else "") + (" + YAPAY ETKİ" if ETKI else ""))
    yaz(f"Veri: {C.shape[1]} hisse · {C.index[0].date()} → {C.index[-1].date()}")
    r1 = C.pct_change(fill_method=None)
    bozuk = (r1.abs() > 0.11)
    boz20 = bozuk.astype(float)[::-1].rolling(21, min_periods=1).max()[::-1].fillna(0).astype(bool)
    evren = (V.rolling(20, min_periods=15).mean().shift(1) >= Z.LIK_MIN) & (C.notna().cumsum() >= 260) & C.notna()
    temiz = evren & ~boz20
    z252 = H.rolling(252, min_periods=240).max().shift(1)
    Z1 = (C > z252) & (C.shift(1) <= z252.shift(1))
    Z1 = Z.soguma(Z1.fillna(False) & temiz, Z.SOGUMA)
    U = {k: ((C.shift(-k) / C - 1).where(temiz).mean(axis=1) * 100).to_numpy() for k in range(1, 21)}
    gg = (C / C.shift(126) - 1) * 100
    gg_rel = gg.sub(gg.where(temiz).median(axis=1), axis=0)
    X = xu100(C)
    rm_all = X.pct_change(fill_method=None).to_numpy()
    rA = r1.where(~bozuk).to_numpy()
    Cn = C.to_numpy()
    kay = []
    for i, j in np.argwhere(Z1.to_numpy()):
        if i + 20 >= len(C) or i < 252:
            continue
        gir = Cn[i, j]
        g = gg_rel.iat[i, j]
        if not (np.isfinite(gir) and np.isfinite(g)) or g < 10:
            continue
        zz = z252.iat[i, j]
        cik, kk = None, 20
        for d in range(1, 21):
            if Cn[i + d, j] < zz:
                cik, kk = Cn[i + d, j], d
                break
        if cik is None:
            cik = Cn[i + 20, j]
        x5 = (cik / gir - 1) * 100 - U[kk][i] - MAL
        x1 = (Cn[i + 5, j] / gir - 1) * 100 - U[5][i] - MAL
        skor, ivol, beta = piyasa_modeli(rA[i - 251:i + 1, j], rm_all[i - 251:i + 1])
        kay.append(dict(gun=C.index[i], sembol=C.columns[j], X5=x5, X5_gun=kk, X1=x1, gg=g, skor=skor, ivol=ivol, beta=beta))
    df = pd.DataFrame(kay).dropna(subset=["X5", "X1"])
    df["ust"] = df.gg >= df.gg.quantile(2 / 3)  # 🥇 (lab-z5 H1 tanımı)
    if ETKI:
        df.loc[df.skor >= df.skor.quantile(2 / 3), "X5"] += 3.0
    gs = sorted(df.gun.unique())
    p = np.array_split(gs, 3)
    df["dn"] = df.gun.map({g: k for k, a in enumerate(p) for g in a})
    yaz(f"💪 🏔 sinyal: {len(df)} · {df.gun.nunique()} gün · {df.gun.min().date()} → {df.gun.max().date()}")
    yaz(f"Hepsi: X5 işlem başına {v(df.X5.mean())} puan · kazanan %{(df.X5 > 0).mean() * 100:.0f} · 🥇 {v(df[df.ust].X5.mean())} / diğer {v(df[~df.ust].X5.mean())}")
    yaz(f"Piyasa modeli hesaplanan: skor {df.skor.notna().sum()} · IVOL {df.ivol.notna().sum()} · ort beta {v(df.beta.mean())}")
    yaz("")
    fikirler = (
        ("H1 arındırılmış güç (en üst üçte bir)", "skor"),
        ("H2 belirsizlik / hisseye özgü oynaklık (en üst üçte bir)", "ivol"),
    )
    ozet = []
    for ad, kol in fikirler:
        d = df.dropna(subset=[kol]).copy()
        a = (d[kol] >= d[kol].quantile(2 / 3)).to_numpy()
        u = d.ust.to_numpy()
        nA, nB = int(a.sum()), int((~a).sum())
        if nA < 2 or nB < 2:
            yaz(f"{ad}: yetersiz veri (A {nA} / B {nB}) → GEÇMEDİ")
            ozet.append((ad, False))
            continue
        f, t = kume_reg(d.X5, [u, a], d.gun)
        don = []
        for k in range(3):
            m = (d.dn == k).to_numpy()
            try:
                don.append(kume_reg(d.X5[m], [u[m], a[m]], d.gun[m])[0] if (a[m].any() and (~a[m]).any()) else np.nan)
            except np.linalg.LinAlgError:
                don.append(np.nan)
        rng = np.random.default_rng(16)
        pl = []
        for _ in range(300):
            ak = a.copy()
            for grp in (u, ~u):
                idx = np.where(grp)[0]
                ak[idx] = rng.permutation(a[idx])
            pl.append(kume_reg(d.X5, [u, ak], d.gun)[1])
        p95 = np.nanpercentile(pl, 95)
        sart = [f >= FARK_ESIK, t >= T_ESIK, all(np.isfinite(x) and x > 0 for x in don), t > p95, nA >= N_MIN and nB >= N_MIN]
        gec = all(sart)
        ozet.append((ad, gec))
        A, B = d[a], d[~a]
        yaz(f"{ad}")
        yaz(f"  A n {nA}: X5 {v(A.X5.mean())} (kazanan %{(A.X5 > 0).mean() * 100:.0f}, {A.X5_gun.mean():.1f} gün) | "
            f"B n {nB}: X5 {v(B.X5.mean())} (kazanan %{(B.X5 > 0).mean() * 100:.0f}, {B.X5_gun.mean():.1f} gün)")
        yaz(f"  KARAR ölçüsü — 🥇 sabitken A'nın katkısı: {v(f)} (t {v(t, 1)}) · dönemler " + " / ".join(v(x) for x in don)
            + f" · plasebo %95 {v(p95, 2)}")
        yaz("  şartlar (katkı ≥ +1 · t ≥ 2,8 · 3 dönem + · plasebo · n ≥ 100): " + " ".join("✅" if s else "❌" for s in sart)
            + (" → ✅ GEÇTİ (öneri; 🏔 kuralı 30 canlı sinyalden önce değişmez)" if gec else " → GEÇMEDİ"))
        # bilgi
        f0, t0 = kume_reg(d.X5, [a], d.gun)
        yaz(f"  bilgi: 🥇 kontrolsüz A − B {v(f0)} (t {v(t0, 1)})")
        for adg, mg in (("🥇 içinde", u), ("🥇 dışında", ~u)):
            aa, bb = d.X5[mg & a], d.X5[mg & ~a]
            yaz(f"  bilgi: {adg}: A n {len(aa)} {v(aa.mean())} | B n {len(bb)} {v(bb.mean())}")
        rho = d[kol].rank().corr(d.gg.rank())
        yaz(f"  bilgi: ham güçle sıra korelasyonu {v(rho)} · A içinde 🥇 payı %{u[a].mean() * 100:.0f}")
        f1, t1 = kume_reg(d.X1, [u, a], d.gun)
        yaz(f"  bilgi X1 (5 gün): 🥇 sabitken katkı {v(f1)} (t {v(t1, 1)})")
        if kol == "skor":
            ust_s, ust_g = a, u
            yaz(f"  bilgi (baş başa): yalnız arındırılmış üst üçte bir n {int((ust_s & ~ust_g).sum())} {v(d.X5[ust_s & ~ust_g].mean())} · "
                f"yalnız 🥇 n {int((ust_g & ~ust_s).sum())} {v(d.X5[ust_g & ~ust_s].mean())} · ikisi de n {int((ust_s & ust_g).sum())} "
                f"{v(d.X5[ust_s & ust_g].mean())} · hiçbiri n {int((~ust_s & ~ust_g).sum())} {v(d.X5[~ust_s & ~ust_g].mean())}")
        yaz("")
    yaz("⚠️ H2 notu: lab-z4'te (10 Ara) oynaklıkla ilişkili belirtiler (son ayda sert gün, sinyal günü ≥ +%6) daha iyi çıkmıştı; H2 tamamen kör değildir.")
    yaz("ÖZET: " + " · ".join(f"{ad.split(' ')[0]} {'GEÇTİ' if g else 'geçmedi'}" for ad, g in ozet))
    if not SAHTE:
        os.makedirs(RAPOR, exist_ok=True)
        open(f"{RAPOR}/lab_zirve6_ozet.txt", "w", encoding="utf-8").write("\n".join(SAT) + "\n")


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001  (teknik: çökse de satırlar + hata dosyaya yazılsın)
        import traceback
        yaz("⚠️ HATA:\n" + traceback.format_exc())
        if not SAHTE:
            os.makedirs(RAPOR, exist_ok=True)
            open(f"{RAPOR}/lab_zirve6_ozet.txt", "w", encoding="utf-8").write("\n".join(SAT) + "\n")
        raise
