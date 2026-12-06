# -*- coding: utf-8 -*-
"""
🧪🏭 Sektör gücü laboratuvarı (lab-sk1, 6 Aralık 2026) — canlı botlara DOKUNMAZ.

━━━ ÖNCEDEN KAYITLI KURALLAR (6 Ara 2026 23:00'te yazıldı, kullanıcı 23:16'da onayladı; sonuç görüldükten sonra DEĞİŞTİRİLMEZ) ━━━
Fikir   : güçlü sektördeki hissenin sinyali daha iyi gider mi? (sektör momentumu: Moskowitz & Grinblatt 1999; MSCI "Industry
          Momentum" 2021 — hisse momentumuyla birleşince iyileştiriyor. BIST: Demirer & Yüksel 2025, Borsa Istanbul Review —
          sektör getirileri piyasanın yönünü öngörüyor; BIST'te sektör momentumunu doğrudan sınayan çalışma bulunamadı.)
          Üç fikirlik dizinin ilki (🏭 sektör, 💪 12 aylık güç, 📊 kâr sürprizi) → t eşiği 2,4.
Sektör  : raporlar/lab_sektor.csv (Yahoo sector; bugünkü sınıflama). [6 Ara 23:50, sonuç görülmeden: borsapy verisi boş çıktığı için kaynak Yahoo]
🏭 tanımı: sinyal gününden ÖNCEKİ kapanışa kadar son 126 işlem günü (≈6 ay) getirisi. Hissenin sektöründeki ÖTEKİ hisselerin
          ortalaması (hisse kendisi hariç) − o gün tüm hisselerin ortalaması = sektör gücü. Yalnız o gün verisi olan en az 5
          hisseli sektörler. O gün sektör ortalamalarının en güçlü üçte birinin alt sınırı (67. yüzdelik) ve üstü → 🏭 güçlü sektör.
          (|günlük getiri| > %25 veri hatası sayılır.)
Sinyaller: destek = lab_destek_sinyaller (güçlü + nötr; zayıf hariç) · kırılım = lab_kirilim_sinyaller (🚀 + 🔸; zayıf hariç).
          İki bot AYRI sınanır.
Ölçü    : fe_k5 = sinyal günü kapanışından 5. işlem günü kapanışına getiri − aynı günlerde tüm hisselerin getirisi.
Dönemler: geliştirme = sinyal başı → 2025-11-30, iki eşit yarı (Y1, Y2) · KİLİTLİ = 2025-12-01 → sonu (EN SONDA okunur).
Geçme (her bot için dördü birden):
  Ö1 🏭 sinyallerin ortalaması diğerlerinden yüksek: tüm dönemde VE üç dönemin (Y1, Y2, kilitli) en az ikisinde
  Ö2 fark şans değil: iki grubun da olduğu günlerde gün içi fark (🏭 ort − diğer ort), günlerin t ≥ +2,4 (tüm dönem)
  Ö3 tüm dönemde en az 100 🏭 sinyal
  Ö4 💪 güçlü hisse sinyallerinin içinde de fark > 0 (tüm dönem) — bildiğimiz "güçlü hisse" bilgisini tekrar etmemeli
Karar   : geçen botun mesajına yalnız "🏭" BİLGİ satırı (sinyal engellenmez). Geçmezse fikir ELENİR; tanım (6 ay, üçte bir, 5 hisse)
          değiştirilip yeniden denenmez.
Çıktı: raporlar/lab_sektor_ozet.txt (+ Telegram'a kısa "bitti").
"""
import datetime as dt
import os
import time

import numpy as np
import pandas as pd

import laboratuvar_sistem as LS

RAPOR = "raporlar"
PENCERE = 126
MIN_HISSE = 5
UST_YUZDELIK = 2 / 3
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


def sektor_gucu(C, sektor):
    """Her gün × hisse için (sektör gücü, o günün 🏭 eşiği). Önceki kapanışa kadar 126 gün getirisi."""
    G = (C.shift(1) / C.shift(1 + PENCERE) - 1) * 100
    G = G[[s for s in G.columns if s in sektor]]
    piyasa = G.mean(axis=1)
    toplam = {}
    sayi = {}
    for sek in sorted(set(sektor.values())):
        uyeler = [s for s in G.columns if sektor[s] == sek]
        toplam[sek] = G[uyeler].sum(axis=1, min_count=1)
        sayi[sek] = G[uyeler].notna().sum(axis=1)
    TOP = pd.DataFrame(toplam)
    SAY = pd.DataFrame(sayi)
    ORT = (TOP / SAY).where(SAY >= MIN_HISSE)                       # sektör ortalamaları (yeterli sektörler)
    esik = ORT.quantile(UST_YUZDELIK, axis=1)                         # o günün üçte bir sınırı (sektör ortalamaları üzerinden)
    guc = {}
    for s in G.columns:
        sek = sektor[s]
        n = SAY[sek] - G[s].notna().astype(int)
        diger = (TOP[sek] - G[s].fillna(0)) / n                      # hisse hariç sektör ortalaması
        diger = diger.where((n >= MIN_HISSE - 1) & (SAY[sek] >= MIN_HISSE))
        guc[s] = diger
    GUC = pd.DataFrame(guc)
    GUCLU = GUC.ge(esik, axis=0).where(GUC.notna())
    return GUC.sub(piyasa, axis=0), GUCLU, ORT.notna().sum(axis=1)


def gun_fark_t(d):
    g = d.groupby(["gun", "sk_"])["fe_k5"].mean().unstack()
    if True not in g.columns or False not in g.columns:
        return np.nan, 0
    f = (g[True] - g[False]).dropna()
    if len(f) < 3 or f.std(ddof=1) == 0:
        return np.nan, len(f)
    return f.mean() / (f.std(ddof=1) / np.sqrt(len(f))), len(f)


def blok(d):
    m, o = d[d["sk_"]], d[~d["sk_"]]
    t, ng = gun_fark_t(d)
    return dict(n_m=len(m), n_o=len(o), ort_m=m["fe_k5"].mean(), ort_o=o["fe_k5"].mean(),
                fark=m["fe_k5"].mean() - o["fe_k5"].mean(), t=t, ng=ng,
                art_m=(m["fe_k5"] > 0).mean() * 100 if len(m) else np.nan, art_o=(o["fe_k5"] > 0).mean() * 100 if len(o) else np.nan,
                k1_m=m["fe_k1"].mean(), k1_o=o["fe_k1"].mean(), k10_m=m["fe_k10"].mean(), k10_o=o["fe_k10"].mean())


def yazblok(baslik, b):
    yaz(f"━━━ {baslik} ━━━")
    yaz(f"  🏭 {b['n_m']} sinyal: 5. gün tüm hisselere göre {yz(b['ort_m'])} (geçen %{yz(b['art_m'], 0).lstrip('+')})"
        f" · diğer {b['n_o']}: {yz(b['ort_o'])} (geçen %{yz(b['art_o'], 0).lstrip('+')})")
    yaz(f"  fark {yz(b['fark'])} puan · gün bazlı t={yz(b['t'], 1)} ({b['ng']} gün)")
    yaz(f"  bilgi · 1. gün 🏭 {yz(b['k1_m'])} / diğer {yz(b['k1_o'])} · 10. gün 🏭 {yz(b['k10_m'])} / diğer {yz(b['k10_o'])}")


def sina(ad, d):
    d = d.dropna(subset=["fe_k5", "sk_"]).copy()
    d["sk_"] = d["sk_"].astype(bool)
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
    g = d[d["grup"] == "guclu"]
    r["GUC"] = blok(g)
    yazblok("💪 GÜÇLÜ HİSSELERİN İÇİNDE (tüm dönem)", r["GUC"])
    r["KL"] = blok(d[d["gun"] >= dn["KL"][0]])
    yazblok(f"🔒 KİLİTLİ {dn['KL'][0]:%Y-%m-%d} → {bit:%Y-%m-%d} (en sonda okunur)", r["KL"])
    iyi = [bool(r[k]["fark"] > 0) for k in ("Y1", "Y2", "KL")]
    o1 = bool(r["TUM"]["fark"] > 0) and sum(iyi) >= 2
    o2 = bool(r["TUM"]["t"] >= T_MIN)
    o3 = r["TUM"]["n_m"] >= N_MIN
    o4 = bool(r["GUC"]["fark"] > 0)
    gecti = o1 and o2 and o3 and o4
    yaz(f"  KARAR: Ö1 🏭 daha iyi: tüm {'✅' if r['TUM']['fark'] > 0 else '❌'}, dönem {sum(iyi)}/3 "
        f"(Y1 {'✅' if iyi[0] else '❌'} Y2 {'✅' if iyi[1] else '❌'} kilitli {'✅' if iyi[2] else '❌'}) {'✅' if o1 else '❌'} · "
        f"Ö2 t={yz(r['TUM']['t'], 1)} ≥ +2,4 {'✅' if o2 else '❌'} · Ö3 🏭 sinyal {r['TUM']['n_m']} ≥ {N_MIN} {'✅' if o3 else '❌'} · "
        f"Ö4 💪 içinde fark {yz(r['GUC']['fark'])} > 0 {'✅' if o4 else '❌'}"
        f" → {'GEÇTİ (🏭 bilgi satırı adayı)' if gecti else 'GEÇMEDİ (elendi)'}")
    return gecti


def main(veri_fonk=None, sektor_df=None):
    t0 = time.time()
    sk = sektor_df if sektor_df is not None else pd.read_csv(os.path.join(RAPOR, "lab_sektor.csv"))
    sk = sk[sk["sektor"].fillna("").str.strip() != ""]
    sektor = dict(zip(sk["sembol"], sk["sektor"].str.strip()))
    ds = pd.read_csv(os.path.join(RAPOR, "lab_destek_sinyaller.csv.gz"), low_memory=False)
    ks = pd.read_csv(os.path.join(RAPOR, "lab_kirilim_sinyaller.csv.gz"), low_memory=False)
    ds = ds[ds["grup"].isin(["guclu", "notr"])].copy()
    ks = ks[ks["kademe"].isin(["guclu", "hacimsiz"]) & (ks["grup"] != "zayif")].copy()
    semboller = sorted(set(sektor) | set(ds["sembol"]) | set(ks["sembol"]))
    veri = (veri_fonk or LS.fiyat_indir)(semboller, dt.date(2024, 3, 1))
    C = pd.DataFrame({s: d["Close"] for s, d in veri.items()}).sort_index()
    R = C.pct_change(fill_method=None)
    R = R.where(R.abs() <= 0.25).fillna(0)
    C = (1 + R).cumprod().where(C.notna())                            # aşırı (>%25) günler sıfırlanmış birikimli seri
    GUC, GUCLU, n_sek = sektor_gucu(C, sektor)
    say = pd.Series(sektor).value_counts()
    yaz(f"Sektör gücü laboratuvarı (lab-sk1) — {dt.date.today()} · {C.shape[1]} hisse fiyatı · sektörü bilinen {len(sektor)} · veri {time.time() - t0:.0f} sn")
    yaz(f"Sektör: {len(say)} · {MIN_HISSE}+ hisseli {int((say >= MIN_HISSE).sum())} · o gün hesaba giren sektör sayısı ort {n_sek[n_sek > 0].mean():.0f}")
    yaz("🏭 = hissenin sektörünün (hisse hariç) son 126 işlem günü getirisi, sektörlerin en güçlü üçte birinde · ölçü: 5. gün, tüm hisselere göre")
    uz = GUCLU.stack()
    uz.index.names = ["gun", "sembol"]
    sk_tab = uz.rename("sk").reset_index()
    gecen = {}
    for ad, d in (("DESTEK (güçlü + nötr)", ds), ("KIRILIM (🚀 + 🔸, zayıf hariç)", ks)):
        d["gun"] = pd.to_datetime(d["gun"])
        d = d.merge(sk_tab, on=["gun", "sembol"], how="left")
        d["sk_"] = np.where(d["sk"].notna(), d["sk"] == 1, np.nan)
        yaz(f"  {ad}: {len(d)} sinyal · sektör gücü hesaplanan {int(d['sk'].notna().sum())} · 🏭 oranı %{(d['sk'] == 1).sum() / max(1, d['sk'].notna().sum()) * 100:.0f}")
        gecen[ad] = sina(ad, d)
    yaz("")
    yaz("Not: bugünkü hisse listesi ve bugünkü sektör sınıflaması. Ölçü sinyal başına ortalama, portföy değil.")
    yaz(f"Süre: {(time.time() - t0) / 60:.1f} dk")
    os.makedirs(RAPOR, exist_ok=True)
    with open(os.path.join(RAPOR, "lab_sektor_ozet.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(SATIRLAR) + "\n")
    tok, sohbet = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if tok and sohbet:
        try:
            import requests
            requests.post(f"https://api.telegram.org/bot{tok}/sendMessage",
                          data={"chat_id": sohbet, "text": "🧪🏭 Sektör gücü laboratuvarı bitti. Ayrıntı: raporlar/lab_sektor_ozet.txt"}, timeout=20)
        except Exception as e:  # noqa: BLE001
            print("telegram hatası:", e)
    return gecen


if __name__ == "__main__":
    main()
