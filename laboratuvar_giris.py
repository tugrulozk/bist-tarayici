# -*- coding: utf-8 -*-
"""
🧪⏳ Giriş anı laboratuvarı (lab-g1, 4 Aralık 2026) — canlı botlara DOKUNMAZ.

━━━ ÖNCEDEN KAYITLI KURALLAR (4 Ara 2026 23:45'te yazıldı, kullanıcı 23:48'de onayladı; sonuç görüldükten sonra DEĞİŞTİRİLMEZ) ━━━
Fikir   : "acele alma, fiyat kendini kanıtlasın". Canlı kayıt (4 Ara): kırılım sinyallerinin yarısı kırdığı seviyenin altına geri
          kapanıyor; destek sinyallerinde sinyal anı → gün sonu ortalama eksi. Literatür: kısa vadeli geri dönüş (Jegadeesh 1990,
          Lehmann 1990); kırılım sonrası geri test / throwback (Bulkowski, Encyclopedia of Chart Patterns).
DESTEK  : sinyaller = lab_destek_sinyaller.csv.gz, botun gönderdikleri (zayıf hisse hariç: grup güçlü veya nötr), destek alt sınırı bilinen.
  Eski (hemen) : sinyal fiyatından al.
  Yeni (bekle) : sinyal günü kapanışı ≥ destek alt sınırı × (1 − %0,3) ise (bot "bozuldu" tanımı, fitil payı) kapanışta al; değilse alma.
KIRILIM : sinyaller = lab_kirilim_sinyaller.csv.gz, botun gönderdikleri (🚀 hacimli ve 🔸 hacimsiz; zayıf hisse hariç).
  Eski (hemen) : kırılım (4 saatlik mum) kapanışından al.
  Yeni (geri test) : kırılım mumundan sonraki saatlik mumlar, sinyal gününden sonraki 2. işlem gününün sonuna kadar izlenir.
                 Saatlik mum seviyenin %0,5 altında kapanırsa → alma (sahte kırılım; botun stop tanımı).
                 Saatlik mumun en düşüğü ≤ seviye × 1,01 VE kapanışı ≥ seviye → o mumun kapanışında al.
                 Hangisi önce olursa o geçerli; ikisi de olmazsa alma (fırsat kaçtı). Seviye = kırılan çizginin kırılım anındaki değeri.
ORTAK ÖLÇÜ: sinyal başına sonuç = alıştan, sinyal gününden sonraki 5. işlem günü kapanışına getiri − %0,3 maliyet; alınmayan = 0 (nakit).
Dönemler: geliştirme = sinyal başı → 2025-11-30, iki eşit yarı (Y1, Y2) · KİLİTLİ = 2025-12-01 → sonu (EN SONDA okunur).
Geçme (üçü birden):
  Ö1 yeni yol sinyal başına ortalamada eskiden iyi: tüm dönemde VE üç dönemin (Y1, Y2, kilitli) en az ikisinde
  Ö2 fark şans değil: aynı günün sinyalleri önce ortalanır, günlerin farkı t ≥ 2 (tüm dönem)
  Ö3 sinyallerin en az %30'u alınabiliyor (tüm dönem)
Karar   : geçen yol "kural adayı" olur, hafta sonu konuşulur, canlı takibe alınır. Geçmezse fikir ELENİR; %1 / 2 gün / %0,3 gibi
          ayarlar değiştirilip yeniden denenmez.
Bilgi (karara girmez): 1. gün sonucu, alınmayanların eski yoldaki sonucu, alınanların kazancı.
Uyarı   : sinyal anından gün kapanışına kadar piyasanın gün içi hareketi ayıklanamıyor (iki yol aynı günlerde, aynı hisselerde
          karşılaştırıldığı için büyük çoğunlukla dengelenir). Bugünkü hisse listesi → biraz iyimser.
Çıktı: raporlar/lab_giris_ozet.txt (+ Telegram'a kısa "bitti").
Kullanım: python laboratuvar_giris.py            (ikisi)
          python laboratuvar_giris.py destek     (yalnız destek; veri indirmez)
"""
import datetime as dt
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd

RAPOR = "raporlar"
MALIYET = 0.3                 # gidiş-dönüş %
BOLGE_PAY = 0.3               # destek: bölge altının %0,3 altı = bozuldu
YAKIN = 1.0                   # kırılım: seviyeye %1 yaklaşma
IPTAL = 0.5                   # kırılım: seviyenin %0,5 altında saatlik kapanış = sahte
BEKLE_GUN = 2                 # kırılım: sinyal gününden sonra kaç işlem günü izlenir
UFUK = 5
ORAN_MIN = 30.0
T_MIN = 2.0
KILIT_BAS = pd.Timestamp("2025-12-01")
GELISTIRME_BIT = pd.Timestamp("2025-11-30")
SATIRLAR = []


def yaz(s=""):
    print(s, flush=True)
    SATIRLAR.append(str(s))


def yz(x, b=2):
    return "—" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:+.{b}f}".replace(".", ",")


def gun_t(fark, gunler):
    v = pd.DataFrame({"g": gunler, "v": fark}).dropna()
    gm = v.groupby("g")["v"].mean()
    if len(gm) < 3 or gm.std(ddof=1) == 0:
        return np.nan, len(gm)
    return gm.mean() / (gm.std(ddof=1) / np.sqrt(len(gm))), len(gm)


def donemler(bas, bit):
    orta = bas + (GELISTIRME_BIT - bas) / 2
    return {"Y1": (bas, orta), "Y2": (orta + pd.Timedelta(days=1), GELISTIRME_BIT), "KL": (KILIT_BAS, bit)}


def degerlendir(ad, d, eski_ad, yeni_ad):
    """d: gun, eski, yeni, alindi, eski1, yeni1 kolonları (sinyal başına, % ve maliyet sonrası)."""
    d = d.dropna(subset=["eski", "yeni"]).copy()
    d["fark"] = d["yeni"] - d["eski"]
    bas, bit = d["gun"].min(), d["gun"].max()
    dn = donemler(bas, bit)

    def blok(x):
        t, ng = gun_t(x["fark"].to_numpy(), x["gun"].to_numpy())
        al = x[x["alindi"]]
        alma = x[~x["alindi"]]
        return dict(n=len(x), ng=ng, eski=x["eski"].mean(), yeni=x["yeni"].mean(), fark=x["fark"].mean(), t=t,
                    oran=x["alindi"].mean() * 100, al_eski=al["eski"].mean(), al_yeni=al["yeni"].mean(), alma_eski=alma["eski"].mean(),
                    eski1=x["eski1"].mean(), yeni1=x["yeni1"].mean())

    def yazblok(baslik, b):
        yaz(f"━━━ {baslik} ━━━")
        yaz(f"  sinyal {b['n']} ({b['ng']} gün) · alınan %{b['oran']:.0f}".replace(".", ","))
        yaz(f"  sinyal başına 5. gün: {eski_ad} {yz(b['eski'])}% · {yeni_ad} {yz(b['yeni'])}% · fark {yz(b['fark'])} puan (gün bazlı t={yz(b['t'], 1)})")
        yaz(f"  bilgi · 1. gün: {eski_ad} {yz(b['eski1'])}% · {yeni_ad} {yz(b['yeni1'])}%")
        yaz(f"  bilgi · alınanlar: {eski_ad} {yz(b['al_eski'])}% → {yeni_ad} {yz(b['al_yeni'])}% · alınmayanların {eski_ad} sonucu {yz(b['alma_eski'])}%")

    yaz("")
    yaz(f"████ {ad} ████")
    r = {}
    for k, baslik in (("Y1", "GELİŞTİRME 1. yarı"), ("Y2", "GELİŞTİRME 2. yarı")):
        x = d[(d["gun"] >= dn[k][0]) & (d["gun"] <= dn[k][1])]
        r[k] = blok(x)
        yazblok(f"{baslik} {dn[k][0]:%Y-%m-%d} → {dn[k][1]:%Y-%m-%d}", r[k])
    r["TUM"] = blok(d)
    yazblok(f"TÜM DÖNEM {bas:%Y-%m-%d} → {bit:%Y-%m-%d}", r["TUM"])
    x = d[d["gun"] >= dn["KL"][0]]
    r["KL"] = blok(x)
    yazblok(f"🔒 KİLİTLİ {dn['KL'][0]:%Y-%m-%d} → {bit:%Y-%m-%d} (en sonda okunur)", r["KL"])

    iyi = [r[k]["fark"] > 0 for k in ("Y1", "Y2", "KL")]
    o1 = r["TUM"]["fark"] > 0 and sum(iyi) >= 2
    o2 = r["TUM"]["t"] >= T_MIN
    o3 = r["TUM"]["oran"] >= ORAN_MIN
    gecti = o1 and o2 and o3
    yaz(f"  KARAR: Ö1 yeni daha iyi: tüm {'✅' if r['TUM']['fark'] > 0 else '❌'}, dönem {sum(iyi)}/3 "
        f"(Y1 {'✅' if iyi[0] else '❌'} Y2 {'✅' if iyi[1] else '❌'} kilitli {'✅' if iyi[2] else '❌'}) {'✅' if o1 else '❌'} · "
        f"Ö2 t={yz(r['TUM']['t'], 1)} ≥ 2 {'✅' if o2 else '❌'} · Ö3 alınan %{r['TUM']['oran']:.0f} ≥ 30 {'✅' if o3 else '❌'}"
        f" → {'GEÇTİ (kural adayı)' if gecti else 'GEÇMEDİ (fikir elendi)'}")
    return gecti


# ------------------------------------------------------------------ DESTEK
def destek():
    d = pd.read_csv(os.path.join(RAPOR, "lab_destek_sinyaller.csv.gz"), low_memory=False)
    d = d[d["grup"].isin(["guclu", "notr"]) & d["destek_alt"].notna() & d["r_gun"].notna()].copy()
    d["gun"] = pd.to_datetime(d["gun"])
    kapanis = d["giris"] * (1 + d["r_gun"] / 100)
    al = kapanis >= d["destek_alt"] * (1 - BOLGE_PAY / 100)
    out = pd.DataFrame({
        "gun": d["gun"],
        "eski": d[f"r_k{UFUK}"] - MALIYET,
        "yeni": np.where(al, d[f"s_k{UFUK}"] - MALIYET, 0.0),
        "eski1": d["r_k1"] - MALIYET,
        "yeni1": np.where(al, d["s_k1"] - MALIYET, 0.0),
        "alindi": al.to_numpy(),
    })
    out.loc[d[f"s_k{UFUK}"].isna().to_numpy(), "yeni"] = np.nan
    yaz(f"Destek: {len(d)} sinyal (zayıf hariç) · eski = sinyal anında al · yeni = gün sonu desteğin üstündeyse kapanışta al")
    return degerlendir("DESTEK · gün sonunda tutarsa al", out, "hemen", "bekle")


# ------------------------------------------------------------------ KIRILIM
def _indir(s):
    import laboratuvar as LK
    try:
        h, g = LK.indir(s, "60m"), LK.indir(s, "1d")
        if h is None or g is None:
            return s, None, None
        return s, LK.saatlik_duzelt(h, g), g
    except Exception:  # noqa: BLE001
        return s, None, None


def kirilim_sinyal(r, h, gk):
    """r: sinyal satırı · h: saatlik (İstanbul) · gk: günlük kapanış (tarih index). Döner: (alındı, yeni5, yeni1, not)."""
    gun = pd.Timestamp(r["gun"])
    if gun not in gk.index:
        return False, np.nan, np.nan, "gun_yok"
    i = gk.index.get_loc(gun)
    if i + UFUK >= len(gk):
        return False, np.nan, np.nan, "veri_az"
    hn = h.index.tz_localize(None)
    blok_bit = gun + pd.Timedelta(hours={8: 12, 12: 16}.get(int(r["mum"]), 24))
    blok = h[(hn >= gun + pd.Timedelta(hours=int(r["mum"]))) & (hn < blok_bit)]
    if len(blok) == 0 or abs(float(blok["Close"].iloc[-1]) / r["giris"] - 1) > 0.02:
        return False, np.nan, np.nan, "uyumsuz"          # düzeltme farkı: sinyal fiyatı tutmuyor
    son_gun = gk.index[i + BEKLE_GUN]
    izle = h[(hn >= blok_bit) & (hn < son_gun + pd.Timedelta(days=1))]
    sev = float(r["cizgi"])
    for t_, m in izle.iterrows():
        c, lo = float(m["Close"]), float(m["Low"])
        if c < sev * (1 - IPTAL / 100):
            return False, 0.0, 0.0, "sahte"
        if lo <= sev * (1 + YAKIN / 100) and c >= sev:
            gt = t_.tz_localize(None).normalize()
            # sonuç: sinyal gününden sonraki 5. ve 1. işlem günü kapanışı (alış o günden sonra olduysa 1. gün = alış günü kapanışı)
            y5 = (float(gk.iloc[i + UFUK]) / c - 1) * 100 - MALIYET
            j1 = max(i + 1, gk.index.get_loc(gt) if gt in gk.index else i + 1)
            y1 = (float(gk.iloc[j1]) / c - 1) * 100 - MALIYET
            return True, y5, y1, "geri_test"
    return False, 0.0, 0.0, "kacti"


def kirilim():
    k = pd.read_csv(os.path.join(RAPOR, "lab_kirilim_sinyaller.csv.gz"), low_memory=False)
    k = k[k["kademe"].isin(["guclu", "hacimsiz"]) & (k["grup"] != "zayif") & k[f"r_k{UFUK}"].notna() & k["cizgi"].notna()].copy()
    semboller = sorted(k["sembol"].unique())
    t0 = time.time()
    veri = {}
    with ThreadPoolExecutor(8) as ex:
        for n, (s, h, g) in enumerate(ex.map(_indir, semboller), 1):
            if h is not None:
                gk = g["Close"].copy()
                gk.index = gk.index.tz_localize(None).normalize()
                veri[s] = (h, gk[~gk.index.duplicated(keep="last")])
            if n % 50 == 0:
                print(f"  {n}/{len(semboller)} hisse · {time.time() - t0:.0f} sn", flush=True)
    sat, notlar = [], {}
    for _, r in k.iterrows():
        if r["sembol"] not in veri:
            notlar["veri_yok"] = notlar.get("veri_yok", 0) + 1
            continue
        h, gk = veri[r["sembol"]]
        al, y5, y1, nt = kirilim_sinyal(r, h, gk)
        notlar[nt] = notlar.get(nt, 0) + 1
        if nt in ("gun_yok", "veri_az", "uyumsuz"):
            continue
        sat.append(dict(gun=pd.Timestamp(r["gun"]), eski=r[f"r_k{UFUK}"] - MALIYET, yeni=y5,
                        eski1=r["r_k1"] - MALIYET, yeni1=y1, alindi=al))
    out = pd.DataFrame(sat)
    yaz(f"Kırılım: {len(k)} sinyal (🚀+🔸, zayıf hariç) · {len(veri)}/{len(semboller)} hissenin saatlik verisi · {time.time() - t0:.0f} sn")
    yaz("  sonuç dağılımı: " + " · ".join(f"{a} {b}" for a, b in sorted(notlar.items(), key=lambda x: -x[1])))
    yaz("  (geri_test = alındı · sahte = önce seviyenin altına kapandı · kacti = 2 günde seviyeye dönmedi · uyumsuz/veri_az/gun_yok = hesap dışı)")
    return degerlendir("KIRILIM · geri testi al", out, "hemen", "geri test")


def main():
    t0 = time.time()
    hangi = sys.argv[1] if len(sys.argv) > 1 else "ikisi"
    yaz(f"Giriş anı laboratuvarı (lab-g1) — {dt.date.today()} · maliyet %0,3 gidiş-dönüş · ufuk {UFUK}. işlem günü kapanışı")
    if hangi in ("ikisi", "destek"):
        destek()
    if hangi in ("ikisi", "kirilim"):
        kirilim()
    yaz("")
    yaz("Not: piyasanın gün içi hareketi ayıklanmadı; sonuçlar sinyal başına ortalama (portföy değil). Bugünkü hisse listesi.")
    yaz(f"Süre: {(time.time() - t0) / 60:.1f} dk")
    os.makedirs(RAPOR, exist_ok=True)
    with open(os.path.join(RAPOR, "lab_giris_ozet.txt" if hangi == "ikisi" else f"lab_giris_{hangi}_ozet.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(SATIRLAR) + "\n")
    tok, sohbet = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if tok and sohbet:
        try:
            import requests
            requests.post(f"https://api.telegram.org/bot{tok}/sendMessage",
                          data={"chat_id": sohbet, "text": "🧪⏳ Giriş anı laboratuvarı bitti. Ayrıntı: raporlar/lab_giris_ozet.txt"}, timeout=20)
        except Exception as e:  # noqa: BLE001
            print("telegram hatası:", e)


if __name__ == "__main__":
    main()
