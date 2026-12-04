# -*- coding: utf-8 -*-
"""
🧪🎰 Piyango hissesi (MAX) laboratuvarı (lab-m1, 5 Aralık 2026) — canlı botlara DOKUNMAZ.

━━━ ÖNCEDEN KAYITLI KURALLAR (5 Ara 2026 00:29'da yazıldı, kullanıcı 00:30'da onayladı; sonuç görüldükten sonra DEĞİŞTİRİLMEZ) ━━━
Fikir   : son bir ayda tek günde çok sert yükselmiş hisseler sonra kötü gider (MAX etkisi, Bali, Cakici & Whitelaw 2011).
          BIST'te: "Preferences for lottery stocks at Borsa Istanbul" (JIFMIM 2018) — yüksek MAX'lı hisseler belirgin geride,
          bireysel yatırımcı hisselerinde daha güçlü; IJFS 2025 (439 hisse, 2013-2023) de etkiyi buldu. Sabancı CEF raporu
          (153 anomali) büyük hisse ağırlıklı aylık testte bulamadı.
🎰 tanımı: sinyal gününden ÖNCEKİ 21 işlem gününde en büyük günlük yükseliş ≥ %9,5 (tavan ya da tavana çok yakın).
          (|günlük getiri| > %25 veri hatası sayılır, hesaba girmez.)
Sinyaller: destek = lab_destek_sinyaller (güçlü + nötr; zayıf hariç) · kırılım = lab_kirilim_sinyaller (🚀 + 🔸; zayıf hariç).
          İki bot AYRI ayrı sınanır.
Ölçü    : fe_k5 = sinyal günü kapanışından 5. işlem günü kapanışına getiri − aynı günlerde tüm hisselerin getirisi (lab tanımı).
Dönemler: geliştirme = sinyal başı → 2025-11-30, iki eşit yarı (Y1, Y2) · KİLİTLİ = 2025-12-01 → sonu (EN SONDA okunur).
Geçme (her bot için üçü birden):
  Ö1 🎰 sinyallerin ortalaması diğerlerinden düşük: tüm dönemde VE üç dönemin (Y1, Y2, kilitli) en az ikisinde
  Ö2 fark şans değil: iki grubun da olduğu günlerde gün içi fark (🎰 ort − diğer ort) alınır, günlerin t ≤ −2 (tüm dönem)
  Ö3 tüm dönemde en az 100 🎰 sinyal
Karar   : geçen botun mesajına yalnız "🎰" BİLGİ satırı eklenir (sinyal engellenmez). Geçmezse fikir ELENİR; %9,5 / 21 gün
          değiştirilip yeniden denenmez.
Çıktı: raporlar/lab_max_ozet.txt (+ Telegram'a kısa "bitti").
"""
import datetime as dt
import os
import time

import numpy as np
import pandas as pd

import laboratuvar_sistem as LS

RAPOR = "raporlar"
ESIK = 9.5
PENCERE = 21
N_MIN = 100
T_MAX = -2.0
KILIT_BAS = pd.Timestamp("2025-12-01")
GELISTIRME_BIT = pd.Timestamp("2025-11-30")
SATIRLAR = []


def yaz(s=""):
    print(s, flush=True)
    SATIRLAR.append(str(s))


def yz(x, b=2):
    return "—" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:+.{b}f}".replace(".", ",")


def gun_fark_t(d):
    g = d.groupby(["gun", "max_"])["fe_k5"].mean().unstack()
    if True not in g.columns or False not in g.columns:
        return np.nan, 0
    f = (g[True] - g[False]).dropna()
    if len(f) < 3 or f.std(ddof=1) == 0:
        return np.nan, len(f)
    return f.mean() / (f.std(ddof=1) / np.sqrt(len(f))), len(f)


def blok(d):
    m, o = d[d["max_"]], d[~d["max_"]]
    t, ng = gun_fark_t(d)
    return dict(n_m=len(m), n_o=len(o), ort_m=m["fe_k5"].mean(), ort_o=o["fe_k5"].mean(),
                fark=m["fe_k5"].mean() - o["fe_k5"].mean(), t=t, ng=ng,
                art_m=(m["fe_k5"] > 0).mean() * 100 if len(m) else np.nan, art_o=(o["fe_k5"] > 0).mean() * 100 if len(o) else np.nan,
                k1_m=m["fe_k1"].mean(), k1_o=o["fe_k1"].mean(), k10_m=m["fe_k10"].mean(), k10_o=o["fe_k10"].mean())


def yazblok(baslik, b):
    yaz(f"━━━ {baslik} ━━━")
    yaz(f"  🎰 {b['n_m']} sinyal: 5. gün tüm hisselere göre {yz(b['ort_m'])} (geçen %{yz(b['art_m'], 0).lstrip('+')})"
        f" · diğer {b['n_o']}: {yz(b['ort_o'])} (geçen %{yz(b['art_o'], 0).lstrip('+')})")
    yaz(f"  fark {yz(b['fark'])} puan · gün bazlı t={yz(b['t'], 1)} ({b['ng']} gün)")
    yaz(f"  bilgi · 1. gün 🎰 {yz(b['k1_m'])} / diğer {yz(b['k1_o'])} · 10. gün 🎰 {yz(b['k10_m'])} / diğer {yz(b['k10_o'])}")


def sina(ad, d):
    d = d.dropna(subset=["fe_k5", "max_"]).copy()
    d["max_"] = d["max_"].astype(bool)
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
    kotu = [bool(r[k]["fark"] < 0) for k in ("Y1", "Y2", "KL")]
    o1 = bool(r["TUM"]["fark"] < 0) and sum(kotu) >= 2
    o2 = bool(r["TUM"]["t"] <= T_MAX)
    o3 = r["TUM"]["n_m"] >= N_MIN
    gecti = o1 and o2 and o3
    yaz(f"  KARAR: Ö1 🎰 daha kötü: tüm {'✅' if r['TUM']['fark'] < 0 else '❌'}, dönem {sum(kotu)}/3 "
        f"(Y1 {'✅' if kotu[0] else '❌'} Y2 {'✅' if kotu[1] else '❌'} kilitli {'✅' if kotu[2] else '❌'}) {'✅' if o1 else '❌'} · "
        f"Ö2 t={yz(r['TUM']['t'], 1)} ≤ −2 {'✅' if o2 else '❌'} · Ö3 🎰 sinyal {r['TUM']['n_m']} ≥ {N_MIN} {'✅' if o3 else '❌'}"
        f" → {'GEÇTİ (🎰 bilgi satırı adayı)' if gecti else 'GEÇMEDİ (elendi)'}")
    return gecti


def main(veri_fonk=None):
    t0 = time.time()
    ds = pd.read_csv(os.path.join(RAPOR, "lab_destek_sinyaller.csv.gz"), low_memory=False)
    ks = pd.read_csv(os.path.join(RAPOR, "lab_kirilim_sinyaller.csv.gz"), low_memory=False)
    ds = ds[ds["grup"].isin(["guclu", "notr"])].copy()
    ks = ks[ks["kademe"].isin(["guclu", "hacimsiz"]) & (ks["grup"] != "zayif")].copy()
    semboller = sorted(set(ds["sembol"]) | set(ks["sembol"]))
    veri = (veri_fonk or LS.fiyat_indir)(semboller, dt.date(2024, 6, 1))
    C = pd.DataFrame({s: d["Close"] for s, d in veri.items()}).sort_index()
    R = C.pct_change(fill_method=None) * 100
    R = R.where(R.abs() <= 25)
    MAX = R.rolling(PENCERE, min_periods=15).max().shift(1)      # sinyal günü hariç, önceki 21 gün
    yaz(f"Piyango hissesi (MAX) laboratuvarı (lab-m1) — {dt.date.today()} · {C.shape[1]} hisse · veri {time.time() - t0:.0f} sn")
    yaz(f"🎰 = sinyalden önceki {PENCERE} işlem gününde en büyük günlük yükseliş ≥ %{ESIK:.1f}".replace(".", ",")
        + " · ölçü: sinyal günü kapanışından 5. gün, tüm hisselere göre")
    for ad, d in (("DESTEK (güçlü + nötr)", ds), ("KIRILIM (🚀 + 🔸, zayıf hariç)", ks)):
        d["gun"] = pd.to_datetime(d["gun"])
        uz = MAX.stack()
        uz.index.names = ["gun", "sembol"]
        mx = uz.rename("mx").reset_index()
        d = d.merge(mx, on=["gun", "sembol"], how="left")
        d["max_"] = np.where(d["mx"].notna(), d["mx"] >= ESIK, np.nan)
        yaz(f"  {ad}: {len(d)} sinyal · MAX hesaplanan {int(d['mx'].notna().sum())} · 🎰 oranı %{(d['mx'] >= ESIK).mean() * 100:.0f}".replace(".", ","))
        sina(ad, d)
    yaz("")
    yaz("Not: bugünkü hisse listesi (borsadan çıkanlar yok). Ölçü sinyal başına ortalama, portföy değil.")
    yaz(f"Süre: {(time.time() - t0) / 60:.1f} dk")
    os.makedirs(RAPOR, exist_ok=True)
    with open(os.path.join(RAPOR, "lab_max_ozet.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(SATIRLAR) + "\n")
    tok, sohbet = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if tok and sohbet:
        try:
            import requests
            requests.post(f"https://api.telegram.org/bot{tok}/sendMessage",
                          data={"chat_id": sohbet, "text": "🧪🎰 Piyango hissesi laboratuvarı bitti. Ayrıntı: raporlar/lab_max_ozet.txt"}, timeout=20)
        except Exception as e:  # noqa: BLE001
            print("telegram hatası:", e)


if __name__ == "__main__":
    main()
