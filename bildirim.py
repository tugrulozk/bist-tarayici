"""BIST düşen trend kırılımı + aşırı satış tepkisi bildirimi (Telegram).

app.py'den bağımsız çalışır, app.py'ye dokunmaz. GitHub Actions tarafından
seans saatlerinde 15 dakikada bir çalıştırılır.

Sabit kurallar:
- Mum: ZAMAN_DILIMI="4s" (varsayılan) ise 4 saatlik mum (TradingView ızgarası: 10:00-12:00, 12:00-16:00, 16:00-kapanış; son ~60 gün 15 dakikalık veriden,
  eskisi saatlik veriden); "1s" ise eski saatlik mum (15 dakikalık veriden tam saatlere). Aktif (kapanmamış) mum dahil, 5 dakikada bir taranır
- Düşen trend çizgisi kırılımı (🚀): en az 3 temas, eğim %3, temas yakınlığı %0,5
- Kırılım: kapanmış mum çizginin en az %0,2 üstünde kapanmış ya da aktif mum %0,5 üstünde, ve fiyat hâlâ çizgi üstünde
- Dönüş teyidi: 6 şart (yeşil mum, hacim, dip korunması, fiyat KAMA üstünde, MACD ve Wave Trend yukarı kesişimi son 5 mumda);
  k5 (28 Kas): 🚀 = hacim + yeşil mum, 🔸 = hacim yok ama yeşil mum var; 🔒📈🔵🌊 yalnız bilgi (karara girmez)
  k6 (28 Kas): zayıf hisse (6 ay göreli güç ≤ −10 puan) kırılımları bildirilmez (laboratuvar sonucu)
  k7 (6 Ara): günlük veri gün içi veriyle tutarsızsa (dünkü kapanış %15+ farklı; bozuk/donmuş veri) kırılım bildirilmez
  k8 (7 Ara): yalnız 💪 güçlü hisse (6 ay göreli güç ≥ +10) kırılımları bildirilir; nötr olanlar elenen olarak kaydedilir
  k9 (7 Ara): sinyal anında gün içinde %9,5+ yükselmiş (tavan/tavana yakın) hissenin kırılımı bildirilmez
- Fiyatın hâlâ altında kaldığı başka geçerli çizgi varsa mesaja uyarı satırı eklenir
- Aynı mesajdaki hisseler en çok teyide göre sıralanır, ilki ⭐ ile işaretlenir
- Aşırı satış tepkisi (🔻): app.py'deki beş göstergeli tarama, ekran görüntüsündeki ayarlarla
  (en az 3 kriter, günlük en az %6 düşüş, en az 2 dönüş teyidi, tabana oturmuşlar hariç)
- Tüm sinyaller tek mesajda, ayrı başlıklar altında gelir; hiçbir grupta yeni hisse yoksa mesaj gelmez
- Aynı hisse aynı gün içinde, her grup için yalnızca bir kez bildirilir

Çalışma modları (MOD ortam değişkeni):
- bildirim : normal çalışma (seans saati kontrolü + tekrar bildirmeme)
- dongu    : tek çalışma içinde DONGU_BITIS'e kadar her DONGU_ARA dakikada bir "bildirim" taraması
- deneme   : seans saati ve tekrar kontrolü yok, o an eşleşen herkesi bildirir
- baglanti : sadece Telegram'a deneme mesajı yollar
- rapor    : gün sonu raporu; bugün bildirilen sinyallerin sonradan 15 dakikalık mumlarla değerlendirmesi
             (en yüksek / en düşük / kapanış, kırdığı seviyenin altına geri düştü mü), akşam seans bittikten sonra çalışır
"""
import datetime as dt
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import yfinance as yf

try:
    import ileri_olcum            # ortak modül (sinyal sonrası 1/3/5 gün ölçümü); dosya depoda yoksa bot yine çalışır, yalnız bu bölüm olmaz
except Exception:
    ileri_olcum = None
try:
    import kap_bilgi              # ortak modül (📰 KAP bilgi satırları, 29 Kas); dosya yoksa ya da KAP'a ulaşılamazsa bot yine çalışır
except Exception:
    kap_bilgi = None
try:
    import temel_kart             # 7 Ara: 📋 temel analiz kartı bilgi satırı (F/K, PD/DD, çeyreklik kâr); dosya yoksa bot yine çalışır
except Exception:
    temel_kart = None
TEMEL_GOSTER = True
try:
    import yedek                  # 6 Ara: gün içi kayıt yedeği (altyapı; çalışma ölse de "kimi bildirdim" kaydı kaybolmasın)
except Exception:
    yedek = None
YEDEK_DAL = "durum-yedek-kirilim"
ZIRVE_SINYAL = True     # 10 Ara (kullanıcı onayı 16:01): 🏔 zirve kırılımı sinyali + 🚪 çıkış uyarısı (zirve_bot.py; lab-z1/z2/z3)
try:
    import zirve_bot
except Exception as _e:  # noqa: BLE001
    zirve_bot = None
    print(f"zirve_bot yüklenemedi ({type(_e).__name__}); 🏔 kapalı")
try:
    import nabiz                  # ortak modül (🧭 piyasa nabzı mesajı); dosya depoda yoksa bot yine çalışır
except Exception:
    nabiz = None

TR = ZoneInfo("Europe/Istanbul")
TOKEN = os.environ.get("TELEGRAM_TOKEN", "").strip()
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "").strip()

PERIYOT, ARALIK, MUM_DAKIKA = "60d", "15m", 60
# Analiz mumu: "4s" = 4 saatlik (varsayılan), "1s" = eski saatlik. Ortam değişkeni ZAMAN_DILIMI ile ya da bu satırdan değiştirilir.
ZAMAN_DILIMI = os.environ.get("ZAMAN_DILIMI", "4s").strip().lower()
if ZAMAN_DILIMI not in ("4s", "1s"):
    ZAMAN_DILIMI = "4s"
ETIKET = " (4 saatlik)" if ZAMAN_DILIMI == "4s" else ""
GECMIS_SN = 6 * 3600     # 4s modunda: eski (saatlikten türetilen) mumlar bu kadar saniye bellekte tutulur, her taramada yeniden çekilmez
HACIM_TAHMIN_MAX = 4.0   # 4s modunda: kapanmamış mumun hacmi geçen süreye göre en fazla bu kadar katına çıkarılarak tahmin edilir
GECMIS_SAATLIK = {}      # sembol -> (zaman, saatlik tablo)
SAATLIK = {}             # sembol -> saatlik tablo (4s modunda likidite ve hareketsiz saat ölçümü için); veri_cek() doldurur
MIN_MUM = 110 if ZAMAN_DILIMI == "4s" else 270   # saatlikte 270 (app.py ile aynı); 4 saatlikte ~37 işlem günü yeter (göstergelerin ısınması için)
# Alti teyit: 🟢 yesil mum, 📊 hacim, 🔒 dip korunmus, 📈 fiyat KAMA'nin ustunde,
#             🔵 MACD (mavi cizgi kirmiziyi yukari kesti), 🌊 Wave Trend (yesil cizgi kirmiziyi yukari kesti)
TEYIT_TOPLAM = 6
SAYILAN_TEYIT = ("🟢", "📊")   # k5 (28 Kas): 🔵 MACD ve 🌊 WaveTrend de karardan çıktı (varken sonuç daha kötüydü; kayıt/mesajda kalır). k4: KARAR icin sayilan teyitler. 🔒 (dip korundu) ve 📈 (KAMA ustu) neredeyse hep "var" oldugundan
                                           # sonucu ayirmiyordu: kayit/mesaj/rapor icin tutulur ama 🚀/🔸 kararinda SAYILMAZ
MIN_TEYIT = 2          # k5: 🚀 = hacim (📊) + yeşil mum (🟢)
MIN_TEYIT_HACIMSIZ = 1  # k5: 🔸 (hacimsiz kirilim) = hacim yok ama yeşil mum (🟢) var (kullanıcı hacimsizleri de görmek istiyor)
TEYIT_SON_N = 3 if ZAMAN_DILIMI == "4s" else 5   # MACD ve Wave Trend kesisimi icin bakilan son mum sayisi (bolge sarti yok); 4 saatlikte 3 mum = yaklasik 1 islem gunu
KIRILIM_KAPANMIS = 0.2  # KAPANMIS mum cizginin en az % kac ustunde kapanmali
KIRILIM_AKTIF = 0.5     # AKTIF (son, kapanmamis) mum cizginin en az % kac ustunde olmali
KIRILIM_PENCERE = 3     # kirilim, son bu kadar mumda (aktif mum dahil) aranir; 4 saatlikte 3 mum = yaklasik 1 islem gunu
KAMA_N, KAMA_HIZLI, KAMA_YAVAS = 21, 2, 30   # TradingView'deki KAMA ayari
UST_CIZGI_YAKIN = 1.5   # fiyatin ustundeki gecerli cizgi en fazla bu % uzaktaysa mesaja uyari yazilir
FIB_GERI = 40          # Fibonacci tepesi: dipten onceki en fazla bu kadar mum icindeki en yuksek nokta
# app.py'deki varsayılan trend ayarları (kaydırıcılar varsayılan değerde)
P = dict(trend_temas=3, trend_egim=3.0, trend_tol=0.5, trend_yakin=1.5)
DURUM_DOSYASI = Path("durum") / "bildirilen.json"

# ---- Bildirimde hangi bölümler açık (kod duruyor, True yapınca geri gelir) ----
ASIRI_GOSTER = False    # 🔻 aşırı satış tepkisi: kapalı (elle Streamlit uygulamasından taranıyor)
ERKEN_GOSTER = False    # ⏳ kırılım adayı: çizgiye yakın, henüz kırılmamış, MFI ve Wave Trend son mumlarda al vermiş
ERKEN_SON_N = 5         # adaylıkta MFI / Wave Trend sinyali için bakılan son mum sayısı
ERKEN_MFI_SEVIYE = 20.0 # MFI bu seviyeyi aşağıdan yukarı kesmiş olmalı (aşırı satımdan çıkış)
ERKEN_YAKIN = 1.0       # fiyat çizginin en fazla bu % altında olmalı
LIKIDITE_MIN = 5000000.0      # gunluk islem tutari (TL) bunun altindaki hisselerin trend sinyalleri (🚀🔸⏳) gosterilmez; 0 = filtre kapali
LIKIDITE_GUN = 20       # islem tutari: son bu kadar tam gunun medyani (bugun haric)
LIKIDITE = {}           # sembol -> medyan gunluk islem tutari (TL); analiz() doldurur
DONUK_GUN = 10         # donuk tahta olcumu: son bu kadar tam gun (bugun haric)
DONUK_MAX = 0.30        # donuk saat orani bunun ustundeyse trend sinyali gosterilmez; 1.0 = filtre kapali (deneme modunda dagilima bakip secilir)
DONUK = {}              # sembol -> donuk saat orani (0-1); analiz() doldurur
HAREKET_TIK = 2         # bir saatlik mumun yuksek-dusuk farki en fazla bu kadar fiyat adimiysa (veya mum hic yoksa) o saat "hareketsiz" sayilir
IZLE_HISSE = ("GLRYH", "ZEDUR", "BIGCH", "HTTBT")   # deneme mesajinda rakamlari ayrica yazilir
DIRENC_GOSTER = False   # 4 saatlik düşen çizgi direnci: kapalı (hedef olarak yalnızca ilk Fibonacci hedefi)
RETEST_GOSTER = False   # 🔁 retest: bildirilen kırılımdan sonraki saatlik mumlarda fiyat çizgiye geri dönüp üstünde tutunursa kısa bildirim
RETEST_YAKIN = 0.3      # retest: mumun dibi çizginin en fazla bu % üstüne kadar inmiş (ya da altına iğne atmış) olmalı
RETEST_STOP = 0.5       # retest: kapanış çizginin bu % altına inerse kırılım bozuldu sayılır, izleme biter
RETEST_DOSYASI = Path("durum") / "retest.json"
GUNLUK_GOSTER = True    # 📅 günlük grafikte düşen çizgi bilgisi (🚀/🔸 mesajlarına bir satır): kırıldı / şu kadar yukarıda / yok
GUNLUK_ONBELLEK_SN = 1800   # aynı hissenin günlük sonucu bu kadar saniye saklanır (her 5 dakikada yeniden çekmemek için)
GUNLUK_ONBELLEK = {}    # sembol -> (zaman, sonuç)
SIKISMA_GOSTER = True   # 🗜 kırılım öncesi mum boyu sıkışması: mesaja bilgi satırı (eleme yapmaz)
SIKISMA_KISA = 5        # kırılım mumundan önceki bu kadar mumun ortalama boyu (yüksek-düşük)
SIKISMA_UZUN = 50       # ...bu kadar mumun ortalama boyuyla kıyaslanır (kısa dönem dahil)
SIKISMA_ESIK = 0.70     # oran bunun altındaysa "sıkışma var"
RETEST_IZLE = {}        # sembol -> kaydedilen çizgi bilgisi; main() doldurur, analiz() bakar
RETEST_SONUC = {}       # sembol -> None / "bozuldu" / dict(cizgi, fiyat, dip); analiz() doldurur

# ---- Aşırı satış tarama ayarları (app.py'deki ekran görüntüsüyle aynı değerler) ----
ASIRI_EN_AZ_KRITER = 3   # 5 göstergeden en az kaç puan (✅ = 1, 🟡 yakın = 1)
ASIRI_MIN_DUSUS = 6.0    # gün içinde en az % kaç düşmüş (önceki kapanışa ya da bugünkü açılışa göre)
ASIRI_EN_AZ_TEYIT = 2    # 3 dönüş teyidinden (🟢 🔒 📊) en az kaçı
TABAN_ESIGI = -9.5       # günlük değişim bunun altındaysa tabana oturmuş sayılır, hariç tutulur
STOP_ATR = 1.5           # örnek stop: fiyat - 1,5 x ATR
# ---- Giriş sınırı ve 4 saatlik direnç (mesajdaki ek bilgiler)
ENDEKS_FILTRE = True    # BIST100 günlük değişimi ENDEKS_ESIK ve altındaysa 🚀/🔸 bildirilmez; "elenen" olarak kaydedilir (eleme=endeks), raporda ayrıca ölçülür
ENDEKS_ESIK = -1.0      # % (dünkü kapanışa göre, tarama anında)
TAVAN_FILTRE = True     # k9 (7 Ara, kullanıcı isteği 00:06): sinyal anında günlük değişim ≥ TAVAN_ESIK ise 🚀/🔸 bildirilmez ("tavandaki hisseyi
TAVAN_ESIK = 9.5        # almıyorum"); "elenen" (eleme=tavan) kaydedilir. % (resmi dünkü kapanışa göre, tarama anında)
# Özellik eşikleri (yalnızca rapor gruplaması için; filtre değildir)
RVOL_ESIK = 1.5         # kırılım mumunun hacmi / aynı saat dilimindeki son 20 mumun medyanı
KAP_KONUM_ESIK = 0.75   # kırılım mumunda kapanışın mum aralığındaki konumu (0 = dip, 1 = tepe)
GOVDE_ATR_ESIK = 1.0    # kırılım mumunun gövdesi / ATR14
GENISLIK_ESIK = 0.5     # taranan hisselerin günlük değişimi pozitif olanların oranı
TEYIT_ADLARI = (("🟢", "yeşil mum"), ("🔒", "dip korundu"), ("📊", "hacim"), ("📈", "KAMA üstü"), ("🔵", "MACD"), ("🌊", "WaveTrend"))
GUNLUK_DEG = {}         # sembol -> günlük değişim (%); analiz() doldurur
SON_FIYAT = {}          # 2 Ara: sembol -> taramadaki son fiyat (resmi dünkü kapanışa göre değişim için)
ONCEKI_15DK = {}        # 2 Ara: sembol -> dünün son 15 dk kapanışı (günlük verinin tutarlılık kontrolü için)
VERI_FILTRE = True      # k7 (6 Ara, kullanıcı onayı): günlük veri tutarsızsa (aşağıdaki eşik) 🚀/🔸 BİLDİRİLMEZ; "elenen" (eleme=veri) kaydedilir.
                        # Neden: DUNYH (2 Ara) donmuş veriden sinyal; ayrıca tutarsız hissede zayıf hisse elemesi çalışamıyordu.
TUTARSIZ_ESIK = 0.15    # 2 Ara: günlük veri ile gün içi veri dünkü kapanışta bundan fazla ayrışırsa günlük veri güvenilmez sayılır
ONCEKI_KAPANIS = {"tarih": None, "fiyat": {}}   # 2 Ara: resmi dünkü kapanışlar (kapanış seansı dahil); günde bir kez toplu çekilir
BAGLAM = {}             # tarama anının bağlamı: endeks (BIST100 günlük %), genislik (0-1); main() doldurur
KURAL_SURUMU = "k10-11Ara"   # kuralları ya da mum ızgarasını değiştirdiğinde bunu da değiştir: rapor sinyalleri sürüme göre ayırır (eski kayıtlar "eski" sayılır)
GIRIS_MIN_RG = 1.5   # "en fazla bu fiyata kadar gir" sınırı için istenen en düşük risk/getiri (kazanç ≥ risk x bu)
DIRENC_PERIYOT = "6mo"  # 4 saatlik düşen çizgi direnci için saatlik mum geçmişi (yalnızca sinyal veren hisselere çekilir)
# app.py'deki "Gelişmiş ayarlar" varsayılanları
PA = dict(yakin_say=True, son_n=2, macd_seviye=0.0, macd_yakinlik=0.3, mfi_os=20.0,
          stoch_os=20.0, wt_yakin=4.0, nw_h=8.0, nw_carpan=3.0)

SEMBOL_KALIBI = re.compile(r"^(?=.*[A-Z])[A-Z0-9]{3,6}$")
YOK_SAY = {"USD", "TRY", "EUR", "TTM", "EPS", "FKO", "POINT", "SEMBOL", "FIYAT", "HACIM", "PYS",
           "FINANS", "ENERJI", "SAT"}


# ---------------------------------------------------- app.py'den birebir alınanlar
def liste_coz(metin):
    """Kutuya yapistirilan metinden hisse kodlarini ayiklar.
    Hem 'AKBNK GARAN THYAO' gibi kod listesini hem de kod + sirket adi iceren
    tablo kopyalarini (her satirin ilk kelimesi) anlar."""
    sonuc = set()
    for satir in metin.replace(",", " ").replace(";", " ").splitlines():
        parcalar = [p.upper().replace(".IS", "").split(":")[-1] for p in satir.split()]
        if not parcalar:
            continue
        hepsi_kod = all(SEMBOL_KALIBI.match(p) and p not in YOK_SAY for p in parcalar)
        for p in (parcalar if hepsi_kod else parcalar[:1]):
            if SEMBOL_KALIBI.match(p) and p not in YOK_SAY:
                sonuc.add(p)
    return sorted(sonuc)


def gunluk_degisim(df):
    gunler = np.array(df.index.date)
    onceki = df[gunler != gunler[-1]]
    if onceki.empty:
        return np.nan
    return (df["Close"].iloc[-1] / onceki["Close"].iloc[-1] - 1) * 100


def onceki_kapanislar(semboller, bugun, parca=80):
    """2 Ara: hisselerin RESMİ dünkü kapanışı (günlük mum, kapanış seansı dahil; Midas/aracı kurum yüzdeleriyle aynı taban).
    Eski yöntem dünün son 15 dk mumunu alıyordu; Yahoo'nun gün içi verisinde kapanış seansı olmadığı için
    piyasa nabzı medyanı ve mesajlardaki "gün %" destek botundan farklı çıkıyordu. Günde bir kez toplu çekilir, bellekte tutulur.
    Alınamazsa boş sözlük döner (o zaman eski yöntem kullanılır)."""
    if ONCEKI_KAPANIS["tarih"] == bugun and ONCEKI_KAPANIS["fiyat"]:
        return ONCEKI_KAPANIS["fiyat"]
    sonuc = {}
    for i in range(0, len(semboller), parca):
        grup = semboller[i:i + parca]
        veri = None
        for deneme in range(2):
            try:
                veri = yf.download(" ".join(x + ".IS" for x in grup), period="10d", interval="1d",
                                   auto_adjust=False, group_by="ticker", progress=False, threads=True)
            except Exception:
                veri = None
            if veri is not None and not veri.empty:
                break
            time.sleep(1.5)
        if veri is None or veri.empty:
            continue
        for x in grup:
            try:
                if isinstance(veri.columns, pd.MultiIndex):
                    if (x + ".IS") not in veri.columns.get_level_values(0):
                        continue
                    d = veri[x + ".IS"]
                else:
                    d = veri
                k = d["Close"].dropna()
                k = k[[t.date() < bugun for t in k.index]]          # yalnız tamamlanmış günler
                if len(k) and float(k.iloc[-1]) > 0:
                    sonuc[x] = float(k.iloc[-1])
            except Exception:
                pass
    print(f"Resmi dünkü kapanış: {len(sonuc)}/{len(semboller)} hisse.")
    if len(sonuc) >= 50:
        ONCEKI_KAPANIS.update(tarih=bugun, fiyat=sonuc)
    return sonuc


def trend_kirilimi(df, p, ust_liste=None):
    """Dusen trend cizgisi kirilimi.
    Son ~200 mumdaki tepelerden (pivot) dusen cizgiler dener. Cizgi gecerli sayilir:
    - en az `trend_temas` AYRI tepe cizgiye degmis (mum ucu cizgiye %tol icinde),
    - cizgi gercekten egimli (baslangic-bitis arasi en az `trend_egim` %),
    - kirilimdan once hicbir kapanis cizginin (tolerans) ustune cikmamis, mum uclari da cok tasmamis.
    Durum: 2 = son mumlarda kapanisla cizginin TOLERANS USTUNE cikti (kirilim),
           1 = cizginin hemen altinda ya da uzerinde ama toleransin icinde (yakin), None = yok."""
    n = len(df)
    pencere = min(n, 200)
    d = df.iloc[-pencere:]
    hi = d["High"].to_numpy(dtype=float)
    cl = d["Close"].to_numpy(dtype=float)
    vol = d["Volume"].to_numpy(dtype=float)
    k = 3
    tol = p["trend_tol"] / 100.0
    m = pencere - 1
    sn = KIRILIM_PENCERE  # kirilim son `sn` mum icinde aranir (aktif mum dahil)
    son_bar = m - sn  # kirilim bolgesinden onceki son mum
    roll = d["High"].rolling(2 * k + 1, center=True).max().to_numpy()
    piv = [i for i in range(k, pencere - k) if hi[i] == roll[i] and i <= son_bar]
    en_iyi = None
    ustte = []   # fiyatin hala altinda kaldigi gecerli cizgilerin son degerleri (uyari icin)
    for a in range(len(piv)):
        for b in range(a + 1, len(piv)):
            i, j = piv[a], piv[b]
            if j - i < 10 or hi[j] >= hi[i]:
                continue
            egim = (hi[j] - hi[i]) / (j - i)
            cizgi = hi[i] + egim * (np.arange(i, m + 1) - i)
            if cizgi[-1] <= 0:
                continue
            # cizgi yeterince egimli olmali (yatay sikisma cizgisi dusen trend degildir)
            if (cizgi[0] - cizgi[-1]) / cizgi[0] * 100 < p["trend_egim"]:
                continue
            on_uz = son_bar - i + 1
            cizgi_on = cizgi[:on_uz]
            # kirilimdan once kapanis cizgiyi gecmemis, mum ucu da cok tasmamis olmali
            if (cl[i:son_bar + 1] > cizgi_on * (1 + tol)).any():
                continue
            if (hi[i:son_bar + 1] > cizgi_on * (1 + 3 * tol)).any():
                continue
            # temas: cizgiye degen AYRI tepeler (aralarinda en az 4 mum)
            temas_idx = [q for q in piv if i <= q <= son_bar
                         and abs(hi[q] - cizgi[q - i]) <= tol * cizgi[q - i]]
            temas, onceki = 0, None
            for q in temas_idx:
                if onceki is None or q - onceki >= 4:
                    temas += 1
                onceki = q
            if temas < p["trend_temas"]:
                continue
            cizgi_son = float(cizgi[-1])
            son_kap = float(cl[m])
            if son_kap < cizgi_son:
                ustte.append(cizgi_son)
            # kapanmis mum (sondan bir onceki) %0,2, aktif mum (son) %0,5 ustunde olmali; fiyat hala cizgi ustunde
            # penceredeki mumlara bak: en eski kirilim mumu (geri = kac mum once; 0 = aktif mum)
            kgeri = None
            for geri in range(sn - 1, -1, -1):
                esik = KIRILIM_AKTIF if geri == 0 else KIRILIM_KAPANMIS
                if cl[m - geri] > cizgi[-1 - geri] * (1 + esik / 100.0):
                    kgeri = geri
                    break
            if kgeri is not None and son_kap > cizgi_son:
                durum = 2  # kirilim: kapanmis mum cizgiyi %0,2 ya da aktif mum %0,5 asti ve fiyat hala cizginin ustunde
            elif son_kap <= cizgi_son * (1 + tol) and son_kap >= cizgi_son * (1 - p["trend_yakin"] / 100.0):
                durum = 1
            else:
                continue
            anahtar = (durum, temas, j)
            if en_iyi is None or anahtar > en_iyi[0]:
                ort_hacim = vol[max(0, m - 20):m].mean() if m > 0 else np.nan
                hacim_x = vol[m] / ort_hacim if ort_hacim and ort_hacim > 0 else np.nan
                lo = d["Low"].to_numpy(dtype=float)
                dip_i = i + int(np.argmin(lo[i:m + 1]))
                dip = float(lo[dip_i])
                # Fibonacci icin SON dusus bacagi: dipten onceki FIB_GERI mum icindeki en yuksek nokta
                tepe_fib = float(hi[max(i, dip_i - FIB_GERI):dip_i + 1].max())
                # kirilim mumu: kapanmis mum (sondan bir onceki) sartı sagladiysa o, yoksa aktif (son) mum
                kgeri = kgeri if durum == 2 else None
                en_iyi = (anahtar, dict(durum=durum, temas=temas, cizgi=cizgi_son,
                                        kirilim=(son_kap / cizgi_son - 1) * 100, hacim=hacim_x,
                                        tepe=tepe_fib, dip=dip,
                                        nokta_i=(d.index[i], float(hi[i])), nokta_j=(d.index[j], float(hi[j])),
                                        kirilim_geri=kgeri,
                                        kirilim_zaman=None if kgeri is None else d.index[m - kgeri]))
    if ust_liste is not None:        # 4 saatlik direnç için: fiyatın altında kalan geçerli çizgilerin son değerleri
        ust_liste.extend(ustte)
    if en_iyi is None:
        return None
    sonuc = en_iyi[1]
    yakin = [c for c in ustte if (c / float(cl[m]) - 1) * 100 <= UST_CIZGI_YAKIN]
    sonuc["ust_cizgi"] = min(yakin) if yakin else None
    return sonuc


def donus_teyidi(df):
    """Dusen hissede tepki basladi mi? 3 basit kontrol (son kapanmis mum):
    yesil mum, hacim son 20 mum ortalamasinin ustunde, onceki mumun dibi kirilmamis."""
    yesil = bool(df["Close"].iloc[-1] > df["Open"].iloc[-1])
    hacim = bool(df["Volume"].iloc[-1] > df["Volume"].iloc[-21:-1].mean())
    dip = bool(df["Low"].iloc[-1] >= df["Low"].iloc[-2])
    isaret = ("🟢" if yesil else "") + ("📊" if hacim else "") + ("🔒" if dip else "")
    return int(yesil) + int(hacim) + int(dip), isaret


def kama_hesapla(kapanis, n=KAMA_N, hizli=KAMA_HIZLI, yavas=KAMA_YAVAS):
    """Kaufman uyarlanabilir hareketli ortalama (TradingView ile ayni formul)."""
    c = np.asarray(kapanis, dtype=float)
    sonuc = np.full(len(c), np.nan)
    if len(c) <= n:
        return sonuc
    hizli_sc, yavas_sc = 2.0 / (hizli + 1), 2.0 / (yavas + 1)
    fark = np.abs(np.diff(c, prepend=c[0]))
    kama = c[n - 1]
    sonuc[n - 1] = kama
    for t in range(n, len(c)):
        gurultu = fark[t - n + 1:t + 1].sum()
        er = abs(c[t] - c[t - n]) / gurultu if gurultu > 0 else 0.0
        sc = (er * (hizli_sc - yavas_sc) + yavas_sc) ** 2
        kama = kama + sc * (c[t] - kama)
        sonuc[t] = kama
    return sonuc


def kama_kesisimi(df, sn=2):
    """(kesti_mi, ustunde_mi, kama_son). Kesti = son `sn` mumdan birinde kapanis KAMA'yi
    alttan uste kesmis ve fiyat su an KAMA'nin ustunde. Ustunde = kesisim eski olsa da su an ustunde."""
    c = df["Close"].to_numpy(dtype=float)
    k = kama_hesapla(c)
    if np.isnan(k[-1]) or np.isnan(k[-1 - sn]):
        return False, False, float("nan")
    ustunde = bool(c[-1] > k[-1])
    kesti = False
    if ustunde:
        for t in range(len(c) - sn, len(c)):
            if c[t - 1] <= k[t - 1] and c[t] > k[t]:
                kesti = True
    return kesti, ustunde, float(k[-1])


# ------------------------------------------------- aşırı satış göstergeleri (app.py'den birebir)
def ema(s, n):
    return s.ewm(span=n, adjust=False).mean()


def dema(s, n):
    e = ema(s, n)
    return 2 * e - ema(e, n)


def rsi_hesapla(kapanis, periyot=14):
    fark = kapanis.diff()
    kazanc = fark.clip(lower=0)
    kayip = -fark.clip(upper=0)
    ort_k = kazanc.ewm(alpha=1 / periyot, adjust=False, min_periods=periyot).mean()
    ort_z = kayip.ewm(alpha=1 / periyot, adjust=False, min_periods=periyot).mean()
    rs = ort_k / ort_z.replace(0, np.nan)
    rsi = 100 - 100 / (1 + rs)
    rsi = rsi.where(ort_z != 0, 100.0)
    return rsi.where(ort_z.notna())


def mfi_hesapla(df, n=14):
    tp = (df["High"] + df["Low"] + df["Close"]) / 3
    akis = tp * df["Volume"]
    poz = akis.where(tp > tp.shift(1), 0.0).rolling(n).sum()
    neg = akis.where(tp < tp.shift(1), 0.0).rolling(n).sum()
    oran = poz / neg.replace(0, np.nan)
    mfi = 100 - 100 / (1 + oran)
    return mfi.where(neg != 0, 100.0)


def wave_trend(df, n1=10, n2=21):
    ap = (df["High"] + df["Low"] + df["Close"]) / 3
    esa = ema(ap, n1)
    d = ema((ap - esa).abs(), n1)
    ci = (ap - esa) / (0.015 * d.replace(0, np.nan))
    wt1 = ema(ci, n2)
    wt2 = wt1.rolling(4).mean()
    return wt1, wt2


def stoch_rsi(kapanis, rsi_n=14, stoch_n=14, k_n=3, d_n=3):
    rsi = rsi_hesapla(kapanis, rsi_n)
    alt = rsi.rolling(stoch_n).min()
    ust = rsi.rolling(stoch_n).max()
    st_ = (rsi - alt) / (ust - alt).replace(0, np.nan) * 100
    k = st_.rolling(k_n).mean()
    d = k.rolling(d_n).mean()
    return k, d


def nadaraya_tv(kapanis, h=8.0, carpan=3.0, n_max=500):
    """TradingView'deki LuxAlgo 'repainting' moduna yaklasik benzetme (app.py ile ayni)."""
    x = kapanis.to_numpy(dtype=float)[-n_max:]
    n = len(x)
    idx = np.arange(n)
    w = np.exp(-((idx[:, None] - idx[None, :]) ** 2) / (2 * h * h))
    y = (w @ x) / w.sum(axis=1)
    sae = np.abs(x - y).sum() / max(n - 1, 1) * carpan
    nw = pd.Series(np.nan, index=kapanis.index)
    nw.iloc[-n:] = y
    return nw, nw - sae, nw + sae


def yukari_kesti(a, b, son_n):
    k = (a.shift(1) <= b.shift(1)) & (a > b)
    return bool(k.iloc[-son_n:].any())


def atr_hesapla(df, n=14):
    onceki = df["Close"].shift(1)
    tr = pd.concat([df["High"] - df["Low"],
                    (df["High"] - onceki).abs(),
                    (df["Low"] - onceki).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()


def bugunku_mumlar(df):
    gunler = np.array(df.index.date)
    return df[gunler == gunler[-1]]


def acilistan_dusus(df):
    """Bugunku seansin acilis fiyatindan son kapanisa degisim (%)."""
    return (df["Close"].iloc[-1] / bugunku_mumlar(df)["Open"].iloc[0] - 1) * 100


def kriter_macd(df, p):
    macd = dema(df["Close"], 12) - dema(df["Close"], 26)
    sinyal = ema(macd, 9)
    hist = macd - sinyal
    altinda = bool(macd.iloc[-1] < p["macd_seviye"])
    kesti = yukari_kesti(macd, sinyal, p["son_n"])
    h1, h0 = hist.iloc[-1], hist.iloc[-2]
    yakin = bool(h1 < 0 and h1 > h0 and abs(h1) <= p["macd_yakinlik"] * hist.abs().iloc[-50:].max())
    return 2 if (altinda and kesti) else 1 if (altinda and yakin) else 0


def kriter_mfi(df, p):
    v = mfi_hesapla(df).iloc[-1]
    return 2 if v <= p["mfi_os"] else 1 if v <= p["mfi_os"] + 8 else 0


def kriter_wt(df, p):
    wt1, wt2 = wave_trend(df)
    kesti = yukari_kesti(wt1, wt2, p["son_n"])
    altta = bool(wt1.iloc[-1] < 0)
    yaklasiyor = bool(wt1.iloc[-1] < wt2.iloc[-1] and wt1.iloc[-1] > wt1.iloc[-2]
                      and (wt2.iloc[-1] - wt1.iloc[-1]) <= p["wt_yakin"] and altta)
    return 2 if (kesti and altta) else 1 if yaklasiyor else 0


def kriter_stoch(df, p):
    k, d = stoch_rsi(df["Close"])
    kesti = yukari_kesti(k, d, p["son_n"])
    asiri = bool(k.iloc[-(p["son_n"] + 1):].min() <= p["stoch_os"])
    yakin_asiri = bool(k.iloc[-1] <= p["stoch_os"] + 10)
    return 2 if (asiri and kesti) else 1 if (asiri or (yakin_asiri and kesti)) else 0


def kriter_nw(df, p):
    """TradingView tarzi (repaint): kapanis alt bandin altina yeni inmisse = yesil ucgen."""
    nw, alt, ust = nadaraya_tv(df["Close"], p["nw_h"], p["nw_carpan"])
    kap = df["Close"]
    alt_alti = kap < alt
    ilk = alt_alti & ~alt_alti.shift(1, fill_value=False)
    ucgen = bool(ilk.iloc[-p["son_n"]:].any())
    konum = (kap.iloc[-1] - alt.iloc[-1]) / (ust.iloc[-1] - alt.iloc[-1]) * 100
    yakin = bool(alt_alti.iloc[-1]) or konum <= 10
    return 2 if ucgen else 1 if yakin else 0


ASIRI_KRITERLER = (("MACD", kriter_macd), ("MFI", kriter_mfi), ("Wave Trend", kriter_wt),
                   ("Stoch RSI", kriter_stoch), ("Nadaraya", kriter_nw))
ISARET = {2: "✅", 1: "🟡", 0: "—"}


def asiri_satis(df, sembol):
    """Aşırı satış tepkisi: app.py'deki seçim kuralının aynısı.
    (puan >= ASIRI_EN_AZ_KRITER) ve (günlük ya da açılıştan düşüş >= ASIRI_MIN_DUSUS) ve
    (tabana oturmamış) ve (dönüş teyidi >= ASIRI_EN_AZ_TEYIT). Bulursa sonuç sözlüğü, yoksa None.
    Ucuz kontroller önce yapılır; beş gösterge yalnızca düşüş ve teyit şartı geçen hisselere hesaplanır."""
    degisim = gunluk_degisim(df)
    acilis = float(acilistan_dusus(df))
    dusus = ((not np.isnan(degisim)) and degisim <= -ASIRI_MIN_DUSUS) or acilis <= -ASIRI_MIN_DUSUS
    if not dusus:
        return None
    if (not np.isnan(degisim)) and degisim <= TABAN_ESIGI:
        return None
    teyit_n, teyit_isaret = donus_teyidi(df)
    if teyit_n < ASIRI_EN_AZ_TEYIT:
        return None
    durumlar = [f(df, PA) for _, f in ASIRI_KRITERLER]
    tam = sum(1 for d in durumlar if d == 2)
    yakin = sum(1 for d in durumlar if d == 1)
    puan = tam + (yakin if PA["yakin_say"] else 0)
    if puan < ASIRI_EN_AZ_KRITER:
        return None
    fiyat = float(df["Close"].iloc[-1])
    atr = float(atr_hesapla(df).iloc[-1])
    stop = fiyat - STOP_ATR * atr
    nw_orta = float(nadaraya_tv(df["Close"], PA["nw_h"], PA["nw_carpan"])[0].iloc[-1])
    hedef = nw_orta if nw_orta > fiyat else None
    risk = fiyat - stop
    rg = (hedef - fiyat) / risk if (hedef is not None and risk > 0) else None
    return dict(
        sembol=sembol, fiyat=fiyat,
        gunluk=None if np.isnan(degisim) else float(degisim), acilis=acilis,
        puan=int(puan), durumlar=durumlar, teyit=int(teyit_n), isaret=teyit_isaret,
        stop=stop, stop_uzak=(fiyat - stop) / fiyat * 100,
        hedef=hedef, hedef_uzak=None if hedef is None else (hedef / fiyat - 1) * 100, rg=rg,
    )


# ------------------------------------------------------------------------ yardımcı
def hisse_listesi():
    icerik = (Path(__file__).parent / "hisseler.txt").read_text(encoding="utf-8")
    return liste_coz(icerik)


def _ham_15dk(sembol):
    """15 dakikalık mumlar (son ~60 gün), Istanbul saatinde; Yahoo geçici hata verirse 3 kez dener. Alınamazsa None."""
    df = None
    for deneme in range(3):
        try:
            df = yf.Ticker(sembol + ".IS").history(period=PERIYOT, interval=ARALIK, auto_adjust=True)
        except Exception:
            df = None
        if df is not None and not df.empty:
            break
        time.sleep(1.5 * (deneme + 1))
    if df is None or df.empty:
        return None
    df = df[["Open", "High", "Low", "Close", "Volume"]].dropna()
    if df.empty:
        return None
    if df.index.tz is None:
        df.index = df.index.tz_localize("UTC")
    df.index = df.index.tz_convert("Europe/Istanbul")
    return df


def _saatlik_yap(ham):
    df = ham.resample(f"{MUM_DAKIKA}min").agg(
        {"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}
    ).dropna(subset=["Open", "Close"])
    return None if df.empty else df


def _ohlcv_topla(m, anahtar):
    g = m.groupby(anahtar).agg(Open=("Open", "first"), High=("High", "max"), Low=("Low", "min"),
                               Close=("Close", "last"), Volume=("Volume", "sum"))
    g.index = pd.DatetimeIndex(g.index).tz_localize("Europe/Istanbul")
    return g


def dort_saatlik_yeni(m):
    """15 dakikalık mumlardan TradingView'daki gibi 4 saatlik mumlar: 08:00-12:00 (seans 10:00'da açılır), 12:00-16:00, 16:00-kapanış.
    (Kullanıcının TradingView'da gördüğü 18 Kasım ilk mumu bu ızgarayla uyuştu; eski 09:40/13:40/17:40 ızgarası tutmadı.)"""
    idx = m.index
    dk = idx.hour * 60 + idx.minute
    bas = np.where(dk < 12 * 60, 8 * 60, np.where(dk < 16 * 60, 12 * 60, 16 * 60))
    return _ohlcv_topla(m, idx.tz_localize(None).normalize() + pd.to_timedelta(bas, unit="m"))


def dort_saatlik_eski(h):
    """Saatlik mumlardan 4 saatlik mumlar (08:00-12:00, 12:00-16:00, 16:00-kapanış; TradingView ızgarası): yalnızca 15 dakikalık
    verinin öncesindeki eski dönem için. Saatlik mumlar bu sınırlara tam oturur."""
    idx = h.index
    blok = np.where(idx.hour < 12, 8, np.where(idx.hour < 16, 12, 16))
    return _ohlcv_topla(h, idx.tz_localize(None).normalize() + pd.to_timedelta(blok, unit="h"))


def gecmis_saatlik(sembol):
    """~6 aylık saatlik mumlar (4s modunda 15 dakikalık verinin öncesini doldurur). Bellekte GECMIS_SN saniye tutulur;
    alınamazsa 10 dakika sonra yeniden denenir."""
    k = GECMIS_SAATLIK.get(sembol)
    if k and time.time() - k[0] < GECMIS_SN:
        return k[1]
    try:
        d = veri_cek_uzun(sembol)
    except Exception:
        d = None
    GECMIS_SAATLIK[sembol] = (time.time() if d is not None else time.time() - GECMIS_SN + 600, d)
    return d


def aktif_hacim_tahmini(df):
    """Kapanmamış 4 saatlik mumun hacmi henüz eksik olduğundan 'hacim ortalamanın üstünde mi' ölçümü hep düşük çıkar.
    Bu yüzden son mumun hacmi, geçen süreye göre (en fazla HACIM_TAHMIN_MAX kat) büyütülür. Kaba bir tahmindir.
    Mumların gerçek işlem süresi: 10:00-12:00 (120 dk), 12:00-16:00 (240 dk), 16:00-18:10 (130 dk)."""
    simdi = dt.datetime.now(TR)
    son = df.index[-1]
    bas = son.hour * 60 + son.minute
    if son.date() != simdi.date():
        return df
    sure = 120 if bas < 12 * 60 else (240 if bas < 16 * 60 else 130)
    gecen = simdi.hour * 60 + simdi.minute - max(bas, 10 * 60)
    if 0 < gecen < sure:
        df = df.copy()
        df["Volume"] = df["Volume"].astype("float64")   # int64 sütuna ondalık yazılamaz (TypeError)
        df.iloc[-1, df.columns.get_loc("Volume")] = float(df["Volume"].iloc[-1]) * min(HACIM_TAHMIN_MAX, float(sure) / gecen)
    return df


def dort_saatlik_tablo(sembol, ham):
    yeni = dort_saatlik_yeni(ham)
    eski = None
    h = gecmis_saatlik(sembol)
    if h is not None:
        h = h[h.index < ham.index[0].normalize()]
        if len(h):
            eski = dort_saatlik_eski(h)
    df = pd.concat([eski, yeni]) if eski is not None and len(eski) else yeni
    return aktif_hacim_tahmini(df)


def veri_cek(sembol):
    """Analiz mumları. 1s modunda saatlik, 4s modunda 4 saatlik (ayrıntı: dort_saatlik_tablo). 4s modunda saatlik tablo
    ayrıca SAATLIK[sembol] içine konur (likidite ve hareketsiz saat ölçümü saatlik mumlarla kalır). Alınamazsa None."""
    ham = _ham_15dk(sembol)
    if ham is None:
        return None
    saatlik = _saatlik_yap(ham)
    if ZAMAN_DILIMI != "4s":
        return saatlik
    if saatlik is not None:
        SAATLIK[sembol] = saatlik
    return dort_saatlik_tablo(sembol, ham)


STOP_ALTI = 0.5                 # stop: kirilan cizginin % kac altinda
FIB_ORANLARI = (0.382, 0.5, 0.618)


def stop_hedef(fiyat, cizgi, tepe, dip):
    """Stop = kirilan cizginin biraz alti. Hedefler = son dusus bacaginin (dipten onceki
    FIB_GERI mum icindeki tepe -> dip) Fibonacci duzeltme seviyeleri; fiyatin zaten
    gectigi seviyeler listeye alinmaz."""
    stop = cizgi * (1 - STOP_ALTI / 100.0)
    hedefler = []
    if tepe > dip:
        for r in FIB_ORANLARI:
            seviye = dip + r * (tepe - dip)
            if seviye > fiyat:
                hedefler.append((r, seviye))
    return dict(stop=stop, stop_uzak=(fiyat - stop) / fiyat * 100, hedefler=hedefler)


def gunluk_islem_tutari(df, bugun):
    """Son LIKIDITE_GUN tam gunun medyan gunluk islem tutari (fiyat x hacim, TL). Veri azsa nan."""
    tutar = (df["Close"] * df["Volume"]).groupby(df.index.date).sum()
    tutar = tutar[np.array([g != bugun for g in tutar.index])].iloc[-LIKIDITE_GUN:]
    return float(tutar.median()) if len(tutar) >= 5 else float("nan")


def fiyat_adimi(fiyat):
    """BIST pay piyasasi fiyat adimi (TL), fiyata gore."""
    for ust, adim in ((20, 0.01), (50, 0.02), (100, 0.05), (250, 0.10), (500, 0.25), (1000, 0.50), (2500, 1.00)):
        if fiyat < ust:
            return adim
    return 2.50


def donuk_orani(df, bugun):
    """Seans saatlerinde (10:00-17:00 arasi 8 saatlik mum) fiyatin neredeyse kipirdamadigi saatlerin orani.
    Mum hic yoksa ya da mumun yuksek-dusuk farki en fazla HAREKET_TIK fiyat adimiysa o saat 'hareketsiz' sayilir.
    Son DONUK_GUN tam gun uzerinden; 5 gunden az veri varsa nan."""
    gunler = sorted({g for g in df.index.date if g != bugun})[-DONUK_GUN:]
    if len(gunler) < 5:
        return float("nan")
    seans = df[(df.index.hour >= 10) & (df.index.hour <= 17)]
    adim = np.array([fiyat_adimi(x) for x in seans["Close"]])
    hareketli = ((seans["High"] - seans["Low"]).values >= (HAREKET_TIK + 0.5) * adim)
    gun_dizi = np.array([x for x in seans.index.date])
    donuk = 0
    for g in gunler:
        donuk += 8 - min(8, int(hareketli[gun_dizi == g].sum()))
    return donuk / (8.0 * len(gunler))


def trend_sinyali(df, sembol):
    """Düşen trend sinyali: 🚀 güçlü kırılım ya da ⏳ kırılım adayı. Yoksa None."""
    tr = trend_kirilimi(df, P)
    if not tr:
        return None
    if tr["durum"] == 2:
        return guclu_kirilim(df, sembol, tr)
    if ERKEN_GOSTER and tr["durum"] == 1:
        return kirilim_adayi(df, sembol, tr)
    return None


def sikisma_orani(df, geri):
    """Kırılım mumundan hemen önceki SIKISMA_KISA mumun ortalama boyu / önceki SIKISMA_UZUN mumun ortalama boyu.
    geri: kırılım mumu kaç mum önce (0 = aktif mum). Veri yetmezse ya da boy 0 ise None."""
    son = len(df) - 1 - int(geri or 0)          # kırılım mumunun sırası
    uzun = (df["High"] - df["Low"]).iloc[max(0, son - SIKISMA_UZUN):son]
    if len(uzun) < SIKISMA_UZUN // 2:
        return None
    kisa = uzun.iloc[-SIKISMA_KISA:]
    if uzun.mean() <= 0:
        return None
    return float(kisa.mean() / uzun.mean())


def kirilim_ozellikleri(df, geri):
    """Kırılım mumunun kalitesi ve hacmi (yalnızca kayıt/rapor için, filtre değil). geri: kırılım mumu kaç mum önce (0 = aktif mum).
    rvol: mum hacmi / aynı saat dilimindeki son 20 mumun medyanı; kapkonum: (kapanış - dip) / (tepe - dip);
    govde_atr: |kapanış - açılış| / ATR14; ustfitil: üst fitilin mum aralığına oranı."""
    oz = {}
    try:
        i = len(df) - 1 - int(geri or 0)
        m = df.iloc[i]
        aralik = float(m["High"] - m["Low"])
        if aralik > 0:
            oz["kapkonum"] = round(float((m["Close"] - m["Low"]) / aralik), 2)
            oz["ustfitil"] = round(float((m["High"] - max(m["Open"], m["Close"])) / aralik), 2)
        atr = atr_hesapla(df).iloc[i]
        if atr and not np.isnan(atr) and atr > 0:
            oz["govde_atr"] = round(float(abs(m["Close"] - m["Open"]) / atr), 2)
        slot = df.index[i].hour * 60 + df.index[i].minute
        onceki = df.iloc[:i]
        ayni = onceki[(onceki.index.hour * 60 + onceki.index.minute) == slot]["Volume"].tail(20)
        if len(ayni) >= 8 and float(ayni.median()) > 0:
            oz["rvol"] = round(float(m["Volume"]) / float(ayni.median()), 2)
    except Exception:
        pass
    return oz


def guclu_kirilim(df, sembol, tr):
    """Kırılım olmuş. k5: hacim + yeşil mum varsa 🚀 (guclu); hacim yok ama yeşil mum varsa 🔸 (hacimsiz);
    teyit yetmiyorsa kademe "elenen" (bildirilmez, gün sonu raporunda ayrıca ölçülür)."""
    teyit_n, isaret = donus_teyidi(df)
    kama_kesti, kama_ustunde, kama_son = kama_kesisimi(df)
    if kama_ustunde:                 # fiyat su an KAMA'nin ustundeyse teyit sayilir
        teyit_n += 1
        isaret += "📈"
    if macd_teyidi(df):              # son 5 mumda MACD yukari kesisim
        teyit_n += 1
        isaret += "🔵"
    if wt_teyidi(df):                # son 5 mumda Wave Trend yukari kesisim
        teyit_n += 1
        isaret += "🌊"
    karar_n = sum(1 for sim in isaret if sim in SAYILAN_TEYIT)   # 🔒 ve 📈 kayit icin tutulur, karara girmez
    if "📊" in isaret and karar_n >= MIN_TEYIT:
        kademe = "guclu"
    elif "📊" not in isaret and karar_n >= MIN_TEYIT_HACIMSIZ:
        kademe = "hacimsiz"
    else:
        kademe = "elenen"            # kirilim var ama teyit yetmedi: bildirilmez, sadece rapor icin kaydedilir
    degisim = gunluk_degisim(df)
    return dict(
        sembol=sembol, fiyat=float(df["Close"].iloc[-1]),
        gunluk=None if np.isnan(degisim) else float(degisim),
        cizgi=float(tr["cizgi"]), temas=int(tr["temas"]), kirilim=float(tr["kirilim"]),
        hacim=None if np.isnan(tr["hacim"]) else float(tr["hacim"]),
        teyit=int(teyit_n), isaret=isaret, kademe=kademe,
        eksik=eksik_sartlar(isaret),
        kama=None if np.isnan(kama_son) else kama_son,
        kama_ustunde=bool(kama_ustunde), kama_yeni=bool(kama_kesti),
        ust_cizgi=tr.get("ust_cizgi"), son_mum=df.index[-1],
        sikisma=sikisma_orani(df, tr.get("kirilim_geri")) if SIKISMA_GOSTER else None,
        nokta_i=tr.get("nokta_i"), nokta_j=tr.get("nokta_j"),
        kirilim_geri=tr.get("kirilim_geri"), kirilim_zaman=tr.get("kirilim_zaman"),
        ozellik=kirilim_ozellikleri(df, tr.get("kirilim_geri")),
        **stop_hedef(float(df["Close"].iloc[-1]), float(tr["cizgi"]), tr["tepe"], tr["dip"]),
    )


def macd_teyidi(df, n=None):
    """Son n mumda MACD (mavi) sinyal cizgisini (kirmizi) asagidan yukari kesti mi? Bolge sarti yok."""
    n = n or TEYIT_SON_N
    macd = dema(df["Close"], 12) - dema(df["Close"], 26)   # app.py ile ayni MACD
    return yukari_kesti(macd, ema(macd, 9), n)


def wt_teyidi(df, n=None):
    """Son n mumda Wave Trend yesil cizgisi (wt1) kirmiziyi (wt2) yukari kesti mi? Bolge sarti yok."""
    n = n or TEYIT_SON_N
    wt1, wt2 = wave_trend(df)
    return yukari_kesti(wt1, wt2, n)


def mfi_yukari_kesti(df, n=None):
    """Son n mumda MFI, ERKEN_MFI_SEVIYE'yi aşağıdan yukarı kesti mi? Kaç mum önce olduğunu döner (0 = son mum), yoksa None."""
    n = n or ERKEN_SON_N
    mfi = mfi_hesapla(df).to_numpy(dtype=float)
    for geri in range(n):
        t = len(mfi) - 1 - geri
        if t >= 1 and mfi[t - 1] < ERKEN_MFI_SEVIYE <= mfi[t]:
            return geri
    return None


def wt_al_verdi(df, n=None):
    """Son n mumda Wave Trend al verdi mi (wt1, wt2'yi sıfırın altında aşağıdan yukarı kesti)? Kaç mum önce, yoksa None."""
    n = n or ERKEN_SON_N
    wt1, wt2 = wave_trend(df)
    a, b = wt1.to_numpy(dtype=float), wt2.to_numpy(dtype=float)
    for geri in range(n):
        t = len(a) - 1 - geri
        if t >= 1 and a[t - 1] <= b[t - 1] and a[t] > b[t] and a[t] < 0:
            return geri
    return None


def kirilim_adayi(df, sembol, tr):
    """⏳ Henüz kırılmamış ama çizgiye çok yakın; son birkaç mumda MFI ve Wave Trend birlikte al vermiş."""
    if tr["kirilim"] < -ERKEN_YAKIN:
        return None
    mfi_geri = mfi_yukari_kesti(df)
    if mfi_geri is None:
        return None
    wt_geri = wt_al_verdi(df)
    if wt_geri is None:
        return None
    fiyat = float(df["Close"].iloc[-1])
    sh = stop_hedef(fiyat, float(tr["cizgi"]), tr["tepe"], tr["dip"])
    # aday henüz çizginin altında; stop, son birkaç mumun dibinin biraz altı
    stop = float(df["Low"].iloc[-ERKEN_SON_N:].min()) * (1 - STOP_ALTI / 100.0)
    sh["stop"], sh["stop_uzak"] = stop, (fiyat - stop) / fiyat * 100
    degisim = gunluk_degisim(df)
    return dict(
        sembol=sembol, fiyat=fiyat, gunluk=None if np.isnan(degisim) else float(degisim),
        cizgi=float(tr["cizgi"]), temas=int(tr["temas"]), kirilim=float(tr["kirilim"]),
        hacim=None, teyit=2, isaret="", kademe="erken", eksik=[], ust_cizgi=None,
        mfi_geri=int(mfi_geri), wt_geri=int(wt_geri),
        nokta_i=tr.get("nokta_i"), nokta_j=tr.get("nokta_j"), **sh,
    )


def veri_cek_uzun(sembol):
    """4 saatlik düşen çizgi için ~6 aylık saatlik mum. Alınamazsa None."""
    df = None
    for deneme in range(2):
        try:
            df = yf.Ticker(sembol + ".IS").history(period=DIRENC_PERIYOT, interval="1h", auto_adjust=True)
        except Exception:
            df = None
        if df is not None and not df.empty:
            break
        time.sleep(1.0 * (deneme + 1))
    if df is None or df.empty:
        return None
    df = df[["Open", "High", "Low", "Close", "Volume"]].dropna()
    if df.empty:
        return None
    if df.index.tz is None:
        df.index = df.index.tz_localize("UTC")
    df.index = df.index.tz_convert("Europe/Istanbul")
    return df


def veri_cek_gunluk(sembol):
    """Günlük düşen çizgi için ~1 yıllık günlük mum. Alınamazsa None."""
    df = None
    for deneme in range(2):
        try:
            df = yf.Ticker(sembol + ".IS").history(period="1y", interval="1d", auto_adjust=True)
        except Exception:
            df = None
        if df is not None and not df.empty:
            break
        time.sleep(1.0 * (deneme + 1))
    if df is None or df.empty:
        return None
    df = df[["Open", "High", "Low", "Close", "Volume"]].dropna()
    return None if df.empty else df


def gunluk_durum(df, fiyat):
    """Günlük grafikte (saatlikle aynı çizgi kuralı) düşen trend çizgisi durumu:
    kirildi (yuzde = çizgi üstü %, geri = kaç gün önce, 0 = bugün), yakin (çizgiye yapışık),
    altinda (yuzde = çizgi fiyatın kaç % yukarısında), yok. Veri azsa None."""
    if df is None or len(df) < 60:
        return None
    ust = []
    tr = trend_kirilimi(df, P, ust_liste=ust)
    if tr and tr["durum"] == 2:
        return dict(tur="kirildi", yuzde=float(tr["kirilim"]), geri=int(tr.get("kirilim_geri") or 0))
    ustunde = [c for c in ust if c > fiyat]
    if ustunde:
        return dict(tur="altinda", yuzde=(min(ustunde) / fiyat - 1) * 100)
    if tr and tr["durum"] == 1:
        return dict(tur="yakin", yuzde=float(tr["kirilim"]))
    return dict(tur="yok")


GG_GOSTER = True          # 28 Kas: mesajda 6 aylık göreli güç satırı (laboratuvar: güçlü hisselerdeki kırılımlar belirgin şekilde daha iyi)
GG_ESIK = 10.0            # endeksten en az bu kadar puan iyi = güçlü (✅), bu kadar kötü = zayıf (⚠️)
RADAR_GG_ESIK = 40.0      # k10 (11 Ara, kullanıcı isteği 17:03): düşen trend kırılımı artık 📡 RADAR; yalnız 6 ay göreli güç ≥ +40
                          # (💪 içinde en güçlü ~üçte bir; lab-k5 K4 +0,64 / +0,17, t 1,1 — kanıt zayıf, GÜRÜLTÜ azaltma tercihi).
                          # +10…+40 arası bildirilmez, eleme="radar_esik" kaydedilir (canlıda ölçülür).
SADECE_GUCLU = True       # k8 (7 Ara, kullanıcı onayı 00:01): yalnız 💪 güçlü hisse (göreli güç 6 ay ≥ +GG_ESIK) kırılımı bildirilir; nötr
                          # olanlar "elenen" (eleme=notr) kaydedilir. Dayanak lab-k2: 5g tüm hisselere göre 💪 +0,67 (t +2,7), nötr −0,21.
                          # lab-sk1/g12/k3 (6 Ara): sektör, 12 ay güç, kaçan kırılım, temas, piyasa yönü 💪'ün üstüne bir şey katmadı.
                          # Göreli güç hesaplanamazsa: 14 Ara itibarıyla GG_YOK_ELE ile elenir (eleme="gg_yok"); kapatılırsa eski davranış (eleme yok).
GG_YOK_ELE = True         # 14 Ara (kullanıcı onayı 18:50): göreli güç hesaplanamazsa radar BİLDİRİLMEZ, eleme="gg_yok" kaydedilir
RADAR_GONDER = False      # 21 Ara (kullanıcı isteği 20:20, onay 20:23): 📡 radar mesajları Telegram'a GÖNDERİLMEZ; sinyaller aynı kurallarla
                          # kaydedilmeye devam eder (rapordaki "📡 radar gönderilen" grubu = gönderilecek olanlar, sessiz ölçüm)
                          # (eskiden eleme yapılmıyordu; KARCL 14 Ara gücü bilinmeden radar mesajı aldı).
GG_FILTRE = True          # k6 (28 Kas): zayıf hisse (göreli güç ≤ −GG_ESIK) kırılımı BİLDİRİLMEZ; "elenen" (eleme=zayif) kaydedilir,
                          # raporda ayrıca ölçülür. Laboratuvar (2 yıl): zayıf hisselerdeki kırılımlar maliyetten sonra kazandırmadı.
GG_GUN = 126              # ~6 ay işlem günü
GG_ONBELLEK = {}          # sembol -> (gün, değer)
_XU_GUNLUK = {"gun": None, "seri": None}
KAP_GOSTER = True         # 29 Kas: mesaja KAP bilgi satırları (⚠️ kötü haber, 📉 bedelli, ⚡ devre kesici, 📊 bilanço, 🟢 geri alım, 📰 diğer).
                          # BİLGİ, filtre değil. Kayda oz.kap_* olarak yazılır (KAP laboratuvarı lab-kap1 bulgularına dayanır).


def _onceki_kapanislar(df, bugun):
    k = df["Close"].dropna()
    return k[[x.date() < bugun for x in k.index]]


def goreli_guc(sembol, bugun):
    """Son ~6 ay (dünkü kapanışa kadar, 126 işlem günü): hisse getirisi − BIST100 getirisi (puan). Günde bir kez hesaplanır.
    Laboratuvardaki gg126 ile aynı tanım."""
    e = GG_ONBELLEK.get(sembol)
    if e and e[0] == bugun:
        return e[1]
    deger = None
    try:
        if _XU_GUNLUK["gun"] != bugun:
            x = veri_cek_gunluk("XU100")
            _XU_GUNLUK.update(gun=bugun, seri=None if x is None else _onceki_kapanislar(x, bugun))
        xs = _XU_GUNLUK["seri"]
        d = veri_cek_gunluk(sembol)
        if xs is not None and d is not None:
            ks = _onceki_kapanislar(d, bugun)
            if len(ks) > GG_GUN and len(xs) > GG_GUN:
                deger = ((ks.iloc[-1] / ks.iloc[-1 - GG_GUN] - 1) - (xs.iloc[-1] / xs.iloc[-1 - GG_GUN] - 1)) * 100
    except Exception as ex:
        print(f"Göreli güç hesaplanamadı: {sembol} ({type(ex).__name__})")
    GG_ONBELLEK[sembol] = (bugun, deger)
    return deger


def goreli_satiri(r):
    if (r.get("ozellik") or {}).get("gunluk_tutarsiz"):
        return ("⚠️ Günlük veri tutarsız (Yahoo'da bölünme/bedelsiz ya da eski fiyat olabilir): göreli güç, 52h zirve, "
                "günlük çizgi ve ATR gösterilmedi · zayıf hisse filtresi uygulanamadı, dikkat\n")
    g = (r.get("ozellik") or {}).get("gg126")
    if g is None:
        return ""
    if g >= GG_ESIK:
        return f"💪 Göreli güç (6 ay): endeksten {sayi(g, 0, True)} puan ✅ güçlü hisse (testte bu grubun kırılımları belirgin şekilde daha iyi)\n"
    if g <= -GG_ESIK:
        return f"⚠️ Göreli güç (6 ay): endeksten {sayi(g, 0, True)} puan · zayıf hisse (testte bu grubun kırılımları ortalamada kazandırmadı)\n"
    return f"Göreli güç (6 ay): endeksten {sayi(g, 0, True)} puan · nötr\n"


def kap_satiri(r):
    return "".join(x + "\n" for x in (r.get("kap_satirlar") or []))


def gunluk_bilgi(sembol, fiyat):
    """gunluk_durum + kısa süreli önbellek (döngü modunda aynı hisse her taramada yeniden çekilmesin)."""
    simdi = time.time()
    eski = GUNLUK_ONBELLEK.get(sembol)
    if eski and simdi - eski[0] < GUNLUK_ONBELLEK_SN:
        return eski[1]
    sonuc = gunluk_durum(veri_cek_gunluk(sembol), fiyat)
    GUNLUK_ONBELLEK[sembol] = (simdi, sonuc)
    return sonuc


CIKIS_GOSTER = True       # 30 Kas: 🛡 çıkış planı BİLGİ satırı (sistem simülatörü lab-s1). Kural/filtre değil; kural sürümü değişmez.
CIKIS_IZ = None          # 4 Ara: kullanıcı isteği, %8 iz stop satırı kaldırıldı (görünüm). Eski: 0.08
CIKIS_ATR_KAT = 2.0       # 7 Ara 20:09 kullanıcı kararı: 1,5 → 2,0 geri (lab-a2: 1,5× getiriyi düşürdü, düşüşü azaltmadı). 12:40 1,5 idi. geniş stop = fiyat − KAT × günlük ATR14 (dünkü kapanışa kadar). None -> stop yazılmaz
CIKIS_GUN = None            # 4 Ara: süre yazılmaz (kalabalık yapmasın). Eski: 10
CIKIS_NOT = ""            # simülatör sonucunun kısa notu (ör. "testte rastgeleyi iki yarıda geçti"); boşsa yazılmaz


def gunluk_atr(df, bugun, n=14):
    """Dünkü kapanışa kadar günlük ATR (son n günün gerçek aralık ortalaması; sistem simülatörüyle aynı tanım). Azsa None."""
    if df is None or len(df) < n + 2:
        return None
    d = df[[x.date() < bugun for x in df.index]]
    if len(d) < n + 1:
        return None
    onceki = d["Close"].shift(1)
    tr = pd.concat([d["High"] - d["Low"], (d["High"] - onceki).abs(), (d["Low"] - onceki).abs()], axis=1).max(axis=1)
    a = float(tr.iloc[-n:].mean())
    return a if a > 0 and not np.isnan(a) else None


ZIRVE_GOSTER = True       # 30 Kas: 🏔/🏚 52 haftalık zirve uzaklığı BİLGİ satırı + ölçüm (lab-k2 tablosu: zirveye %15 içindeki kırılımlar
ZIRVE_YAKIN = 0.85        #   10g tüm hisselerden +0,75 puan, t 2,9, iki yarıda pozitif; güçlü+yakın +0,88). Kural/filtre değil.
ZIRVE_UZAK = 0.60
ZIRVE_DIRENC = 0.97      # 30 Kas: zirveye %3'ten yakın -> eski zirve direnç; testte iki botta da zayıf (destek 10g −0,80, kırılım 5g −1,08)


def gunluk_tutarli(sembol, bugun):
    """2 Ara (DUNYH vakası): Yahoo'nun GÜNLÜK verisi bazı hisselerde bayat/düzeltilmemiş olabiliyor (bölünme, bedelsiz, uzun
    işlem yasağı sonrası). Günlük verinin dünkü kapanışı gün içi verinin dünkü kapanışından %15'ten fazla farklıysa
    False döner: o hissede göreli güç, 52h zirve, günlük çizgi ve günlük ATR hesaplanmaz (yanlış 💪/🧱 göstermemek için).
    Karşılaştırılamıyorsa True (eski davranış)."""
    try:
        o15 = ONCEKI_15DK.get(sembol)
        d = veri_cek_gunluk(sembol)
        if not o15 or d is None or d.empty:
            return True
        k = d["Close"][[x.date() < bugun for x in d.index]]
        if not len(k):
            return True
        return abs(float(k.iloc[-1]) / o15 - 1) <= TUTARSIZ_ESIK
    except Exception:
        return True


def zirve52_hesap(df, bugun):
    """Dünkü kapanış / son 252 günün en yüksek fiyatı (laboratuvardaki zirve52 ile aynı tanım; en az 120 gün). Azsa None."""
    if df is None or df.empty:
        return None
    d = df[[x.date() < bugun for x in df.index]]
    if len(d) < 120:
        return None
    z = float(d["Close"].iloc[-1]) / float(d["High"].iloc[-252:].max())
    return z if 0 < z <= 1.5 else None


def zirve_satiri(r):
    z = (r.get("ozellik") or {}).get("zirve52")
    if not ZIRVE_GOSTER or z is None:
        return ""
    u = max(0, round((1 - z) * 100))
    if z >= ZIRVE_DIRENC:
        return f"🧱 52 haftalık zirveye %{u} uzakta: eski zirve direnç olabilir; testte zirvenin hemen dibindeki kırılımlar zayıftı\n"
    if z >= ZIRVE_YAKIN:
        return f"🏔 52 haftalık zirvenin %{u} altında: testte zirvenin %3-15 altındaki kırılımlar daha iyiydi\n"
    if z < ZIRVE_UZAK:
        return f"🏚 52 haftalık zirvenin %{u} altında: testte zirveden uzak kırılımlarda üstünlük yoktu\n"
    return f"52 haftalık zirvenin %{u} altında\n"

def cikis_satiri(r):
    if not CIKIS_GOSTER:
        return ""
    parca = []
    if CIKIS_IZ:
        iz = r['fiyat'] * (1 - CIKIS_IZ)
        parca.append(f"iz süren stop: kapanış, girişten beri en yüksek kapanışın %{sayi(CIKIS_IZ * 100, 0)} altına inerse çık (şimdilik {sayi(iz)})")
    atr = r.get("atr_g")
    if CIKIS_ATR_KAT and atr and not CIKIS_IZ:
        stop = r["fiyat"] - CIKIS_ATR_KAT * atr
        parca.append(f"ATR stop {sayi(stop)} (-%{sayi((r['fiyat'] - stop) / r['fiyat'] * 100, 1)}, {sayi(CIKIS_ATR_KAT, 1)}×günlük ATR)")
    if CIKIS_GUN and not CIKIS_IZ:
        parca.append(f"en geç {CIKIS_GUN} işlem günü sonra çık")
    if not parca:
        return ""
    return "🛡 " + " · ".join(parca) + (f" ({CIKIS_NOT})" if CIKIS_NOT else "") + "\n"


def dort_saatlik(df):
    """Saatlik mumlardan 4 saatlik mumlar üretir (seans: 10-14 ve 14-18)."""
    bas = df.index.normalize() + pd.to_timedelta(np.where(df.index.hour >= 14, 14, 10), unit="h")
    g = df.groupby(bas)
    return pd.DataFrame({"Open": g["Open"].first(), "High": g["High"].max(), "Low": g["Low"].min(),
                         "Close": g["Close"].last(), "Volume": g["Volume"].sum()})


def direnc_4s(df, fiyat):
    """Fiyatın üstündeki en yakın GEÇERLİ düşen trend çizgisi (4 saatlik grafikte, saatlik grafikteki
    çizgi bulma kuralının aynısıyla); yoksa None. Henüz kırılmamış, fiyatın üstünde kalan çizgiler aranır."""
    d4 = dort_saatlik(df)
    if len(d4) < 40:
        return None
    ust = []
    trend_kirilimi(d4, P, ust_liste=ust)
    ustunde = [c for c in ust if c > fiyat]
    return min(ustunde) if ustunde else None


def ilk_hedef(r):
    if "hedefler" in r:
        return r["hedefler"][0][1] if r["hedefler"] else None
    return r.get("hedef")


def etkin_hedef(fiyat, hedef, direnc):
    """Fiyatın üstündeki hedef ve direncin yakın olanı. Dönüş: (hedef, dirence_gore_mi)."""
    adaylar = [(h, ad) for h, ad in ((hedef, "hedef"), (direnc, "direnc")) if h is not None and h > fiyat]
    if not adaylar:
        return None, False
    h, ad = min(adaylar)
    return h, ad == "direnc"


def hedef_bilgisi(r):
    return etkin_hedef(r["fiyat"], ilk_hedef(r), r.get("direnc"))


def rg_hesapla(fiyat, stop, hedef):
    if hedef is None or hedef <= fiyat or fiyat <= stop:
        return None
    return (hedef - fiyat) / (fiyat - stop)


def giris_satiri(fiyat, stop, hedef, dirence=False):
    """'En fazla bu fiyata kadar gir' sınırı: risk/getiri GIRIS_MIN_RG'nin altına düşmesin.
    Hedef olarak ilk hedef ya da (daha yakınsa) 4 saatlik direnç alınır."""
    rg = rg_hesapla(fiyat, stop, hedef)
    if rg is None:
        return ""
    sinir = (hedef + GIRIS_MIN_RG * stop) / (1 + GIRIS_MIN_RG)
    ek = " · hedef olarak 4s direnç alındı" if dirence else ""
    if rg < GIRIS_MIN_RG:
        return (f"⚠️ R/G şu an {sayi(rg, 1)} ({sayi(GIRIS_MIN_RG, 1)} altında) · "
                f"giriş sınırı {sayi(sinir)} geçilmiş{ek}\n")
    return (f"Giriş sınırı {sayi(sinir)} (R/G ≥ {sayi(GIRIS_MIN_RG, 1)} için) · "
            f"şu an R/G {sayi(rg, 1)}{ek}\n")


ESKI_STOP_GOSTER = False   # 6 Ara (görünüm, kullanıcı onayı): çizgiye göre eski "Stop" ve "Giriş sınırı / R/G" satırları kaldırıldı;
                           # stop olarak 🛡 2×ATR kullanılıyor. Değerler kayıtta kalır (stop, rg).
MUM_AYRINTI_GOSTER = False # 6 Ara (görünüm, kullanıcı onayı): 🕯 satırından gövde/ATR ve üst fitil kaldırıldı (canlıda fark yok); kapanış konumu kalır.


def risk_getiri_satiri(r):
    if not ESKI_STOP_GOSTER:
        return ""
    hedef, dirence = hedef_bilgisi(r)
    return giris_satiri(r["fiyat"], r["stop"], hedef, dirence)


def direnc_satiri(r):
    if "direnc" not in r:
        return ""
    if r["direnc"] is None:
        return "4s düşen çizgi direnci: geçerli çizgi yok\n"
    uzak = (r["direnc"] / r["fiyat"] - 1) * 100
    return f"4s düşen çizgi direnci {sayi(r['direnc'])} (+%{sayi(uzak, 1)})\n"


def analiz(sembol, bugun):
    """(durum, trend_sonucu, asiri_sonucu) döner.
    durum: veri_yok / kisa / bugun_yok / yok / bulundu (iki taramadan en az biri sinyal verdi)"""
    df = veri_cek(sembol)
    if df is None:
        return "veri_yok", None, None
    if len(df) < MIN_MUM:
        return "kisa", None, None
    if df.index[-1].date() != bugun:
        return "bugun_yok", None, None   # tatil günü ya da bugün hiç işlem görmemiş hisse
    ds = SAATLIK.get(sembol, df)         # 4s modunda likidite ve hareketsiz saat ölçümü saatlik tablodan
    try:
        GUNLUK_DEG[sembol] = float(gunluk_degisim(df))
        SON_FIYAT[sembol] = float(df["Close"].iloc[-1])
        _g = np.array(df.index.date)
        _o = df[_g != _g[-1]]
        if len(_o):
            ONCEKI_15DK[sembol] = float(_o["Close"].iloc[-1])
    except Exception:
        pass
    LIKIDITE[sembol] = gunluk_islem_tutari(ds, bugun)
    DONUK[sembol] = donuk_orani(ds, bugun)
    if sembol in RETEST_IZLE:            # bu hissenin bugün bildirilmiş kırılımı var: retest oldu mu
        try:
            RETEST_SONUC[sembol] = retest_kontrol(df, RETEST_IZLE[sembol])
        except Exception as e:
            print(f"Retest kontrolü hata verdi: {sembol} ({type(e).__name__}: {e})")
    tr_r = trend_sinyali(df, sembol)
    if tr_r and LIKIDITE_MIN > 0 and LIKIDITE[sembol] < LIKIDITE_MIN:   # nan ise filtre uygulanmaz
        tr_r = None
    if tr_r and DONUK_MAX < 1.0 and DONUK[sembol] > DONUK_MAX:           # nan ise filtre uygulanmaz
        tr_r = None
    gunluk_ok = True
    if tr_r and tr_r.get("kademe") in ("guclu", "hacimsiz", "elenen"):
        gunluk_ok = gunluk_tutarli(sembol, bugun)
        if not gunluk_ok:
            tr_r.setdefault("ozellik", {})["gunluk_tutarsiz"] = True
            print(f"{sembol}: günlük veri gün içi veriyle tutarsız; göreli güç / 52h zirve / günlük çizgi / ATR atlandı")
            if VERI_FILTRE and tr_r.get("kademe") in ("guclu", "hacimsiz"):
                tr_r["kademe"] = "elenen"        # k7 (6 Ara): bozuk veriye dayanan sinyal bildirilmez; kaydedilir, raporda ayrı ölçülür
                tr_r["eleme"] = "veri"
    if GG_GOSTER and gunluk_ok and tr_r and tr_r.get("kademe") in ("guclu", "hacimsiz", "elenen"):
        g = goreli_guc(sembol, bugun)
        if g is None and SADECE_GUCLU and GG_YOK_ELE and tr_r.get("kademe") in ("guclu", "hacimsiz"):
            tr_r["kademe"] = "elenen"            # k10 düzeltme (14 Ara): güç hesaplanamadı → 📡 radar (+40) şartı doğrulanamaz; kaydedilir (KARCL 14 Ara)
            tr_r["eleme"] = "gg_yok"
        if g is not None:
            tr_r.setdefault("ozellik", {})["gg126"] = round(float(g), 1)
            if GG_FILTRE and g <= -GG_ESIK and tr_r.get("kademe") in ("guclu", "hacimsiz"):
                tr_r["kademe"] = "elenen"        # bildirilmez; kaydedilir, raporda "zayıf hisse nedeniyle elenen" ayrı ölçülür
                tr_r["eleme"] = "zayif"
            elif SADECE_GUCLU and g < GG_ESIK and tr_r.get("kademe") in ("guclu", "hacimsiz"):
                tr_r["kademe"] = "elenen"        # k8 (7 Ara): nötr hisse kırılımı bildirilmez; kaydedilir, raporda ayrı ölçülür
                tr_r["eleme"] = "notr"
            elif SADECE_GUCLU and g < RADAR_GG_ESIK and tr_r.get("kademe") in ("guclu", "hacimsiz"):
                tr_r["kademe"] = "elenen"        # k10 (11 Ara): radar eşiği altı güçlü hisse; kaydedilir
                tr_r["eleme"] = "radar_esik"
    if ZIRVE_GOSTER and gunluk_ok and tr_r and tr_r.get("kademe") in ("guclu", "hacimsiz", "elenen"):
        try:
            z = zirve52_hesap(veri_cek_gunluk(sembol), bugun)
            if z is not None:
                tr_r.setdefault("ozellik", {})["zirve52"] = round(z, 3)
        except Exception as e:
            print(f"52 hafta zirve hesabı hata verdi: {sembol} ({type(e).__name__}: {e})")
    if KAP_GOSTER and kap_bilgi is not None and tr_r and tr_r.get("kademe") in ("guclu", "hacimsiz"):
        try:
            gd = veri_cek_gunluk(sembol)
            sat, kay = kap_bilgi.bilgi(sembol, None if gd is None else gd["Close"], _XU_GUNLUK.get("seri"))
            tr_r["kap_satirlar"] = sat
            tr_r.setdefault("ozellik", {}).update(kay)
        except Exception as e:
            print(f"KAP bilgisi eklenemedi: {sembol} ({type(e).__name__}: {e})")
    if GUNLUK_GOSTER and gunluk_ok and tr_r and tr_r.get("kademe") in ("guclu", "hacimsiz"):
        try:
            tr_r["gunluk_cizgi"] = gunluk_bilgi(sembol, float(df["Close"].iloc[-1]))
        except Exception as e:
            print(f"Günlük çizgi hesabı hata verdi: {sembol} ({type(e).__name__}: {e})")
    if CIKIS_GOSTER and gunluk_ok and tr_r and tr_r.get("kademe") in ("guclu", "hacimsiz"):
        try:
            a = gunluk_atr(veri_cek_gunluk(sembol), bugun)
            if a is not None:
                tr_r["atr_g"] = a
                tr_r.setdefault("ozellik", {})["atr_g"] = round(a / float(tr_r["fiyat"]) * 100, 2)   # günlük ATR % (kayıt: ölçüm için)
        except Exception as e:
            print(f"Günlük ATR hesaplanamadı: {sembol} ({type(e).__name__}: {e})")
    try:
        as_r = asiri_satis(df, sembol) if ASIRI_GOSTER else None
    except Exception as e:               # tek hissenin hesap hatası taramanın tamamını durdurmasın
        print(f"Aşırı satış hesabı hata verdi: {sembol} ({type(e).__name__}: {e})")
        as_r = None
    if DIRENC_GOSTER and (tr_r or as_r):
        try:
            uzun = veri_cek_uzun(sembol)
            direnc = direnc_4s(uzun if uzun is not None else df, float(df["Close"].iloc[-1]))
            for r in (tr_r, as_r):
                if r:
                    r["direnc"] = direnc
        except Exception as e:
            print(f"4 saatlik direnç hesabı hata verdi: {sembol} ({type(e).__name__}: {e})")
    return ("bulundu" if (tr_r or as_r) else "yok"), tr_r, as_r


def sayi(x, n=2, isaretli=False):
    s = f"{x:+.{n}f}" if isaretli else f"{x:.{n}f}"
    return s.replace(".", ",")


def eksik_sartlar(isaret):
    adlar = (("🟢", "yeşil mum"), ("📊", "hacim"))   # k5: yalnız karara giren teyitler "eksik" sayılır (🔒📈🔵🌊 bilgi amaçlı)
    return [ad for sim, ad in adlar if sim not in isaret]


def kama_satiri(r):
    if r.get("kama") is None:
        return ""
    if r.get("kama_ustunde"):
        ek = " · fiyat üstünde" + (" (yeni kesişim)" if r.get("kama_yeni") else "")
    else:
        ek = " · fiyat altında"
    return f"KAMA {sayi(r['kama'])}{ek}\n"


def gunluk_satiri(r):
    g = r.get("gunluk_cizgi")
    if not g:
        return ""
    if g["tur"] == "kirildi":
        zaman = "bugün" if g["geri"] == 0 else f"{g['geri']} gün önce"
        return f"📅 Günlük: düşen çizgi kırıldı ({zaman}, çizgi üstü %{sayi(g['yuzde'], 1, True)})\n"
    if g["tur"] == "altinda":
        return f"📅 Günlük: düşen çizgi %{sayi(g['yuzde'], 1)} yukarıda\n"
    if g["tur"] == "yakin":
        return f"📅 Günlük: düşen çizgiye yapışık (%{sayi(g['yuzde'], 1, True)})\n"
    return "📅 Günlük: geçerli düşen çizgi yok\n"


def sikisma_satiri(r):
    o = r.get("sikisma")
    if o is None:
        return ""
    if o < SIKISMA_ESIK:
        return f"🗜 Sıkışma: var · kırılım öncesi mum boyu normalin %{o * 100:.0f} düzeyinde\n"
    return f"🗜 Sıkışma: yok · mum boyu normalin %{o * 100:.0f} düzeyinde\n"


def stop_hedef_satirlari(r):
    satir = f"Stop {sayi(r['stop'])} (-%{sayi(r['stop_uzak'], 1)})\n" if ESKI_STOP_GOSTER else ""
    if r["hedefler"]:
        satir += "Hedef " + " · ".join(sayi(sv) for _, sv in r["hedefler"]) + "\n"
    else:
        satir += "Hedef: fib seviyeleri geçilmiş\n"
    if r.get("ust_cizgi"):
        satir += f"⚠️ Üstte hâlâ geçerli çizgi var: {sayi(r['ust_cizgi'])}\n"
    return satir


def siralama_anahtari(r):
    """En cok teyit once; sonra ustte cizgi uyarisi olmayan; sonra hacim, temas."""
    return (-r["teyit"], r.get("ust_cizgi") is not None, -(r["hacim"] or 0.0), -r["temas"], r["sembol"])


def cizgi_nokta_satiri(r):
    a, b = r.get("nokta_i"), r.get("nokta_j")
    if not a or not b:
        return ""
    return f"Çizgi noktaları: {a[0]:%d.%m %H:%M} ({sayi(a[1])}) → {b[0]:%d.%m %H:%M} ({sayi(b[1])})\n"


def kirilim_mum_satiri(r):
    if r.get("kirilim_geri") is None or r.get("kirilim_zaman") is None:
        return ""
    g = r["kirilim_geri"]
    durum = "aktif, kapanmadı" if g == 0 else f"kapanmış, {g} mum önce"
    return f"Kırılım mumu: {r['kirilim_zaman']:%H:%M} ({durum})\n"


def baglam_satirlari(r):
    """Mesaja karar yardımcısı satırlar (bilgi; eleme yapmaz): piyasa bağlamı, hissenin endekse göre gücü, kırılım mumunun kalitesi.
    ✅/⚠️ işaretleri henüz kanıtlanmamış eşiklere göre (RVOL_ESIK, KAP_KONUM_ESIK, GOVDE_ATR_ESIK, GENISLIK_ESIK); rapor biriktikçe doğrulanır."""
    oz = r.get("ozellik") or {}
    out = ""
    e, g = BAGLAM.get("endeks"), BAGLAM.get("genislik")
    parca = []
    if e is not None:
        parca.append(f"BIST100 %{sayi(e, 1, True)}")
    if g is not None:
        parca.append(f"{'✅' if g >= GENISLIK_ESIK else '⚠️'} yükselen hisse oranı %{int(round(g * 100))}")
    if parca:
        out += "🌐 " + " · ".join(parca) + "\n"
    parca = []
    if r.get("gunluk") is not None and e is not None:
        fark = float(r["gunluk"]) - e
        parca.append(f"{'✅' if fark > 0 else '⚠️'} endeksten %{sayi(abs(fark), 1)} {'güçlü' if fark > 0 else 'zayıf'}")
    if oz.get("rvol") is not None:
        parca.append(f"{'✅' if oz['rvol'] >= RVOL_ESIK else '⚠️'} hacim {sayi(oz['rvol'], 1)}x (saatine göre)")
    if parca:
        out += "💪 " + " · ".join(parca) + "\n"
    parca = []
    if oz.get("kapkonum") is not None:
        parca.append(f"{'✅' if oz['kapkonum'] >= KAP_KONUM_ESIK else '⚠️'} kapanış mum aralığının %{int(round(oz['kapkonum'] * 100))}'inde")
    if MUM_AYRINTI_GOSTER and oz.get("govde_atr") is not None:
        parca.append(f"{'✅' if oz['govde_atr'] >= GOVDE_ATR_ESIK else '⚠️'} gövde {sayi(oz['govde_atr'], 1)} ATR")
    if MUM_AYRINTI_GOSTER and oz.get("ustfitil") is not None and oz["ustfitil"] >= 0.3:
        parca.append(f"⚠️ üst fitil %{int(round(oz['ustfitil'] * 100))}")
    if parca:
        out += "🕯 " + " · ".join(parca) + "\n"
    return out


def temel_satiri(r):
    if not TEMEL_GOSTER or temel_kart is None:
        return ""
    x = temel_kart.satir(r["sembol"], r.get("fiyat"))
    return x + "\n" if x else ""


def blok_trend(r, yildiz):
    gun = f"gün {sayi(r['gunluk'], 1, True)}%" if r["gunluk"] is not None else "gün ?"
    hac = f" · hacim {sayi(r['hacim'], 1)}x" if r["hacim"] is not None else ""
    return (
        f"{yildiz}{r['sembol']}  {sayi(r['fiyat'])} TL  ({gun})\n"
        f"Çizgi {sayi(r['cizgi'])} · {r['temas']} temas · çizgi üstü %{sayi(r['kirilim'], 1, True)}{hac}\n"
        f"{kirilim_mum_satiri(r)}"
        f"Teyit {r['teyit']}/{TEYIT_TOPLAM} {r['isaret']}"
        f"{'  · eksik: ' + ', '.join(r['eksik']) if r['eksik'] else ''}\n"
        f"{goreli_satiri(r)}"
        f"{kap_satiri(r)}"
        f"{temel_satiri(r)}"
        f"{zirve_satiri(r)}"
        f"{kama_satiri(r)}"
        f"{gunluk_satiri(r)}"
        f"{sikisma_satiri(r)}"
        f"{baglam_satirlari(r)}"
        f"{stop_hedef_satirlari(r)}"
        f"{cikis_satiri(r)}"
        f"{risk_getiri_satiri(r)}"
        f"{direnc_satiri(r)}"
        f"https://www.tradingview.com/chart/?symbol=BIST%3A{r['sembol']}\n"
    )


def tl_kisa(x):
    return f"{x / 1e6:.1f}".replace(".", ",") + " mn"


def likidite_ozeti(sinyaller):
    """Deneme modunda: 582 hissenin gunluk islem tutari dagilimi (esigi veriden secmek icin)."""
    v = {s: x for s, x in LIKIDITE.items() if x == x}
    if not v:
        return "💧 Likidite verisi hesaplanamadı."
    sirali = sorted(v.values())
    yuzde = lambda q: sirali[min(len(sirali) - 1, int(q * len(sirali)))]
    satirlar = [f"💧 Günlük işlem tutarı dağılımı (son {LIKIDITE_GUN} günün medyanı, TL) · {len(v)} hisse",
                "Yüzdelikler: " + " · ".join(f"%{int(q * 100)}: {tl_kisa(yuzde(q))}" for q in (0.1, 0.25, 0.5, 0.75, 0.9)),
                ""]
    kenar = [0, 1e6, 2.5e6, 5e6, 10e6, 25e6, 50e6, float("inf")]
    for alt, ust in zip(kenar[:-1], kenar[1:]):
        grup = sorted((x, s) for s, x in v.items() if alt <= x < ust)
        if not grup:
            continue
        ad = f"{tl_kisa(alt)} - {tl_kisa(ust)}" if ust != float("inf") else f"{tl_kisa(alt)} üstü"
        if alt == 0:
            ad = f"{tl_kisa(ust)} altı"
        orta = len(grup) // 2
        ornek = ", ".join(s for _, s in grup[max(0, orta - 1):orta + 2])
        satirlar.append(f"{ad}: {len(grup)} hisse (örn. {ornek})")
    if sinyaller:
        satirlar += ["", "Şu an sinyal verenler: " + " · ".join(
            f"{r['sembol']} {tl_kisa(v[r['sembol']]) if r['sembol'] in v else '?'}" for r in sinyaller)]
    satirlar += ["", "Eşik seçmek için: \"şu banttan altı bana sığ\" demeniz yeter (LIKIDITE_MIN)."]
    return "\n".join(satirlar)


def donuk_ozeti(sinyaller):
    """Deneme modunda: donuk saat orani dagilimi (DONUK_MAX esigini veriden secmek icin)."""
    d = {s: x for s, x in DONUK.items() if x == x}
    if not d:
        return "🧊 Donuk saat verisi hesaplanamadı."
    yz = lambda x: f"%{round(x * 100)}"
    satirlar = [f"🧊 Hareketsiz saat oranı (fiyatı en fazla {HAREKET_TIK} adım oynayan ya da hiç işlem görmeyen seans saatlerinin payı, son {DONUK_GUN} gün) · {len(d)} hisse", ""]
    kenar = [0, 0.10, 0.20, 0.30, 0.50, 0.70, 1.01]
    for alt, ust in zip(kenar[:-1], kenar[1:]):
        grup = sorted((x, s) for s, x in d.items() if alt <= x < ust)
        if not grup:
            continue
        ad = f"{yz(alt)} - {yz(min(ust, 1.0))}" if ust <= 1.0 else f"{yz(alt)} üstü"
        orta = len(grup) // 2
        ornek = ", ".join(s for _, s in grup[max(0, orta - 1):orta + 2])
        satirlar.append(f"{ad}: {len(grup)} hisse (örn. {ornek})")
    en_donuk = sorted(((x, s) for s, x in d.items()), reverse=True)[:15]
    satirlar += ["", "En donuk 15: " + " · ".join(f"{s} {yz(x)}" for x, s in en_donuk)]
    izle = [f"{s} {yz(d[s])}" if s in d else f"{s} yok" for s in IZLE_HISSE]
    satirlar.append("İzlenenler: " + " · ".join(izle))
    if sinyaller:
        satirlar += ["", "Şu an sinyal verenler: " + " · ".join(
            f"{r['sembol']} {yz(d[r['sembol']]) if r['sembol'] in d else '?'}" for r in sinyaller)]
    satirlar += ["", "Eşik seçmek için: \"şu orandan üstü donuk\" demeniz yeter (DONUK_MAX)."]
    return "\n".join(satirlar)


def mum_oncesi(geri):
    return "şu anki mum" if geri == 0 else f"{geri} mum önce"


def blok_aday(r, yildiz):
    gun = f"gün {sayi(r['gunluk'], 1, True)}%" if r["gunluk"] is not None else "gün ?"
    return (
        f"{yildiz}{r['sembol']}  {sayi(r['fiyat'])} TL  ({gun})\n"
        f"Düşen çizgi {sayi(r['cizgi'])} (fiyat %{sayi(-r['kirilim'], 1)} altında) · {r['temas']} temas\n"
        f"MFI yukarı kesti ({mum_oncesi(r['mfi_geri'])}) · Wave Trend al ({mum_oncesi(r['wt_geri'])})\n"
        f"🔔 Midas alarmı: {sayi(r['cizgi'])} üstü\n"
        f"{stop_hedef_satirlari(r)}"
        f"{risk_getiri_satiri(r)}"
        f"https://www.tradingview.com/chart/?symbol=BIST%3A{r['sembol']}\n"
    )


def blok_asiri(r, yildiz):
    gun = f"gün {sayi(r['gunluk'], 1, True)}%" if r["gunluk"] is not None else "gün ?"
    kriterler = " · ".join(f"{ad} {ISARET[d]}" for (ad, _), d in zip(ASIRI_KRITERLER, r["durumlar"]))
    if r["hedef"] is not None:
        hedef = f"Hedef {sayi(r['hedef'])} (+%{sayi(r['hedef_uzak'], 1)})"
    else:
        hedef = "Hedef yok (fiyat Nadaraya orta çizgisinin üstünde)"
    return (
        f"{yildiz}{r['sembol']}  {sayi(r['fiyat'])} TL  ({gun} · açılıştan {sayi(r['acilis'], 1, True)}%)\n"
        f"Puan {r['puan']}/5 · {kriterler}\n"
        f"Teyit {r['teyit']}/3 {r['isaret']}\n"
        f"Stop {sayi(r['stop'])} (-%{sayi(r['stop_uzak'], 1)}) · {hedef}\n"
        f"{risk_getiri_satiri(r)}"
        f"{direnc_satiri(r)}"
        f"https://www.tradingview.com/chart/?symbol=BIST%3A{r['sembol']}\n"
    )


def bolum(tur, ad, liste, blok_fonksiyonu):
    """Bir başlık altındaki hisseleri (sembol, metin) çiftleri olarak hazırlar; ilki ⭐ (birden çoksa)."""
    bloklar = []
    for sira, r in enumerate(liste):
        yildiz = "⭐ " if (sira == 0 and len(liste) > 1) else ""
        bloklar.append((r["sembol"], blok_fonksiyonu(r, yildiz)))
    return (tur, ad, bloklar)


def mesaj_parcalari(bolumler, simdi, onek="", ek_satir="", baslik=None, alt=None):
    """Tüm başlıkları tek mesajda toplar; çok uzarsa parçalara böler.
    Dönüş: [(metin, [(tur, sembol), ...]), ...]  (her parçada hangi hisselerin gittiği bilinsin diye)."""
    ust = baslik if baslik is not None else f"{onek}📡 BIST tarayıcı · {simdi:%H:%M}"
    if ek_satir:
        ust += "\n" + ek_satir
    if alt is None:
        alt = (giris_hatirlatmasi(simdi) +
               "⚠️ Veri ~15 dk gecikmeli. Aktif mumda sinyal, mum kapanınca kaybolabilir. "
               "Girmeden önce grafiği ve Midas'taki güncel fiyatı kontrol et.")
    parcalar, mevcut, anahtarlar = [], ust + "\n", []
    for tur, ad, bloklar in bolumler:
        mevcut += f"\n{ad} · {len(bloklar)} hisse\n\n"
        for sembol, metin in bloklar:
            if len(mevcut) + len(metin) > 3500:
                parcalar.append((mevcut.rstrip(), anahtarlar))
                mevcut, anahtarlar = f"{ad} (devam)\n\n", []
            mevcut += metin + "\n"
            anahtarlar.append((tur, sembol))
    parcalar.append(((mevcut + alt).strip(), anahtarlar))
    return parcalar


def giris_hatirlatmasi(simdi):
    """Günün İLK kırılım mesajına bir kez eklenen hatırlatma (her mesajda değil; kullanıcı isteği, 28 Kas)."""
    yol = DURUM_DOSYASI.parent / "giris_hatirlatma.txt"
    bugun = f"{simdi:%Y-%m-%d}"
    try:
        if yol.exists() and yol.read_text(encoding="utf-8").strip() == bugun:
            return ""
        yol.parent.mkdir(exist_ok=True)
        yol.write_text(bugun, encoding="utf-8")
    except Exception:
        pass
    return ("⏱ Günün hatırlatması: testte (2 yıl) kırılım anında almak, gün sonuna kadar beklemekten ortalama %0,3 kötü çıktı. "
            "Acele etme.\n")


SABAH_ETIKET = True   # k5: 10:00-12:00 sinyallerine uyarı satırı (karar A, 25 Kas). Rapor zaten saate göre ayrı ölçüyor.


def sabah_satiri(simdi):
    if SABAH_ETIKET and simdi.hour * 60 + simdi.minute < 12 * 60:
        return ("⚠️ SABAH SİNYALİ (10:00-12:00): geçmişte belirgin şekilde zayıf "
                "(çoğu kırdığı seviyenin altına geri döndü). Öğleden sonrakilerden daha temkinli bak.")
    return ""


def gonder(bolumler, simdi, onek="", ek_satir=""):
    """Mesajı yollar. Dönüş: (başarıyla giden (tur, sembol) kümesi, hata_var_mı)."""
    gitti, hata = set(), False
    for metin, anahtarlar in mesaj_parcalari(bolumler, simdi, onek, ek_satir):
        if telegram_gonder(metin):
            gitti |= set(anahtarlar)
        else:
            hata = True
    return gitti, hata


# ------------------------------------------------------- sinyal kaydı ve gün sonu raporu
GERI_TEST_PAY = 0.5   # geri test: fiyat kırılan seviyenin en fazla bu kadar % üstüne indiyse 'geri test yaptı' sayılır
GECMIS_SINIR = 600   # geçmişte en fazla bu kadar değerlendirilmiş sinyal tutulur


def kayit_yap(tur, r, simdi):
    """Gönderilen bir sinyalin sonradan değerlendirilmesi için gereken bilgiler."""
    hedef, _ = hedef_bilgisi(r)      # mesajdaki hedef: ilk hedef ya da daha yakınsa 4s direnç
    if tur in ("g", "h", "x", "e"):
        ek = dict(ust_cizgi=r.get("ust_cizgi") is not None, teyit=r["teyit"], sikisma=r.get("sikisma"))
        if tur in ("g", "h", "x"):
            ek["tmax"] = TEYIT_TOPLAM      # teyit kaç üzerinden (eski 4'lü kayıtlarla karışmasın)
        if tur in ("g", "h", "x"):
            ek["kirilan"] = r["cizgi"]     # kırılan çizginin değeri (rapor: kırdığı yerin altına geri düştü mü)
        if tur == "x":
            ek["isaret"] = r["isaret"]
        if tur == "e":
            ek["cizgi"] = r["cizgi"]
    else:
        ek = dict(puan=r["puan"], teyit=r["teyit"])
    if tur in ("g", "h", "x"):
        ek["isaret"] = r.get("isaret", "")
        oz = dict(r.get("ozellik") or {})
        if r.get("gunluk") is not None:
            oz["gun"] = round(float(r["gunluk"]), 2)               # hissenin o anki günlük değişimi
            if BAGLAM.get("endeks") is not None:
                oz["alfa_gun"] = round(float(r["gunluk"]) - BAGLAM["endeks"], 2)   # hisse - endeks (gün içi, sinyal anında)
        if oz:
            ek["oz"] = oz
        bag = {a: round(v, 2) for a, v in (("endeks", BAGLAM.get("endeks")), ("genislik", BAGLAM.get("genislik")),
                                            ("medyan", BAGLAM.get("medyan"))) if v is not None}
        if bag:
            ek["bag"] = bag
        if r.get("eleme"):
            ek["eleme"] = r["eleme"]
    rg = rg_hesapla(r["fiyat"], r["stop"], hedef)
    if rg is not None:
        ek["rg_ok"] = bool(rg >= GIRIS_MIN_RG)
    return dict(tur=tur, sembol=r["sembol"], saat=f"{simdi:%H:%M}", fiyat=r["fiyat"],
                stop=r["stop"], hedef=hedef, surum=KURAL_SURUMU, **ek)


def kayit_dosyasi():
    return DURUM_DOSYASI.parent / "sinyaller.json"


def gecmis_dosyasi():
    return DURUM_DOSYASI.parent / "gecmis.json"


def kayit_oku(bugun_str):
    try:
        d = json.loads(kayit_dosyasi().read_text(encoding="utf-8"))
        if d.get("tarih") == bugun_str:
            return d.get("kayitlar", [])
    except Exception:
        pass
    return []


def kayit_ekle(bugun_str, yeni):
    DURUM_DOSYASI.parent.mkdir(exist_ok=True)
    kayit_dosyasi().write_text(
        json.dumps({"tarih": bugun_str, "kayitlar": kayit_oku(bugun_str) + yeni}, ensure_ascii=False),
        encoding="utf-8")


def gecmis_oku():
    try:
        return json.loads(gecmis_dosyasi().read_text(encoding="utf-8"))
    except Exception:
        return []


def gecmis_yaz(bugun_str, yeni):
    """Bugünün değerlendirilmiş sinyallerini geçmişe ekler (aynı gün iki kez çalışırsa üstüne yazar)."""
    liste = [k for k in gecmis_oku() if k.get("tarih") != bugun_str] + yeni
    DURUM_DOSYASI.parent.mkdir(exist_ok=True)
    gecmis_dosyasi().write_text(json.dumps(liste[-GECMIS_SINIR:], ensure_ascii=False), encoding="utf-8")


def veri_cek_15dk(sembol):
    """Gün sonu değerlendirmesi için ham 15 dakikalık mumlar (birleştirme yok)."""
    df = None
    for deneme in range(3):
        try:
            df = yf.Ticker(sembol + ".IS").history(period="5d", interval="15m", auto_adjust=True)
        except Exception:
            df = None
        if df is not None and not df.empty:
            break
        time.sleep(1.5 * (deneme + 1))
    if df is None or df.empty:
        return None
    df = df[["Open", "High", "Low", "Close", "Volume"]].dropna()
    if df.empty:
        return None
    if df.index.tz is None:
        df.index = df.index.tz_localize("UTC")
    df.index = df.index.tz_convert("Europe/Istanbul")
    return df


def endeks_verisi():
    """BIST100 (XU100) 15 dakikalık mumlar; alınamazsa None."""
    return veri_cek_15dk("XU100")


def _bas_zamani(k, tarih):
    h, m = (int(x) for x in k["saat"].split(":"))
    dak = -(-(h * 60 + m) // 15) * 15
    return pd.Timestamp(tarih.year, tarih.month, tarih.day, tz=TR) + pd.Timedelta(minutes=dak)


def endeks_getirisi(df_e, k, tarih):
    """Sinyalden sonraki ilk 15 dk sınırından gün sonuna BIST100 yüzde değişimi; veri yoksa None."""
    if df_e is None:
        return None
    gunluk = np.array(df_e.index.date) == tarih
    yol = df_e[(df_e.index >= _bas_zamani(k, tarih)) & gunluk]
    if yol.empty:
        return None
    return (float(yol["Close"].iloc[-1]) / float(yol["Open"].iloc[0]) - 1) * 100


def endeks_gunluk(df_e, tarih):
    """BIST100'ün o günkü değişimi (dünkü son 15 dk kapanışına göre, bugünkü son kapanış); veri yoksa None."""
    if df_e is None:
        return None
    gunler = np.array(df_e.index.date)
    bugun, once = df_e[gunler == tarih], df_e[gunler < tarih]
    if bugun.empty or once.empty:
        return None
    return (float(bugun["Close"].iloc[-1]) / float(once["Close"].iloc[-1]) - 1) * 100


def degerlendir(k, df15, tarih):
    """Sinyalden SONRAKİ 15 dakikalık mumlara bakar (sinyal saatini bir sonraki 15 dk sınırına yuvarlar).
    Stop/hedef kullanılmaz. en yüksek / en düşük / kapanış: sinyal fiyatına göre yüzde (sinyalden günün sonuna kadar).
    Kırılım sinyallerinde (g, h, x) ayrıca kırılan çizginin değerine göre: gün sonu seviyenin üstünde mi, mumlardan biri
    kapanışla seviyenin altına indi mi (seviye_alt_saat), fitille deldi mi (seviye_fitil_saat).
    sonuc: bos (mum verisi yok) ya da tamam."""
    h, m = (int(x) for x in k["saat"].split(":"))
    dak = -(-(h * 60 + m) // 15) * 15
    bas = pd.Timestamp(tarih.year, tarih.month, tarih.day, tz=TR) + pd.Timedelta(minutes=dak)
    gunluk = np.array(df15.index.date) == tarih
    yol = df15[(df15.index >= bas) & gunluk]
    if yol.empty:
        return dict(sonuc="bos")
    giris = k["fiyat"]
    ek = {}
    if k.get("cizgi"):
        asan = yol[yol["High"] >= k["cizgi"]]
        ek = dict(kirdi=not asan.empty, kirdi_saat=None if asan.empty else f"{asan.index[0]:%H:%M}")
    kap = float(yol["Close"].iloc[-1])
    if k["tur"] in ("g", "h", "x"):
        seviye = k.get("kirilan") or k["stop"] / (1 - STOP_ALTI / 100.0)   # eski kayıtlarda çizgi stoptan geri hesaplanır
        alt_kap = yol[yol["Close"] < seviye]
        fitil = yol[yol["Low"] < seviye]
        ek.update(seviye=float(seviye), kap_seviye=(kap / seviye - 1) * 100,
                  seviye_alt_saat=None if alt_kap.empty else f"{alt_kap.index[0]:%H:%M}",
                  seviye_fitil_saat=None if fitil.empty else f"{fitil.index[0]:%H:%M}")
        # geri test: sinyal seviyeden uzaktayken fiyat seviyenin %GERI_TEST_PAY üstüne kadar döndü mü, orada tuttu mu
        giris_gt = float(seviye) * (1 + GERI_TEST_PAY / 100)
        if giris <= giris_gt:
            ek.update(geri="yakin")                      # sinyal zaten seviyeye çok yakın: ayrı bir geri test beklenemezdi
        else:
            dene = yol[yol["Low"] <= giris_gt]
            if dene.empty:
                ek.update(geri="yok")
            else:
                sonra = yol[yol.index >= dene.index[0]]
                tuttu = bool((sonra["Close"] >= seviye).all())
                ek.update(geri="tuttu" if tuttu else "kirildi", geri_saat=f"{dene.index[0]:%H:%M}",
                          geri_kap=(kap / giris_gt - 1) * 100)
    return dict(
        **ek, sonuc="tamam",
        yuk=(float(yol["High"].max()) / giris - 1) * 100,
        dus=(float(yol["Low"].min()) / giris - 1) * 100,
        kap=(kap / giris - 1) * 100,
    )


def sonuc_metni(k, d):
    """Kırılım sinyallerinde: kırdığı seviyenin üstünde mi kaldı, altına geri düştü mü. Diğer türlerde boş."""
    if "seviye" not in d:
        return ""
    sv = sayi(d["seviye"])
    if d["seviye_alt_saat"]:
        durum = f"↩️ {d['seviye_alt_saat']} mumunda kapanışla kırılım seviyesinin ({sv}) altına indi"
    elif d["seviye_fitil_saat"]:
        durum = f"〰️ {d['seviye_fitil_saat']} mumunda seviyeyi ({sv}) fitille deldi, kapanışla altına inmedi"
    else:
        durum = f"✅ gün içinde kırılım seviyesinin ({sv}) altına inmedi"
    yon = "üstünde" if d["kap_seviye"] >= 0 else "altında"
    gt = {"yok": f"🔁 Geri test yapmadı (seviyenin %{sayi(GERI_TEST_PAY, 1)} üstüne inmedi)",
          "yakin": "🔁 Sinyal zaten seviyeye yakındı",
          "tuttu": f"🔁 {d.get('geri_saat')} mumunda seviyeye geri döndü ve tuttu",
          "kirildi": f"🔁 {d.get('geri_saat')} mumunda seviyeye geri döndü, sonra altına kapandı"}.get(d.get("geri"))
    return f"{durum}\nGün sonu seviyenin %{sayi(abs(d['kap_seviye']), 1)} {yon}\n" + (gt + "\n" if gt else "")


def rapor_blogu(k, d):
    baslik = f"{k['sembol']}  {k['saat']} · {sayi(k['fiyat'])} TL"
    if k["tur"] == "x":
        baslik += f" · teyit {k.get('teyit')}/{TEYIT_TOPLAM} {k.get('isaret', '')}"
        if d["sonuc"] == "bos":
            return baslik + "\nmum verisi alınamadı\n"
        return (baslik + "\n"
                f"en yüksek %{sayi(d['yuk'], 1, True)} · en düşük %{sayi(d['dus'], 1, True)} · "
                f"kapanış %{sayi(d['kap'], 1, True)}\n"
                f"{sonuc_metni(k, d)}")
    if d["sonuc"] == "bos":
        return baslik + "\n" + "Sinyalden sonra mum verisi alınamadı\n"
    cizgi = ""
    if "kirdi" in d:
        cizgi = (f"Çizgiye ({sayi(k['cizgi'])}) {d['kirdi_saat']} mumunda ulaştı\n" if d["kirdi"]
                 else f"Çizgiye ({sayi(k['cizgi'])}) ulaşamadı\n")
    return (baslik + "\n"
            f"en yüksek %{sayi(d['yuk'], 1, True)} · en düşük %{sayi(d['dus'], 1, True)} · "
            f"kapanış %{sayi(d['kap'], 1, True)}\n"
            f"{cizgi}"
            f"{sonuc_metni(k, d)}")


def ozet_satiri(etiket, grup):
    """Değerlendirilmiş (mum verisi olan) sinyallerin kısa özeti."""
    grup = [k for k in grup if k.get("sonuc") != "bos"]
    if not grup:
        return None
    n = len(grup)
    ort = lambda alan: sum(k[alan] for k in grup) / n
    kd = [k for k in grup if "kirdi" in k]
    kirdi = f" · çizgiye ulaşan {sum(1 for k in kd if k['kirdi'])}/{len(kd)}" if kd else ""
    sv = [k for k in grup if "seviye_alt" in k]
    sevtxt = f" · kırdığı seviyenin altına kapanışla inen {sum(1 for k in sv if k['seviye_alt'])}/{len(sv)}" if sv else ""
    return (f"{etiket} {n} sinyal · artıda kapanan {sum(1 for k in grup if k['kap'] > 0)}/{n}"
            f"{sevtxt}{kirdi}\n   ort. en yüksek %{sayi(ort('yuk'), 1, True)} · "
            f"ort. en düşük %{sayi(ort('dus'), 1, True)} · ort. kapanış %{sayi(ort('kap'), 1, True)}")


def kisa_grup(ad, grup):
    """Tek satırlık özet: sinyal sayısı, artıda kapanan, ort. kapanış, kırdığı seviyenin altına inen, endeksi geçen."""
    g = [k for k in grup if k.get("sonuc") != "bos" and "kap" in k]
    if len(g) < 3:
        return None
    n = len(g)
    sv = [k for k in g if "seviye_alt" in k]
    al = [k["alfa"] for k in g if "alfa" in k]
    ek = (f" · seviye altı {sum(1 for k in sv if k['seviye_alt'])}/{len(sv)}" if sv else "") + \
         (f" · endeksi geçen {sum(1 for x in al if x > 0)}/{len(al)}" if al else "")
    return f"  {ad}: {n} · artıda {sum(1 for k in g if k['kap'] > 0)}/{n} · ort. kapanış %{sayi(sum(k['kap'] for k in g) / n, 1, True)}{ek}"


def ozellik_satirlari(gecmis):
    """Kırılımların (bildirilen + elenen) özelliklere göre karşılaştırması. Hepsi bilgi amaçlıdır; kural değildir."""
    kir = [k for k in gecmis if k["tur"] in ("g", "h", "x")]
    out = []

    def blok(baslik, ciftler):
        satir = [kisa_grup(ad, [k for k in kir if f(k)]) for ad, f in ciftler]
        satir = [x for x in satir if x]
        if satir:
            out.append(baslik)
            out.extend(satir)

    blok("⏰ Saate göre (🚀🔸🚫 hepsi):", (("10:00-12:00", lambda k: k["saat"] < "12:00"),
                                         ("12:00-15:00", lambda k: "12:00" <= k["saat"] < "15:00"),
                                         ("15:00 sonrası", lambda k: k["saat"] >= "15:00")))
    oz = lambda k, a: (k.get("oz") or {}).get(a)
    blok("🔬 Özelliğe göre (bildirilen + elenen):", (
        (f"hacim ≥ {RVOL_ESIK:g}x (saatine göre)", lambda k: oz(k, "rvol") is not None and oz(k, "rvol") >= RVOL_ESIK),
        (f"hacim < {RVOL_ESIK:g}x", lambda k: oz(k, "rvol") is not None and oz(k, "rvol") < RVOL_ESIK),
        (f"💪 göreli güç 6 ay ≥ +{GG_ESIK:g} (güçlü)", lambda k: oz(k, "gg126") is not None and oz(k, "gg126") >= GG_ESIK),
        ("göreli güç 6 ay nötr", lambda k: oz(k, "gg126") is not None and -GG_ESIK < oz(k, "gg126") < GG_ESIK),
        (f"göreli güç 6 ay ≤ −{GG_ESIK:g} (zayıf)", lambda k: oz(k, "gg126") is not None and oz(k, "gg126") <= -GG_ESIK),
        ("🧱 52 hafta zirvesine %3 içinde", lambda k: oz(k, "zirve52") is not None and oz(k, "zirve52") >= ZIRVE_DIRENC),
        ("🏔 52 hafta zirvesinin %3-15 altında", lambda k: oz(k, "zirve52") is not None and ZIRVE_YAKIN <= oz(k, "zirve52") < ZIRVE_DIRENC),
        ("🏚 52 hafta zirvesinden %40+ aşağıda", lambda k: oz(k, "zirve52") is not None and oz(k, "zirve52") < ZIRVE_UZAK),
        ("hisse endeksten güçlü (gün içi)", lambda k: oz(k, "alfa_gun") is not None and oz(k, "alfa_gun") > 0),
        ("hisse endeksten zayıf", lambda k: oz(k, "alfa_gun") is not None and oz(k, "alfa_gun") <= 0),
        (f"kapanış mum üst %{int((1 - KAP_KONUM_ESIK) * 100)}'inde", lambda k: oz(k, "kapkonum") is not None and oz(k, "kapkonum") >= KAP_KONUM_ESIK),
        ("kapanış mumun altında/ortasında", lambda k: oz(k, "kapkonum") is not None and oz(k, "kapkonum") < KAP_KONUM_ESIK),
        (f"gövde ≥ {GOVDE_ATR_ESIK:g} ATR", lambda k: oz(k, "govde_atr") is not None and oz(k, "govde_atr") >= GOVDE_ATR_ESIK),
        (f"gövde < {GOVDE_ATR_ESIK:g} ATR", lambda k: oz(k, "govde_atr") is not None and oz(k, "govde_atr") < GOVDE_ATR_ESIK),
        (f"piyasa genişliği ≥ %{int(GENISLIK_ESIK * 100)}", lambda k: (k.get("bag") or {}).get("genislik") is not None and k["bag"]["genislik"] >= GENISLIK_ESIK),
        (f"piyasa genişliği < %{int(GENISLIK_ESIK * 100)}", lambda k: (k.get("bag") or {}).get("genislik") is not None and k["bag"]["genislik"] < GENISLIK_ESIK),
        ("endeks gün içi ≥ 0", lambda k: (k.get("bag") or {}).get("endeks") is not None and k["bag"]["endeks"] >= 0),
        ("endeks gün içi < 0", lambda k: (k.get("bag") or {}).get("endeks") is not None and k["bag"]["endeks"] < 0)))
    ciftler = []
    for simge, ad in TEYIT_ADLARI:
        ciftler.append((f"{simge} {ad} VAR", lambda k, s=simge: bool(k.get("isaret")) and s in k["isaret"]))
        ciftler.append((f"{simge} {ad} yok", lambda k, s=simge: bool(k.get("isaret")) and s not in k["isaret"]))
    blok("✔️ Tek tek teyit (hangisi işe yarıyor):", ciftler)
    blok("🌐 Endeks filtresi:", ((f"endeks nedeniyle elenen (BIST100 ≤ %{ENDEKS_ESIK:g})", lambda k: k.get("eleme") == "endeks"),))
    blok("💪 Göreli güç filtresi:", ((f"zayıf hisse nedeniyle elenen (göreli güç 6 ay ≤ −{GG_ESIK:g})", lambda k: k.get("eleme") == "zayif"),))
    blok("💪 Yalnız güçlü kuralı:", ((f"nötr hisse nedeniyle elenen (göreli güç 6 ay −{GG_ESIK:g}…+{GG_ESIK:g})", lambda k: k.get("eleme") == "notr"),))
    blok("📡 Radar eşiği (k10):", ((f"güçlü ama +{RADAR_GG_ESIK:g} altı, bildirilmeyen (göreli güç 6 ay +{GG_ESIK:g}…+{RADAR_GG_ESIK:g})", lambda k: k.get("eleme") == "radar_esik"),))
    blok("🔺 Tavan filtresi:", ((f"tavan/tavana yakın diye elenen (gün ≥ %{TAVAN_ESIK:g})", lambda k: k.get("eleme") == "tavan"),))
    blok("🧩 Veri filtresi:", (("günlük veri tutarsız diye elenen", lambda k: k.get("eleme") == "veri"),))
    return out


def genel_toplam(gecmis):
    gunler = {k["tarih"] for k in gecmis}
    satirlar = [f"📈 Genel toplam ({len(gunler)} işlem günü)"]
    for tur, simge in (("g", "🚀"), ("h", "🔸"), ("e", "⏳"), ("a", "🔻"), ("x", "🚫 elenen")):
        satir = ozet_satiri(simge, [k for k in gecmis if k["tur"] == tur])
        if satir:
            satirlar.append(satir)
    # teyit sayisina gore (yalnizca 6'li sistemdeki 🚀 ve 🔸 kayitlari)
    for tur, simge in (("g", "🚀"), ("h", "🔸")):
        for n in range(MIN_TEYIT_HACIMSIZ if tur == "h" else MIN_TEYIT, TEYIT_TOPLAM + 1):
            grup = [k for k in gecmis if k["tur"] == tur and k.get("tmax") == TEYIT_TOPLAM and k.get("teyit") == n]
            satir = ozet_satiri(f"{simge} {n}/{TEYIT_TOPLAM} teyitli", grup)
            if satir:
                satirlar.append(satir)
    trend = [k for k in gecmis if k["tur"] in ("g", "h", "e") and "ust_cizgi" in k]
    for ad, secim in (("⚠️ üstte çizgi uyarılı 🚀🔸⏳", True), ("üstte çizgi uyarısız 🚀🔸⏳", False)):
        satir = ozet_satiri(ad, [k for k in trend if k["ust_cizgi"] == secim])
        if satir:
            satirlar.append(satir)
    rg_var = [k for k in gecmis if "rg_ok" in k and k["tur"] != "x"]
    for ad, secim in ((f"R/G ≥ {sayi(GIRIS_MIN_RG, 1)} olanlar", True), (f"⚠️ R/G < {sayi(GIRIS_MIN_RG, 1)} olanlar", False)):
        satir = ozet_satiri(ad, [k for k in rg_var if k["rg_ok"] == secim])
        if satir:
            satirlar.append(satir)
    surumler = sorted({k.get("surum", "eski") for k in gecmis})
    if len(surumler) > 1 or surumler != ["eski"]:
        satirlar.append("Kural sürümüne göre (🚀🔸 bildirilenler):")
        for sv in surumler:
            satir = ozet_satiri(f"  {sv}:", [k for k in gecmis if k.get("surum", "eski") == sv and k["tur"] in ("g", "h")])
            if satir:
                satirlar.append(satir)
            al_s = [k["alfa"] for k in gecmis if k.get("surum", "eski") == sv and "alfa" in k and k["tur"] in ("g", "h")]
            if al_s:
                satirlar.append(f"     🆚 endeksi geçen {sum(1 for x in al_s if x > 0)}/{len(al_s)} · hisse − endeks ort %{sayi(sum(al_s) / len(al_s), 1, True)}")
    al = [k["alfa"] for k in gecmis if "alfa" in k and k["tur"] != "x"]
    if al:
        satirlar.append(f"🆚 Hisse − BIST100 (bildirilenler): {len(al)} sinyal · ort %{sayi(sum(al) / len(al), 1, True)} · "
                        f"endeksi geçen {sum(1 for x in al if x > 0)}/{len(al)}")
    gt = [k for k in gecmis if k.get("geri") in ("yok", "tuttu", "kirildi") and k["tur"] != "x"]
    if gt:
        t = [k for k in gt if k["geri"] == "tuttu"]
        satirlar.append(f"🔁 Geri test (bildirilenler, {len(gt)} sinyal): döndü ve tuttu {len(t)} · döndü, altına kapandı "
                        f"{sum(1 for k in gt if k['geri'] == 'kirildi')} · dönmedi {sum(1 for k in gt if k['geri'] == 'yok')}")
        if t:
            satirlar.append(f"   Tutanlarda: sinyal anında ort %{sayi(sum(k['kap'] for k in t) / len(t), 1, True)} · "
                            f"geri testte ort %{sayi(sum(k['geri_kap'] for k in t) / len(t), 1, True)}")
    if sum(1 for k in gecmis if k.get("sonuc") != "bos") < 30:
        satirlar.append("Örnek sayısı az; kesin yorum için erken.")
    return "\n".join(satirlar)


def kapanis_ozeti(sonuclar):
    """Gün sonu raporunun üst özetine eklenen kapanış satırları."""
    liste = [(k, d) for k, d in sonuclar if d["sonuc"] != "bos" and k["tur"] != "x"]
    if not liste:
        return ""

    def ort(v):
        return sum(v) / len(v)

    def medyan(v):
        v = sorted(v)
        m = len(v) // 2
        return v[m] if len(v) % 2 else (v[m - 1] + v[m]) / 2

    kap = [d["kap"] for _, d in liste]
    satirlar = [f"📉 Kapanışta artıda: {sum(1 for x in kap if x > 0)}/{len(kap)} · ort. kapanış %{sayi(ort(kap), 1, True)} · "
                f"medyan %{sayi(medyan(kap), 1, True)}"]
    for ad, secim in (("↩️ Kırdığı seviyenin altına kapanışla inenlerde", True), ("✅ Seviyenin üstünde kalanlarda", False)):
        v = [d["kap"] for _, d in liste if "seviye" in d and bool(d["seviye_alt_saat"]) == secim]
        if v:
            satirlar.append(f"{ad} ({len(v)}): artıda kapanan {sum(1 for x in v if x > 0)}/{len(v)} · "
                            f"ort. kapanış %{sayi(ort(v), 1, True)}")
    al = [d["alfa"] for _, d in liste if "alfa" in d]
    if al:
        satirlar.append(f"🆚 Hisse − BIST100 (aynı saatlerde): ort %{sayi(ort(al), 1, True)} · endeksi geçen {sum(1 for x in al if x > 0)}/{len(al)}")
    satirlar += geri_test_satirlari([(k, d) for k, d in liste if "geri" in d])
    return "\n".join(satirlar)


def geri_test_satirlari(liste):
    """liste: [(k, d)]. Geri test bekleyerek girmek ile sinyal anında girmeyi karşılaştırır (gün sonu getirileri)."""
    yok = [d for _, d in liste if d["geri"] == "yok"]
    yakin = [d for _, d in liste if d["geri"] == "yakin"]
    tuttu = [d for _, d in liste if d["geri"] == "tuttu"]
    kir = [d for _, d in liste if d["geri"] == "kirildi"]
    uzak = len(yok) + len(tuttu) + len(kir)
    if not uzak:
        return []
    ort = lambda v: sum(v) / len(v)
    sat = [f"🔁 Geri test (seviyenin %{sayi(GERI_TEST_PAY, 1)} üstü): sinyal seviyeden uzakta gelen {uzak} sinyalin "
           f"{len(tuttu) + len(kir)}'i geri döndü (tuttu {len(tuttu)} · altına kapandı {len(kir)}), {len(yok)}'i dönmedi"
           + (f" · {len(yakin)} sinyal zaten seviyeye yakındı" if yakin else "")]
    if tuttu:
        sat.append(f"   Geri dönüp tutanlar: sinyal anında girseydin ort %{sayi(ort([d['kap'] for d in tuttu]), 1, True)} · "
                   f"geri testte girseydin ort %{sayi(ort([d['geri_kap'] for d in tuttu]), 1, True)}")
    if kir:
        sat.append(f"   Geri dönüp altına kapananlar: sinyal anında ort %{sayi(ort([d['kap'] for d in kir]), 1, True)} · "
                   f"geri testte ort %{sayi(ort([d['geri_kap'] for d in kir]), 1, True)}")
    if yok:
        sat.append(f"   Geri dönmeyenler (geri test bekleseydin kaçırırdın): ort kapanış %{sayi(ort([d['kap'] for d in yok]), 1, True)}")
    return sat


ILERI_GUN = 14   # ileri ölçüm için kaç takvim günü geriye bakılır


def ileri_isle(simdi, bugun):
    """Geçmiş kırılım kayıtlarının (önceki günler) ertesi gün açılış/12:00/kapanış, 3. ve 5. gün getirilerini (hisse ve BIST100) doldurur
    ve ilgili satırları döndürür. Kayıtların tarihi geçmişte olmalı; boş kalan ufuklar sonraki raporlarda tamamlanır."""
    if ileri_olcum is None:
        return []
    liste = gecmis_oku()
    sinir = str(bugun - dt.timedelta(days=ILERI_GUN))
    bekleyen = [k for k in liste if k.get("tur") in ("g", "h", "x") and sinir <= k.get("tarih", "") < str(bugun)
                and ileri_olcum.eksik_mi(k.get("ileri"))]
    if bekleyen:
        sonuc = ileri_olcum.ileri_hesapla([(k["sembol"], k["tarih"]) for k in bekleyen], simdi)
        for k in bekleyen:
            r = sonuc.get((k["sembol"], k["tarih"]))
            if r:
                k["ileri"] = ileri_olcum.birlestir(k.get("ileri"), r)
        gecmis_dosyasi().write_text(json.dumps(liste[-GECMIS_SINIR:], ensure_ascii=False), encoding="utf-8")
    olcumlu = [k for k in liste if k.get("tur") in ("g", "h", "x") and k.get("ileri")]
    cift = lambda grup: [(k["ileri"], k.get("kap")) for k in grup]
    gruplar = [("🚀🔸🚫 hepsi", cift(olcumlu)),
               ("🚀 düşen trend kırılımı", cift([k for k in olcumlu if k["tur"] == "g"])),
               ("🔸 hacimsiz kırılım", cift([k for k in olcumlu if k["tur"] == "h"])),
               ("🚫 elenen kırılım", cift([k for k in olcumlu if k["tur"] == "x"])),
               # 20 Ara (ÖLÇÜM, kullanıcı onayı 21:13): 📡 radar eşiği canlı ölçütü — +40 altı kesilenlerin 5. gün sonucu gönderilenlerden iyi mi?
               (f"📡 radar gönderilen (k10, 6 ay ≥ +{RADAR_GG_ESIK:g})", cift([k for k in olcumlu if str(k.get("surum", "")).startswith("k10") and k["tur"] in ("g", "h")])),
               (f"📡 +{RADAR_GG_ESIK:g} altı kesilen (k10, bildirilmedi)", cift([k for k in olcumlu if k.get("eleme") == "radar_esik"])),
               ("💪 güçlü hisse (göreli güç 6 ay ≥ +10)", cift([k for k in olcumlu if ((k.get("oz") or {}).get("gg126") or -999) >= GG_ESIK])),
               ("⚠️ zayıf hisse (göreli güç 6 ay ≤ −10)", cift([k for k in olcumlu if ((k.get("oz") or {}).get("gg126") or 999) <= -GG_ESIK])),
               ("🧱 52 hafta zirvesine %3 içinde", cift([k for k in olcumlu if ((k.get("oz") or {}).get("zirve52") or 0) >= ZIRVE_DIRENC])),
               ("🏔 52 hafta zirvesinin %3-15 altında", cift([k for k in olcumlu if ZIRVE_YAKIN <= ((k.get("oz") or {}).get("zirve52") or 0) < ZIRVE_DIRENC])),
               ("🏚 52 hafta zirvesinden %40+ aşağıda", cift([k for k in olcumlu if ((k.get("oz") or {}).get("zirve52") or 9) < ZIRVE_UZAK])),
               ("💪🏔 güçlü + zirvenin %3-15 altında", cift([k for k in olcumlu if ((k.get("oz") or {}).get("gg126") or -999) >= GG_ESIK
                                                    and ZIRVE_YAKIN <= ((k.get("oz") or {}).get("zirve52") or 0) < ZIRVE_DIRENC])),
               ("⚡ son 30 günde devre kesici VAR", cift([k for k in olcumlu if ((k.get("oz") or {}).get("kap_dk30") or 0) > 0])),
               ("   devre kesici YOK", cift([k for k in olcumlu if (k.get("oz") or {}).get("kap_dk30") == 0])),
               ("📊 son 30 günde bilanço açıklamış", cift([k for k in olcumlu if (k.get("oz") or {}).get("kap_bil_gun") is not None])),
               ("⏰ sabah sinyalleri (12:00 öncesi)", cift([k for k in olcumlu if k.get("saat", "") < "12:00"])),
               ("⏰ 12:00 sonrası sinyaller", cift([k for k in olcumlu if k.get("saat", "") >= "12:00"]))]
    return ileri_olcum.ileri_satirlari(gruplar)


def zirve_rapor_gonder(bugun):
    """12 Ara (GÖRÜNÜM/ÖLÇÜM): gün sonu raporuna 🏔 bölümü (zirve_bot.rapor_satirlari). Hata raporu etkilemez."""
    if not ZIRVE_SINYAL or zirve_bot is None:
        return
    try:
        satirlar = zirve_bot.rapor_satirlari(bugun)
        parca = ""
        for s in satirlar:
            if parca and len(parca) + len(s) + 1 > 3500:
                telegram_gonder(parca.strip())
                parca = ""
            parca += s + "\n"
        if parca.strip():
            telegram_gonder(parca.strip())
    except Exception as e:
        print(f"🏔 rapor bölümü gönderilemedi ({type(e).__name__}: {e})")


def rapor_calistir(simdi, bugun):
    rapor_kaydi_baslat(str(bugun), "kirilim")
    kayitlar = kayit_oku(str(bugun))
    if not kayitlar:
        print(f"{bugun} için bildirilmiş sinyal kaydı yok, rapor gönderilmedi.")
        telegram_gonder(f"📊 Gün sonu raporu · {bugun:%d.%m.%Y}: bu tarih için kayıtlı sinyal yok "
                        "(o gün sinyal gelmedi ya da kayıt dosyası bulunamadı).")
        zirve_rapor_gonder(bugun)
        return
    semboller = sorted({k["sembol"] for k in kayitlar})
    with ThreadPoolExecutor(max_workers=4) as havuz:
        veriler = dict(zip(semboller, havuz.map(veri_cek_15dk, semboller)))
    df_e = endeks_verisi()
    sonuclar = []
    for k in sorted(kayitlar, key=lambda x: x["saat"]):
        df = veriler.get(k["sembol"])
        d = degerlendir(k, df, bugun) if df is not None else dict(sonuc="bos")
        if d["sonuc"] != "bos":
            e = endeks_getirisi(df_e, k, bugun)
            if e is not None:
                d["endeks"] = e
                d["alfa"] = d["kap"] - e
        sonuclar.append((k, d))

    gecmise = []
    for k, d in sonuclar:
        kayit = dict(tarih=str(bugun), tur=k["tur"], sembol=k["sembol"], saat=k["saat"],
                     sonuc=d["sonuc"], teyit=k.get("teyit"))
        for alan in ("ust_cizgi", "puan", "rg_ok", "tmax", "surum", "isaret", "oz", "bag", "eleme"):
            if alan in k:
                kayit[alan] = k[alan]
        if "kirdi" in d:
            kayit["kirdi"] = d["kirdi"]
        for alan in ("yuk", "dus", "kap"):
            if alan in d:
                kayit[alan] = round(d[alan], 2)
        if "seviye" in d:
            kayit["seviye_alt"] = bool(d["seviye_alt_saat"])
            if d.get("geri"):
                kayit["geri"] = d["geri"]
                if "geri_kap" in d:
                    kayit["geri_kap"] = round(d["geri_kap"], 2)
        if "alfa" in d:
            kayit["alfa"] = round(d["alfa"], 2)
        gecmise.append(kayit)
    gecmis_yaz(str(bugun), gecmise)

    adlar = (("g", "🚀 Düşen trend kırılımı"), ("h", "🔸 Hacimsiz kırılım"), ("e", "⏳ Kırılım adayı"),
             ("a", "🔻 Aşırı satış tepkisi"), ("x", "🚫 Elenen kırılımlar (teyit yetmedi, bildirilmedi)"))
    bolumler = []
    for tur, ad in adlar:
        bloklar = [(k["sembol"], rapor_blogu(k, d)) for k, d in sonuclar if k["tur"] == tur]
        if bloklar:
            bolumler.append((tur, ad, bloklar))
    ozet = (f"Bugün {sum(1 for k, _ in sonuclar if k['tur'] != 'x')} sinyal "
            f"(+ {sum(1 for k, _ in sonuclar if k['tur'] == 'x')} elenen kırılım)")
    eg = endeks_gunluk(df_e, bugun)
    if eg is not None:
        ozet += f"\n📉 BIST100 bugün: %{sayi(eg, 2, True)} (dünkü kapanışa göre)"
    kap_oz = kapanis_ozeti(sonuclar)
    if kap_oz:
        ozet += "\n" + kap_oz
    alt = (genel_toplam(gecmis_oku()) + "\n\n"
           "ℹ️ Değerlendirme, sinyalden sonraki ilk 15 dk sınırından günün sonuna kadarki 15 dakikalık "
           "mumlarla yapıldı. Sinyal fiyatı gecikmeli veriden geldiği için gerçek girişin biraz farklı "
           "olabilir. Stop/hedef kullanılmadı: kırılım sinyallerinde kırılan çizginin değerine göre bakıldı "
           "(↩️ = bir 15 dakikalık mum kapanışla seviyenin altına indi).")
    ok = True
    for metin, _ in mesaj_parcalari(bolumler, simdi, ek_satir=ozet, alt=alt,
                                    baslik=f"📊 Gün sonu raporu · {bugun:%d.%m.%Y}"):
        ok = telegram_gonder(metin) and ok
    # Özellik analizi: uzun olduğu için ayrı mesaj(lar)la (Telegram 4096 karakter sınırı)
    try:
        oz_satirlar = ozellik_satirlari(gecmis_oku())
        if oz_satirlar:
            parca, uzunluk = [], 0
            for satir in ["🔬 KIRILIM ÖZELLİK ANALİZİ (bilgi amaçlı; örnek az olabilir, şans eseri farklar çıkar)"] + oz_satirlar:
                if uzunluk + len(satir) > 3500:
                    telegram_gonder("\n".join(parca))
                    parca, uzunluk = [], 0
                parca.append(satir)
                uzunluk += len(satir) + 1
            if parca:
                telegram_gonder("\n".join(parca))
    except Exception as e:
        print(f"Özellik analizi gönderilemedi ({type(e).__name__}: {e})")
    try:
        ileri_satirlar = ileri_isle(simdi, bugun)
        if ileri_satirlar:
            telegram_gonder("\n".join(ileri_satirlar)[:3900])
    except Exception as e:
        print(f"İleri ölçüm gönderilemedi ({type(e).__name__}: {e})")
    zirve_rapor_gonder(bugun)
    if not ok:
        print("Rapor mesajı gönderilemedi.")
        sys.exit(1)


RAPOR_KAYIT = {"yol": None}   # 28 Kas: rapor metni depoya da yazılır (raporlar/), iş akışı commit eder. Ortam: RAPOR_KAYDET=1


def rapor_kaydi_baslat(etiket, ek):
    """Bu çalışmada gönderilecek rapor mesajlarını raporlar/<etiket>_<ek>.txt dosyasına da yaz (dosya baştan yazılır)."""
    if os.environ.get("RAPOR_KAYDET", "").strip() != "1":
        return
    try:
        os.makedirs("raporlar", exist_ok=True)
        yol = os.path.join("raporlar", f"{etiket}_{ek}.txt")
        with open(yol, "w", encoding="utf-8") as f:
            f.write("")
        RAPOR_KAYIT["yol"] = yol
    except Exception as e:
        print(f"Rapor dosyası açılamadı ({type(e).__name__})")


def rapor_kaydina_ekle(metin):
    if RAPOR_KAYIT["yol"]:
        try:
            with open(RAPOR_KAYIT["yol"], "a", encoding="utf-8") as f:
                f.write(metin.rstrip() + "\n\n")
        except Exception:
            pass


def telegram_gonder(metin):
    rapor_kaydina_ekle(metin)
    url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    veri = urllib.parse.urlencode(
        {"chat_id": CHAT_ID, "text": metin, "disable_web_page_preview": "true"}).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=veri), timeout=30) as yanit:
            return bool(json.load(yanit).get("ok"))
    except urllib.error.HTTPError as e:
        try:
            aciklama = json.load(e).get("description", "")
        except Exception:
            aciklama = ""
        print(f"Telegram hatası: HTTP {e.code} {aciklama}")
    except Exception as e:
        print(f"Telegram hatası: {type(e).__name__}")
    return False


def durum_oku(bugun_str):
    """(guclu, hacimsiz, erken, asiri, elenen) bildirilen / kaydedilen hisse kümelerini döner."""
    try:
        d = json.loads(DURUM_DOSYASI.read_text(encoding="utf-8"))
        if d.get("tarih") == bugun_str:
            return (set(d.get("hisseler", [])), set(d.get("hacimsizler", [])),
                    set(d.get("erkenler", [])), set(d.get("asirilar", [])), set(d.get("elenenler", [])))
    except Exception:
        pass
    return set(), set(), set(), set(), set()


def durum_yaz(bugun_str, guclu, hacimsiz, erken, asiri, elenen=()):
    DURUM_DOSYASI.parent.mkdir(exist_ok=True)
    DURUM_DOSYASI.write_text(
        json.dumps({"tarih": bugun_str, "hisseler": sorted(guclu), "hacimsizler": sorted(hacimsiz),
                    "erkenler": sorted(erken), "asirilar": sorted(asiri), "elenenler": sorted(elenen)},
                   ensure_ascii=False),
        encoding="utf-8")


# ------------------------------------------------------- retest (kırılım sonrası çizgiye geri dönüş)
def retest_oku(bugun_str):
    """(izle, bitti): bugün bildirilen kırılımların çizgi bilgileri ve izlemesi bitenler."""
    try:
        d = json.loads(RETEST_DOSYASI.read_text(encoding="utf-8"))
        if d.get("tarih") == bugun_str:
            return d.get("izle", {}), set(d.get("bitti", []))
    except Exception:
        pass
    return {}, set()


def retest_yaz(bugun_str, izle, bitti):
    DURUM_DOSYASI.parent.mkdir(exist_ok=True)
    RETEST_DOSYASI.write_text(
        json.dumps({"tarih": bugun_str, "izle": izle, "bitti": sorted(bitti)}, ensure_ascii=False),
        encoding="utf-8")


def retest_kaydet(bugun_str, liste):
    """Bildirimi giden 🚀/🔸 kırılımların çizgisini (iki tepe noktası) ve bildirim mumunu kaydeder."""
    izle, bitti = retest_oku(bugun_str)
    for r in liste:
        a, b, m = r.get("nokta_i"), r.get("nokta_j"), r.get("son_mum")
        if not a or not b or m is None:
            continue
        izle.setdefault(r["sembol"], dict(i=[a[0].isoformat(), float(a[1])],
                                          j=[b[0].isoformat(), float(b[1])], mum=m.isoformat()))
    retest_yaz(bugun_str, izle, bitti)


def retest_kontrol(df, k):
    """Kaydedilen çizgi bugünün saatlik mumlarına uzatılır. Bildirim mumundan SONRAKİ mumlarda:
    kapanış çizginin RETEST_STOP altına indiyse "bozuldu"; son iki mumdan birinin dibi çizgiye
    RETEST_YAKIN içinde inmiş ve kapanış çizgi üstündeyse retest sözlüğü; yoksa None."""
    try:
        ts_i, ts_j, ts_m = pd.Timestamp(k["i"][0]), pd.Timestamp(k["j"][0]), pd.Timestamp(k["mum"])
        pi, pj = float(k["i"][1]), float(k["j"][1])
        pos_i, pos_j = df.index.get_loc(ts_i), df.index.get_loc(ts_j)
    except (KeyError, ValueError, TypeError):
        return None                      # çizginin tepe mumları veride yoksa güvenli tarafta kal
    if pos_j <= pos_i:
        return None
    egim = (pj - pi) / (pos_j - pos_i)
    cl = df["Close"].to_numpy(dtype=float)
    lo = df["Low"].to_numpy(dtype=float)
    sonraki = [p for p in range(len(df)) if df.index[p] > ts_m]
    retest = None
    for p in sonraki:
        cizgi = pi + egim * (p - pos_i)
        if cl[p] < cizgi * (1 - RETEST_STOP / 100.0):
            return "bozuldu"
        if p >= len(df) - 2 and lo[p] <= cizgi * (1 + RETEST_YAKIN / 100.0) and cl[p] > cizgi:
            retest = dict(cizgi=float(cizgi), fiyat=float(cl[p]), dip=float(lo[p]))
    return retest


def retest_isle(simdi, bugun):
    """Taramadan sonra: bozulanları izlemeden çıkarır, retest olanlara tek mesajla haber verir."""
    if not RETEST_IZLE:
        return
    izle, bitti = retest_oku(str(bugun))
    bloklar, gidecek = [], []
    for s in sorted(RETEST_IZLE):
        sonuc = RETEST_SONUC.get(s)
        if sonuc == "bozuldu":
            bitti.add(s)
        elif isinstance(sonuc, dict):
            bloklar.append(f"{s}  {sayi(sonuc['fiyat'])} TL · çizgi {sayi(sonuc['cizgi'])} · dip {sayi(sonuc['dip'])}\n"
                           f"https://www.tradingview.com/chart/?symbol=BIST%3A{s}\n")
            gidecek.append(s)
    print("Retest:", gidecek, "| Bozulan:", sorted(s for s in RETEST_IZLE if RETEST_SONUC.get(s) == "bozuldu"))
    if bloklar:
        metin = f"🔁 Retest ({simdi:%H:%M}) · kırılım sonrası çizgiye dönüp üstünde tutundu\n\n" + "\n".join(bloklar)
        if telegram_gonder(metin):
            bitti |= set(gidecek)
        else:
            print("Retest mesajı gönderilemedi; sonraki taramada tekrar denenecek.")
    retest_yaz(str(bugun), izle, bitti)


def seans_icinde(simdi):
    dakika = simdi.hour * 60 + simdi.minute
    return simdi.weekday() < 5 and 10 * 60 <= dakika <= 18 * 60 + 10


def main(mod=None):
    mod = (mod or os.environ.get("MOD") or "bildirim").strip()
    simdi = dt.datetime.now(TR)
    bugun = simdi.date()
    DURUM_DOSYASI.parent.mkdir(exist_ok=True)

    if not TOKEN or not CHAT_ID:
        print("TELEGRAM_TOKEN / TELEGRAM_CHAT_ID tanımlı değil (GitHub Secrets).")
        sys.exit(1)

    if mod == "baglanti":
        ok = telegram_gonder("✅ BIST tarayıcı botu bağlandı. Bildirimler bu sohbete gelecek.")
        print("Bağlantı mesajı gönderildi." if ok else "Bağlantı mesajı GÖNDERİLEMEDİ.")
        sys.exit(0 if ok else 1)

    if mod == "rapor":
        hedef = bugun
        if not kayit_oku(str(bugun)):        # gece yarısından sonra çalıştırılırsa: kayıtlı son günün raporu verilir
            try:
                son = dt.date.fromisoformat(json.loads(kayit_dosyasi().read_text(encoding="utf-8")).get("tarih", ""))
                if son < bugun:
                    print(f"Bugün ({bugun}) kayıt yok; kayıtlı son gün ({son}) için rapor hazırlanıyor.")
                    hedef = son
            except Exception:
                pass
        rapor_calistir(simdi, hedef)
        return

    if mod == "bildirim" and not seans_icinde(simdi):
        print(f"Seans dışı ({simdi:%d.%m.%Y %H:%M}), tarama yapılmadı.")
        return

    RETEST_IZLE.clear()
    RETEST_SONUC.clear()
    if mod == "bildirim" and RETEST_GOSTER:
        izle_, bitti_ = retest_oku(str(bugun))
        RETEST_IZLE.update({s: k for s, k in izle_.items() if s not in bitti_})
    semboller = hisse_listesi()
    print(f"{len(semboller)} hisse taranacak ({simdi:%d.%m.%Y %H:%M}, mod: {mod}).")
    sayac = {"veri_yok": 0, "kisa": 0, "bugun_yok": 0, "yok": 0, "bulundu": 0}
    trend_liste, asiri_liste = [], []
    if KAP_GOSTER and kap_bilgi is not None and mod == "bildirim":
        kap_bilgi.isindir()                # KAP önbelleğini tarama öncesi doldur/yenile (hata vermez; ilk turda ~1 dk, sonra 1 sorgu)
    with ThreadPoolExecutor(max_workers=6) as havuz:
        for durum, tr_r, as_r in havuz.map(lambda s: analiz(s, bugun), semboller):
            sayac[durum] += 1
            if tr_r:
                trend_liste.append(tr_r)
            if as_r:
                asiri_liste.append(as_r)
    print("Sayım:", sayac)
    # Tarama anının bağlamı: BIST100 günlük değişimi ve piyasa genişliği (kayıt + endeks filtresi için)
    BAGLAM.clear()
    try:
        e_gun = endeks_gunluk(endeks_verisi(), bugun)
        if e_gun is not None:
            BAGLAM["endeks"] = float(e_gun)
    except Exception as e:
        print(f"BIST100 anlık değişimi alınamadı ({type(e).__name__}: {e})")
    degs = [v for v in GUNLUK_DEG.values() if v == v]
    try:                                                   # 2 Ara: resmi dünkü kapanışa göre (destek botuyla aynı taban)
        onc = onceki_kapanislar(semboller, bugun) if mod == "bildirim" else {}
        onc = {s: v for s, v in onc.items()                # gün içi veriyle tutarsız (bölünme/bayat) olanlar eski yöntemle kalır
               if not ONCEKI_15DK.get(s) or abs(v / ONCEKI_15DK[s] - 1) <= TUTARSIZ_ESIK}
        resmi = {s: (SON_FIYAT[s] / onc[s] - 1) * 100 for s in GUNLUK_DEG if s in onc and s in SON_FIYAT}
        if len(resmi) >= 50:
            eski_med = float(np.median(degs)) if degs else float("nan")
            degs = list(resmi.values())
            print(f"Medyan değişim: resmi kapanışa göre {np.median(degs):+.2f} · eski (son 15 dk) {eski_med:+.2f} · {len(degs)} hisse")
            for r in trend_liste + asiri_liste:            # mesajdaki "gün %" de aynı tabana
                if r.get("sembol") in onc and r.get("fiyat"):
                    r["gunluk"] = (float(r["fiyat"]) / onc[r["sembol"]] - 1) * 100
    except Exception as e:
        print(f"Resmi kapanış hesabı hata verdi; eski yöntem kullanılıyor ({type(e).__name__}: {e})")
    if len(degs) >= 50:
        BAGLAM["genislik"] = sum(1 for v in degs if v > 0) / len(degs)
        BAGLAM["medyan"] = float(np.median(degs))        # taranan tüm hisselerin medyan günlük değişimi (küçük/orta hisse ölçüsü)
    print("Bağlam:", {a: round(v, 2) for a, v in BAGLAM.items()})
    if mod == "bildirim" and nabiz is not None:
        nabiz.nabiz_isle(DURUM_DOSYASI.parent, simdi, BAGLAM.get("endeks"), BAGLAM.get("medyan"), BAGLAM.get("genislik"), telegram_gonder)

    if sayac["veri_yok"] > 0.5 * len(semboller):
        print("Hisselerin yarısından fazlasının verisi alınamadı (Yahoo erişim sorunu olabilir).")
        sys.exit(1)

    if mod == "bildirim" and RETEST_GOSTER:
        retest_isle(simdi, bugun)
    if TAVAN_FILTRE:
        for r in trend_liste:
            if r.get("kademe") in ("guclu", "hacimsiz") and r.get("gunluk") is not None and r["gunluk"] >= TAVAN_ESIK:
                r["kademe"] = "elenen"          # k9 (7 Ara): tavandaki/tavana yakın hisse bildirilmez; kaydedilir, raporda ayrı ölçülür
                r["eleme"] = "tavan"
    if ENDEKS_FILTRE and BAGLAM.get("endeks") is not None and BAGLAM["endeks"] <= ENDEKS_ESIK:
        for r in trend_liste:
            if r.get("kademe") in ("guclu", "hacimsiz"):
                r["kademe"] = "elenen"          # bildirilmez; elenen olarak kaydedilir, raporda "endeks nedeniyle elenen" ayrı ölçülür
                r["eleme"] = "endeks"
    trend_liste.sort(key=siralama_anahtari)
    elenenler = [r for r in trend_liste if r["kademe"] == "elenen"]     # sadece rapor icin kaydedilir
    trend_liste = [r for r in trend_liste if r["kademe"] != "elenen"]
    # aşırı satış sırası: önce puan (çoktan aza), sonra daha çok düşen
    asiri_liste.sort(key=lambda r: (-r["puan"], -r["teyit"], r["gunluk"] if r["gunluk"] is not None else 0.0, r["sembol"]))
    ozet = (f"Taranan: {len(semboller)} · veri alınamayan: {sayac['veri_yok']} · "
            f"bugün işlem görmeyen: {sayac['bugun_yok']}")

    gucluler = [r for r in trend_liste if r["kademe"] == "guclu"]
    hacimsizler = [r for r in trend_liste if r["kademe"] == "hacimsiz"]
    erkenler = [r for r in trend_liste if r["kademe"] == "erken"] if ERKEN_GOSTER else []
    erkenler.sort(key=lambda r: (abs(r["kirilim"]), -r["temas"], r["sembol"]))   # çizgiye en yakın önce
    BASLIK_G, BASLIK_E, BASLIK_A = "📡 RADAR · 🚀 Düşen trend kırılımı" + ETIKET, "⏳ Kırılım adayı (çizgiye yakın, henüz kırılmadı)" + ETIKET, "🔻 Aşırı satış tepkisi"
    BASLIK_H = "📡 RADAR · 🔸 Hacimsiz kırılım (çizgi kırıldı, hacim henüz teyit etmedi)" + ETIKET

    def bolumleri_kur(g, h, e, a):
        sonuc = []
        if g:
            sonuc.append(bolum("g", BASLIK_G, g, blok_trend))
        if h:
            sonuc.append(bolum("h", BASLIK_H, h, blok_trend))
        if e:
            sonuc.append(bolum("e", BASLIK_E, e, blok_aday))
        if a:
            sonuc.append(bolum("a", BASLIK_A, a, blok_asiri))
        return sonuc

    if mod == "deneme":
        telegram_gonder(likidite_ozeti(trend_liste))
        telegram_gonder(donuk_ozeti(trend_liste))
        if not (trend_liste or asiri_liste):
            telegram_gonder(f"🧪 DENEME ({simdi:%H:%M}): şu an şartları sağlayan hisse yok.\n{ozet}")
            return
        gonder(bolumleri_kur(gucluler, hacimsizler, erkenler, asiri_liste), simdi, "🧪 DENEME · ", ozet)
        return

    g_gitti, h_gitti, e_gitti, a_gitti, x_gitti = durum_oku(str(bugun))
    yeni_g = [r for r in gucluler if r["sembol"] not in g_gitti]
    # hacimsiz kirilim: bugun ne 🚀 ne 🔸 olarak bildirilmis olmali (hacim gelince 🚀 ayrica gelir)
    yeni_h = [r for r in hacimsizler if r["sembol"] not in h_gitti and r["sembol"] not in g_gitti]
    # erken sinyal: ne erken ne guclu ne hacimsiz olarak bugun bildirilmis olmali
    yeni_e = [r for r in erkenler if r["sembol"] not in e_gitti and r["sembol"] not in g_gitti
              and r["sembol"] not in h_gitti]
    yeni_a = [r for r in asiri_liste if r["sembol"] not in a_gitti]
    print("Güçlü:", [r["sembol"] for r in gucluler], "| Yeni:", [r["sembol"] for r in yeni_g])
    print("Hacimsiz:", [r["sembol"] for r in hacimsizler], "| Yeni:", [r["sembol"] for r in yeni_h])
    # elenen kirilim: bugun ilk kez elendiyse ve bildirilmemisse sessizce kaydedilir (gun sonu raporu icin)
    yeni_x = [r for r in elenenler if r["sembol"] not in x_gitti and r["sembol"] not in g_gitti
              and r["sembol"] not in h_gitti]
    print("Elenen kırılım:", [r["sembol"] for r in elenenler], "| Yeni kayıt:", [r["sembol"] for r in yeni_x])
    print("Erken:", [r["sembol"] for r in erkenler], "| Yeni:", [r["sembol"] for r in yeni_e])
    print("Aşırı satış:", [r["sembol"] for r in asiri_liste], "| Yeni:", [r["sembol"] for r in yeni_a])
    if yeni_x and not (yeni_g or yeni_h or yeni_e or yeni_a):
        x_gitti |= {r["sembol"] for r in yeni_x}
        durum_yaz(str(bugun), g_gitti, h_gitti, e_gitti, a_gitti, x_gitti)
        kayit_ekle(str(bugun), [kayit_yap("x", r, simdi) for r in yeni_x])
    if not (yeni_g or yeni_h or yeni_e or yeni_a):
        return

    if RADAR_GONDER:
        gitti, hata = gonder(bolumleri_kur(yeni_g, yeni_h, yeni_e, yeni_a), simdi, ek_satir=sabah_satiri(simdi))
    else:   # 21 Ara: sessiz kayıt — mesaj yok, kayıt ve ölçüm aynen sürer
        gitti = {(t, r["sembol"]) for t, liste in (("g", yeni_g), ("h", yeni_h), ("e", yeni_e), ("a", yeni_a)) for r in liste}
        hata = False
    g_gitti |= {s for t, s in gitti if t == "g"}
    h_gitti |= {s for t, s in gitti if t == "h"}
    e_gitti |= {s for t, s in gitti if t == "e"}
    a_gitti |= {s for t, s in gitti if t == "a"}
    x_gitti |= {r["sembol"] for r in yeni_x}
    durum_yaz(str(bugun), g_gitti, h_gitti, e_gitti, a_gitti, x_gitti)
    if RETEST_GOSTER:
        retest_kaydet(str(bugun), [r for tur, liste in (("g", yeni_g), ("h", yeni_h))
                                   for r in liste if (tur, r["sembol"]) in gitti])
    yeni_kayitlar = [kayit_yap(tur, r, simdi)
                     for tur, liste in (("g", yeni_g), ("h", yeni_h), ("e", yeni_e), ("a", yeni_a))
                     for r in liste if (tur, r["sembol"]) in gitti]
    yeni_kayitlar += [kayit_yap("x", r, simdi) for r in yeni_x]
    if yeni_kayitlar:
        kayit_ekle(str(bugun), yeni_kayitlar)
    if hata:
        print("Bazı mesajlar gönderilemedi; o hisseler kayda eklenmedi, sonraki taramada tekrar denenecek.")
        sys.exit(1)


def bellek_yaz():
    """2 Ara: her taramadan sonra bellek kullanımı (Actions kaydında). Çalışmalar ~4 saatte "runner lost communication" ile
    ölüyordu; bellek sürekli artıyorsa sızıntı, sabitse GitHub tarafı."""
    try:
        import resource
        simdiki = None
        with open("/proc/self/status", encoding="utf-8") as f:
            for satir in f:
                if satir.startswith("VmRSS:"):
                    simdiki = int(satir.split()[1]) / 1024
        tepe = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
        print(f"Bellek: şu an {simdiki:.0f} MB · en yüksek {tepe:.0f} MB")
    except Exception:
        pass


def dongu_calistir():
    """MOD=dongu: tek bir GitHub çalışması içinde, DONGU_BITIS (TR saati, "SS:DD") olana kadar
    her DONGU_ARA dakikada bir normal taramayı çalıştırır. GitHub zamanlayıcısının geç kalması
    ya da çalışma atlaması sorununu aşmak için; durum dosyaları aynı çalışma içinde diskte durur."""
    if not TOKEN or not CHAT_ID:
        print("TELEGRAM_TOKEN / TELEGRAM_CHAT_ID tanımlı değil (GitHub Secrets).")
        sys.exit(1)
    ara = max(1, int(os.environ.get("DONGU_ARA") or 5))
    sa, dk = (int(x) for x in (os.environ.get("DONGU_BITIS") or "18:10").split(":"))
    print(f"Döngü başladı: her {ara} dakikada bir tarama, bitiş {sa:02d}:{dk:02d} (TR).")
    while True:
        simdi = dt.datetime.now(TR)
        bitis = simdi.replace(hour=sa, minute=dk, second=0, microsecond=0)
        if simdi > bitis:
            break
        if seans_icinde(simdi):
            try:
                main("bildirim")
            except SystemExit as e:        # tek taramanın hatası döngüyü durdurmasın
                print(f"Tarama hata koduyla bitti ({e.code}); döngü devam ediyor.")
            except Exception as e:
                print(f"Tarama beklenmedik hata verdi ({type(e).__name__}: {e}); döngü devam ediyor.")
            # 10 Ara: 🏔 zirve kırılımı + 🚪 çıkış uyarısı, günde bir kez ZIRVE_SAAT sonrası (ayrı dosya; hata taramayı etkilemez)
            if ZIRVE_SINYAL and zirve_bot is not None:
                _s = dt.datetime.now(TR)
                if (_s.hour, _s.minute) < zirve_bot.ZIRVE_SAAT:
                    try:                                            # 👀 gün içi bilgi (al sinyali değil)
                        _r = zirve_bot.izle(telegram_gonder, dict(SON_FIYAT), _s)
                        if _r:
                            print(_r)
                    except Exception as e:
                        print(f"👀 zirve izleme hata verdi ({type(e).__name__}: {e}); kırılım taraması etkilenmez.")
                if (_s.hour, _s.minute) >= zirve_bot.ZIRVE_SAAT:
                    try:
                        print(zirve_bot.calistir(telegram_gonder, _s))
                    except Exception as e:
                        print(f"🏔 zirve taraması hata verdi ({type(e).__name__}: {e}); kırılım taraması etkilenmez.")
            if yedek is not None:
                yedek.yedekle(str(DURUM_DOSYASI.parent), YEDEK_DAL)
        bellek_yaz()
        simdi = dt.datetime.now(TR)
        sonraki = simdi.replace(second=0, microsecond=0) + dt.timedelta(minutes=ara - simdi.minute % ara)
        if sonraki > bitis:
            break
        time.sleep(max(0.0, (sonraki - dt.datetime.now(TR)).total_seconds()))
    if yedek is not None:
        yedek.yedekle(str(DURUM_DOSYASI.parent), YEDEK_DAL, zorla=True)
    print("Döngü bitti.")


if __name__ == "__main__":
    if yedek is not None and (os.environ.get("MOD") or "").strip() in ("dongu", "bildirim", "rapor", ""):
        yedek.geri_yukle(str(DURUM_DOSYASI.parent), YEDEK_DAL)
    if (os.environ.get("MOD") or "").strip() == "dongu":
        dongu_calistir()
    else:
        main()
