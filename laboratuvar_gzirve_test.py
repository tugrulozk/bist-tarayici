# -*- coding: utf-8 -*-
"""
🧪📈 lab-g2 (20 Aralık 2026) — GÖRELİ ZİRVE KIRILIMI testi. Canlı botlara DOKUNMAZ.
━━━ ÖNCEDEN KAYITLI KURALLAR (20 Ara 2026 ~21:50, sonuç GÖRÜLMEDEN yazıldı; geçerli saat = commit saati) ━━━
Kullanıcı 21:21: düşen piyasada da "güçlü hissenin yukarı kırılımı" sinyali isteniyor; 21:30 "Tamam, yapalım".
Ön sayım (raporlar/lab_gzirve_sayim.txt) yalnız sinyal SAYISINA baktı, getiri hesaplanmadı.
Sinyal  : R = hisse kapanışı / XU100 kapanışı. Bugün R > önceki 252 günün R en yükseği (= göreli seviye), dün değildi.
          Likit (önceki 20 gün ort. ≥ 10 mn TL, ≥ 260 gün geçmiş), sinyal günü bozuk değil (|getiri| ≤ %11),
          💪 (6 ay getirisi − evren medyanı ≥ +10), 20 iş günü soğuma.
          YALNIZ fiyatı 52h zirvesinde OLMAYANLAR (kapanış ≤ önceki 252 günün en yükseği): 🏔 ile çakışanlar zaten 🏔'de.
          d..d+20 içinde bozuk gün olan atılır (lab-z5 ile aynı veri temizliği).
Giriş   : sinyal günü kapanışı.
Çıkış   : kapanışta R göreli seviyenin altına inerse o kapanışta; yoksa en geç 20. iş günü (🏔 çıkışının göreli karşılığı).
Sonuç X : (çıkış/giriş − 1) − aynı tutma süresinde evren ortalama getirisi − %0,3 maliyet (puan).
KARAR ("göreli zirve" sinyali önerilir; hepsi gerekli):
  1) ortalama X ≥ +1,0 puan
  2) t ≥ 2,8 (gün bazında kümelenmiş; 12-13 ve 16 Ara'da 13 test → eşik en az 2,8)
  3) üç dönemde (zaman üçte birleri) de ortalama X > 0
  4) plasebo: her sinyal için aynı gün RASTGELE bir 💪 likit hisse, aynı sayıda gün tutulur (300 kez);
     gerçek ortalama, plasebo ortalamalarının %95'inden büyük
  5) DÜŞEN PİYASA: XU100 sinyal günü 200 günlük ortalamasının altındayken ortalama X > 0 ve n ≥ 100
  6) n ≥ 300
Geçerse yalnız ÖNERİ: canlıya almadan önce kullanıcıyla karar (yeni mesaj türü; 🏔 kuralı DEĞİŞMEZ). Geçmezse ELENİR,
          eşik/pencere/çıkış değiştirilip yeniden denenmez.
Bilgi (karar vermez): kazanan oranı, ort. tutma; XU100 200g üstü; son 20 günde düşen/yükselen piyasa; yıllar;
          🥇 (6 ay gücü en üst üçte bir) / diğer; 5 gün sabit tutma sonucu.
Deneme  : SAHTE=1 rastgele yürüyüş (≈ 0) · ETKI=1 sahte veride sinyallere +3 puan (kod bulmalı).
Çıktı   : raporlar/lab_gzirve_ozet.txt
"""
import os

import numpy as np
import pandas as pd

import laboratuvar_zirve as Z

MAL = 0.3
T_ESIK, FARK_ESIK = 2.8, 1.0
SAHTE = os.environ.get("SAHTE") == "1"
ETKI = os.environ.get("ETKI") == "1"
SAT = []


def yaz(s=""):
    print(s, flush=True)
    SAT.append(str(s))


def v(x, b=2):
    return "—" if x is None or not np.isfinite(x) else f"{x:+.{b}f}".replace(".", ",")


def kume_ort(y, gun):
    y = np.asarray(y, float)
    m = y.mean()
    kod = pd.factorize(np.asarray(gun))[0]
    s = np.bincount(kod, weights=y - m)
    G = len(s)
    return m, m / (np.sqrt((s ** 2).sum() * G / (G - 1)) / len(y))


def xu100(C):
    if SAHTE:
        return pd.Series(100 * np.exp(np.cumsum(np.random.default_rng(3).normal(0, 0.015, len(C)))), index=C.index)
    from laboratuvar_sistem import fiyat_indir
    return fiyat_indir(["XU100.IS"], Z.BAS)["XU100.IS"]["Close"].reindex(C.index).ffill()


def main():
    O, H, L, C, V = Z.veri()
    X = xu100(C)
    yaz("🧪📈 lab-g2 · göreli zirve kırılımı (20 Ara 2026)" + (" · ⚠️ SAHTE" if SAHTE else "") + (" + YAPAY ETKİ" if ETKI else ""))
    yaz(f"Veri: {C.shape[1]} hisse · {C.index[0].date()} → {C.index[-1].date()}")
    r1 = C.pct_change(fill_method=None)
    bozuk = r1.abs() > 0.11
    boz20 = bozuk.astype(float)[::-1].rolling(21, min_periods=1).max()[::-1].fillna(0).astype(bool)
    evren = (V.rolling(20, min_periods=15).mean().shift(1) >= Z.LIK_MIN) & (C.notna().cumsum() >= 260) & C.notna()
    temiz = evren & ~boz20
    gg = (C / C.shift(126) - 1) * 100
    gg_rel = gg.sub(gg.where(evren).median(axis=1), axis=0)
    R = C.div(X, axis=0)
    rz = R.rolling(252, min_periods=240).max().shift(1)
    z252 = H.rolling(252, min_periods=240).max().shift(1)
    G1 = (R > rz) & (R.shift(1) <= rz.shift(1)) & (C <= z252)
    G1 = Z.soguma((G1 & temiz & (gg_rel >= 10)).fillna(False), Z.SOGUMA)
    U = {k: ((C.shift(-k) / C - 1).where(temiz).mean(axis=1) * 100).to_numpy() for k in range(1, 21)}
    Cn, Rn, rzn = C.to_numpy(), R.to_numpy(), rz.to_numpy()
    ort200 = (X < X.rolling(200).mean()).to_numpy()
    dus20 = (X / X.shift(20) < 1).to_numpy()
    havuz_m = (temiz & (gg_rel >= 10)).to_numpy()
    kay = []
    for i, j in np.argwhere(G1.to_numpy()):
        if i + 20 >= len(C) or i < 252:
            continue
        gir, sev = Cn[i, j], rzn[i, j]
        if not (np.isfinite(gir) and np.isfinite(sev)):
            continue
        kk = 20
        for d in range(1, 21):
            if Rn[i + d, j] < sev:
                kk = d
                break
        x = (Cn[i + kk, j] / gir - 1) * 100 - U[kk][i] - MAL
        x5 = (Cn[i + 5, j] / gir - 1) * 100 - U[5][i] - MAL
        kay.append(dict(gun=C.index[i], i=i, j=j, X=x, X5=x5, kk=kk, gg=gg_rel.iat[i, j], alt200=bool(ort200[i]), dus20=bool(dus20[i])))
    df = pd.DataFrame(kay).dropna(subset=["X"])
    if ETKI:
        df["X"] += 3.0
    gs = sorted(df.gun.unique())
    p = np.array_split(gs, 3)
    df["dn"] = df.gun.map({g: k for k, a in enumerate(p) for g in a})
    yaz(f"Sinyal (fiyat zirvesinde olmayan 💪 göreli zirve): {len(df)} · {df.gun.nunique()} gün · {df.gun.min().date()} → {df.gun.max().date()}")
    m, t = kume_ort(df.X, df.gun)
    don = [df.X[df.dn == k].mean() for k in range(3)]
    a = df[df.alt200]
    # plasebo
    rng = np.random.default_rng(20)
    havuz = {i: np.where(havuz_m[i] & np.isfinite(Cn[i]))[0] for i in df.i.unique()}
    pl = []
    for _ in range(300):
        top, n = 0.0, 0
        for i, j, kk in zip(df.i, df.j, df.kk):
            h = havuz[i]
            h = h[h != j]
            if len(h) == 0:
                continue
            q = rng.choice(h)
            if np.isfinite(Cn[i + kk, q]) and np.isfinite(Cn[i, q]):
                top += (Cn[i + kk, q] / Cn[i, q] - 1) * 100 - U[kk][i] - MAL
                n += 1
        pl.append(top / n if n else np.nan)
    p95 = np.nanpercentile(pl, 95)
    sart = [m >= FARK_ESIK, t >= T_ESIK, all(np.isfinite(x) and x > 0 for x in don), m > p95,
            len(a) >= 100 and a.X.mean() > 0, len(df) >= 300]
    gec = all(sart)
    yaz("")
    yaz(f"KARAR · işlem başına X (piyasaya göre, maliyet dahil): {v(m)} puan (t {v(t, 1)}) · kazanan %{(df.X > 0).mean() * 100:.0f} · ort. tutma {df.kk.mean():.1f} gün")
    yaz(f"  dönemler " + " / ".join(v(x) for x in don) + f" · plasebo (rastgele 💪, aynı süre) ort {v(np.nanmean(pl))} · %95 {v(p95)}")
    yaz(f"  düşen piyasa (XU100 200g altı): n {len(a)} · X {v(a.X.mean())}")
    yaz("  şartlar (ort ≥ +1 · t ≥ 2,8 · 3 dönem + · plasebo · düşen piyasada + · n ≥ 300): " + " ".join("✅" if s else "❌" for s in sart)
        + (" → ✅ GEÇTİ (öneri; canlıya almadan önce kullanıcıyla karar)" if gec else " → GEÇMEDİ (elenir)"))
    yaz("")
    yaz("Bilgi (karar vermez):")
    b = df[~df.alt200]
    yaz(f"  XU100 200g üstü: n {len(b)} · X {v(b.X.mean())}")
    for ad, mm in (("son 20 günde düşen piyasa", df.dus20), ("son 20 günde yükselen piyasa", ~df.dus20)):
        g = df[mm]
        yaz(f"  {ad}: n {len(g)} · X {v(g.X.mean())}")
    ust = df.gg >= df.gg.quantile(2 / 3)
    yaz(f"  🥇 (6 ay gücü en üst üçte bir): n {int(ust.sum())} · X {v(df.X[ust].mean())} | diğer n {int((~ust).sum())} · X {v(df.X[~ust].mean())}")
    m5, t5 = kume_ort(df.X5, df.gun)
    yaz(f"  5 gün sabit tutma: X5 {v(m5)} (t {v(t5, 1)})")
    for y, g in df.groupby(df.gun.dt.year):
        yaz(f"  {y}: n {len(g)} · X {v(g.X.mean())}")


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
            open("raporlar/lab_gzirve_ozet.txt", "w", encoding="utf-8").write("\n".join(SAT) + "\n")
