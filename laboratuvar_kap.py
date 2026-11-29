# -*- coding: utf-8 -*-
"""
🧪📰 KAP laboratuvarı (lab-kap2, 29 Kasım 2026 gece) — canlı botlara DOKUNMAZ.

Ne yapar:
  1) KAP'tan son ~2 yılın TÜM bildirimlerini gün gün çeker (tek sorguda tüm şirketler; günlük ~300).
  2) Bildirimleri haber türlerine ayırır (bilanço, geri alım, içeriden alım/satım, yeni iş, bedelsiz,
     bedelli/tahsisli, devre kesici, yakın izleme, tedbir, kâr payı ...). Yalnız hisseler.txt'deki hisseler.
  3) OLAY ÇALIŞMASI: her haber için "tepki günü" (seans içinde/öncesinde yayımlandıysa aynı gün,
     18:00'den sonra ya da tatilde yayımlandıysa sonraki işlem günü) ve sonrasındaki 1/3/5/10 işlem günü.
       tepki  = tepki günü getirisi (önceki kapanıştan)        -> haberin ilk etkisi
       sonra  = tepki günü KAPANIŞINDAN N gün sonraya getiri  -> haberi gördükten sonra girilseydi
     Hepsi aynı günün tüm (likit) hisselerinin ortalamasına göre FARK olarak da verilir.
  4) SİNYALLERLE BİRLEŞİM: laboratuvarın kırılım ve destek sinyal tablolarındaki her sinyal için,
     sinyal günü SEANS AÇILMADAN ÖNCE (09:55) yayımlanmış haberlere bakılır (son 30 gün / son 5 gün).
     Böylece "o anda bilinmeyen haberi kullanma" hatası olmaz. Sinyal sonuçları (s_k5, fe_k5, s_k10)
     haberli / habersiz karşılaştırılır.

Sınırlar: bugünkü hisse listesi; Yahoo günlük verisi (bedelsiz düzeltmesi Yahoo'nun); KAP özetleri kısa
(içeriden işlemin yönü yalnız özette yazıyorsa bulunur). Gün bazlı t-değeri (aynı günün olayları bağımsız değil).

Çıktı: raporlar/lab_kap_ozet.txt, raporlar/lab_kap_olaylar.csv.gz (sınıflanmış olaylar, küçük tablo).
Ham KAP tablosu depoya yazılmaz; GitHub'da "artifact" olarak 7 gün saklanır.
"""
import datetime as dt
import os
import re
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd

BAS_TARIH = dt.date(2024, 12, 1)        # sinyaller Ocak 2025'te başlıyor; 30 günlük geriye bakış için
UFUK = (1, 3, 5, 10)
GUCLU_TEPKI = 3.0                        # tepki farkı ≥ +%3 "güçlü olumlu", ≤ −%3 "güçlü olumsuz"
LIKIDITE_MIN = 5e6                       # önceki 20 gün ort. işlem tutarı (TL)
KAPANIS_SAATI = 18                       # bu saatten sonra yayımlanan haber ertesi işlem günü fiyatlanır
SEANS_ONCESI = dt.time(9, 55)            # sinyal birleşiminde: sinyal günü bu saatten önce yayımlanmış olmalı
RAPOR = "raporlar"
SATIRLAR = []


def yaz(s=""):
    print(s, flush=True)
    SATIRLAR.append(str(s))


def _yz(x, b=2):
    return "—" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:+.{b}f}".replace(".", ",")


# ------------------------------------------------------------------ 1) KAP
def kap_gun_cek(gun):
    """Bir günün tüm KAP bildirimleri (ham sözlükler). Hata olursa 3 deneme."""
    from kap_client import Kap
    from kap_client._endpoints import MEMBER_DISCLOSURE_QUERY_URL, MemberDisclosureQueryBody
    global _KAP
    if "_KAP" not in globals():
        _KAP = Kap(timeout=60)
        _KAP.__enter__()
    govde = MemberDisclosureQueryBody(fromDate=str(gun), toDate=str(gun))
    for deneme in range(3):
        try:
            return _KAP._require_http().post(MEMBER_DISCLOSURE_QUERY_URL, govde) or []
        except Exception as e:  # noqa: BLE001
            hata = e
            time.sleep(3 * (deneme + 1))
    # oturumu yenile (KAP bir süre engellemiş olabilir)
    try:
        _KAP.__exit__(None, None, None)
    except Exception:  # noqa: BLE001
        pass
    _KAP = Kap(timeout=60)
    _KAP.__enter__()
    raise hata


def kap_hepsi(bas, bit):
    satirlar, dolu = [], []
    gunler = [bas + dt.timedelta(days=i) for i in range((bit - bas).days + 1)]
    bekleyen = list(gunler)
    t0 = time.time()
    for tur_no, bekle in enumerate((0, 60, 180, 300)):
        if not bekleyen:
            break
        if bekle:
            print(f"  {len(bekleyen)} gün başarısız; {bekle} sn bekleyip tekrar ({tur_no}. tekrar)", flush=True)
            time.sleep(bekle)
        kalan = []
        for i, gun in enumerate(bekleyen):
            try:
                r = kap_gun_cek(gun)
                if len(r) >= 2000:
                    dolu.append(str(gun))
                for x in r:
                    satirlar.append({
                        "yayin": x.get("publishDate"),
                        "kodlar": x.get("stockCodes") or "",
                        "konu": x.get("subject") or "",
                        "ozet": (x.get("summary") or "").strip()[:300],
                        "sinif": x.get("disclosureClass") or "",
                    })
            except Exception:  # noqa: BLE001
                kalan.append(gun)
            if (i + 1) % 50 == 0:
                print(f"  KAP: {i + 1}/{len(bekleyen)} gün · {len(satirlar)} bildirim · başarısız {len(kalan)} · {time.time() - t0:.0f} sn", flush=True)
            time.sleep(0.15)
        bekleyen = kalan
    hatali = [str(g) for g in bekleyen]
    df = pd.DataFrame(satirlar)
    if len(df):
        df["zaman"] = pd.to_datetime(df["yayin"], dayfirst=True, errors="coerce", format="mixed").astype("datetime64[ns]")
        df = df.dropna(subset=["zaman"])
    return df, hatali, dolu


# ------------------------------------------------------------------ 2) sınıflama
def _kucuk(s):
    return (s or "").replace("İ", "i").replace("I", "ı").lower()


def tur_bul(konu, ozet):
    """(tur, yon). Bilinmeyen -> ('diger', '')."""
    k, o = _kucuk(konu), _kucuk(ozet)
    ko = k + " | " + o
    if "fon" in k and "finansal rapor" in k:
        return "diger", ""
    if k.startswith("finansal rapor") or k == "finansal rapor":
        return "bilanco", ""
    if "devre kesici" in k:
        return "devre_kesici", ""
    if "pazar değişikliği" in k or "pazar degisikligi" in k:
        return ("yakin_izleme", "") if "yakın izleme" in o or "yakin izleme" in o else ("pazar_degisikligi", "")
    if any(t in ko for t in ("brüt takas", "tek fiyat", "kredili işlem", "açığa satış yasa", "emir paketi", "tedbir")):
        return "tedbir", ""
    if "geri alın" in k or "geri alım" in k:
        return ("geri_alim_bitti", "") if any(t in o for t in ("sonlandır", "tamamlan", "bitiş")) else ("geri_alim", "")
    if "pay alım satım bildirimi" in k:
        alim = bool(re.search(r"\balım|\balımı|\balış|satın al", o))
        satis = bool(re.search(r"\bsatış|\bsatışı|\bsatım", o))
        return "iceriden", ("alim" if alim and not satis else "satis" if satis and not alim else "belirsiz")
    if "yeni iş ilişkisi" in k:
        return "yeni_is", ""
    if "sermaye artırımı" in k or "sermaye artirimi" in k:
        if "bedelsiz" in o or "iç kaynak" in o:
            return "bedelsiz", ""
        if "tahsisli" in o:
            return "tahsisli", ""
        if "bedelli" in o or "rüçhan" in o:
            return "bedelli", ""
        return "sermaye_diger", ""
    if "olağan dışı fiyat" in k or "olağandışı fiyat" in k:
        return "olagandisi", ""
    if "ihale süreci" in k:
        return "ihale", ""
    if "spk işlem yasağı" in k:
        return "spk_islem_yasagi", ""
    if "kar payı" in k or "kâr payı" in k:
        return "kar_payi", ""
    if "haber ve söylenti" in k:
        return "haber_soylenti", ""
    if "kredi derecelendirme" in k:
        return "kredi_notu", ""
    if "finansal duran varlık" in k or "maddi duran varlık" in k:
        return "varlik_edinimi", ""
    if "birleşme" in ko or "bölünme" in k:
        return "birlesme", ""
    if "özel durum açıklaması" in k:
        return "ozel_durum", ""
    return "diger", ""


KOD_RE = re.compile(r"\b([A-Z0-9]{3,6})\.E\b")


def siniflandir(ham, semboller):
    olay, cozulmeyen = [], Counter()
    for r in ham.itertuples(index=False):
        tur, yon = tur_bul(r.konu, r.ozet)
        if tur == "diger":
            continue
        kodlar = [c.strip().upper() for c in re.split(r"[,;\s]+", r.kodlar or "") if c.strip()]
        if not kodlar:
            kodlar = KOD_RE.findall(r.ozet or "")
        kodlar = [c for c in kodlar if c in semboller]
        if not kodlar:
            cozulmeyen[tur] += 1
            continue
        for c in dict.fromkeys(kodlar):
            olay.append({"zaman": r.zaman, "hisse": c, "tur": tur, "yon": yon, "konu": r.konu[:60], "ozet": (r.ozet or "")[:120]})
    return pd.DataFrame(olay), cozulmeyen


# ------------------------------------------------------------------ 3) fiyatlar
def fiyat_indir(semboller):
    import yfinance as yf

    def tek(s):
        for deneme in range(3):
            try:
                df = yf.Ticker(s + ".IS").history(start=str(BAS_TARIH - dt.timedelta(days=60)), interval="1d", auto_adjust=True)
                if df is not None and len(df):
                    df = df[["Close", "Volume"]].dropna()
                    df.index = df.index.tz_localize(None).normalize() if df.index.tz is not None else df.index.normalize()
                    return s, df[~df.index.duplicated(keep="last")]
            except Exception:  # noqa: BLE001
                pass
            time.sleep(2 * (deneme + 1))
        return s, None

    with ThreadPoolExecutor(8) as ex:
        sonuc = dict(ex.map(tek, semboller))
    C = pd.DataFrame({s: d["Close"] for s, d in sonuc.items() if d is not None}).sort_index()
    V = pd.DataFrame({s: d["Close"] * d["Volume"] for s, d in sonuc.items() if d is not None}).reindex(C.index)
    return C, V


def matrisler(C, V):
    R1 = (C / C.shift(1) - 1) * 100
    R1 = R1.where(R1.abs() <= 21)
    lik = V.rolling(20, min_periods=10).mean().shift(1) >= LIKIDITE_MIN
    F = {}
    for n in UFUK:
        f = (C.shift(-n) / C - 1) * 100
        F[n] = f.where(f.abs() < 10.5 * n + 1)
    bench1 = R1.where(lik).mean(axis=1)
    benchF = {n: F[n].where(lik).mean(axis=1) for n in UFUK}
    return R1, F, lik, bench1, benchF


def tepki_gunu(zamanlar, gunler):
    """Haber zamanı -> (tepki günü, önceki işlem günü). 18:00'den sonra ya da tatilde -> sonraki işlem günü."""
    gunler = pd.DatetimeIndex(gunler).astype("datetime64[ns]")
    z = pd.to_datetime(zamanlar).astype("datetime64[ns]")
    d0 = z.dt.normalize().to_numpy()
    sonra = (z.dt.hour >= KAPANIS_SAATI).to_numpy()
    pos = np.where(sonra, gunler.searchsorted(d0, "right"), gunler.searchsorted(d0, "left"))
    ok = (pos < len(gunler)) & (pos >= 1)
    vals = np.full(len(z), np.datetime64("NaT"), dtype="datetime64[ns]")
    vals[ok] = gunler.to_numpy()[pos[ok]]
    return pd.Series(vals, index=z.index)


def olay_olc(ol, C, R1, F, lik, bench1, benchF):
    ol = ol.copy()
    ol["r"] = tepki_gunu(ol["zaman"], C.index)
    ol = ol.dropna(subset=["r"])
    ol = ol[ol["hisse"].isin(C.columns)]
    # aynı hisse + tür + tepki günü -> tek olay
    ol = ol.sort_values("zaman").drop_duplicates(["hisse", "tur", "r"], keep="first")
    # "ilk": aynı hissede aynı türden önceki 30 günde olay yok (tekrarlayan günlük bildirimler için)
    ol["onceki"] = ol.groupby(["hisse", "tur"])["r"].shift(1)
    ol["ilk"] = ol["onceki"].isna() | ((ol["r"] - ol["onceki"]).dt.days > 30)
    ri = C.index.get_indexer(pd.DatetimeIndex(ol["r"]))
    ci = C.columns.get_indexer(ol["hisse"])
    gecerli = (ri >= 0) & (ci >= 0)

    def al(M):
        a = M.reindex(index=C.index, columns=C.columns).to_numpy(dtype=float)
        out = np.full(len(ri), np.nan)
        out[gecerli] = a[ri[gecerli], ci[gecerli]]
        return out

    ol["likit"] = al(lik.astype(float)) == 1.0
    ol["tepki"] = al(R1)
    ol["tepki_fark"] = ol["tepki"] - ol["r"].map(bench1).to_numpy()
    for n in UFUK:
        ol[f"m_k{n}"] = al(F[n])
        ol[f"f_k{n}"] = ol[f"m_k{n}"] - ol["r"].map(benchF[n]).to_numpy()
    ol["gun"] = ol["r"].dt.strftime("%Y-%m-%d")
    ol["tepki_ani"] = (ol["r"] + pd.Timedelta(hours=18, minutes=15)).astype("datetime64[ns]")   # tepki ancak bu andan sonra bilinir
    return ol


# ------------------------------------------------------------------ ölçü yardımcıları
def gun_bazli(seri, gunler):
    v = pd.DataFrame({"g": gunler, "v": seri}).dropna()
    if len(v) < 20:
        return None
    gm = v.groupby("g")["v"].mean()
    if len(gm) < 10 or gm.std(ddof=1) == 0:
        return None
    return len(v), len(gm), gm.mean(), gm.mean() / (gm.std(ddof=1) / np.sqrt(len(gm)))


def kisa(d, kolon):
    r = gun_bazli(d[kolon], d["gun"]) if len(d) else None
    return "—" if r is None else f"{_yz(r[2])} (t={_yz(r[3], 1)})"


def olay_satiri(ad, d):
    r = gun_bazli(d["f_k5"], d["gun"])
    if r is None:
        return f"  {ad}: n={len(d)} (az)"
    return (f"  {ad}: n={len(d)} ({r[1]} gün) · tepki {kisa(d, 'tepki_fark')} · sonra 1g {kisa(d, 'f_k1')} · "
            f"3g {kisa(d, 'f_k3')} · 5g {kisa(d, 'f_k5')} · 10g {kisa(d, 'f_k10')}")


def yari_satiri(d, orta):
    a, b = d[d["r"] < orta], d[d["r"] >= orta]
    return f"      yarılar 5g: {kisa(a, 'f_k5')} / {kisa(b, 'f_k5')} · 10g: {kisa(a, 'f_k10')} / {kisa(b, 'f_k10')} · mutlak 10g {kisa(d, 'm_k10')}"


# ------------------------------------------------------------------ 4) sinyallerle birleşim
def sinyal_oku(yol):
    if not os.path.exists(yol):
        return None
    s = pd.read_csv(yol)
    if "likit" in s:
        s = s[s["likit"] == True]  # noqa: E712
    s["sembol"] = s["sembol"].astype(str)
    s["gun_dt"] = pd.to_datetime(s["gun"]).astype("datetime64[ns]")
    s["bilgi_ani"] = s["gun_dt"] + pd.Timedelta(hours=SEANS_ONCESI.hour, minutes=SEANS_ONCESI.minute)
    return s.reset_index(drop=True)


def birlestir(s, ol, tur, ad_ek="", filtre=None, anahtar="zaman"):
    """Her sinyal için: bilgi anından ÖNCE bilinen son <tur> olayının yaşı (gün) + o olayın tepki farkı.
    anahtar="zaman": haberin yayın anı (haberin VARLIĞI için) · "tepki_ani": tepki günü kapanışı (TEPKİYE göre ayırırken).
    tur=None -> tüm türler."""
    e = ol if tur is None else ol[ol["tur"] == tur]
    if filtre is not None:
        e = e[filtre(e)]
    e = e[["hisse", anahtar, "tepki_fark"]].astype({anahtar: "datetime64[ns]"}).sort_values(anahtar).rename(columns={"hisse": "sembol", anahtar: "o_zaman", "tepki_fark": "o_tepki"})
    s = s.assign(bilgi_ani=s["bilgi_ani"].astype("datetime64[ns]"))
    s2 = s.sort_values("bilgi_ani")
    m = pd.merge_asof(s2, e, left_on="bilgi_ani", right_on="o_zaman", by="sembol", direction="backward", allow_exact_matches=False)
    m = m.set_index(s2.index).reindex(s.index)
    yas = (s["bilgi_ani"] - m["o_zaman"]).dt.total_seconds() / 86400
    return yas, m["o_tepki"]


def plasebo_yap(ol, tohum=7):
    """Aynı tarihlerdeki haberler rastgele başka hisselere dağıtılır (tür ve zaman aynı kalır).
    Gerçek sonuç bundan belirgin ayrılmıyorsa tesadüf sayılır."""
    rng = np.random.default_rng(tohum)
    p = ol.copy()
    hisseler = ol["hisse"].unique()
    p["hisse"] = rng.choice(hisseler, size=len(p))
    return p


MAT = {}


def kotu_haber_raporu(s, ol, on_ek):
    """Son ~10 işlem gününde sert düşüş (tüm hisselere göre ≤ −%3'lük bir gün) KAP haberiyle mi, habersiz mi?
    Haber tepkisi yalnız tepki günü kapanışından sonra bilinmiş sayılır (anahtar=tepki_ani)."""
    if "R1" not in MAT:
        return
    D = MAT["R1"].sub(MAT["bench1"], axis=0)
    dmin = D.rolling(10, min_periods=3).min().shift(1)            # sinyal gününden ÖNCEKİ 10 işlem günü
    dmax = D.rolling(10, min_periods=3).max().shift(1)
    ri = dmin.index.get_indexer(pd.DatetimeIndex(s["gun_dt"]))
    ci = dmin.columns.get_indexer(s["sembol"])
    ok = (ri >= 0) & (ci >= 0)
    mn = np.full(len(s), np.nan)
    mx = np.full(len(s), np.nan)
    mn[ok] = dmin.to_numpy()[ri[ok], ci[ok]]
    mx[ok] = dmax.to_numpy()[ri[ok], ci[ok]]
    haber_turu = ~ol["tur"].isin(["devre_kesici", "olagandisi"])
    yas_k, _ = birlestir(s, ol, None, filtre=lambda e: haber_turu.reindex(e.index) & (e["tepki_fark"] <= -GUCLU_TEPKI), anahtar="tepki_ani")
    yas_i, _ = birlestir(s, ol, None, filtre=lambda e: haber_turu.reindex(e.index) & (e["tepki_fark"] >= GUCLU_TEPKI), anahtar="tepki_ani")
    kotu = (yas_k <= 14).to_numpy()
    iyi = (yas_i <= 14).to_numpy()
    sert = mn <= -GUCLU_TEPKI
    yuk = mx >= GUCLU_TEPKI
    orta = s["gun_dt"].min() + (s["gun_dt"].max() - s["gun_dt"].min()) / 2
    yaz(f"  {on_ek}— son 10 işlem günü: sert düşüş/yükseliş (tüm hisselere göre ±%3 gün) × KAP haberi —")
    for etiket, kosul in (("sert düşüş + KÖTÜ HABER", sert & kotu), ("sert düşüş, haber YOK", sert & ~kotu),
                          ("sert düşüş yok", ~sert & ~np.isnan(mn)), ("sert yükseliş + İYİ HABER", yuk & iyi),
                          ("sert yükseliş, haber YOK", yuk & ~iyi)):
        g = s[kosul]
        if len(g) < 20:
            yaz(f"  {on_ek}{etiket}: n={len(g)} (az)")
            continue
        a, b = g[g["gun_dt"] < orta], g[g["gun_dt"] >= orta]
        kotu5 = (g["s_k5"] < -5).mean() * 100
        yaz(f"  {on_ek}{etiket}: n={len(g)} · 5g {kisa(g, 's_k5')} · fark {kisa(g, 'fe_k5')} · 10g {kisa(g, 's_k10')} · "
            f"−%5'ten kötü %{kotu5:.0f} · yarılar fark {kisa(a, 'fe_k5')} / {kisa(b, 'fe_k5')}")


def sinyal_raporu(ad, s, ol):
    if s is None:
        yaz(f"(sinyal tablosu yok: {ad})")
        return
    yaz("")
    yaz(f"━━━ {ad.upper()} SİNYALLERİ × KAP (n={len(s)}) — sinyal günü seans öncesine kadar yayımlanmış haberler ━━━")
    yaz("  sütunlar: n · kapanıştan 5g mutlak · 5g tüm hisselere göre fark (fe_k5) · 10g mutlak")
    yaz("  🎲 plasebo = aynı haberler rastgele hisselere dağıtılmış; gerçek satır plasebodan belirgin farklı değilse tesadüf say")
    pl = [plasebo_yap(ol, t) for t in (7, 8, 9)]
    tum = s
    yaz(f"  TÜM: n={len(tum)} · 5g {kisa(tum, 's_k5')} · fark {kisa(tum, 'fe_k5')} · 10g {kisa(tum, 's_k10')}")
    turler = ["bilanco", "geri_alim", "iceriden", "yeni_is", "ozel_durum", "bedelsiz", "bedelli", "tahsisli",
              "devre_kesici", "yakin_izleme", "tedbir", "kar_payi", "spk_islem_yasagi", "haber_soylenti", "varlik_edinimi"]
    for tur in turler:
        if (ol["tur"] == tur).sum() == 0:
            continue
        yas, tep = birlestir(s, ol, tur)
        for pencere in (5, 30):
            var = yas <= pencere
            g = s[var]
            if len(g) < 20:
                continue
            yaz(f"  {tur:<17} son {pencere:>2}g VAR: n={len(g):>5} · 5g {kisa(g, 's_k5')} · fark {kisa(g, 'fe_k5')} · 10g {kisa(g, 's_k10')}")
        yok = s[~(yas <= 30)]
        yaz(f"  {'':<17}       YOK(30g): n={len(yok):>5} · 5g {kisa(yok, 's_k5')} · fark {kisa(yok, 'fe_k5')}")
        pv = []
        for p in pl:
            py, _ = birlestir(s, p, tur)
            r = gun_bazli(s.loc[py <= 30, "fe_k5"], s.loc[py <= 30, "gun"])
            if r is not None:
                pv.append(r[2])
        if pv:
            yaz(f"  {'':<17}  🎲 plasebo 30g fark: " + " / ".join(_yz(v) for v in pv))
    # içeriden alım ayrı
    yas, _ = birlestir(s, ol, "iceriden", filtre=lambda e: e["yon"] == "alim")
    g = s[yas <= 30]
    yaz(f"  içeriden ALIM son 30g: n={len(g)} · 5g {kisa(g, 's_k5')} · fark {kisa(g, 'fe_k5')} · 10g {kisa(g, 's_k10')}")
    # bilanço sonrası tepkiye göre (son 14 takvim günü içinde açıklanmış bilanço)
    yas, tep = birlestir(s, ol, "bilanco", anahtar="tepki_ani")
    yakin = yas <= 14
    for etiket, kosul in (("bilanço sonrası GÜÇLÜ OLUMLU tepki", tep >= GUCLU_TEPKI), ("bilanço sonrası olumsuz tepki", tep <= -GUCLU_TEPKI),
                          ("bilanço sonrası nötr tepki", tep.abs() < GUCLU_TEPKI)):
        g = s[yakin & kosul]
        yaz(f"  {etiket} (≤14g): n={len(g)} · 5g {kisa(g, 's_k5')} · fark {kisa(g, 'fe_k5')} · 10g {kisa(g, 's_k10')}")
    # önümüzdeki 7 günde bilanço var mı (RİSK ölçüsü: sonuçların yayılımı)
    e = ol[ol["tur"] == "bilanco"][["hisse", "zaman"]].astype({"zaman": "datetime64[ns]"}).sort_values("zaman").rename(columns={"hisse": "sembol", "zaman": "s_zaman"})
    s2 = s.sort_values("bilgi_ani")
    m = pd.merge_asof(s2, e, left_on="bilgi_ani", right_on="s_zaman", by="sembol", direction="forward").set_index(s2.index).reindex(s.index)
    ileri = ((m["s_zaman"] - s["bilgi_ani"]).dt.total_seconds() / 86400) <= 7
    for etiket, g in (("önümüzdeki 7g bilanço VAR", s[ileri]), ("önümüzdeki 7g bilanço yok", s[~ileri])):
        sd = g["s_k5"].std()
        yaz(f"  {etiket}: n={len(g)} · 5g {kisa(g, 's_k5')} · 5g oynaklık (std) {_yz(sd, 1)} · −%5'ten kötü oranı %{(g['s_k5'] < -5).mean() * 100:.0f}")
    kotu_haber_raporu(s, ol, "")
    # güçlü hisseler içinde en önemli birkaç tür
    if "grup" in s:
        gs = s[s["grup"] == "guclu"]
        yaz(f"  [💪 güçlü] TÜM: n={len(gs)} · 5g {kisa(gs, 's_k5')} · fark {kisa(gs, 'fe_k5')}")
        for tur in ("bilanco", "geri_alim", "iceriden", "yeni_is", "devre_kesici", "yakin_izleme"):
            if (ol["tur"] == tur).sum() == 0:
                continue
            yas, _ = birlestir(gs, ol, tur)
            g = gs[yas <= 30]
            if len(g) >= 20:
                pv = []
                for p in pl:
                    py, _ = birlestir(gs, p, tur)
                    r = gun_bazli(gs.loc[py <= 30, "fe_k5"], gs.loc[py <= 30, "gun"])
                    if r is not None:
                        pv.append(_yz(r[2]))
                yaz(f"  [💪 güçlü] {tur} son 30g: n={len(g)} · 5g {kisa(g, 's_k5')} · fark {kisa(g, 'fe_k5')} · 🎲 {' / '.join(pv)}")
        kotu_haber_raporu(gs, ol, "[💪 güçlü] ")


# ------------------------------------------------------------------ ana akış
def main(kap_fonk=None, fiyat_fonk=None, bugun=None, sembol_dosya="hisseler.txt"):
    t0 = time.time()
    bugun = bugun or dt.date.today()
    semboller = sorted(set(open(sembol_dosya, encoding="utf-8").read().split()))
    yaz(f"KAP laboratuvarı (lab-kap2) — {bugun} · {len(semboller)} hisse · {BAS_TARIH} → {bugun}")

    global kap_gun_cek
    if kap_fonk is not None:
        kap_gun_cek = kap_fonk
    ham, hatali, dolu = kap_hepsi(BAS_TARIH, bugun)
    yaz(f"KAP: {len(ham)} bildirim · hatalı gün {len(hatali)} · 2000 sınırına dayanan gün {len(dolu)} ({time.time() - t0:.0f} sn)")
    if hatali:
        yaz("  hatalı günler: " + ", ".join(hatali[:20]))
    if dolu:
        yaz("  ⚠️ sınıra dayanan günler (eksik olabilir): " + ", ".join(dolu[:20]))
    os.makedirs("lab_kap", exist_ok=True)
    ham.to_csv("lab_kap/kap_ham.csv.gz", index=False)

    ol, cozulmeyen = siniflandir(ham, set(semboller))
    yaz(f"Sınıflanan olay: {len(ol)} · hisse kodu bulunamayan: {dict(cozulmeyen)}")

    C, V = (fiyat_fonk or fiyat_indir)(semboller)
    yaz(f"Fiyat: {C.shape[1]} hisse × {C.shape[0]} gün ({time.time() - t0:.0f} sn)")
    R1, F, lik, bench1, benchF = matrisler(C, V)
    MAT.update(R1=R1, bench1=bench1)
    ol = olay_olc(ol, C, R1, F, lik, bench1, benchF)
    ol = ol[ol["likit"]]
    orta = ol["r"].min() + (ol["r"].max() - ol["r"].min()) / 2

    yaz("")
    yaz("━━━ 1) HABER SONRASI (olay çalışması) — tüm hisselere göre FARK, % ━━━")
    yaz("  tepki = tepki günü (haber fiyatlanırken) · sonra Ng = tepki günü kapanışından N gün (haberi görüp girseydin)")
    for tur, g in sorted(ol.groupby("tur"), key=lambda x: -len(x[1])):
        yaz(olay_satiri(f"{tur}", g))
        if tur in ("geri_alim", "devre_kesici", "iceriden", "ozel_durum"):
            yaz(olay_satiri(f"{tur} · yalnız ilk (30g)", g[g["ilk"]]))
        if tur == "iceriden":
            for y in ("alim", "satis", "belirsiz"):
                yaz(olay_satiri(f"iceriden · {y}", g[g["yon"] == y]))
        if len(g) >= 100:
            yaz(yari_satiri(g, orta))
        for etiket, kosul in (("güçlü olumlu tepki", g["tepki_fark"] >= GUCLU_TEPKI), ("güçlü olumsuz tepki", g["tepki_fark"] <= -GUCLU_TEPKI)):
            gg = g[kosul]
            if len(gg) >= 30:
                yaz(olay_satiri(f"{tur} · {etiket}", gg))

    yaz("")
    yaz("━━━ 2) BİLANÇO SONRASI SÜRÜKLENME (tepkiye göre 5 grup) ━━━")
    b = ol[ol["tur"] == "bilanco"].dropna(subset=["tepki_fark"])
    if len(b) >= 50:
        b = b.assign(kova=pd.qcut(b["tepki_fark"], 5, labels=["1 en kötü", "2", "3", "4", "5 en iyi"]))
        for k, g in b.groupby("kova", observed=True):
            yaz(olay_satiri(f"tepki grubu {k} (ort. tepki {_yz(g['tepki_fark'].mean(), 1)})", g))

    s_kir = sinyal_oku(os.path.join(RAPOR, "lab_kirilim_sinyaller.csv.gz"))
    s_des = sinyal_oku(os.path.join(RAPOR, "lab_destek_sinyaller.csv.gz"))
    sinyal_raporu("kırılım", s_kir, ol)
    sinyal_raporu("destek", s_des, ol)

    yaz("")
    yaz("━━━ 3) EN SIK KAP KONULARI (sınıflama kontrolü) ━━━")
    for konu, n in Counter(ham["konu"]).most_common(60):
        yaz(f"  {n:6d}  {tur_bul(konu, '')[0]:<16} {konu[:80]}")
    yaz("")
    yaz(f"Süre: {(time.time() - t0) / 60:.1f} dk")

    os.makedirs(RAPOR, exist_ok=True)
    kolonlar = ["zaman", "hisse", "tur", "yon", "r", "ilk", "tepki_fark"] + [f"f_k{n}" for n in UFUK] + ["m_k10", "konu", "ozet"]
    cikti = ol[kolonlar].copy()
    cikti.loc[~cikti["tur"].isin(["iceriden", "yeni_is", "ozel_durum", "varlik_edinimi", "birlesme", "bedelli", "tahsisli", "bedelsiz"]), ["konu", "ozet"]] = ""
    cikti.round(3).to_csv(os.path.join(RAPOR, "lab_kap_olaylar.csv.gz"), index=False)
    with open(os.path.join(RAPOR, "lab_kap_ozet.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(SATIRLAR) + "\n")

    tok, sohbet = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if tok and sohbet:
        try:
            import requests
            requests.post(f"https://api.telegram.org/bot{tok}/sendMessage",
                          data={"chat_id": sohbet, "text": f"🧪📰 KAP laboratuvarı bitti: {len(ol)} olay. Ayrıntı: raporlar/lab_kap_ozet.txt"}, timeout=20)
        except Exception as e:  # noqa: BLE001
            print("telegram hatası:", e)


if __name__ == "__main__":
    main()
