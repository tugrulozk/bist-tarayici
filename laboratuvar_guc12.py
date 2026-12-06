# -*- coding: utf-8 -*-
"""
🧪💪 12 aylık güç laboratuvarı (lab-g12, 6 Aralık 2026) — canlı botlara DOKUNMAZ.

━━━ ÖNCEDEN KAYITLI KURALLAR (6 Ara 2026 23:52'de yazıldı, kullanıcı 23:50'de onayladı; sonuç görüldükten sonra DEĞİŞTİRİLMEZ) ━━━
Fikir   : bugünkü 💪 (6 ay göreli güç ≥ +10) yerine 12 ay − son 1 ay göreli güç daha iyi ayırır mı? (Jegadeesh & Titman 1993
          standart 12-1 ölçüsü; BIST: Kandır & İnan 2011 — 3/6/9 ay zayıf, 12 ay kârlı.) Üç fikirlik dizinin ikincisi → t eşiği 2,4.
💪6     : sinyal dosyasındaki grup == "guclu" (botların bugünkü tanımı).
💪12    : (önceki kapanıştan 21 gün öncesi / 252 gün öncesi − 1) hissede − aynısı BIST100'de (puan). Eşik: o botun sinyallerinde
          💪12 sayılan pay, 💪6 payına eşit olacak şekilde (iki tanım aynı sayıda sinyal seçer; sonuca bakılmadan belirlenir).
Sinyaller: destek = lab_destek_sinyaller (tümü) · kırılım = lab_kirilim_sinyaller (🚀 + 🔸, tümü). İki bot AYRI.
Ölçü    : fe_k5. Gün bazlı fark = o gün 💪12 sinyallerinin ortalaması − 💪6 sinyallerinin ortalaması.
Dönemler: geliştirme = başı → 2025-11-30, iki eşit yarı (Y1, Y2) · KİLİTLİ = 2025-12-01 → sonu (EN SONDA okunur).
Geçme (her bot için üçü birden):
  Ö1 💪12 ortalaması 💪6'dan yüksek: tüm dönemde VE üç dönemin en az ikisinde
  Ö2 günlerin t ≥ +2,4 (tüm dönem)
  Ö3 tüm dönemde en az 100 💪12 sinyal
Karar   : geçerse o botta 💪 tanımı 12-1'e geçirilmesi önerilir (kural değişikliği: hafta sonu, sürüm etiketi, kullanıcı onayı).
          Geçmezse fikir ELENİR; pencere (12 ay, 1 ay atlama) değiştirilip yeniden denenmez.
Çıktı: raporlar/lab_guc12_ozet.txt (+ Telegram'a kısa "bitti").
"""
import datetime as dt
import os
import time

import numpy as np
import pandas as pd

import laboratuvar_sistem as LS

RAPOR = "raporlar"
N_MIN = 100
T_MIN = 2.4
KILIT_BAS = pd.Timestamp("2025-12-01")
GELISTIRME_BIT = pd.Timestamp("2025-11-30")
SATIRLAR = []


def yaz(s=""):
    print(s, flush=True)
    SATIRLAR.append(str(s))


def yz(x, b=2):
    return "—" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:+.{b}f}".replace(".", ",")


def blok(d):
    a, b = d[d["g12"]], d[d["g6"]]
    ga = a.groupby("gun")["fe_k5"].mean()
    gb = b.groupby("gun")["fe_k5"].mean()
    f = (ga - gb).dropna()
    t = f.mean() / (f.std(ddof=1) / np.sqrt(len(f))) if len(f) >= 3 and f.std(ddof=1) > 0 else np.nan
    ort = d["fe_k5"].mean()
    return dict(n12=len(a), n6=len(b), o12=a["fe_k5"].mean(), o6=b["fe_k5"].mean(), fark=a["fe_k5"].mean() - b["fe_k5"].mean(),
                t=t, ng=len(f), ort=ort, ortak=int((d["g12"] & d["g6"]).sum()),
                k10_12=a["fe_k10"].mean(), k10_6=b["fe_k10"].mean())


def yazblok(baslik, b):
    yaz(f"━━━ {baslik} ━━━")
    yaz(f"  💪12 {b['n12']} sinyal: 5. gün tüm hisselere göre {yz(b['o12'])} · 💪6 {b['n6']} sinyal: {yz(b['o6'])} · "
        f"(iki tanımda ortak {b['ortak']}) · tüm sinyaller {yz(b['ort'])}")
    yaz(f"  fark {yz(b['fark'])} puan · gün bazlı t={yz(b['t'], 1)} ({b['ng']} gün) · bilgi 10. gün 💪12 {yz(b['k10_12'])} / 💪6 {yz(b['k10_6'])}")


def sina(ad, d):
    d = d.dropna(subset=["fe_k5", "gg12"]).copy()
    bas, bit = d["gun"].min(), d["gun"].max()
    orta = bas + (GELISTIRME_BIT - bas) / 2
    dn = {"Y1": (bas, orta), "Y2": (orta + pd.Timedelta(days=1), GELISTIRME_BIT), "KL": (KILIT_BAS, bit)}
    yaz("")
    yaz(f"████ {ad} ████")
    r = {}
    for k, baslik in (("Y1", "GELİŞTİRME 1. yarı"), ("Y2", "GELİŞTİRME 2. yarı")):
        r[k] = blok(d[(d["gun"] >= dn[k][0]) & (d["gun"] <= dn[k][1])])
        yazblok(f"{baslik} {dn[k][0]:%Y-%m-%d} → {dn[k][1]:%Y-%m-%d}", r[k])
    r["TUM"] = blok(d)
    yazblok(f"TÜM DÖNEM {bas:%Y-%m-%d} → {bit:%Y-%m-%d}", r["TUM"])
    r["KL"] = blok(d[d["gun"] >= dn["KL"][0]])
    yazblok(f"🔒 KİLİTLİ {dn['KL'][0]:%Y-%m-%d} → {bit:%Y-%m-%d} (en sonda okunur)", r["KL"])
    iyi = [bool(r[k]["fark"] > 0) for k in ("Y1", "Y2", "KL")]
    o1 = bool(r["TUM"]["fark"] > 0) and sum(iyi) >= 2
    o2 = bool(r["TUM"]["t"] >= T_MIN)
    o3 = r["TUM"]["n12"] >= N_MIN
    gecti = o1 and o2 and o3
    yaz(f"  KARAR: Ö1 💪12 daha iyi: tüm {'✅' if r['TUM']['fark'] > 0 else '❌'}, dönem {sum(iyi)}/3 "
        f"(Y1 {'✅' if iyi[0] else '❌'} Y2 {'✅' if iyi[1] else '❌'} kilitli {'✅' if iyi[2] else '❌'}) {'✅' if o1 else '❌'} · "
        f"Ö2 t={yz(r['TUM']['t'], 1)} ≥ +2,4 {'✅' if o2 else '❌'} · Ö3 💪12 sinyal {r['TUM']['n12']} ≥ {N_MIN} {'✅' if o3 else '❌'}"
        f" → {'GEÇTİ (💪 tanımı 12-1 adayı)' if gecti else 'GEÇMEDİ (elendi)'}")
    return gecti


def main(veri_fonk=None):
    t0 = time.time()
    ds = pd.read_csv(os.path.join(RAPOR, "lab_destek_sinyaller.csv.gz"), low_memory=False)
    ks = pd.read_csv(os.path.join(RAPOR, "lab_kirilim_sinyaller.csv.gz"), low_memory=False)
    ks = ks[ks["kademe"].isin(["guclu", "hacimsiz"])].copy()
    semboller = sorted(set(ds["sembol"]) | set(ks["sembol"])) + ["XU100.IS"]
    veri = (veri_fonk or LS.fiyat_indir)(semboller, dt.date(2023, 11, 1))
    C = pd.DataFrame({("XU100" if s == "XU100.IS" else s): d["Close"] for s, d in veri.items()}).sort_index()
    if "XU100" not in C.columns:
        raise SystemExit("BIST100 verisi alınamadı")
    P = C.shift(1)                                                     # önceki kapanış (sinyal günü hariç)
    G = (P.shift(21) / P.shift(252) - 1) * 100                          # 12 ay − son 1 ay
    GG = G.drop(columns="XU100").sub(G["XU100"], axis=0)
    uz = GG.stack()
    uz.index.names = ["gun", "sembol"]
    tab = uz.rename("gg12").reset_index()
    yaz(f"12 aylık güç laboratuvarı (lab-g12) — {dt.date.today()} · {C.shape[1]} seri · veri {time.time() - t0:.0f} sn")
    yaz("💪12 = (önceki kapanıştan 21 gün önce / 252 gün önce) hisse − BIST100 · eşik: 💪6 ile aynı pay · ölçü: 5. gün, tüm hisselere göre")
    gecen = {}
    for ad, d in (("DESTEK (tüm sinyaller)", ds), ("KIRILIM (🚀 + 🔸, tümü)", ks)):
        d["gun"] = pd.to_datetime(d["gun"])
        d = d.merge(tab, on=["gun", "sembol"], how="left")
        d = d[d["gg12"].notna()].copy()
        d["g6"] = d["grup"] == "guclu"
        pay = d["g6"].mean()
        esik = d["gg12"].quantile(1 - pay)
        d["g12"] = d["gg12"] >= esik
        yaz(f"  {ad}: {len(d)} sinyal (12 ay verisi olan) · 💪6 payı %{pay * 100:.0f} → 💪12 eşiği {yz(esik, 1)} puan")
        gecen[ad] = sina(ad, d)
    yaz("")
    yaz("Not: bugünkü hisse listesi. Ölçü sinyal başına ortalama, portföy değil.")
    yaz(f"Süre: {(time.time() - t0) / 60:.1f} dk")
    os.makedirs(RAPOR, exist_ok=True)
    with open(os.path.join(RAPOR, "lab_guc12_ozet.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(SATIRLAR) + "\n")
    tok, sohbet = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if tok and sohbet:
        try:
            import requests
            requests.post(f"https://api.telegram.org/bot{tok}/sendMessage",
                          data={"chat_id": sohbet, "text": "🧪💪 12 aylık güç laboratuvarı bitti. Ayrıntı: raporlar/lab_guc12_ozet.txt"}, timeout=20)
        except Exception as e:  # noqa: BLE001
            print("telegram hatası:", e)
    return gecen


if __name__ == "__main__":
    main()
