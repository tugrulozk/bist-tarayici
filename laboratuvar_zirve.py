# -*- coding: utf-8 -*-
"""
🧪🏔 Kırılım-2 laboratuvarı (lab-z1, 9 Aralık 2026) — canlı botlara DOKUNMAZ.

━━━ ÖNCEDEN KAYITLI KURALLAR (9 Ara 2026 20:45, veri İNMEDEN yazıldı; kullanıcı 20:34 "üçünü de deneyelim") ━━━
Neden   : mevcut kırılım botunun (düşen trend çizgisi) avantajı küçük (💪 içinde 5 günde ~+0,3 puan); lab-s1'de K1-K3
          filtreleri geçmedi. Literatürde güçlü iki fikir sınanıyor:
          · 52 haftalık zirve etkisi (George & Hwang 2004): yeni yıllık zirveye yakın/çıkan hisseler sonra da iyi gider.
          · Daralma sonrası kırılım (Crabel 1990 NR; Minervini VCP): oynaklık daraldıktan sonra kutunun kırılması.
Veri    : Yahoo günlük (auto_adjust), hisseler.txt + XU100.IS, 2018-01 → bugün. Bugünkü liste → hayatta kalma yanlılığı.
          BIST günlük limit ±%10: |günlük getiri| > %11 olan gün bedelsiz/veri hatası sayılır; ileri 20 günlük penceresinde
          böyle gün olan sinyal atılır.
Evren   : t günü önceki 20 gün ort. işlem tutarı ≥ 10 mn TL ve ≥ 260 gün geçmiş.
Sinyal  : t günü KAPANIŞINA göre (giriş = t kapanışı; canlıda ⏳ gün sonu girişi). Aynı hissede aynı türden sinyal sonrası
          20 iş günü yeni sinyal yok.
  Z1 🏔 52h zirve kırılımı : C[t] > önceki 252 günün en yükseği (H, t−252..t−1) ve C[t−1] ≤ onun (t−253..t−2) en yükseği.
  Z2 🗜 daralma sonrası    : ATR10/ATR50 (t−1'de) ≤ 0,70 ve C[t] > önceki 10 günün en yükseği (t−10..t−1),
                             C[t−1] ≤ (t−11..t−2) en yükseği.
  Z3 🏔🗜 ikisi birlikte    : aynı gün Z1 ve (t−1'de) ATR10/ATR50 ≤ 0,70.
Ölçü    : 5 günlük getiri (C[t+5]/C[t]−1), aynı gün evrenin ORTALAMA 5 günlük getirisine göre (puan).
          (20:55 düzeltme, VERİ GÖRÜLMEDEN, sahte veri denemesiyle: medyana göre ölçü rastgele seçimde bile ~+0,2 verir;
          ortalamaya göre rastgele = 0. Medyana göre sonuç bilgi olarak yazılır.)
          t-değeri gün bazında (o günün sinyallerinin ortalaması → günler üzerinden). Maliyet hariç (gidiş-dönüş ~%0,3).
GEÇME (her sinyal türü ayrı; 3 test → t eşiği 2,5; beşi birden):
  Ö1 ortalama ≥ +1,0 puan ve t ≥ 2,5 · Ö2 üç eşit zaman diliminin üçünde > 0 · Ö3 kilitli dönem (son 12 ay) > 0
  Ö4 rastgele 20 sinyal seti (her gün aynı sayıda, aynı evrenden): gerçek ortalama ≥ 18'inden yüksek · Ö5 n ≥ 100.
İkincil (bilgi, karar vermez): 10 ve 20 gün; ertesi gün açılış girişi; 💪 (6 ay göreli güç ≥ +10) içinde/dışında;
          hacim ≥ 1,5× (20 gün) olanlar; ATR stoplu (2×ATR) 10 günlük basit işlem sonucu.
Karar   : geçen tür → canlı sinyal adayı (önce canlı takip, sonra kural). Geçmeyen tür ELENİR (eşik/pencere değiştirilip
          yeniden denenmez).
Çıktı   : raporlar/lab_zirve_ozet.txt · raporlar/lab_zirve_sinyaller.csv.gz
Deneme  : SAHTE=1 rastgele yürüyüş (sonuç ~0 çıkmalı) · KARISTIR=1 ileri getiriler günler içinde karıştırılır (~0 çıkmalı).
"""
import os
import numpy as np
import pandas as pd

RAPOR = "raporlar"
BAS = "2018-01-01"
LIK_MIN = 10e6
SOGUMA = 20
ESIK_DAR = 0.70
UFUKLAR = (5, 10, 20)
SAT = []


def yaz(s=""):
    print(s, flush=True)
    SAT.append(str(s))


def v(x, b=2):
    return "—" if x is None or not np.isfinite(x) else f"{x:+.{b}f}".replace(".", ",")


# ------------------------------------------------------------------ veri
def veri():
    semboller = open("hisseler.txt", encoding="utf-8").read().split()
    if os.environ.get("SAHTE") == "1":
        rng = np.random.default_rng(11)
        g = pd.bdate_range(BAS, "2026-12-08")
        n = 250
        r = rng.normal(0, 0.025, (len(g), n))
        C = pd.DataFrame(10 * np.exp(np.cumsum(r, axis=0)), index=g, columns=[f"S{i}" for i in range(n)])
        H = C * (1 + np.abs(rng.normal(0, 0.01, C.shape)))
        L = C * (1 - np.abs(rng.normal(0, 0.01, C.shape)))
        O = C.shift(1).fillna(C)
        V = pd.DataFrame(rng.uniform(5e6, 1e8, C.shape), index=g, columns=C.columns)
        return O, H, L, C, V
    from laboratuvar_sistem import fiyat_indir, matrisle
    vv = fiyat_indir(semboller, BAS)
    O, H, L, C, V, _ = matrisle(vv)
    return O, H, L, C, V


def atr(H, L, C, n):
    onceki = C.shift(1)
    tr = np.maximum.reduce([(H - L).to_numpy(), (H - onceki).abs().to_numpy(), (L - onceki).abs().to_numpy()])
    return pd.DataFrame(tr, index=C.index, columns=C.columns).rolling(n, min_periods=int(n * 0.8)).mean()


def soguma(m, gun):
    """Aynı hissede sinyalden sonra `gun` iş günü yeni sinyal yok."""
    a = m.to_numpy().copy()
    for j in range(a.shape[1]):
        son = -10 ** 9
        for i in np.flatnonzero(a[:, j]):
            if i - son <= gun:
                a[i, j] = False
            else:
                son = i
    return pd.DataFrame(a, index=m.index, columns=m.columns)


# ------------------------------------------------------------------ sinyaller
def sinyaller(O, H, L, C, V):
    r1 = C.pct_change(fill_method=None)
    bozuk = r1.abs() > 0.11
    tut = V.rolling(20, min_periods=15).mean().shift(1)
    gecmis = C.notna().cumsum()
    evren = (tut >= LIK_MIN) & (gecmis >= 260) & C.notna()

    z252 = H.rolling(252, min_periods=240).max().shift(1)
    z10 = H.rolling(10, min_periods=10).max().shift(1)
    a10, a50 = atr(H, L, C, 10), atr(H, L, C, 50)
    dar = (a10 / a50).shift(1) <= ESIK_DAR

    Z1 = (C > z252) & (C.shift(1) <= z252.shift(1))
    Z2 = dar & (C > z10) & (C.shift(1) <= z10.shift(1))
    Z3 = Z1 & dar

    # ileri pencerede bozuk gün varsa at (evren ortalaması da yalnız temiz hisselerden)
    bozuk_ileri = bozuk.astype(float)[::-1].rolling(20, min_periods=1).max()[::-1].shift(-1).fillna(0).astype(bool)
    temiz = evren & ~bozuk_ileri & ~bozuk
    ileri = {}
    for k in UFUKLAR:
        g = C.shift(-k) / C - 1
        g = g.where(temiz)
        ileri[k] = (g.sub(g.mean(axis=1), axis=0) * 100)            # evren ORTALAMASINA göre (rastgele seçim = 0)
        if k == 5:
            ileri["med5"] = (g.sub(g.median(axis=1), axis=0) * 100)  # bilgi: medyana göre (eski lablarla kıyas)
    acilis = (C.shift(-5) / O.shift(-1) - 1).where(temiz)
    acilis = acilis.sub(acilis.mean(axis=1), axis=0) * 100

    gg = (C / C.shift(126) - 1) * 100
    hacim = V / V.rolling(20, min_periods=15).mean().shift(1)
    a14 = atr(H, L, C, 14)

    tablolar = {}
    for ad, m in (("Z1", Z1), ("Z2", Z2), ("Z3", Z3)):
        m = soguma(m.fillna(False) & temiz, SOGUMA)
        st = m.stack()
        st = st[st]
        idx = st.index
        df = pd.DataFrame({"gun": idx.get_level_values(0), "sembol": idx.get_level_values(1)})
        for k in UFUKLAR:
            df[f"g{k}"] = ileri[k].stack().reindex(idx).to_numpy()
        df["acilis5"] = acilis.stack().reindex(idx).to_numpy()
        df["med5"] = ileri["med5"].stack().reindex(idx).to_numpy()
        df["gg126_ham"] = gg.stack().reindex(idx).to_numpy()
        df["hacim_x"] = hacim.stack().reindex(idx).to_numpy()
        df["giris"] = C.stack().reindex(idx).to_numpy()
        df["atr"] = a14.stack().reindex(idx).to_numpy()
        df["tur"] = ad
        tablolar[ad] = df.dropna(subset=["g5"])
    # 💪: göreli güç = hisse 6 ay − evren medyanı 6 ay (endeks yerine; XU100 indirilmez)
    gg_med = gg.where(temiz).median(axis=1)
    for ad, df in tablolar.items():
        df["gg126"] = df.gg126_ham - gg_med.reindex(df.gun).to_numpy()
    return tablolar, ileri, temiz, (O, H, L, C, a14)


def atr_islem(df, O, H, L, C, A, gun=10, kat=2.0):
    """Basit işlem: t kapanışında gir, stop = giriş − kat×ATR (gün içi en düşük değerse stop fiyatından çık),
    en çok `gun` gün; mutlak getiri %, maliyet %0,3 düşülür."""
    sonuc = []
    ci = {c: i for i, c in enumerate(C.columns)}
    gi = {g: i for i, g in enumerate(C.index)}
    Ln, Cn = L.to_numpy(), C.to_numpy()
    for g, s, gir, a in zip(df.gun, df.sembol, df.giris, df.atr):
        i, j = gi[g], ci[s]
        if not np.isfinite(a) or i + gun >= len(C):
            sonuc.append(np.nan)
            continue
        stop = gir - kat * a
        cik = None
        for d in range(1, gun + 1):
            if Ln[i + d, j] <= stop:
                cik = stop
                break
        if cik is None:
            cik = Cn[i + gun, j]
        sonuc.append((cik / gir - 1) * 100 - 0.3)
    return np.array(sonuc)


# ------------------------------------------------------------------ ölçüm
def gun_ort(df, c):
    return df.groupby("gun")[c].mean().dropna()


def tst(s):
    s = s.dropna()
    return (s.mean(), s.mean() / (s.std(ddof=1) / np.sqrt(len(s))) if len(s) > 2 else np.nan, len(s))


def plasebo(df, ileri5, evren, n=20, tohum=7):
    rng = np.random.default_rng(tohum)
    sayim = df.groupby("gun").size()
    E = ileri5.where(evren)
    ort = []
    for _ in range(n):
        vals = []
        for g, k in sayim.items():
            satir = E.loc[g].dropna()
            if len(satir) == 0:
                continue
            sec = rng.choice(satir.to_numpy(), size=min(k, len(satir)), replace=False)
            vals.append(sec.mean())
        ort.append(np.mean(vals))
    return np.array(ort)


def degerlendir(ad, baslik, df, ileri, evren, son_gun):
    yaz(f"\n━━━ {ad} {baslik} ━━━")
    if len(df) == 0:
        yaz("  sinyal yok")
        return False
    gs = gun_ort(df, "g5")
    m, t, ng = tst(gs)
    gunler = sorted(gs.index)
    parca = np.array_split(np.array(gunler), 3)
    don = [gs.loc[list(p)].mean() for p in parca]
    kilit_bas = son_gun - pd.Timedelta(days=365)
    kilit = gs[gs.index >= kilit_bas].mean()
    pl = plasebo(df, ileri[5], evren)
    gecen_pl = int((m > pl).sum())
    o1, o2, o3, o4, o5 = (m >= 1.0 and t >= 2.5), all(d > 0 for d in don), (kilit > 0), (gecen_pl >= 18), (len(df) >= 100)
    yaz(f"  n {len(df)} sinyal · {ng} gün · {df.gun.min().date()} → {df.gun.max().date()} · yılda ~{len(df) / max(1, (df.gun.max() - df.gun.min()).days / 365):.0f}")
    yaz(f"  5 gün, tüm hisselerin ortalamasına göre: ort {v(m)} puan (t {v(t, 1)}) · artıda %{(df.g5 > 0).mean() * 100:.0f}")
    yaz(f"  Ö1 ort ≥ +1 ve t ≥ 2,5: {'✅' if o1 else '❌'} · Ö2 dönemler {' / '.join(v(d) for d in don)}: {'✅' if o2 else '❌'}"
        f" · Ö3 son 12 ay {v(kilit)}: {'✅' if o3 else '❌'}")
    yaz(f"  Ö4 rastgele 20 setin {gecen_pl}'inden iyi (rastgele ort {v(pl.mean())}): {'✅' if o4 else '❌'} · Ö5 n ≥ 100: {'✅' if o5 else '❌'}")
    gec = o1 and o2 and o3 and o4 and o5
    yaz(f"  SONUÇ: {'✅ GEÇTİ → canlı sinyal adayı' if gec else '❌ GEÇMEDİ → elenir'}")
    # ikincil
    yaz("  · bilgi: " + " · ".join(f"{k} gün {v(tst(gun_ort(df, f'g{k}'))[0])} (t {v(tst(gun_ort(df, f'g{k}'))[1], 1)})" for k in UFUKLAR[1:]))
    yaz(f"  · bilgi: ertesi gün açılışta girseydin 5 gün {v(tst(gun_ort(df, 'acilis5'))[0])} · medyana göre 5 gün {v(tst(gun_ort(df, 'med5'))[0])} (eski lablarla kıyas)")
    for etk, mm in (("💪 güçlü (≥ +10)", df.gg126 >= 10), ("güçlü değil", df.gg126 < 10), ("hacim ≥ 1,5×", df.hacim_x >= 1.5), ("hacim < 1,5×", df.hacim_x < 1.5)):
        alt = df[mm]
        if len(alt) >= 20:
            a, ta, _ = tst(gun_ort(alt, "g5"))
            yaz(f"  · bilgi: {etk}: n {len(alt)} · 5 gün {v(a)} (t {v(ta, 1)})")
    return gec


def main():
    O, H, L, C, V = veri()
    yaz("🧪🏔 lab-z1 · Kırılım-2: 52 haftalık zirve ve daralma sonrası kırılım (9 Ara 2026)")
    yaz(f"Veri: {C.shape[1]} hisse · {C.index[0].date()} → {C.index[-1].date()}" + (" · ⚠️ SAHTE VERİ" if os.environ.get("SAHTE") == "1" else ""))
    tablolar, ileri, evren, fiyat = sinyaller(O, H, L, C, V)
    if os.environ.get("KARISTIR") == "1":
        yaz("⚠️ KARIŞTIRILMIŞ: ileri getiriler her gün kendi içinde karıştırıldı (sonuç ~0 olmalı)")
        rng = np.random.default_rng(3)
        for ad, df in tablolar.items():
            for k in UFUKLAR:
                E = ileri[k].where(evren)
                df[f"g{k}"] = [(lambda a: rng.choice(a) if len(a) else np.nan)(E.loc[g].dropna().to_numpy()) for g in df.gun]
            tablolar[ad] = df.dropna(subset=["g5"])
    son = C.index[-1]
    basliklar = {"Z1": "🏔 52 haftalık zirve kırılımı", "Z2": "🗜 daralma sonrası kırılım", "Z3": "🏔🗜 ikisi birlikte"}
    sonuc = {}
    for ad in ("Z1", "Z2", "Z3"):
        sonuc[ad] = degerlendir(ad, basliklar[ad], tablolar[ad], ileri, evren, son)
        df = tablolar[ad]
        if len(df):
            isl = atr_islem(df, *fiyat)
            isl = isl[np.isfinite(isl)]
            if len(isl):
                yaz(f"  · bilgi: 2×ATR stoplu 10 günlük işlem (maliyet dahil, mutlak): ort %{v(isl.mean())} · kazanan %{(isl > 0).mean() * 100:.0f}")
    yaz("\nÖzet: " + " · ".join(f"{a} {'GEÇTİ' if g else 'geçmedi'}" for a, g in sonuc.items()))
    yaz("Kıyas (medyana göre ölçü): mevcut kırılım botu (💪, düşen trend) 5 günde ~+0,3 puan; destek ⭐ ~+0,85 puan (lab-s1).")
    if os.environ.get("SAHTE") != "1" and os.environ.get("KARISTIR") != "1":
        os.makedirs(RAPOR, exist_ok=True)
        pd.concat(tablolar.values()).to_csv(f"{RAPOR}/lab_zirve_sinyaller.csv.gz", index=False)
    ad = "lab_zirve_ozet.txt" if os.environ.get("SAHTE") != "1" else "lab_zirve_sahte.txt"
    os.makedirs(RAPOR, exist_ok=True)
    with open(f"{RAPOR}/{ad}", "w", encoding="utf-8") as f:
        f.write("\n".join(SAT) + "\n")


if __name__ == "__main__":
    main()
