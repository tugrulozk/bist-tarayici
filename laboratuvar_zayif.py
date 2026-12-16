# -*- coding: utf-8 -*-
"""
🧪⚠️ lab-g1 (16 Aralık 2026) — "ZAYIFI TUTMA": güçlüyken alınmış hisse en zayıf beşte bire düşünce satmalı mı? Canlı botlara DOKUNMAZ.
━━━ ÖNCEDEN KAYITLI KURALLAR (16 Ara 2026 ~14:30, veri İNMEDEN ve sonuç GÖRÜLMEDEN yazıldı; geçerli saat = commit saati) ━━━
Kullanıcı 14:16 "olur" (fikir havuzu #7). Dayanak: momentum literatürü (Jegadeesh-Titman 1993: kaybedenler kaybetmeye devam
          eder); lablarımızda "zayıftan uzak durmak" (zayıf hisse sinyalleri kötü). Karşı görüş: BIST'te kısa vadeli geri dönüş
          (düşeni toparlanma) olabilir; bu yüzden test.
Veri    : laboratuvar_zirve.Z.veri() (Yahoo günlük auto_adjust, 2018 →). Evren: önceki 20 gün ort. işlem ≥ 10 mn TL, ≥ 260 gün
          geçmiş. Bozuk gün (|günlük getiri| > %11) d..d+20 içinde olan olay atılır.
Güç     : gg_rel = 6 ay (126 gün) getirisi − aynı gün evren medyanı (lab 💪 tanımı; 💪 = ≥ +10).
OLAY    : d günü hisse evrenin en zayıf beşte birine GİRER (gg_rel ≤ o günün evren %20'liği, dün değildi) VE son 63 iş günü
          içinde en az bir gün 💪 (gg_rel ≥ +10) olmuştu (= "güçlüyken alınmış, sonra zayıflamış" elde tutulan hisse).
          Aynı hissede olaydan sonra 20 iş günü yeni olay yok.
Ölçü    : TUTMAYA DEVAM ederse kaçırılan/kurtarılan = C[d+20]/C[d] − 1 − aynı dönemde evren ortalama getirisi (puan).
          Satış maliyeti yok sayılır (satış zaten bir gün yapılacak). EKSİ çıkarsa "sat" doğru.
KARAR ("zayıfa düşeni sat" kuralı önerilir; hepsi gerekli):
  1) ortalama ≤ −1,0 puan
  2) t ≤ −2,8 (gün bazında kümelenmiş; bu hafta 12 test → eşik en az 2,8)
  3) üç dönemde (zaman üçte birleri) de ortalama < 0
  4) plasebo: aynı günlerde aynı sayıda RASTGELE evren hissesi (300 kez); gerçek ortalama plasebo ortalamalarının %5'inden düşük
  5) n ≥ 100 olay
Geçerse: yalnız ÖNERİ — portföy panosuna "⚠️ zayıfa düştü" uyarı satırı (görünüm), kural kullanıcıyla. Geçmezse ELENİR
          (eşik/pencere değiştirilip yeniden denenmez).
Bilgi (karar vermez): 5 ve 10 günlük sonuç; 💪 şartı olmadan tüm girişler; kazanan (toparlanan) oranı; yıllara göre.
Deneme  : SAHTE=1 rastgele yürüyüş (≈ 0) · ETKI=1 sahte veride olaylara −3 puan (kod bulmalı).
Çıktı   : raporlar/lab_zayif_ozet.txt
"""
import os

import numpy as np
import pandas as pd

import laboratuvar_zirve as Z

RAPOR = "raporlar"
T_ESIK, FARK_ESIK, N_MIN = 2.8, 1.0, 100
SAHTE = os.environ.get("SAHTE") == "1"
ETKI = os.environ.get("ETKI") == "1"
SAT = []


def yaz(s=""):
    print(s, flush=True)
    SAT.append(str(s))


def v(x, b=2):
    return "—" if x is None or not np.isfinite(x) else f"{x:+.{b}f}".replace(".", ",")


def kume_ort(y, gun):
    """Ortalama ve gün bazında kümelenmiş t."""
    y = np.asarray(y, float)
    m = y.mean()
    kod = pd.factorize(np.asarray(gun))[0]
    s = np.bincount(kod, weights=y - m)
    G, n = len(s), len(y)
    se = np.sqrt((s ** 2).sum() * G / (G - 1)) / n
    return m, m / se


def main():
    O, H, L, C, V = Z.veri()
    yaz("🧪⚠️ lab-g1 · zayıfı tutma: güçlüyken alınan hisse en zayıf beşte bire düşünce (16 Ara 2026)" + (" · ⚠️ SAHTE" if SAHTE else "") + (" + YAPAY ETKİ" if ETKI else ""))
    yaz(f"Veri: {C.shape[1]} hisse · {C.index[0].date()} → {C.index[-1].date()}")
    r1 = C.pct_change(fill_method=None)
    bozuk = (r1.abs() > 0.11)
    boz20 = bozuk.astype(float)[::-1].rolling(21, min_periods=1).max()[::-1].fillna(0).astype(bool)
    evren = (V.rolling(20, min_periods=15).mean().shift(1) >= Z.LIK_MIN) & (C.notna().cumsum() >= 260) & C.notna()
    temiz = evren & ~boz20
    gg = (C / C.shift(126) - 1) * 100
    gg_rel = gg.sub(gg.where(evren).median(axis=1), axis=0)
    q20 = gg_rel.where(evren).quantile(0.2, axis=1)
    alt = gg_rel.le(q20, axis=0) & evren
    giris = alt & ~alt.shift(1, fill_value=False)
    guclu63 = (gg_rel >= 10).astype(float).rolling(63, min_periods=1).max().shift(1).fillna(0).astype(bool)
    U = {k: ((C.shift(-k) / C - 1).where(temiz).mean(axis=1) * 100) for k in (5, 10, 20)}
    F = {k: ((C.shift(-k) / C - 1) * 100).sub(U[k], axis=0) for k in (5, 10, 20)}
    olay_tum = Z.soguma((giris & temiz).fillna(False), Z.SOGUMA)
    olay = Z.soguma((giris & guclu63 & temiz).fillna(False), Z.SOGUMA)
    son = len(C) - 21

    def topla(M):
        kay = []
        for i, j in np.argwhere(M.to_numpy()):
            if i < 252 or i > son:
                continue
            f20 = F[20].iat[i, j]
            if not np.isfinite(f20):
                continue
            kay.append(dict(gun=C.index[i], i=i, sembol=C.columns[j], F20=f20, F5=F[5].iat[i, j], F10=F[10].iat[i, j]))
        return pd.DataFrame(kay)

    df = topla(olay)
    if ETKI:
        df["F20"] -= 3.0
    gs = sorted(df.gun.unique())
    p = np.array_split(gs, 3)
    df["dn"] = df.gun.map({g: k for k, a in enumerate(p) for g in a})
    yaz(f"Olay (güçlüyken alınmış → en zayıf beşte bire düştü): {len(df)} · {df.gun.nunique()} gün · {df.gun.min().date()} → {df.gun.max().date()}")
    m, t = kume_ort(df.F20, df.gun)
    don = [df.F20[df.dn == k].mean() for k in range(3)]
    # plasebo: aynı günlerde aynı sayıda rastgele temiz hisse
    T = temiz.to_numpy()
    F20n = F[20].to_numpy()
    say = df.groupby("i").size()
    havuz = {i: np.where(T[i] & np.isfinite(F20n[i]))[0] for i in say.index}
    rng = np.random.default_rng(7)
    pl = []
    for _ in range(300):
        top, n = 0.0, 0
        for i, k in say.items():
            h = havuz[i]
            if len(h) == 0:
                continue
            s = rng.choice(h, size=min(k, len(h)), replace=False)
            top += F20n[i, s].sum()
            n += len(s)
        pl.append(top / n if n else np.nan)
    p05 = np.nanpercentile(pl, 5)
    sart = [m <= -FARK_ESIK, t <= -T_ESIK, all(np.isfinite(x) and x < 0 for x in don), m < p05, len(df) >= N_MIN]
    gec = all(sart)
    yaz("")
    yaz("KARAR · 20 gün tutmaya devam etseydin (piyasaya göre, puan):")
    yaz(f"  ortalama {v(m)} (t {v(t, 1)}) · toparlanan (artıda) %{(df.F20 > 0).mean() * 100:.0f} · dönemler " + " / ".join(v(x) for x in don)
        + f" · plasebo %5 {v(p05)}")
    yaz("  şartlar (ort ≤ −1 · t ≤ −2,8 · 3 dönem − · plasebo · n ≥ 100): " + " ".join("✅" if s else "❌" for s in sart)
        + (" → ✅ GEÇTİ: zayıfa düşeni satmak doğru (öneri: panoya uyarı satırı)" if gec else " → GEÇMEDİ (elenir)"))
    yaz("")
    yaz("Bilgi (karar vermez):")
    for k in (5, 10):
        mk, tk = kume_ort(df[f"F{k}"].dropna(), df.gun[df[f"F{k}"].notna()])
        yaz(f"  {k} gün: {v(mk)} (t {v(tk, 1)})")
    dt = topla(olay_tum)
    mt, tt = kume_ort(dt.F20, dt.gun)
    yaz(f"  💪 şartı olmadan tüm 'en zayıf beşte bire giriş': n {len(dt)} · 20 gün {v(mt)} (t {v(tt, 1)})")
    for y, g in df.groupby(df.gun.dt.year):
        yaz(f"  {y}: n {len(g)} · 20 gün {v(g.F20.mean())}")
    if not SAHTE:
        os.makedirs(RAPOR, exist_ok=True)
        open(f"{RAPOR}/lab_zayif_ozet.txt", "w", encoding="utf-8").write("\n".join(SAT) + "\n")


if __name__ == "__main__":
    try:
        main()
    except Exception:  # noqa: BLE001  (teknik: çökse de satırlar + hata dosyaya yazılsın)
        import traceback
        yaz("⚠️ HATA:\n" + traceback.format_exc())
        if not SAHTE:
            os.makedirs(RAPOR, exist_ok=True)
            open(f"{RAPOR}/lab_zayif_ozet.txt", "w", encoding="utf-8").write("\n".join(SAT) + "\n")
        raise
