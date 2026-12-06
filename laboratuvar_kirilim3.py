# -*- coding: utf-8 -*-
"""
🧪🚀 Gerçek kırılım laboratuvarı (lab-k3, 7 Aralık 2026) — canlı botlara DOKUNMAZ, yeni veri indirmez.

━━━ ÖNCEDEN KAYITLI KURALLAR (7 Ara 2026 00:00'da yazıldı, kullanıcı 6 Ara 23:58'de onayladı; sonuç görüldükten sonra DEĞİŞTİRİLMEZ) ━━━
Soru    : hangi kırılım gerçek? Canlıda bildirilen kırılımların yarısı seviyenin altına dönüyor, ertesi gün piyasanın −0,9 puan gerisinde.
Bilgiler (her biri AYRI sınanır; üçü birlikte → t eşiği 2,5):
  🏃 kaçan kırılım : sinyal anında fiyat kırılan çizginin ≥ %2 üstünde (kirilim ≥ 2,0). Dayanak: lab-g1 — geri test yapmayan
                     (arkasına bakmayan) kırılımlar en iyisiydi (+%1,8).
  📏 sağlam çizgi  : çizgiye temas ≥ 4 (şu anki alt sınır 3). Dayanak: teknik analizde çok test edilmiş seviyenin kırılımı daha anlamlı.
  📈 piyasa yönü   : BIST100 son 20 işlem günü getirisi > 0 (sinyal günü hariç, x_get20). Dayanak: zaman serisi momentumu
                     (Moskowitz, Ooi & Pedersen 2012); bağlam §8-7 "endeks yönü".
Sinyaller: lab_kirilim_sinyaller, 🚀 + 🔸 (kademe guclu/hacimsiz), zayıf hisse hariç (canlı botla aynı küme).
Ölçü    : fe_k5 = sinyal günü kapanışından 5. işlem günü kapanışına getiri − aynı günlerde tüm hisselerin getirisi.
Dönemler: geliştirme = başı → 2025-11-30, iki eşit yarı (Y1, Y2) · KİLİTLİ = 2025-12-01 → sonu (EN SONDA okunur).
Geçme (her bilgi için dördü birden):
  Ö1 bilgisi olan sinyallerin ortalaması olmayanlardan yüksek: tüm dönemde VE üç dönemin (Y1, Y2, kilitli) en az ikisinde
  Ö2 gün bazlı fark, günlerin t ≥ +2,5 (tüm dönem). 📈 piyasa yönü o gün bütün sinyallerde aynı olduğundan aynı gün eşleşmesi
     olmaz: onda gün ortalamaları iki grup gün olarak karşılaştırılır (Welch t). [00:05, sonuç görülmeden, karışık veriyle denemede fark edildi]
  Ö3 tüm dönemde en az 100 sinyal bilgiyi taşıyor
  Ö4 💪 güçlü hisse sinyallerinin içinde de fark > 0 (tüm dönem)
Karar   : geçen bilgi kırılım mesajına BİLGİ satırı olarak eklenir (sinyal engellenmez). Geçmeyen ELENİR; eşikler (%2, 4 temas,
          20 gün) değiştirilip yeniden denenmez.
Çıktı: raporlar/lab_kirilim3_ozet.txt (+ Telegram'a kısa "bitti").
"""
import datetime as dt
import os
import time

import numpy as np
import pandas as pd

RAPOR = "raporlar"
N_MIN = 100
T_MIN = 2.5
KILIT_BAS = pd.Timestamp("2025-12-01")
GELISTIRME_BIT = pd.Timestamp("2025-11-30")
BILGILER = (
    ("🏃 kaçan kırılım (çizginin ≥ %2 üstünde)", lambda d: d["kirilim"] >= 2.0),
    ("📏 sağlam çizgi (≥ 4 temas)", lambda d: d["temas"] >= 4),
    ("📈 piyasa yönü (BIST100 20 gün > 0)", lambda d: np.where(d["x_get20"].notna(), d["x_get20"] > 0, np.nan)),
)
SATIRLAR = []


def yaz(s=""):
    print(s, flush=True)
    SATIRLAR.append(str(s))


def yz(x, b=2):
    return "—" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:+.{b}f}".replace(".", ",")


def gun_fark_t(d):
    g = d.groupby(["gun", "b_"])["fe_k5"].mean().unstack()
    if True not in g.columns or False not in g.columns:
        return np.nan, 0
    f = (g[True] - g[False]).dropna()
    if len(f) < 3 or f.std(ddof=1) == 0:                     # gün düzeyi bilgi (piyasa yönü): iki grup gün, Welch t
        a, b = g[True].dropna(), g[False].dropna()
        if len(a) < 3 or len(b) < 3:
            return np.nan, len(f)
        se = np.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
        return (a.mean() - b.mean()) / se, len(a) + len(b)
    return f.mean() / (f.std(ddof=1) / np.sqrt(len(f))), len(f)


def blok(d):
    m, o = d[d["b_"]], d[~d["b_"]]
    t, ng = gun_fark_t(d)
    return dict(n_m=len(m), n_o=len(o), ort_m=m["fe_k5"].mean(), ort_o=o["fe_k5"].mean(),
                fark=m["fe_k5"].mean() - o["fe_k5"].mean(), t=t, ng=ng,
                k1_m=m["fe_k1"].mean(), k1_o=o["fe_k1"].mean(), k10_m=m["fe_k10"].mean(), k10_o=o["fe_k10"].mean(),
                g_m=m["fx_gun"].mean() if "fx_gun" in m else np.nan, g_o=o["fx_gun"].mean() if "fx_gun" in o else np.nan)


def yazblok(baslik, b):
    yaz(f"  ━ {baslik}")
    yaz(f"    var {b['n_m']} sinyal: 5. gün tüm hisselere göre {yz(b['ort_m'])} · yok {b['n_o']}: {yz(b['ort_o'])} · "
        f"fark {yz(b['fark'])} puan · gün bazlı t={yz(b['t'], 1)} ({b['ng']} gün)")
    yaz(f"    bilgi · aynı gün (girişten kapanışa, endekse göre) var {yz(b['g_m'])} / yok {yz(b['g_o'])} · "
        f"1. gün {yz(b['k1_m'])} / {yz(b['k1_o'])} · 10. gün {yz(b['k10_m'])} / {yz(b['k10_o'])}")


def sina(ad, d):
    d = d.dropna(subset=["fe_k5", "b_"]).copy()
    d["b_"] = d["b_"].astype(bool)
    bas, bit = d["gun"].min(), d["gun"].max()
    orta = bas + (GELISTIRME_BIT - bas) / 2
    dn = {"Y1": (bas, orta), "Y2": (orta + pd.Timedelta(days=1), GELISTIRME_BIT), "KL": (KILIT_BAS, bit)}
    yaz("")
    yaz(f"████ {ad} · bilgiyi taşıyan %{d['b_'].mean() * 100:.0f} ████")
    r = {}
    for k, baslik in (("Y1", "GELİŞTİRME 1. yarı"), ("Y2", "GELİŞTİRME 2. yarı")):
        r[k] = blok(d[(d["gun"] >= dn[k][0]) & (d["gun"] <= dn[k][1])])
        yazblok(f"{baslik} {dn[k][0]:%Y-%m-%d} → {dn[k][1]:%Y-%m-%d}", r[k])
    r["TUM"] = blok(d)
    yazblok(f"TÜM DÖNEM {bas:%Y-%m-%d} → {bit:%Y-%m-%d}", r["TUM"])
    r["GUC"] = blok(d[d["grup"] == "guclu"])
    yazblok("💪 GÜÇLÜ HİSSELERİN İÇİNDE (tüm dönem)", r["GUC"])
    r["KL"] = blok(d[d["gun"] >= dn["KL"][0]])
    yazblok(f"🔒 KİLİTLİ {dn['KL'][0]:%Y-%m-%d} → {bit:%Y-%m-%d} (en sonda okunur)", r["KL"])
    iyi = [bool(r[k]["fark"] > 0) for k in ("Y1", "Y2", "KL")]
    o1 = bool(r["TUM"]["fark"] > 0) and sum(iyi) >= 2
    o2 = bool(r["TUM"]["t"] >= T_MIN)
    o3 = r["TUM"]["n_m"] >= N_MIN
    o4 = bool(r["GUC"]["fark"] > 0)
    gecti = o1 and o2 and o3 and o4
    yaz(f"  KARAR: Ö1 daha iyi: tüm {'✅' if r['TUM']['fark'] > 0 else '❌'}, dönem {sum(iyi)}/3 "
        f"(Y1 {'✅' if iyi[0] else '❌'} Y2 {'✅' if iyi[1] else '❌'} kilitli {'✅' if iyi[2] else '❌'}) {'✅' if o1 else '❌'} · "
        f"Ö2 t={yz(r['TUM']['t'], 1)} ≥ +2,5 {'✅' if o2 else '❌'} · Ö3 sinyal {r['TUM']['n_m']} ≥ {N_MIN} {'✅' if o3 else '❌'} · "
        f"Ö4 💪 içinde fark {yz(r['GUC']['fark'])} > 0 {'✅' if o4 else '❌'}"
        f" → {'GEÇTİ (bilgi satırı adayı)' if gecti else 'GEÇMEDİ (elendi)'}")
    return gecti


def main(dosya=None):
    t0 = time.time()
    ks = pd.read_csv(dosya or os.path.join(RAPOR, "lab_kirilim_sinyaller.csv.gz"), low_memory=False)
    ks = ks[ks["kademe"].isin(["guclu", "hacimsiz"]) & (ks["grup"] != "zayif")].copy()
    ks["gun"] = pd.to_datetime(ks["gun"])
    yaz(f"Gerçek kırılım laboratuvarı (lab-k3) — {dt.date.today()} · {len(ks)} kırılım sinyali (🚀 + 🔸, zayıf hariç)")
    yaz("Ölçü: sinyal günü kapanışından 5. gün, tüm hisselere göre (puan). Her bilgi ayrı sınanır, t eşiği 2,5.")
    gecen = {}
    for ad, f in BILGILER:
        d = ks.copy()
        d["b_"] = f(d)
        gecen[ad] = sina(ad, d)
    yaz("")
    yaz("Not: bugünkü hisse listesi. Ölçü sinyal başına ortalama, portföy değil.")
    yaz(f"Süre: {(time.time() - t0) / 60:.1f} dk")
    os.makedirs(RAPOR, exist_ok=True)
    with open(os.path.join(RAPOR, "lab_kirilim3_ozet.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(SATIRLAR) + "\n")
    tok, sohbet = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if tok and sohbet:
        try:
            import requests
            requests.post(f"https://api.telegram.org/bot{tok}/sendMessage",
                          data={"chat_id": sohbet, "text": "🧪🚀 Gerçek kırılım laboratuvarı bitti. Ayrıntı: raporlar/lab_kirilim3_ozet.txt"}, timeout=20)
        except Exception as e:  # noqa: BLE001
            print("telegram hatası:", e)
    return gecen


if __name__ == "__main__":
    main()
