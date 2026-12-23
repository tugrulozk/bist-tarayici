# -*- coding: utf-8 -*-
"""
🧪💰 lab-kk1 (23 Aralık 2026) — KISMİ KÂR ALMA testi. Canlı botlara DOKUNMAZ.
━━━ ÖNCEDEN KAYITLI KURALLAR: raporlar/lab_kk1_plan.txt (23 Ara 14:05 commit 7e26589, sonuç GÖRÜLMEDEN) ━━━
Kullanıcı 14:01: "güzel kâr gördüğümde dayanamıyorum"; 14:03 "kesinlikle yapalım"; 14:12 "şimdi çalıştıralım".
Sinyaller:
  S1 ⭐  = lab_destek_sinyaller: likit, 💪 (gg126 ≥ 10), 🌊 NW alt bant, 🚨 yok (gün getirisi − o günün sinyal medyanı > −5,
        lab-y3 yaklaşımı), ⏳ geçti (sinyal günü kapanışı ≥ destek_alt). Giriş sinyal günü kapanışı. (Veri 2025-06 → 2026-11.)
  S2 🏔  = laboratuvar_zirve Z1 (kapanış 252 günün zirvesini ilk kez geçer), 💪 (evren medyanına göre ≥ +10), likit, 20 gün soğuma.
  S3 📈  = lab-g2 ile aynı göreli zirve (fiyat 52h zirvesinde değil).
Temel çıkış: ⭐ kapanış < giriş − 2×ATR14 → o kapanışta; 🏔 kapanış < kırılan seviye; 📈 hisse/XU100 < kırılan göreli seviye;
  hepsinde en geç 20. iş günü kapanışı.
Varyantlar (ilk tetik, temel çıkıştan ÖNCEKİ bir kapanışta; temel çıkış günü tetiklenirse temel çıkış geçerli):
  H1 kapanış ≥ giriş + 2×ATR → YARISI o kapanışta satılır, kalan yarı temel kurala göre.
  H2 günlük kapanış değişimi ≥ +%9,5 → YARISI satılır, kalan yarı temel kurala göre.
  H3 kapanış ≥ giriş + 3×ATR → TAMAMI satılır.
Sonuç X (puan): her parça için (çıkış/giriş − 1) − aynı tutma süresinde evren ortalama getirisi; parçalar ağırlıklı; − %0,3 maliyet.
Karar (her varyant × sinyal türü; fark = varyant X − temel X, aynı işlem):
  ÜSTÜN   : fark > 0 · t ≥ 2,8 (gün kümeli) · 3 dönemin en az 2'sinde fark > 0
  ZARARSIZ: fark ≥ −0,25 · 3 dönemin en az 2'sinde fark ≥ −0,25
  ZARARLI : diğer.
Bilgi (karar vermez): kazanan oranı, ort. tutma, tetik oranı, en iyi %10 işlemin toplam kazanç içindeki payı.
Deneme: SAHTE=1 rastgele yürüyüş (farklar ≈ 0) · ETKI=1 sahte veride H1'in satılan yarısına +3 puan (fark ≈ +1,5 bulmalı).
Çıktı: raporlar/lab_kk1_ozet.txt
"""
import os

import numpy as np
import pandas as pd

import laboratuvar_zirve as Z

MAL = 0.3
T_ESIK = 2.8
ZARARSIZ = -0.25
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
    if G < 3:
        return m, np.nan
    return m, m / (np.sqrt((s ** 2).sum() * G / (G - 1)) / len(y))


def xu100(C):
    if SAHTE:
        return pd.Series(100 * np.exp(np.cumsum(np.random.default_rng(3).normal(0, 0.015, len(C)))), index=C.index)
    from laboratuvar_sistem import fiyat_indir
    return fiyat_indir(["XU100.IS"], Z.BAS)["XU100.IS"]["Close"].reindex(C.index).ffill()


def yildiz_sinyaller(C, A, cols):
    """⭐: lab_destek_sinyaller'den (i, j, atr, alt)."""
    if SAHTE:
        rng = np.random.default_rng(5)
        out = []
        for _ in range(1500):
            i, j = int(rng.integers(260, len(C) - 25)), int(rng.integers(0, C.shape[1]))
            out.append((i, j))
        return out
    d = pd.read_csv("raporlar/lab_destek_sinyaller.csv.gz", low_memory=False,
                    usecols=["sembol", "zaman", "gun", "gg126", "a_NW_alt_bant", "gun_get", "destek_alt"])
    d["gun"] = pd.to_datetime(d["gun"]).astype("datetime64[ns]")
    d = d.sort_values("zaman").drop_duplicates(["gun", "sembol"], keep="first")
    d["medg"] = d.groupby("gun")["gun_get"].transform("median")
    m = (d.gg126 >= 10) & (d.a_NW_alt_bant.astype(str) == "True") & ~((d.gun_get - d.medg) <= -5)
    d = d[m]
    pos = {g: k for k, g in enumerate(C.index)}
    jpos = {s: k for k, s in enumerate(cols)}
    out = []
    Cn = C.to_numpy()
    for g, s, alt in zip(d.gun, d.sembol, d.destek_alt):
        i, j = pos.get(pd.Timestamp(g)), jpos.get(s)
        if i is None or j is None or not np.isfinite(Cn[i, j]):
            continue
        if np.isfinite(alt) and Cn[i, j] < alt:  # ⏳ geçmedi
            continue
        out.append((i, j))
    return out


def islem(i, j, Cn, An, U, cikis, n=20):
    """Temel çıkış günü kk ve varyant sonuçları. cikis(d) True → temel çıkış o kapanışta."""
    gir, atr = Cn[i, j], An[i, j]
    if not (np.isfinite(gir) and np.isfinite(atr) and atr > 0):
        return None
    yol = Cn[i:i + n + 1, j]
    if not np.all(np.isfinite(yol)):
        return None
    kk = n
    for d in range(1, n + 1):
        if cikis(d):
            kk = d
            break
    def x(d):
        return (yol[d] / gir - 1) * 100 - U[d][i]
    temel = x(kk) - MAL
    def ilk(f):
        for d in range(1, kk):  # temel çıkış gününden ÖNCE
            if f(d):
                return d
        return None
    d1 = ilk(lambda d: yol[d] >= gir + 2 * atr)
    d2 = ilk(lambda d: yol[d] / yol[d - 1] - 1 >= 0.095)
    d3 = ilk(lambda d: yol[d] >= gir + 3 * atr)
    ek = 3.0 if (ETKI and SAHTE) else 0.0
    h1 = (0.5 * (x(d1) + ek) + 0.5 * x(kk) - MAL) if d1 else temel
    h2 = (0.5 * x(d2) + 0.5 * x(kk) - MAL) if d2 else temel
    h3 = (x(d3) - MAL) if d3 else temel
    return dict(kk=kk, temel=temel, H1=h1, H2=h2, H3=h3, t1=d1 is not None, t2=d2 is not None, t3=d3 is not None,
                k3=(d3 or kk))


def degerlendir(ad, df):
    gs = sorted(df.gun.unique())
    p = np.array_split(gs, 3)
    dn = df.gun.map({g: k for k, a in enumerate(p) for g in a})
    m0, t0 = kume_ort(df.temel, df.gun)
    yaz(f"\n{ad}: {len(df)} işlem · {df.gun.nunique()} gün · {df.gun.min().date()} → {df.gun.max().date()}")
    yaz(f"  TEMEL kural: X {v(m0)} puan (t {v(t0, 1)}) · kazanan %{(df.temel > 0).mean() * 100:.0f} · ort. tutma {df.kk.mean():.1f} gün"
        + f" · en iyi %10 işlemin toplam kazanç içindeki payı %{_kuyruk(df.temel):.0f}")
    sonuc = {}
    for h, aciklama in (("H1", "+2×ATR'de yarısı"), ("H2", "≥ +%9,5 günde yarısı"), ("H3", "+3×ATR'de tamamı")):
        f = df[h] - df.temel
        m, t = kume_ort(f, df.gun)
        don = [f[dn == k].mean() for k in range(3)]
        ust = m > 0 and np.isfinite(t) and t >= T_ESIK and sum(x > 0 for x in don) >= 2
        zsiz = m >= ZARARSIZ and sum(x >= ZARARSIZ for x in don) >= 2
        karar = "✅ ÜSTÜN" if ust else ("🟡 ZARARSIZ" if zsiz else "❌ ZARARLI")
        sonuc[h] = karar
        tet = df[{"H1": "t1", "H2": "t2", "H3": "t3"}[h]].mean() * 100
        yaz(f"  {h} {aciklama}: X {v(df[h].mean())} · fark {v(m)} (t {v(t, 1)}) · dönemler " + " / ".join(v(x) for x in don)
            + f" · tetiklenen %{tet:.0f} · kazanan %{(df[h] > 0).mean() * 100:.0f} → {karar}")
    return sonuc


def _kuyruk(s):
    s = np.sort(np.asarray(s, float))[::-1]
    poz = s[s > 0].sum()
    if poz <= 0:
        return np.nan
    return s[: max(1, len(s) // 10)].sum() / poz * 100


def main():
    O, H, L, C, V = Z.veri()
    X = xu100(C)
    yaz("🧪💰 lab-kk1 · kısmi kâr alma (23 Ara 2026)" + (" · ⚠️ SAHTE" if SAHTE else "") + (" + YAPAY ETKİ" if ETKI else ""))
    yaz(f"Veri: {C.shape[1]} hisse · {C.index[0].date()} → {C.index[-1].date()} · ön kayıt raporlar/lab_kk1_plan.txt")
    r1 = C.pct_change(fill_method=None)
    bozuk = r1.abs() > 0.11
    evren = (V.rolling(20, min_periods=15).mean().shift(1) >= Z.LIK_MIN) & (C.notna().cumsum() >= 260) & C.notna()
    boz_ileri = bozuk.astype(float)[::-1].rolling(20, min_periods=1).max()[::-1].shift(-1).fillna(0).astype(bool)
    temiz = evren & ~boz_ileri & ~bozuk
    gg = (C / C.shift(126) - 1) * 100
    gg_rel = gg.sub(gg.where(evren).median(axis=1), axis=0)
    U = {k: ((C.shift(-k) / C - 1).where(temiz).mean(axis=1) * 100).to_numpy() for k in range(1, 21)}
    A = Z.atr(H, L, C, 14)
    Cn, An = C.to_numpy(), A.to_numpy()
    N = len(C)

    tablolar = {}
    # S1 ⭐
    kay = []
    for i, j in yildiz_sinyaller(C, A, list(C.columns)):
        if i + 20 >= N:
            continue
        stop = Cn[i, j] - 2 * An[i, j]
        r = islem(i, j, Cn, An, U, lambda d, i=i, j=j, s=stop: Cn[i + d, j] < s)
        if r:
            kay.append(dict(gun=C.index[i], **r))
    tablolar["S1 ⭐ güçlü + NW destek (⏳ geçen)"] = pd.DataFrame(kay)
    # S2 🏔
    z252 = H.rolling(252, min_periods=240).max().shift(1)
    Z1 = (C > z252) & (C.shift(1) <= z252.shift(1))
    Z1 = Z.soguma((Z1 & temiz & (gg_rel >= 10)).fillna(False), Z.SOGUMA)
    zn = z252.to_numpy()
    kay = []
    for i, j in np.argwhere(Z1.to_numpy()):
        if i + 20 >= N or i < 252:
            continue
        sev = zn[i, j]
        r = islem(i, j, Cn, An, U, lambda d, i=i, j=j, s=sev: Cn[i + d, j] < s)
        if r:
            kay.append(dict(gun=C.index[i], **r))
    tablolar["S2 🏔 zirve kırılımı (💪)"] = pd.DataFrame(kay)
    # S3 📈
    R = C.div(X, axis=0)
    rz = R.rolling(252, min_periods=240).max().shift(1)
    G1 = (R > rz) & (R.shift(1) <= rz.shift(1)) & (C <= z252)
    G1 = Z.soguma((G1 & temiz & (gg_rel >= 10)).fillna(False), Z.SOGUMA)
    Rn, rzn = R.to_numpy(), rz.to_numpy()
    kay = []
    for i, j in np.argwhere(G1.to_numpy()):
        if i + 20 >= N or i < 252:
            continue
        sev = rzn[i, j]
        if not np.isfinite(sev):
            continue
        r = islem(i, j, Cn, An, U, lambda d, i=i, j=j, s=sev: Rn[i + d, j] < s)
        if r:
            kay.append(dict(gun=C.index[i], **r))
    tablolar["S3 📈 göreli zirve"] = pd.DataFrame(kay)

    yaz("Puan = piyasaya (evren ortalamasına) göre, maliyet dahil, işlem başına. Fark = varyant − bugünkü kural (aynı işlemler).")
    hepsi = {}
    for ad, df in tablolar.items():
        if len(df) < 30:
            yaz(f"\n{ad}: yalnız {len(df)} işlem → değerlendirilmedi")
            continue
        hepsi[ad] = degerlendir(ad, df.dropna(subset=["temel"]))
    yaz("\nÖZET (ÜSTÜN → kural adayı · ZARARSIZ → isteğe bağlı kâr alma kullanılabilir · ZARARLI → kâr alma yapılmaz):")
    for ad, s in hepsi.items():
        yaz(f"  {ad}: " + " · ".join(f"{h} {k}" for h, k in s.items()))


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
            open("raporlar/lab_kk1_ozet.txt", "w", encoding="utf-8").write("\n".join(SAT) + "\n")
