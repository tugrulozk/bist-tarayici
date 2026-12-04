# -*- coding: utf-8 -*-
"""
🧪🧺 Yoğunlaşma laboratuvarı (lab-y1, 4 Aralık 2026) — canlı botlara DOKUNMAZ.

━━━ ÖNCEDEN KAYITLI KURALLAR (4 Ara 2026 19:12'de yazıldı, kullanıcı 19:19'da onayladı; sonuç görüldükten sonra DEĞİŞTİRİLMEZ) ━━━
Fikir   : lab-r1'de (3 Ara) büyük düşüşün kaynağı YOĞUNLAŞMA çıktı: Eyl-Eki 2026'da haftalarca aynı 10 küçük hisse tutuldu,
          birlikte çöktü (BIST +%0,4 iken portföy −%6,9). lab-a1'de ATR stop düşüşü −%65'ten −%47'ye indirdi ama çözmedi.
          Literatür: Markowitz (1952) çeşitlendirme; korelasyon kümelenmesi / düşüşte korelasyonun artması (Longin & Solnik 2001).
Sinyaller: destek lab sinyalleri (raporlar/lab_destek_sinyaller.csv.gz), yalnız 💪 güçlü + 🌊 NW alt bandı.
Temel (T0): kullanıcının seçtiği sistem: en çok 10 hisse, eşit TL, giriş sinyal günü kapanışı, öncelik 6 ay göreli güç,
          sabit 2×ATR stop (alış − 2×ATR14), en geç 20. gün kapanışta çıkış, maliyet %0,15 tek yön, tavan/taban kilidi, nakit faizsiz.
          (lab-a1'deki B kuralının birebir aynısı: +%105 / −%47 civarı beklenir — ön kontrol.)
Sınır 1 (S1): günde en çok 2 YENİ hisse alınır; aynı gün çok sinyal gelirse göreli gücü en yüksek 2'si.
Sınır 2 (S2): benzer hisse alınmaz: aday, elde tutulan (o gün alınanlar dahil) herhangi bir hisseyle son 60 işlem günü
          günlük getiri korelasyonu ≥ 0,6 ise alınmaz, sıradakine geçilir. Pencere: sinyal gününden önceki 60 gün
          (t−60 … t−1); ortak gözlem 40'tan azsa korelasyon bakılmaz (alınır).
Dönemler: geliştirme = sinyal başı → 2025-11-30, iki eşit yarı (Y1, Y2) · KİLİTLİ = 2025-12-01 → sonu (EN SONDA okunur).
Geçme (bir sınır için üçü birden):
  Ö1 üç dönemin (Y1, Y2, kilitli) en az ikisinde en büyük düşüş T0'dan en az %20 daha az: |dd_X| ≤ 0,8 × |dd_T0|
  Ö2 tüm dönem toplam getiri ≥ T0'ın %70'i (T0 ≤ 0 ise ≥ T0)
  Ö3 aynı günlerde aynı sayıda RASTGELE güçlü likit hisseyle 20 koşu: her koşuda T0 ve sınır aynı rastgele listeye uygulanır;
     sınırın tüm dönem düşüşü T0'dan küçük olduğu koşu sayısı ≥ 14
Karar   : ikisi geçerse daha basit olan (S1, günde en çok 2) aday. Biri geçerse o. Hiçbiri geçmezse fikir ELENİR;
          3 hisse / 0,7 gibi ayarlar denenmez.
Uyarı   : lab-r1 ve lab-a1 son 12 ayı da görmüştü → kilitli dönem tam "görülmemiş" değil. Bugünkü hisse listesi → biraz iyimser.
Çıktı: raporlar/lab_yogunlasma_ozet.txt (+ Telegram'a kısa "bitti").
"""
import datetime as dt
import os
import time

import numpy as np
import pandas as pd

import laboratuvar_sistem as LS

RAPOR = "raporlar"
K = 10
ATR_KAT = 2.0
SURE = 20
KOR_PENCERE = 60
KOR_MIN_GOZLEM = 40
SINIRLAR = {
    "T0": dict(ad="temel (sınırsız)", gunluk=None, kor=None),
    "S1": dict(ad="günde en çok 2 yeni", gunluk=2, kor=None),
    "S2": dict(ad="benzer alınmaz (kor≥0,6)", gunluk=None, kor=0.6),
}
ADAYLAR = ("S1", "S2")
RASTGELE_N = 20
RASTGELE_GEC = 14
DD_ORAN = 0.8
GETIRI_ORAN = 0.7
KILIT_BAS = pd.Timestamp("2025-12-01")
GELISTIRME_BIT = pd.Timestamp("2025-11-30")
SATIRLAR = []


def yaz(s=""):
    print(s, flush=True)
    SATIRLAR.append(str(s))


def yz(x, b=1):
    return "—" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:+.{b}f}".replace(".", ",")


def _kor(Rn, t, j1, j2):
    a = Rn[max(0, t - KOR_PENCERE):t, j1]
    b = Rn[max(0, t - KOR_PENCERE):t, j2]
    ok = ~(np.isnan(a) | np.isnan(b))
    if ok.sum() < KOR_MIN_GOZLEM:
        return np.nan
    a, b = a[ok], b[ok]
    if a.std() == 0 or b.std() == 0:
        return np.nan
    return float(np.corrcoef(a, b)[0, 1])


# ------------------------------------------------------------------ simülasyon (lab-a1 simule'nin B kuralı + iki sınır)
def simule(adaylar, O, H, L, C, ATR, Rn, sinir, bas, bit):
    gunler = C.index[(C.index >= bas) & (C.index <= bit)]
    aday_gun = {g: grp.sort_values("oncelik", ascending=False)["sembol"].tolist() for g, grp in adaylar.groupby("gun")}
    Cn, On, Hn, Ln, An = C.to_numpy(), O.to_numpy(), H.to_numpy(), L.to_numpy(), ATR.to_numpy()
    ci = {s: i for i, s in enumerate(C.columns)}
    gi = {g: i for i, g in enumerate(C.index)}
    nakit, poz, islem, deger = 1.0, {}, [], []
    sayac = {"tavan_atla": 0, "taban_bekle": 0, "gunluk_atla": 0, "kor_atla": 0}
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
                if cikis is None and p["gun"] >= SURE:
                    cikis, neden = c, "sure"
                if cikis is not None and kilit:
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
        yeni = 0
        for s in aday_gun.get(g, []):
            if len(poz) >= K:
                break
            if s in poz or s not in ci:
                continue
            if sinir["gunluk"] is not None and yeni >= sinir["gunluk"]:
                sayac["gunluk_atla"] += 1
                break
            j = ci[s]
            c = Cn[t, j]
            if np.isnan(c) or c <= 0:
                continue
            pc, hh = (Cn[t - 1, j] if t > 0 else np.nan), Hn[t, j]
            if LS.KILIT and not np.isnan(pc) and c >= pc * (1 + LS.KILIT_ESIK) and not np.isnan(hh) and c >= hh * 0.999:
                sayac["tavan_atla"] += 1
                continue
            if sinir["kor"] is not None and poz:
                if any((k := _kor(Rn, t, j, ci[x])) == k and k >= sinir["kor"] for x in poz):   # k == k: NaN değil
                    sayac["kor_atla"] += 1
                    continue
            tutar = min(toplam / K, nakit)
            if tutar <= toplam * 0.02:
                break
            nakit -= tutar
            p = dict(giris=c, giris_gun=g, adet=tutar / (c * (1 + LS.MALIYET)), son=c, gun=0)
            if not np.isnan(An[t, j]):
                p["stop"] = c - ATR_KAT * An[t, j]
            poz[s] = p
            yeni += 1
        deger.append((g, nakit + sum(p["adet"] * p["son"] for p in poz.values()), len(poz)))
    seri = pd.DataFrame(deger, columns=["gun", "deger", "n"]).set_index("gun")
    seri.attrs.update(sayac)
    return seri, pd.DataFrame(islem)


def ozet(seri, isl):
    m = LS.olc(seri)
    if m is None:
        return None
    m["isl"] = len(isl)
    if len(isl):
        m["kazan"] = (isl["getiri"] > 0).mean() * 100
        m["ort_gun"] = isl["gun"].mean()
        m["stop_n"] = int((isl["neden"] == "stop").sum())
        m["ort_kaz"] = isl.loc[isl["getiri"] > 0, "getiri"].mean() * 100 if (isl["getiri"] > 0).any() else np.nan
        m["ort_kay"] = isl.loc[isl["getiri"] <= 0, "getiri"].mean() * 100 if (isl["getiri"] <= 0).any() else np.nan
    else:
        m.update(kazan=np.nan, ort_gun=np.nan, stop_n=0, ort_kaz=np.nan, ort_kay=np.nan)
    m["ort_hisse"] = seri["n"].mean()
    m["atla"] = seri.attrs.get("gunluk_atla", 0) + seri.attrs.get("kor_atla", 0)
    return m


def satir(kod, m):
    if m is None:
        return f"    {kod:<3} {SINIRLAR[kod]['ad']:<26}: veri az"
    return (f"    {kod:<3} {SINIRLAR[kod]['ad']:<26}: toplam %{yz(m['top'])} · en büyük düşüş %{yz(m['dd'])} · Sharpe {yz(m['sharpe'], 2)}"
            f" · işlem {m['isl']} · kazanan %{yz(m['kazan'], 0).lstrip('+')} (ort {yz(m['ort_kaz'])} / {yz(m['ort_kay'])})"
            f" · ort {yz(m['ort_gun'], 0).lstrip('+')} gün · stopla çıkış {m['stop_n']} · ort. hisse {yz(m['ort_hisse']).lstrip('+')}"
            f" · sınırla atlanan {m['atla']}")


def donem_calistir(aday, O, H, L, C, ATR, Rn, bas, bit):
    a = aday[(aday["gun"] >= bas) & (aday["gun"] <= bit)]
    return {kod: ozet(*simule(a, O, H, L, C, ATR, Rn, sn, bas, bit)) for kod, sn in SINIRLAR.items()}, len(a)


def main(veri_fonk=None):
    t0 = time.time()
    d = LS.sinyaller_oku(os.path.join(RAPOR, "lab_destek_sinyaller.csv.gz"))
    s = d[(d["grup"] == "guclu") & (d["a_NW_alt_bant"] == True)].copy()  # noqa: E712
    aday = s[["gun", "sembol", "oncelik"]]
    semboller = sorted(set(open("hisseler.txt", encoding="utf-8").read().split()) | set(d["sembol"]))
    veri = (veri_fonk or LS.fiyat_indir)(semboller + ["XU100.IS"], dt.date(2024, 1, 1))
    xu_df = veri.pop("XU100.IS", None)
    O, H, L, C, V, ATR = LS.matrisle(veri)
    XU = xu_df["Close"].reindex(C.index).ffill() if xu_df is not None else C.mean(axis=1)
    lik = (V.rolling(20, min_periods=10).mean().shift(1) >= 5e6)
    gg_mat = ((C / C.shift(126) - 1).sub((XU / XU.shift(126) - 1), axis=0) * 100).shift(1)
    R = C.pct_change()
    R = R.where(R.abs() <= 0.25)          # veri sıçramaları korelasyonu bozmasın
    Rn = R.to_numpy()

    bas = max(s["gun"].min(), C.index[0])
    bit = C.index[-1]
    orta = bas + (GELISTIRME_BIT - bas) / 2
    yaz(f"Yoğunlaşma laboratuvarı (lab-y1) — {dt.date.today()} · {C.shape[1]} hisse · veri {time.time() - t0:.0f} sn")
    yaz(f"Sinyal: 💪 güçlü + 🌊 NW destek · {len(s)} sinyal, {s['gun'].nunique()} gün · {bas:%Y-%m-%d} → {bit:%Y-%m-%d}")
    yaz("Ortak (T0): en çok 10 hisse, eşit TL, sinyal günü kapanışında giriş, sabit 2×ATR stop, en geç 20. gün, maliyet %0,15, tavan/taban kilidi")
    yaz("S1 günde en çok 2 yeni hisse (göreli gücü en yüksek 2) · S2 elde tutulanla son 60 gün korelasyonu ≥0,6 olan alınmaz")

    donemler = {"Y1": (bas, orta), "Y2": (orta + pd.Timedelta(days=1), GELISTIRME_BIT), "KL": (KILIT_BAS, bit)}
    sonuc = {}
    for dn, baslik in (("Y1", "GELİŞTİRME 1. yarı"), ("Y2", "GELİŞTİRME 2. yarı")):
        yaz("")
        yaz(f"━━━ {baslik} {donemler[dn][0]:%Y-%m-%d} → {donemler[dn][1]:%Y-%m-%d} ━━━")
        sonuc[dn], n = donem_calistir(aday, O, H, L, C, ATR, Rn, *donemler[dn])
        yaz(f"  sinyal {n}")
        for kod in SINIRLAR:
            yaz(satir(kod, sonuc[dn][kod]))

    yaz("")
    yaz(f"━━━ TÜM DÖNEM {bas:%Y-%m-%d} → {bit:%Y-%m-%d} (tek portföy) ━━━")
    tum = {kod: ozet(*simule(aday, O, H, L, C, ATR, Rn, sn, bas, bit)) for kod, sn in SINIRLAR.items()}
    for kod in SINIRLAR:
        yaz(satir(kod, tum[kod]))
    t0m = tum["T0"]
    if t0m:
        yaz(f"  Ön kontrol: T0 tüm dönem %{yz(t0m['top'])} / düşüş %{yz(t0m['dd'])} (lab-a1 B sabit 2×ATR: +105 / −47 civarı beklenir)")

    yaz("")
    yaz(f"━━━ 🎲 RASTGELE güçlü likit hisseler ({RASTGELE_N} koşu, her koşuda T0 ve sınır aynı listeye) ━━━")
    rast = {kod: 0 for kod in ADAYLAR}
    rast_dd = {kod: [] for kod in SINIRLAR}
    for i in range(RASTGELE_N):
        pa = LS.plasebo_adaylar(s, C, gg_mat, lik, True, 1000 + i)
        mm = {kod: LS.olc(simule(pa, O, H, L, C, ATR, Rn, sn, bas, bit)[0]) for kod, sn in SINIRLAR.items()}
        for kod in SINIRLAR:
            rast_dd[kod].append(mm[kod]["dd"] if mm[kod] else np.nan)
        for kod in ADAYLAR:
            if mm[kod] and mm["T0"] and abs(mm[kod]["dd"]) < abs(mm["T0"]["dd"]):
                rast[kod] += 1
    for kod in SINIRLAR:
        ek = f" · düşüşü T0'dan küçük {rast[kod]}/{RASTGELE_N} koşu" if kod in rast else ""
        yaz(f"    {kod:<3} {SINIRLAR[kod]['ad']:<26}: rastgele düşüş medyanı %{yz(np.nanmedian(rast_dd[kod]))}{ek}")

    yaz("")
    yaz(f"━━━ 🔒 KİLİTLİ DÖNEM {donemler['KL'][0]:%Y-%m-%d} → {donemler['KL'][1]:%Y-%m-%d} (en sonda okunur) ━━━")
    sonuc["KL"], n = donem_calistir(aday, O, H, L, C, ATR, Rn, *donemler["KL"])
    yaz(f"  sinyal {n}")
    for kod in SINIRLAR:
        yaz(satir(kod, sonuc["KL"][kod]))

    yaz("")
    yaz("━━━ KARAR (önceden yazılan ölçütler) ━━━")
    gecenler = []
    for kod in ADAYLAR:
        dus = []
        for dn in ("Y1", "Y2", "KL"):
            mx, mt = sonuc[dn][kod], sonuc[dn]["T0"]
            dus.append(bool(mx and mt and abs(mx["dd"]) <= DD_ORAN * abs(mt["dd"])))
        o1 = sum(dus) >= 2
        if tum[kod] and t0m:
            esik = GETIRI_ORAN * t0m["top"] if t0m["top"] > 0 else t0m["top"]
            o2 = tum[kod]["top"] >= esik
        else:
            esik, o2 = np.nan, False
        o3 = rast[kod] >= RASTGELE_GEC
        gecti = o1 and o2 and o3
        if gecti:
            gecenler.append(kod)
        yaz(f"  {kod} {SINIRLAR[kod]['ad']}: "
            f"Ö1 düşüş T0'dan ≥%20 az {sum(dus)}/3 dönem (Y1 {'✅' if dus[0] else '❌'} Y2 {'✅' if dus[1] else '❌'} kilitli {'✅' if dus[2] else '❌'}) {'✅' if o1 else '❌'} · "
            f"Ö2 getiri {yz(tum[kod]['top'] if tum[kod] else np.nan)} ≥ T0×0,7 ({yz(esik)}) {'✅' if o2 else '❌'} · "
            f"Ö3 rastgele {rast[kod]}/{RASTGELE_N} (gerekli {RASTGELE_GEC}) {'✅' if o3 else '❌'} → {'GEÇTİ' if gecti else 'GEÇMEDİ'}")
    if gecenler:
        sec = "S1" if "S1" in gecenler else gecenler[0]
        yaz(f"  SONUÇ: geçen {', '.join(gecenler)} · aday (ikisi geçerse daha basit olan S1): {sec} {SINIRLAR[sec]['ad']} → hafta sonu kural adayı, canlı takip")
    else:
        yaz("  SONUÇ: hiçbir sınır geçmedi → yoğunlaşma sınırı fikri ELENDİ (3 hisse / 0,7 gibi ayarlar denenmez)")
    yaz("")
    yaz("Not: lab-r1 ve lab-a1 son 12 ayı da görmüştü; kilitli dönem tam görülmemiş değil. Nakit faizsiz.")
    yaz(f"Süre: {(time.time() - t0) / 60:.1f} dk")
    os.makedirs(RAPOR, exist_ok=True)
    with open(os.path.join(RAPOR, "lab_yogunlasma_ozet.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(SATIRLAR) + "\n")
    tok, sohbet = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if tok and sohbet:
        try:
            import requests
            requests.post(f"https://api.telegram.org/bot{tok}/sendMessage",
                          data={"chat_id": sohbet, "text": "🧪🧺 Yoğunlaşma laboratuvarı bitti. Ayrıntı: raporlar/lab_yogunlasma_ozet.txt"}, timeout=20)
        except Exception as e:  # noqa: BLE001
            print("telegram hatası:", e)


if __name__ == "__main__":
    main()
