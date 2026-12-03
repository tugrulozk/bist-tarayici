# -*- coding: utf-8 -*-
"""
🧪⚖️ Pozisyon büyüklüğü / risk laboratuvarı (lab-r1, 2 Aralık 2026) — canlı botlara DOKUNMAZ.

━━━ ÖNCEDEN KAYITLI KURALLAR (2 Ara 2026 öğlen yazıldı, kullanıcı 14:10'da onayladı; sonuç görüldükten sonra DEĞİŞTİRİLMEZ) ━━━
Fikir   : lab-d2 yan bulgusu — destek portföyü (IZ8, K=10) kilitli 12 ayda +%5 ama en büyük düşüş −%65. Seçim değil,
          PARA YÖNETİMİ sorunu olabilir. Literatür: oynaklığa göre pozisyon (Moreira & Muir 2017; Barroso & Santa-Clara 2015),
          sabit kesirli risk + düşüş freni (Van Tharp, Turtle kuralları).
Ortak   : lab-s2 simülatörü aynen (giriş sinyal günü kapanışı, öncelik 6 ay göreli güç, en çok K=10 hisse, çıkış IZ8,
          tavan/taban kilidi, maliyet %0,15 tek yön, nakit faizsiz). Yalnız GİRİŞ TUTARI değişir:
  R0 eşit TL       : portföy değerinin 1/K'sı (bugünkü simülatör).
  R1 oynaklığa göre: tutar = portföy × %1 × fiyat / (2 × ATR14)  (2×ATR'lik ters hareket portföyün %1'i), en çok eşit payın
                     2 katı; ATR yoksa eşit pay.
  R2 düşüş freni   : portföy kendi zirvesinden −%10'a inince yeni pozisyonlar YARIM tutar, −%20'de YENİ GİRİŞ YOK;
                     −%5'in üstüne dönünce normal (arada bir önceki durum korunur; −%20'den çıkınca yarım).
                     Uygulama notu (3 Ara): "giriş yok"tayken portföy tamamen nakite dönerse kilitlenmemek için yarım tutarla
                     devam eder (aksi halde zirveye hiç dönemez, sonsuza dek giriş yapmaz).
  R3 = R1 + R2.
Ortamlar: (a) kırılım (tümü) GELİŞTİRME 2025-01-22 → 2025-11-30
          (b) destek (tümü) GELİŞTİRME 2025-06-12 → 2025-11-30
          (c) haftalık momentum (lab-u1 C kuralı, K=10, stopsuz) 2015-01 → 2025-11-30 (R1'de tutar girişte ATR'ye göre)
          (d) destek (tümü) KİLİTLİ 2025-12-01 → sonu — EN SONDA okunur, ölçüte 4. ortam olarak girer.
Geçme (hepsi):
  K1 en büyük düşüş R0'dan en az %25 az (|düşüş| ≤ 0,75 × |R0 düşüşü|), ≥ 3/4 ortamda
  K2 getiri / |en büyük düşüş| oranı R0'dan yüksek, ≥ 3/4 ortamda
  K3 toplam getiri R0'ın ≥ %70'i (R0 negatifse: R0 − 0,3×|R0|'dan iyi), ≥ 3/4 ortamda
  K4 rastgele girişlerde ((a) ve (b), 200'er kez; aynı günler aynı sayıda rastgele likit hisse) koşuların ≥ %80'inde
     en büyük düşüş R0'dan az (her iki ortamda)
Karar   : birden çok geçerse en basiti (R2 → R1 → R3). Hiçbiri geçmezse fikir ELENİR; yüzde/eşik değiştirilip yeniden denenmez.
Ön kontrol: (d)'de R0, lab-d2'nin +%5,1 / −%64,8'ini tekrar üretmeli (küçük veri farkı olabilir); en kötü 10 gün dökümü çıkar.
Bilgi   : R1 sakin hisseye pozisyon başına %10-20 ayırır, bazen 6-8 hisseyle çalışır (onaylanan haliyle bu).
Uyarı   : bugünkü hisse listesi (borsadan çıkanlar yok). Nakit faizsiz (gerçekte TL nakit faiz kazandırır → nakitte
          çok kalan R1/R2 gerçekte tablodakinden biraz iyi olur).
Çıktı: raporlar/lab_risk_ozet.txt (+ Telegram'a kısa "bitti").
"""
import datetime as dt
import os
import time

import numpy as np
import pandas as pd

import laboratuvar_sistem as LS

RAPOR = "raporlar"
K = 10
KURAL = LS.CIKISLAR["IZ8"]
YONTEMLER = ("R0", "R1", "R2", "R3")
RISK = 0.01             # R1: 2×ATR'lik hareket portföyün %1'i
ATR_KAT = 2.0
TAVAN_KAT = 2.0         # R1: en çok eşit payın 2 katı
FREN_YARIM, FREN_YOK, FREN_NORMAL = -0.10, -0.20, -0.05
RASTGELE_N = 200
A_BAS, A_BIT = pd.Timestamp("2025-01-22"), pd.Timestamp("2025-11-30")
B_BAS, B_BIT = pd.Timestamp("2025-06-12"), pd.Timestamp("2025-11-30")
C_BAS, C_BIT = pd.Timestamp("2015-01-01"), pd.Timestamp("2025-11-30")
D_BAS = pd.Timestamp("2025-12-01")
SATIRLAR = []


def yaz(s=""):
    print(s, flush=True)
    SATIRLAR.append(str(s))


def yz(x, b=1):
    return "—" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:+.{b}f}".replace(".", ",")


# ------------------------------------------------------------------ boyut ve fren
class Fren:
    """R2 düşüş freni durumu. carpan(): 1 normal, 0,5 yarım, 0 giriş yok."""

    def __init__(self, acik):
        self.acik, self.zirve, self.mod = acik, None, "normal"
        self.gun = {"normal": 0, "yarim": 0, "yok": 0}

    def guncelle(self, toplam, poz_sayisi):
        if not self.acik:
            return 1.0
        self.zirve = toplam if self.zirve is None else max(self.zirve, toplam)
        dd = toplam / self.zirve - 1
        if dd <= FREN_YOK:
            self.mod = "yok"
        elif dd <= FREN_YARIM:
            self.mod = "yarim"
        elif dd > FREN_NORMAL:
            self.mod = "normal"
        elif self.mod == "yok":
            self.mod = "yarim"
        if self.mod == "yok" and poz_sayisi == 0:     # tamamen nakit: kilitlenme yok, yarımla devam
            self.mod = "yarim"
        self.gun[self.mod] += 1
        return {"normal": 1.0, "yarim": 0.5, "yok": 0.0}[self.mod]


def hedef_tutar(yontem, toplam, c, atr, carpan, k=K):
    esit = toplam / k
    if yontem in ("R1", "R3") and atr is not None and not np.isnan(atr) and atr > 0:
        t = min(toplam * RISK * c / (ATR_KAT * atr), TAVAN_KAT * esit)
    else:
        t = esit
    return t * carpan


# ------------------------------------------------------------------ simülasyon (LS.simule'nin kopyası + boyut)
def simule(adaylar, O, H, L, C, ATR, kural, bas, bit, yontem="R0", kayit=False):
    gunler = C.index[(C.index >= bas) & (C.index <= bit)]
    aday_gun = {g: grp.sort_values("oncelik", ascending=False)["sembol"].tolist() for g, grp in adaylar.groupby("gun")}
    Cn, On, Hn, Ln, An = C.to_numpy(), O.to_numpy(), H.to_numpy(), L.to_numpy(), ATR.to_numpy()
    ci = {s: i for i, s in enumerate(C.columns)}
    gi = {g: i for i, g in enumerate(C.index)}
    nakit, poz, islem, deger, elde = 1.0, {}, [], [], []
    sayac = {"tavan_atla": 0, "taban_bekle": 0}
    fren = Fren(yontem in ("R2", "R3"))
    paylar = []
    for g in gunler:
        t = gi[g]
        for s in list(poz):
            p = poz[s]
            j = ci[s]
            c, o, h, lo = Cn[t, j], On[t, j], Hn[t, j], Ln[t, j]
            if np.isnan(c):
                continue
            onceki = p["son"]
            cikis = None
            kilit = LS.KILIT and onceki and c <= onceki * (1 - LS.KILIT_ESIK) and not np.isnan(lo) and c <= lo * 1.001
            if onceki and abs(c / onceki - 1) > 0.25:
                cikis, neden = onceki, "veri"
            elif p.get("bekle"):
                if kilit and not np.isnan(h) and h <= onceki * (1 - LS.KILIT_ESIK) * 1.002:
                    sayac["taban_bekle"] += 1
                else:
                    cikis, neden = (o if not np.isnan(o) else c), p["bekle"]
            else:
                p["gun"] += 1
                if p.get("stop") is not None:
                    if not np.isnan(o) and o <= p["stop"]:
                        cikis, neden = o, "stop"
                    elif not np.isnan(lo) and lo <= p["stop"]:
                        cikis, neden = p["stop"], "stop"
                if cikis is None and p.get("hedef") is not None and not np.isnan(h) and h >= p["hedef"]:
                    cikis, neden = (max(o, p["hedef"]) if not np.isnan(o) else p["hedef"]), "hedef"
                if cikis is None and p.get("iz") is not None:
                    p["tepe"] = max(p["tepe"], c)
                    if c < p["tepe"] * (1 - p["iz"]):
                        cikis, neden = c, "iz"
                if cikis is None and p["gun"] >= kural["gun"]:
                    cikis, neden = c, "sure"
                if cikis is not None and kilit and neden != "hedef":
                    p["bekle"], cikis = neden, None
                    sayac["taban_bekle"] += 1
            if cikis is not None:
                nakit += p["adet"] * cikis * (1 - LS.MALIYET)
                islem.append(dict(sembol=s, giris_gun=p["giris_gun"], cikis_gun=g,
                                  getiri=(cikis * (1 - LS.MALIYET)) / (p["giris"] * (1 + LS.MALIYET)) - 1, gun=p["gun"], neden=neden))
                del poz[s]
            else:
                p["son"] = c
        toplam = nakit + sum(p["adet"] * p["son"] for p in poz.values())
        carpan = fren.guncelle(toplam, len(poz))
        if carpan > 0:
            for s in aday_gun.get(g, []):
                if len(poz) >= K:
                    break
                if s in poz or s not in ci:
                    continue
                j = ci[s]
                c = Cn[t, j]
                if np.isnan(c) or c <= 0:
                    continue
                pc, hh = (Cn[t - 1, j] if t > 0 else np.nan), Hn[t, j]
                if LS.KILIT and not np.isnan(pc) and c >= pc * (1 + LS.KILIT_ESIK) and not np.isnan(hh) and c >= hh * 0.999:
                    sayac["tavan_atla"] += 1
                    continue
                if nakit <= toplam * 0.02:
                    break
                tutar = min(hedef_tutar(yontem, toplam, c, An[t, j], carpan), nakit)
                if tutar <= toplam * 0.02:
                    continue
                adet = tutar / (c * (1 + LS.MALIYET))
                nakit -= tutar
                paylar.append(tutar / toplam)
                p = dict(giris=c, giris_gun=g, adet=adet, son=c, gun=0, tepe=c)
                if "stop" in kural:
                    p["stop"] = c * (1 - kural["stop"])
                if "atr" in kural and not np.isnan(An[t, j]):
                    p["stop"] = c - kural["atr"] * An[t, j]
                if "hedef" in kural:
                    p["hedef"] = c * (1 + kural["hedef"])
                if "iz" in kural:
                    p["iz"] = kural["iz"]
                poz[s] = p
        deger.append((g, nakit + sum(p["adet"] * p["son"] for p in poz.values()), len(poz)))
        if kayit:
            elde.append(sorted(poz))
    seri = pd.DataFrame(deger, columns=["gun", "deger", "n"]).set_index("gun")
    seri.attrs.update(sayac)
    seri.attrs["fren"] = dict(fren.gun)
    seri.attrs["pay"] = float(np.mean(paylar)) if paylar else np.nan
    if kayit:
        seri["elde"] = elde
    return seri, pd.DataFrame(islem)


# ------------------------------------------------------------------ momentum (LS.momentum_portfoy'un kopyası + boyut; iz/tohum yok)
def momentum(C, O, H, L, V, XU, ATR, bas, bit, yontem="R0"):
    gunler = C.index[(C.index >= bas) & (C.index <= bit)]
    lik = V.rolling(20, min_periods=10).mean() >= LS.LIK_MIN
    gg = (C / C.shift(126) - 1).sub((XU / XU.shift(126) - 1), axis=0) * 100
    zirve = C / C.rolling(252, min_periods=120).max()
    hafta = set(pd.Series(gunler, index=gunler).groupby(gunler.to_period("W")).max().values)
    Cn, On, Hn, Lm, An = C.to_numpy(), O.to_numpy(), H.to_numpy(), L.to_numpy(), ATR.to_numpy()
    ci = {s: i for i, s in enumerate(C.columns)}
    gi = {g: i for i, g in enumerate(C.index)}
    nakit, poz, deger, alis = 1.0, {}, [], 0
    sayac = {"tavan_atla": 0, "taban_bekle": 0}
    fren = Fren(yontem in ("R2", "R3"))
    paylar = []

    def sat(s, fiyat):
        nonlocal nakit
        nakit += poz[s]["adet"] * fiyat * (1 - LS.MALIYET)
        del poz[s]

    for g in gunler:
        t = gi[g]
        for s in list(poz):
            p, j = poz[s], ci[s]
            c, o, h = Cn[t, j], On[t, j], Hn[t, j]
            if np.isnan(c):
                continue
            if p["son"] and abs(c / p["son"] - 1) > 0.25:
                sat(s, p["son"])
                continue
            if p.get("bekle"):
                if not np.isnan(h) and h <= p["son"] * (1 - LS.KILIT_ESIK) * 1.002:
                    sayac["taban_bekle"] += 1
                    p["son"] = c
                    continue
                sat(s, o if not np.isnan(o) else c)
                continue
            p["son"] = c
        toplam = nakit + sum(p["adet"] * p["son"] for p in poz.values())
        carpan = fren.guncelle(toplam, len(poz))
        if g in hafta:
            ok = lik.loc[g] & (zirve.loc[g] >= 0.85)
            sira = list(gg.loc[g][ok].dropna().sort_values(ascending=False).index)
            hedef = set(sira[:K])
            for s in list(poz):
                if s in hedef or poz[s].get("bekle"):
                    continue
                j = ci[s]
                c, pc, lo = Cn[t, j], (Cn[t - 1, j] if t > 0 else np.nan), Lm[t, j]
                if np.isnan(c):
                    poz[s]["bekle"] = True
                    continue
                kilit = LS.KILIT and not np.isnan(pc) and c <= pc * (1 - LS.KILIT_ESIK) and not np.isnan(lo) and c <= lo * 1.001
                if kilit:
                    poz[s]["bekle"] = True
                    sayac["taban_bekle"] += 1
                else:
                    sat(s, c)
            if carpan > 0:
                for s in sira:
                    if len(poz) >= K:
                        break
                    if s in poz:
                        continue
                    j = ci[s]
                    c, pc, hh = Cn[t, j], (Cn[t - 1, j] if t > 0 else np.nan), Hn[t, j]
                    if np.isnan(c) or c <= 0:
                        continue
                    if LS.KILIT and not np.isnan(pc) and c >= pc * (1 + LS.KILIT_ESIK) and not np.isnan(hh) and c >= hh * 0.999:
                        sayac["tavan_atla"] += 1
                        continue
                    if nakit <= toplam * 0.02:
                        break
                    tutar = min(hedef_tutar(yontem, toplam, c, An[t, j], carpan), nakit)
                    if tutar <= toplam * 0.02:
                        continue
                    nakit -= tutar
                    paylar.append(tutar / toplam)
                    poz[s] = dict(adet=tutar / (c * (1 + LS.MALIYET)), son=c, tepe=c)
                    alis += 1
        deger.append((g, nakit + sum(p["adet"] * p["son"] for p in poz.values()), len(poz)))
    seri = pd.DataFrame(deger, columns=["gun", "deger", "n"]).set_index("gun")
    seri.attrs.update(sayac)
    seri.attrs["fren"] = dict(fren.gun)
    seri.attrs["pay"] = float(np.mean(paylar)) if paylar else np.nan
    return seri, alis


# ------------------------------------------------------------------ ölçü ve rapor
def olc(seri):
    m = LS.olc(seri[["deger", "n"]])
    if m is None:
        return None
    m["oran"] = m["top"] / abs(m["dd"]) if m["dd"] < 0 else np.nan
    return m


def ortam_satiri(ad, sonuc):
    yaz(f"  {ad}")
    for y in YONTEMLER:
        m, seri, n_isl = sonuc[y]
        if m is None:
            yaz(f"    {y}: veri az")
            continue
        fr = seri.attrs.get("fren", {})
        top_gun = max(1, sum(fr.values()))
        ek = f" · fren: yarım %{fr.get('yarim', 0) / top_gun * 100:.0f} / giriş yok %{fr.get('yok', 0) / top_gun * 100:.0f} gün" if y in ("R2", "R3") else ""
        yaz(f"    {y}: toplam %{yz(m['top'])} · en büyük düşüş %{yz(m['dd'])} · getiri/düşüş {yz(m['oran'], 2)} · Sharpe {yz(m['sharpe'], 2)}"
            f" · ort. hisse {yz(seri['n'].mean()).lstrip('+')} · ort. giriş payı %{yz(seri.attrs.get('pay', np.nan) * 100).lstrip('+')} · işlem/alış {n_isl}{ek}")


def kosullar(sonuc):
    """Her yöntem için ortamdaki K1-K3 sonucunu döndür."""
    r0 = sonuc["R0"][0]
    cikti = {}
    for y in YONTEMLER[1:]:
        m = sonuc[y][0]
        if m is None or r0 is None:
            cikti[y] = (False, False, False)
            continue
        k1 = abs(m["dd"]) <= 0.75 * abs(r0["dd"])
        k2 = (m["oran"] if not np.isnan(m["oran"]) else -np.inf) > (r0["oran"] if not np.isnan(r0["oran"]) else -np.inf)
        k3 = m["top"] >= (0.7 * r0["top"] if r0["top"] >= 0 else r0["top"] - 0.3 * abs(r0["top"]))
        cikti[y] = (k1, k2, k3)
    return cikti


def calistir(aday, O, H, L, C, ATR, bas, bit, kayit=False):
    sonuc = {}
    for y in YONTEMLER:
        seri, isl = simule(aday, O, H, L, C, ATR, KURAL, bas, bit, y, kayit=kayit)
        sonuc[y] = (olc(seri), seri, len(isl))
    return sonuc


def rastgele_k4(s, O, H, L, C, ATR, gg_mat, lik, bas, bit, tohum0):
    """Aynı günler aynı sayıda rastgele likit hisse; her koşuda R1-R3 düşüşü R0'dan az mı."""
    s = s[(s["gun"] >= bas) & (s["gun"] <= bit)]
    say = {y: 0 for y in YONTEMLER[1:]}
    gecerli = 0
    for i in range(RASTGELE_N):
        pa = LS.plasebo_adaylar(s, C, gg_mat, lik, False, tohum0 + i)
        if pa.empty:
            continue
        dds = {}
        for y in YONTEMLER:
            seri, _ = simule(pa, O, H, L, C, ATR, KURAL, bas, bit, y)
            m = olc(seri)
            dds[y] = m["dd"] if m else np.nan
        if np.isnan(dds["R0"]):
            continue
        gecerli += 1
        for y in YONTEMLER[1:]:
            say[y] += bool(dds[y] > dds["R0"])
    return {y: (say[y] / gecerli * 100 if gecerli else 0.0) for y in say}, gecerli


def main(veri_fonk=None):
    t0 = time.time()
    k = LS.sinyaller_oku(os.path.join(RAPOR, "lab_kirilim_sinyaller.csv.gz"))
    d = LS.sinyaller_oku(os.path.join(RAPOR, "lab_destek_sinyaller.csv.gz"))
    semboller = sorted(set(open("hisseler.txt", encoding="utf-8").read().split()) | set(d["sembol"]) | set(k["sembol"]))
    veri = (veri_fonk or LS.fiyat_indir)(semboller + ["XU100.IS"], dt.date(2014, 1, 1))
    xu_df = veri.pop("XU100.IS", None)
    O, H, L, C, V, ATR = LS.matrisle(veri)
    XU = xu_df["Close"].reindex(C.index).ffill() if xu_df is not None else C.mean(axis=1)
    yaz(f"Pozisyon büyüklüğü / risk laboratuvarı (lab-r1) — {dt.date.today()} · {C.shape[1]} hisse · {C.index[0]:%Y-%m-%d} → {C.index[-1]:%Y-%m-%d} · veri {time.time() - t0:.0f} sn")
    yaz(f"Ortak: K={K}, çıkış IZ8, tavan/taban kilidi, maliyet %0,15 tek yön, nakit faizsiz")
    yaz("R0 eşit TL · R1 oynaklığa göre (portföy %1 × fiyat / 2×ATR14, en çok eşit payın 2 katı) · R2 düşüş freni (−%10 yarım, −%20 giriş yok, −%5 üstü normal) · R3 = R1+R2")

    lik = (V.rolling(20, min_periods=10).mean().shift(1) >= 5e6)
    gg_mat = ((C / C.shift(126) - 1).sub((XU / XU.shift(126) - 1), axis=0) * 100).shift(1)
    tum = {}

    yaz("")
    yaz("━━━ (a) KIRILIM (tümü) — GELİŞTİRME 2025-01-22 → 2025-11-30 ━━━")
    ka = k[(k["gun"] >= A_BAS) & (k["gun"] <= A_BIT)][["gun", "sembol", "oncelik"]]
    tum["a"] = calistir(ka, O, H, L, C, ATR, A_BAS, A_BIT)
    ortam_satiri(f"sinyal {len(ka)}", tum["a"])

    yaz("")
    yaz("━━━ (b) DESTEK (tümü) — GELİŞTİRME 2025-06-12 → 2025-11-30 ━━━")
    db = d[(d["gun"] >= B_BAS) & (d["gun"] <= B_BIT)][["gun", "sembol", "oncelik"]]
    tum["b"] = calistir(db, O, H, L, C, ATR, B_BAS, B_BIT)
    ortam_satiri(f"sinyal {len(db)}", tum["b"])

    yaz("")
    yaz("━━━ (c) HAFTALIK MOMENTUM (lab-u1 C kuralı, K=10, stopsuz) — 2015 → 2025-11-30 ━━━")
    vort = V.rolling(20, min_periods=15).mean()
    V2 = (vort.rank(axis=1, ascending=False) <= 150).astype(float) * 2 * LS.LIK_MIN
    cbas = max(C_BAS, C.index[min(260, len(C.index) - 1)])
    tum["c"] = {}
    for y in YONTEMLER:
        seri, alis = momentum(C, O, H, L, V2, XU, ATR, cbas, C_BIT, y)
        tum["c"][y] = (olc(seri), seri, alis)
    ortam_satiri(f"{cbas:%Y-%m-%d} → {C_BIT:%Y-%m-%d}", tum["c"])

    yaz("")
    yaz(f"━━━ K4) RASTGELE GİRİŞLER ({RASTGELE_N}'er kez; aynı günler, aynı sayıda rastgele likit hisse) ━━━")
    k4 = {}
    for ad, s, bas, bit, tohum in (("a", k, A_BAS, A_BIT, 5000), ("b", d, B_BAS, B_BIT, 6000)):
        oran, n = rastgele_k4(s, O, H, L, C, ATR, gg_mat, lik, bas, bit, tohum)
        k4[ad] = oran
        yaz(f"  ({ad}) {n} geçerli koşu · düşüşü R0'dan az olan koşu oranı: "
            + " · ".join(f"{y} %{oran[y]:.0f}" for y in YONTEMLER[1:]))

    # ━━━ KİLİTLİ ━━━
    yaz("")
    yaz("━━━ (d) DESTEK (tümü) — KİLİTLİ 2025-12-01 → sonu (geliştirmede hiç bakılmadı) ━━━")
    dd_ = d[d["gun"] >= D_BAS][["gun", "sembol", "oncelik"]]
    tum["d"] = calistir(dd_, O, H, L, C, ATR, D_BAS, C.index[-1], kayit=True)
    r0 = tum["d"]["R0"][0]
    if r0:
        tutar = abs(r0["top"] - 5.1) <= 3 and abs(r0["dd"] + 64.8) <= 3
        yaz(f"  ÖN KONTROL: R0 toplam %{yz(r0['top'])} · düşüş %{yz(r0['dd'])} (lab-d2: +5,1 / −64,8) → "
            + ("✅ tutuyor" if tutar else "⚠️ FARKLI — veri değişmiş olabilir, sonuçları temkinle oku"))
    ortam_satiri(f"sinyal {len(dd_)}", tum["d"])
    seri0 = tum["d"]["R0"][1]
    if len(seri0) > 5:
        r = seri0["deger"].pct_change()
        xr = XU.reindex(seri0.index).pct_change()
        tepe = seri0["deger"].cummax()
        dip_g = (seri0["deger"] / tepe - 1).idxmin()
        tepe_g = seri0["deger"][:dip_g].idxmax()
        yaz(f"  R0 en büyük düşüş: zirve {tepe_g:%Y-%m-%d} → dip {dip_g:%Y-%m-%d}")
        yaz("  R0 en kötü 10 gün (portföy % · BIST100 % · elde hisse sayısı · elde):")
        for g in r.nsmallest(10).index:
            i = seri0.index.get_loc(g)
            onceki = seri0["elde"].iloc[i - 1] if i > 0 else []
            yaz(f"    {g:%Y-%m-%d}: %{yz(r[g] * 100)} · BIST100 %{yz(xr[g] * 100)} · {len(onceki)} hisse · {', '.join(onceki[:10])}")

    # ━━━ KARAR ━━━
    yaz("")
    yaz("━━━ KARAR (4 ortam: a, b, c, d; ≥3/4 gerekli) ━━━")
    kos = {o: kosullar(tum[o]) for o in ("a", "b", "c", "d")}
    ok = lambda x: "✅" if x else "❌"  # noqa: E731
    gecen = []
    for y in YONTEMLER[1:]:
        k1 = sum(kos[o][y][0] for o in kos)
        k2 = sum(kos[o][y][1] for o in kos)
        k3 = sum(kos[o][y][2] for o in kos)
        k4_ok = k4["a"][y] >= 80 and k4["b"][y] >= 80
        hepsi = k1 >= 3 and k2 >= 3 and k3 >= 3 and k4_ok
        yaz(f"  {y}: K1 düşüş −%25 {k1}/4 {ok(k1 >= 3)} · K2 getiri/düşüş {k2}/4 {ok(k2 >= 3)} · K3 getiri ≥%70 {k3}/4 {ok(k3 >= 3)}"
            f" · K4 rastgele (a %{k4['a'][y]:.0f}, b %{k4['b'][y]:.0f}) {ok(k4_ok)} → {'GEÇTİ' if hepsi else 'geçmedi'}")
        yaz("       ortam ayrıntısı (K1/K2/K3): " + " · ".join(f"({o}) {''.join(ok(x) for x in kos[o][y])}" for o in kos))
        if hepsi:
            gecen.append(y)
    yaz("")
    yaz("━━━ SONUÇ ━━━")
    if gecen:
        secim = next(y for y in ("R2", "R1", "R3") if y in gecen)
        sonuc = f"GEÇEN: {', '.join(gecen)} → en basiti {secim}. Canlı kâğıt takibe aday (hafta sonu, onayla)"
    else:
        sonuc = "Hiçbiri geçmedi → fikir ELENİR; yüzde/eşik değiştirilip yeniden denenmez"
    yaz("  " + sonuc)
    yaz("")
    yaz("Uyarı: bugünkü hisse listesi; nakit faizsiz (nakitte çok kalan yöntemler gerçekte biraz daha iyi olur).")
    yaz(f"Süre: {(time.time() - t0) / 60:.1f} dk")
    os.makedirs(RAPOR, exist_ok=True)
    with open(os.path.join(RAPOR, "lab_risk_ozet.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(SATIRLAR) + "\n")
    tok, sohbet = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if tok and sohbet:
        try:
            import requests
            requests.post(f"https://api.telegram.org/bot{tok}/sendMessage",
                          data={"chat_id": sohbet, "text": f"🧪⚖️ lab-r1 bitti: {sonuc}. Ayrıntı: raporlar/lab_risk_ozet.txt"}, timeout=20)
        except Exception as e:  # noqa: BLE001
            print("telegram hatası:", e)


if __name__ == "__main__":
    main()
