# -*- coding: utf-8 -*-
"""
🧪🛡 ATR 1,5× ölçümü (lab-a2, 7 Aralık 2026; lab-a1 kopyası). AMAÇ ÖLÇÜM: kullanıcı 7 Ara 12:40'ta zarar toleransı için
1,5×ATR seçti (lab-a1'de denenmemişti). Kural değişikliği DEĞİL; 1,5×'in getiri ve düşüşe maliyeti A, B, B2, B3 ile aynı simülasyonda
ölçülür. Eklenen: C1 sabit 1,5×ATR (mesajdaki stop), C2 hareketli 1,5×ATR (panodaki stop: tepe − 1,5×ATR). Aşağıdaki lab-a1 metni olduğu gibi.

(lab-a1 özgün başlığı) ATR stop laboratuvarı (lab-a1, 4 Aralık 2026) — canlı botlara DOKUNMAZ.

━━━ ÖNCEDEN KAYITLI KURALLAR (4 Ara 2026 akşam yazıldı, kullanıcı 17:54'te onayladı; sonuç görüldükten sonra DEĞİŞTİRİLMEZ) ━━━
Fikir   : kullanıcının önerisi — stop, hissenin kendi günlük hareketine (ATR) göre konsun. lab-s2'de (30 Kas) 💪🌊 portföyünde
          ATR2 düşüşü −%65'ten −%47'ye indirmişti ama 13 kural arasından seçilmişti (şans olabilir). Literatür: Wilder (1978) ATR;
          LeBeau "Chandelier" iz süren çıkış (en yüksek − 3×ATR).
Sinyaller: destek laboratuvarı sinyalleri (raporlar/lab_destek_sinyaller.csv.gz), yalnız 💪 güçlü (6 ay göreli güç ≥ +10) VE
          🌊 NW alt bandı ana destekte.
Ortak   : lab-s2 simülatörü: giriş sinyal günü KAPANIŞI, öncelik 6 ay göreli güç, en çok 10 hisse, eşit TL, maliyet %0,15 tek yön,
          tavanda kilitli alınamaz / tabanda kilitli satılamaz, nakit faizsiz. ATR = 14 günlük ortalama gerçek aralık.
Çıkış kuralları (yalnız bu dördü):
  A   %8 iz stop      : kapanış, alıştan beri en yüksek kapanışın %8 altına inerse kapanışta çık; en çok 60 gün (kıyas).
  B   sabit 2×ATR     : stop = alış − 2×ATR (alış günü), hiç değişmez; gün içi değerse stoptan, boşlukla altında açılırsa
                        açılıştan; en geç 20. gün kapanışta.
  B2  sabit 3×ATR     : aynı, 3 kat.
  B3  hareketli 3×ATR : ilk stop = alış − 3×ATR; her gün kapanıştan sonra stop = max(eski stop, en yüksek kapanış − 3×o günün ATR'si)
                        (yalnız yukarı gider); gün içi değerse stoptan, boşlukla altında açılırsa açılıştan; en çok 60 gün.
Dönemler: geliştirme = sinyal başı → 2025-11-30, iki eşit yarı (Y1, Y2) · KİLİTLİ = 2025-12-01 → sonu (EN SONDA okunur).
          Her dönem ayrı, boş portföyle başlar. "Tüm dönem" = baştan sona tek portföy.
Geçme (bir ATR kuralı için dördü birden):
  Ö1 üç dönemin (Y1, Y2, kilitli) en az ikisinde en büyük düşüşü A'dan küçük
  Ö2 tüm dönemde toplam getirisi A'nın en çok 5 puan gerisinde (getiri_X ≥ getiri_A − 5)
  Ö3 aynı kural, aynı günlerde aynı sayıda RASTGELE güçlü likit hisseyle 20 kez: gerçek sinyallerin tüm dönem getirisi
     bu 20 koşunun en az 18'inden yüksek (üç ATR şekli birden denendiği için 16 yerine 18)
  Ö4 kilitli dönem en sonda okunur (Ö1'e üçüncü dönem olarak girer)
Karar   : birden çok geçerse tüm dönemde en büyük düşüşü en küçük olan aday olur. Hiçbiri geçmezse ATR stop fikri ELENİR;
          kat (1,5 / 2,5 / 4 …) değiştirilip yeniden denenmez.
Ön kontrol: A'nın tüm dönem sonucu lab-s2'deki 💪🌊 K=10 IZ8 satırına yakın olmalı (+%66 / −%65; küçük veri farkı olabilir).
Uyarı   : lab-s2 son 12 ayı da görmüştü → kilitli dönem bu fikir için tam "görülmemiş" değil; asıl sınav Ö3 ve sonra canlı takip.
          Bugünkü hisse listesi (borsadan çıkanlar yok) → biraz iyimser.
Çıktı: raporlar/lab_atr15_ozet.txt (+ Telegram'a kısa "bitti").
"""
import datetime as dt
import os
import time

import numpy as np
import pandas as pd

import laboratuvar_sistem as LS

RAPOR = "raporlar"
K = 10
KURALLAR = {
    "A":  dict(ad="%8 iz stop (kıyas)", gun=60, iz=0.08),
    "B":  dict(ad="sabit 2×ATR", gun=20, atr=2.0),
    "B2": dict(ad="sabit 3×ATR", gun=20, atr=3.0),
    "B3": dict(ad="hareketli 3×ATR", gun=60, atr=3.0, atr_iz=True),
    "C1": dict(ad="sabit 1,5×ATR", gun=20, atr=1.5),
    "C2": dict(ad="hareketli 1,5×ATR", gun=60, atr=1.5, atr_iz=True),
}
ATR_ADAYLAR = ("B", "B2", "B3", "C1", "C2")
RASTGELE_N = 20
RASTGELE_GEC = 18
GETIRI_TOLERANS = 5.0
KILIT_BAS = pd.Timestamp("2025-12-01")
GELISTIRME_BIT = pd.Timestamp("2025-11-30")
SATIRLAR = []


def yaz(s=""):
    print(s, flush=True)
    SATIRLAR.append(str(s))


def yz(x, b=1):
    return "—" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:+.{b}f}".replace(".", ",")


# ------------------------------------------------------------------ simülasyon (LS.simule'nin kopyası + hareketli ATR stop)
def simule(adaylar, O, H, L, C, ATR, kural, bas, bit):
    gunler = C.index[(C.index >= bas) & (C.index <= bit)]
    aday_gun = {g: grp.sort_values("oncelik", ascending=False)["sembol"].tolist() for g, grp in adaylar.groupby("gun")}
    Cn, On, Hn, Ln, An = C.to_numpy(), O.to_numpy(), H.to_numpy(), L.to_numpy(), ATR.to_numpy()
    ci = {s: i for i, s in enumerate(C.columns)}
    gi = {g: i for i, g in enumerate(C.index)}
    nakit, poz, islem, deger = 1.0, {}, [], []
    sayac = {"tavan_atla": 0, "taban_bekle": 0}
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
                if cikis is None and p.get("iz") is not None:
                    p["tepe"] = max(p["tepe"], c)
                    if c < p["tepe"] * (1 - p["iz"]):
                        cikis, neden = c, "iz"
                if cikis is None and p["gun"] >= kural["gun"]:
                    cikis, neden = c, "sure"
                if cikis is not None and kilit:
                    p["bekle"], cikis = neden, None
                    sayac["taban_bekle"] += 1
                if cikis is None and kural.get("atr_iz") and p.get("stop") is not None and not p.get("bekle"):   # B3: stop yalnız yukarı
                    p["tepe"] = max(p["tepe"], c)
                    a = An[t, j]
                    if not np.isnan(a):
                        p["stop"] = max(p["stop"], p["tepe"] - kural["atr"] * a)
            if cikis is not None:
                nakit += p["adet"] * cikis * (1 - LS.MALIYET)
                islem.append(dict(sembol=s, giris_gun=p["giris_gun"], cikis_gun=g,
                                  getiri=(cikis * (1 - LS.MALIYET)) / (p["giris"] * (1 + LS.MALIYET)) - 1, gun=p["gun"], neden=neden))
                del poz[s]
            else:
                p["son"] = c
        toplam = nakit + sum(p["adet"] * p["son"] for p in poz.values())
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
            tutar = min(toplam / K, nakit)
            if tutar <= toplam * 0.02:
                break
            nakit -= tutar
            p = dict(giris=c, giris_gun=g, adet=tutar / (c * (1 + LS.MALIYET)), son=c, gun=0, tepe=c)
            if "atr" in kural and not np.isnan(An[t, j]):
                p["stop"] = c - kural["atr"] * An[t, j]
            if "iz" in kural:
                p["iz"] = kural["iz"]
            poz[s] = p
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
        m["stop_n"] = int((isl["neden"].isin(["stop", "iz"])).sum())
        m["ort_kaz"] = isl.loc[isl["getiri"] > 0, "getiri"].mean() * 100 if (isl["getiri"] > 0).any() else np.nan
        m["ort_kay"] = isl.loc[isl["getiri"] <= 0, "getiri"].mean() * 100 if (isl["getiri"] <= 0).any() else np.nan
    else:
        m.update(kazan=np.nan, ort_gun=np.nan, stop_n=0, ort_kaz=np.nan, ort_kay=np.nan)
    m["ort_hisse"] = seri["n"].mean()
    return m


def satir(kod, m):
    if m is None:
        return f"    {kod:<3} {KURALLAR[kod]['ad']:<20}: veri az"
    return (f"    {kod:<3} {KURALLAR[kod]['ad']:<20}: toplam %{yz(m['top'])} · en büyük düşüş %{yz(m['dd'])} · Sharpe {yz(m['sharpe'], 2)}"
            f" · işlem {m['isl']} · kazanan %{yz(m['kazan'], 0).lstrip('+')} (ort {yz(m['ort_kaz'])} / {yz(m['ort_kay'])})"
            f" · ort {yz(m['ort_gun'], 0).lstrip('+')} gün · stopla çıkış {m['stop_n']} · ort. hisse {yz(m['ort_hisse']).lstrip('+')}")


def donem_calistir(aday, O, H, L, C, ATR, bas, bit):
    a = aday[(aday["gun"] >= bas) & (aday["gun"] <= bit)]
    return {kod: ozet(*simule(a, O, H, L, C, ATR, kural, bas, bit)) for kod, kural in KURALLAR.items()}, len(a)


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

    bas = max(s["gun"].min(), C.index[0])
    bit = C.index[-1]
    orta = bas + (GELISTIRME_BIT - bas) / 2
    yaz(f"ATR stop laboratuvarı (lab-a1) — {dt.date.today()} · {C.shape[1]} hisse · veri {time.time() - t0:.0f} sn")
    yaz(f"Sinyal: 💪 güçlü + 🌊 NW destek · {len(s)} sinyal, {s['gun'].nunique()} gün · {bas:%Y-%m-%d} → {bit:%Y-%m-%d}")
    yaz("Ortak: en çok 10 hisse, eşit TL, giriş sinyal günü kapanışı, maliyet %0,15 tek yön, tavan/taban kilidi, nakit faizsiz")
    yaz("A %8 iz stop (60 gün) · B sabit 2×ATR (20 gün) · B2 sabit 3×ATR (20 gün) · B3 hareketli 3×ATR, yalnız yukarı (60 gün)")

    donemler = {"Y1": (bas, orta), "Y2": (orta + pd.Timedelta(days=1), GELISTIRME_BIT), "KL": (KILIT_BAS, bit)}
    sonuc = {}

    yaz("")
    yaz(f"━━━ GELİŞTİRME 1. yarı {donemler['Y1'][0]:%Y-%m-%d} → {donemler['Y1'][1]:%Y-%m-%d} ━━━")
    sonuc["Y1"], n = donem_calistir(aday, O, H, L, C, ATR, *donemler["Y1"])
    yaz(f"  sinyal {n}")
    for kod in KURALLAR:
        yaz(satir(kod, sonuc["Y1"][kod]))

    yaz("")
    yaz(f"━━━ GELİŞTİRME 2. yarı {donemler['Y2'][0]:%Y-%m-%d} → {donemler['Y2'][1]:%Y-%m-%d} ━━━")
    sonuc["Y2"], n = donem_calistir(aday, O, H, L, C, ATR, *donemler["Y2"])
    yaz(f"  sinyal {n}")
    for kod in KURALLAR:
        yaz(satir(kod, sonuc["Y2"][kod]))

    yaz("")
    yaz(f"━━━ TÜM DÖNEM {bas:%Y-%m-%d} → {bit:%Y-%m-%d} (tek portföy) + 🎲 rastgele güçlü hisse ({RASTGELE_N} kez) ━━━")
    tum = {}
    rast = {}
    for kod, kural in KURALLAR.items():
        seri, isl = simule(aday, O, H, L, C, ATR, kural, bas, bit)
        tum[kod] = ozet(seri, isl)
        gercek = tum[kod]["top"] if tum[kod] else np.nan
        pl = []
        for i in range(RASTGELE_N):
            pa = LS.plasebo_adaylar(s, C, gg_mat, lik, True, 1000 + i)
            m = LS.olc(simule(pa, O, H, L, C, ATR, kural, bas, bit)[0])
            if m is not None:
                pl.append(m["top"])
        pl = np.array(pl)
        rast[kod] = (int((pl < gercek).sum()), len(pl), np.median(pl) if len(pl) else np.nan)
        yaz(satir(kod, tum[kod]))
        yaz(f"        🎲 rastgele medyan %{yz(rast[kod][2])} · gerçek, {rast[kod][1]} rastgele koşudan {rast[kod][0]} tanesini geçti")
    ak = tum["A"]
    if ak:
        yaz(f"  Ön kontrol: A tüm dönem %{yz(ak['top'])} / düşüş %{yz(ak['dd'])} (lab-s2 💪🌊 K=10 IZ8: +66 / −65 civarı beklenir)")

    yaz("")
    yaz(f"━━━ 🔒 KİLİTLİ DÖNEM {donemler['KL'][0]:%Y-%m-%d} → {donemler['KL'][1]:%Y-%m-%d} (en sonda okunur) ━━━")
    sonuc["KL"], n = donem_calistir(aday, O, H, L, C, ATR, *donemler["KL"])
    yaz(f"  sinyal {n}")
    for kod in KURALLAR:
        yaz(satir(kod, sonuc["KL"][kod]))

    yaz("")
    yaz("━━━ KARAR (önceden yazılan ölçütler) ━━━")
    gecenler = []
    for kod in ATR_ADAYLAR:
        dus = []
        for dn in ("Y1", "Y2", "KL"):
            mx, ma = sonuc[dn][kod], sonuc[dn]["A"]
            dus.append(bool(mx and ma and abs(mx["dd"]) < abs(ma["dd"])))
        o1 = sum(dus) >= 2
        o2 = bool(tum[kod] and ak and tum[kod]["top"] >= ak["top"] - GETIRI_TOLERANS)
        o3 = rast[kod][0] >= RASTGELE_GEC
        gecti = o1 and o2 and o3
        if gecti:
            gecenler.append(kod)
        yaz(f"  {kod} {KURALLAR[kod]['ad']}: "
            f"Ö1 düşüş A'dan küçük {sum(dus)}/3 dönem (Y1 {'✅' if dus[0] else '❌'} Y2 {'✅' if dus[1] else '❌'} kilitli {'✅' if dus[2] else '❌'}) {'✅' if o1 else '❌'} · "
            f"Ö2 getiri {yz(tum[kod]['top'] if tum[kod] else np.nan)} ≥ A−5 ({yz(ak['top'] - GETIRI_TOLERANS if ak else np.nan)}) {'✅' if o2 else '❌'} · "
            f"Ö3 rastgele {rast[kod][0]}/{rast[kod][1]} (gerekli {RASTGELE_GEC}) {'✅' if o3 else '❌'} → {'GEÇTİ' if gecti else 'GEÇMEDİ'}")
    if gecenler:
        sec = min(gecenler, key=lambda x: abs(tum[x]["dd"]))
        yaz(f"  SONUÇ: geçen {', '.join(gecenler)} · aday (tüm dönemde düşüşü en küçük): {sec} {KURALLAR[sec]['ad']} → hafta sonu kural adayı, canlı takip")
    else:
        yaz("  SONUÇ: hiçbir ATR kuralı geçmedi → ATR stop fikri ELENDİ (kat değiştirilip yeniden denenmez)")
    yaz("")
    yaz("Not: lab-s2 son 12 ayı da görmüştü; kilitli dönem bu fikir için tam görülmemiş değil. Nakit faizsiz.")
    yaz(f"Süre: {(time.time() - t0) / 60:.1f} dk")
    os.makedirs(RAPOR, exist_ok=True)
    with open(os.path.join(RAPOR, "lab_atr15_ozet.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(SATIRLAR) + "\n")
    tok, sohbet = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if tok and sohbet:
        try:
            import requests
            requests.post(f"https://api.telegram.org/bot{tok}/sendMessage",
                          data={"chat_id": sohbet, "text": "🧪🛡 ATR 1,5× ölçümü bitti. Ayrıntı: raporlar/lab_atr15_ozet.txt"}, timeout=20)
        except Exception as e:  # noqa: BLE001
            print("telegram hatası:", e)


if __name__ == "__main__":
    main()
