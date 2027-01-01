"""Orta vade fiyat bekçisi (1 Oca 2027, kullanıcı onayı 01:01).

Kırılım ve destek botlarından BAĞIMSIZ. Onların dosyalarını, kurallarını ve kayıtlarını değiştirmez.
Sinyal üretmez: orta vade planındaki hisselerin fiyatı önceden belirlenen seviyeye gelince
AYRI bir Telegram botundan tek mesaj atar. Haber kontrolü sohbette yapılır.

Liste depoda şifreli durur (depo herkese açık): bekci/liste.enc. Şifreleme anahtarı orta vade botunun
Telegram anahtarından türetilir; gizli yarısı yalnız GitHub Actions içinde oluşur, depoya yazılan
bekci/anahtar.txt sadece ŞİFRELEMEYE yarar.

Modlar:
  python fiyat_bekcisi.py tara                 tek tur (Actions çağırır)
  python fiyat_bekcisi.py nobet                kendi zinciri: seansta 30 dakikada bir tara, dışında uyu
  python fiyat_bekcisi.py kur                  açık anahtarı yazar, kurulum mesajı atar
  python fiyat_bekcisi.py kontrol              fiyat verisini sınar, mesaj atmaz
  python fiyat_bekcisi.py sifrele liste.json   listeyi bekci/liste.enc olarak yazar (gizli anahtar gerekmez)
"""
import datetime as d
import hashlib
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zoneinfo

TR = zoneinfo.ZoneInfo("Europe/Istanbul")
KOK = os.path.dirname(os.path.abspath(__file__))
ANAHTAR = os.path.join(KOK, "bekci", "anahtar.txt")
LISTE = os.path.join(KOK, "bekci", "liste.enc")
DURUM = os.path.join("durum_bekci", "durum.json")

YAKIN = 1.015          # alım seviyesine %1,5 kala 🟡
SIFIR_GELDI = 1.02     # fiyat seviyenin %2 üstüne çıkarsa 🟢 yeniden gelebilir
SIFIR_YAKIN = 1.04     # %4 üstüne çıkarsa 🟡 yeniden gelebilir
KACIYOR = 1.05         # başlangıç fiyatından %5 yukarı: haber gelmeden kaçıyor
BAS_DK, BIT_DK = 10 * 60 + 5, 18 * 60 + 30


# ---------- şifreleme ----------
def gizli_anahtar():
    from nacl.public import PrivateKey
    token = os.environ.get("ORTAVADE_TELEGRAM_TOKEN", "")
    if not token:
        raise SystemExit("Telegram anahtarı yok.")
    return PrivateKey(hashlib.sha256(b"fiyat-bekcisi-v1|" + token.encode()).digest())


def sifrele(metin, yol):
    from nacl.encoding import Base64Encoder
    from nacl.public import PublicKey, SealedBox
    with open(ANAHTAR, encoding="utf-8") as f:
        kutu = SealedBox(PublicKey(f.read().strip().encode(), encoder=Base64Encoder))
    with open(yol, "wb") as f:
        f.write(kutu.encrypt(metin.encode("utf-8"), encoder=Base64Encoder) + b"\n")


def coz(yol):
    from nacl.encoding import Base64Encoder
    from nacl.public import SealedBox
    with open(yol, "rb") as f:
        return SealedBox(gizli_anahtar()).decrypt(f.read().strip(), encoder=Base64Encoder).decode("utf-8")


# ---------- Telegram ----------
def tg(metot, **veri):
    url = f"https://api.telegram.org/bot{os.environ['ORTAVADE_TELEGRAM_TOKEN']}/{metot}"
    try:
        with urllib.request.urlopen(url, urllib.parse.urlencode(veri).encode(), timeout=30) as y:
            return json.load(y)
    except urllib.error.HTTPError as e:
        try:
            return json.load(e)
        except Exception:
            return {"ok": False, "error_code": e.code}
    except Exception as e:                       # adres anahtar içerdiği için hata metni yazdırılmaz
        return {"ok": False, "hata": type(e).__name__}


def gonder(metin, sohbet):
    y = tg("sendMessage", chat_id=sohbet, text=metin, disable_web_page_preview="true")
    yeni = (y.get("parameters") or {}).get("migrate_to_chat_id")
    if not y.get("ok") and yeni:                 # grup "süper grup"a dönüşmüşse kimliği değişir
        y = tg("sendMessage", chat_id=yeni, text=metin, disable_web_page_preview="true")
    if not y.get("ok"):
        print("Telegram gönderilemedi, kod:", y.get("error_code", y.get("hata")))
    return bool(y.get("ok"))


# ---------- karar (saf fonksiyon; deneme bunu sınar) ----------
def tl(x):
    s = f"{x:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return s


def fiyat_satiri(k):
    p = [f"Alım fiyatı: {tl(k['alim'])} ve altı", f"{tl(k['stop'])} altında kapanırsa sat"]
    if k.get("hedef"):
        p.append(f"hedef {tl(k['hedef'])}")
    return "\n".join(p)


def karar(k, son, dusuk, yuksek, eski, bugun):
    """k: liste satırı, eski: bu hissenin kaydı. (mesajlar, yeni kayıt) döner."""
    kayit, mesajlar, ad = dict(eski), [], k["hisse"]

    def yaz(tur, metin):
        kayit[tur] = bugun
        mesajlar.append(metin)

    if k["tur"] == "alim":
        alim, stop = k["alim"], k["stop"]
        if kayit.get("seviye") != [alim, stop]:   # seviye değiştiyse kayıt sıfırlanır
            kayit = {"seviye": [alim, stop]}
        if son > alim * SIFIR_GELDI:
            kayit.pop("geldi", None)
            kayit.pop("degdi", None)
            kayit.pop("dustu", None)
        if son > alim * SIFIR_YAKIN:
            kayit.pop("yakin", None)
        haber = f"Beklenen haber: {k['haber']}" if k.get("haber") else ""
        if k.get("once") and bugun < k["once"]:
            g = d.date.fromisoformat(k["once"])
            haber += f"\n⏳ {g.day}.{g.month:02d}.{g.year} tarihinden önce alım yok."
        son_satir = "👉 Almadan önce bu mesajı Claude'a at, haberi kontrol etsin."
        if son <= stop:
            if "dustu" not in kayit:
                yaz("dustu", f"⛔ {ad} zarar-kes seviyesinin altında: {tl(son)}\n{fiyat_satiri(k)}\nPlan bozuldu, ALMA. Claude'a sor.")
        elif son <= alim:
            if "geldi" not in kayit:
                kayit["yakin"] = kayit.get("yakin", bugun)
                yaz("geldi", f"🟢 {ad} alım fiyatına GELDİ: {tl(son)}\n{fiyat_satiri(k)}\n{haber}\n{son_satir}".replace("\n\n", "\n"))
        elif dusuk is not None and dusuk <= alim and "geldi" not in kayit:
            if kayit.get("degdi") != bugun:
                kayit["yakin"] = kayit.get("yakin", bugun)
                yaz("degdi", f"🟢 {ad} gün içinde alım fiyatına indi ({tl(dusuk)}), şimdi {tl(son)}\n{fiyat_satiri(k)}\n{haber}\n{son_satir}".replace("\n\n", "\n"))
        elif son <= alim * YAKIN:
            if "yakin" not in kayit:
                yaz("yakin", f"🟡 {ad} alım fiyatına YAKLAŞTI: {tl(son)} (%{tl((son / alim - 1) * 100)} kaldı)\n{fiyat_satiri(k)}\n{haber}".rstrip())
        if k.get("bas") and son >= k["bas"] * KACIYOR and kayit.get("kac_bas") != k["bas"]:
            kayit["kac_bas"] = k["bas"]
            yaz("kac", f"🟠 {ad} KAÇIYOR: {tl(son)} (başlangıç {tl(k['bas'])}, %{tl((son / k['bas'] - 1) * 100)} yukarıda)\n"
                       f"Alım fiyatımız {tl(k['alim'])} idi. Kovalamıyoruz; bu akşam Claude ile karar verilir.")

    elif k["tur"] == "elde":
        for ad_s, kosul, metin in (
            ("sat", son <= k["stop"], f"🔴 {ad} (elinde) SATIŞ seviyesinin altında: {tl(son)}\nKural: {tl(k['stop'])} altında KAPANIRSA sat. Kapanışı bekle."),
            ("uyari", bool(k.get("uyari")) and k["stop"] < son <= (k.get("uyari") or 0),
             f"⚠️ {ad} (elinde) uyarı seviyesinde: {tl(son)}\nSatış seviyesi {tl(k['stop'])} altı kapanış. Şimdilik bekle."),
        ):
            if kosul and kayit.get(ad_s) != bugun:
                yaz(ad_s, metin)
        for i, h in enumerate(k.get("kar", [])):
            t = f"kar{i}_{h['fiyat']}"
            if max(son, yuksek or son) >= h["fiyat"] and t not in kayit:
                yaz(t, f"💰 {ad} (elinde) kâr seviyesine geldi: {tl(max(son, yuksek or son))}, şimdi {tl(son)}\nPlan: {h['ne']}")

    elif k["tur"] == "piyasa":
        t = f"{k['yon']}{k['seviye']}"
        gecti = son <= k["seviye"] if k["yon"] == "alt" else son >= k["seviye"]
        geri = son > k["seviye"] * 1.02 if k["yon"] == "alt" else son < k["seviye"] * 0.98
        if geri:
            kayit.pop(t, None)
        if gecti and t not in kayit:
            yaz(t, f"🌍 {ad}: {tl(son)} ({tl(k['seviye'])} {'altına indi' if k['yon'] == 'alt' else 'üstüne çıktı'})\n{k['ne']}\nBu mesajı Claude'a at.")
    return mesajlar, kayit


# ---------- fiyat ----------
def mumlar(sembol, donem, aralik):
    import yfinance as yf
    for deneme in range(3):
        try:
            x = yf.Ticker(sembol).history(period=donem, interval=aralik, auto_adjust=False)[["High", "Low", "Close"]].dropna()
            if not x.empty:
                return x, x.index[-1].tz_convert(TR).date() if aralik != "1d" else x.index[-1].date()
        except Exception:
            pass
        time.sleep(2 * (deneme + 1))
    return None, None


def fiyatlar(liste, bugun, zorla):
    """{sembol: (son, bugün en düşük, bugün en yüksek)}; bugüne ait fiyat yoksa hisse atlanır.
    Günlük mum kapanış seansını da içerir; 5 dakikalık mum yedek ve gün içi içindir. İkisi de bugünse
    son fiyat olarak seans içinde 5 dakikalık, 18:10'dan sonra günlük kapanış alınır."""
    sonuc = {}
    kapandi = zorla or d.datetime.now(TR).strftime("%H:%M") >= "18:10"
    for no, k in enumerate(liste, 1):
        s = k.get("sembol") or k["hisse"] + ".IS"
        if s in sonuc:
            continue
        emtia = s.endswith("=F")                  # vadeli petrol/altın: Yahoo yalnız günlük mum veriyor
        x5, g5 = (None, None) if emtia else mumlar(s, "5d", "5m")
        x1, g1 = mumlar(s, "1mo", "1d")
        gun = max([g for g in (g5, g1) if g], default=None)
        if gun is None:
            print(f"Fiyat alınamadı: satır {no}")
            continue
        eski = (d.datetime.now(TR).date() - gun).days
        if not zorla and (eski > 4 if emtia else gun.isoformat() != bugun):
            continue
        var5, var1 = g5 == gun, g1 == gun
        if var5:
            x5 = x5[[i.tz_convert(TR).date() == gun for i in x5.index]]
        if zorla:
            print(f"satır {no}: 5dk={'var' if var5 else 'yok'} günlük={'var' if var1 else 'yok'}")
        son = float(x1["Close"].iloc[-1]) if var1 and (kapandi or not var5) else float(x5["Close"].iloc[-1])
        dusukler, yuksekler = [son], [son]
        if var5:
            dusukler.append(float(x5["Low"].min()))
            yuksekler.append(float(x5["High"].max()))
        if var1:
            dusukler.append(float(x1["Low"].iloc[-1]))
            yuksekler.append(float(x1["High"].iloc[-1]))
        sonuc[s] = (son, min(dusukler), max(yuksekler))
    return sonuc


def tara():
    simdi = d.datetime.now(TR)
    zorla = os.environ.get("ZORLA") == "true"
    dk = simdi.hour * 60 + simdi.minute
    if not zorla and (simdi.weekday() > 4 or not BAS_DK <= dk <= BIT_DK):
        print("Seans dışı, bakılmadı.")
        return
    sohbet = os.environ.get("ORTAVADE_SOHBET", "")
    if not os.path.exists(LISTE) or not os.environ.get("ORTAVADE_TELEGRAM_TOKEN") or not sohbet:
        print("Orta vade botu henüz kurulmamış, bakılmadı.")
        return
    veri = json.loads(coz(LISTE))
    bugun = simdi.date().isoformat()
    try:
        with open(DURUM, encoding="utf-8") as f:
            durum = json.load(f)
    except (OSError, ValueError):
        durum = {}
    liste = veri["liste"]
    f = fiyatlar(liste, bugun, zorla)
    hisse = [k for k in liste if k["tur"] != "piyasa"]
    gelen = sum(1 for k in hisse if (k.get("sembol") or k["hisse"] + ".IS") in f)
    print(f"{simdi:%H:%M}: {len(hisse)} hisseden {gelen} tanesinin bugünkü fiyatı geldi.")
    if gelen == 0:                                # tatil ya da veri yok: piyasa satırları da beklesin
        if simdi.weekday() < 5 and dk >= 11 * 60 and durum.get("_veri_uyari") != bugun and not zorla:
            if gonder("📌 ORTA VADE\n⚠️ Bugün hiç fiyat gelmedi. Borsa tatilse normal; değilse Claude'a haber ver.", sohbet):
                durum["_veri_uyari"] = bugun
        kaydet(durum)
        return
    giden = 0
    for k in liste:
        s = k.get("sembol") or k["hisse"] + ".IS"
        if s not in f:
            continue
        anahtar = f"{k['hisse']}|{k['tur']}"
        mesajlar, yeni = karar(k, *f[s], durum.get(anahtar, {}), bugun)
        if all([gonder("📌 ORTA VADE\n" + m, sohbet) for m in mesajlar]):
            durum[anahtar] = yeni                 # gönderilemediyse kayıt yazılmaz, sonraki turda yeniden denenir
            giden += len(mesajlar)
    print("Giden mesaj:", giden)
    kaydet(durum)


def kaydet(durum):
    os.makedirs(os.path.dirname(DURUM), exist_ok=True)
    with open(DURUM, "w", encoding="utf-8") as f:
        json.dump(durum, f, ensure_ascii=False)


def kontrol():
    """Kuru deneme: mesaj atmaz, kayıt yazmaz. Günlük herkese açık olduğu için hisse adı yazdırılmaz."""
    liste = json.loads(coz(LISTE))["liste"]
    f = fiyatlar(liste, "", True)
    sembol = lambda k: k.get("sembol") or k["hisse"] + ".IS"
    print(f"Kontrol: {len(liste)} satırdan {sum(sembol(k) in f for k in liste)} fiyat geldi.")
    fark = [abs(f[sembol(k)][0] / k["bas"] - 1) * 100 for k in liste if k.get("bas") and sembol(k) in f]
    print("Bilinen son kapanıştan en büyük sapma: %" + f"{max(fark, default=-1):.2f}")
    n = {}
    for k in liste:
        if sembol(k) in f:
            for m in karar(k, *f[sembol(k)], {}, "2027-01-04")[0]:
                n[m[0]] = n.get(m[0], 0) + 1
    print("Bu fiyatlarla gidecek mesajlar:", n)


# ---------- kendi zinciri (başka hiçbir işe bağlı değil) ----------
SURE_DK = 165                                     # bir işin en uzun süresi; iş sınırı 180 dk
TURLAR = [10 * 60 + 5 + 30 * i for i in range(17)] + [18 * 60 + 20]   # 10:05 ... 18:05 ve kapanış sonrası 18:20


def sonraki_tur(t):
    """t anından sonraki ilk tarama zamanı (hafta içi)."""
    g = t.replace(hour=0, minute=0, second=0, microsecond=0)
    while True:
        if g.weekday() < 5:
            for dk in TURLAR:
                z = g + d.timedelta(minutes=dk)
                if z > t:
                    return z
        g += d.timedelta(days=1)


def nobet(simdi=lambda: d.datetime.now(TR), uyu=time.sleep, tur=None, komut=None):
    tur = tur or tara
    komut = komut or (lambda *a: subprocess.run(a, capture_output=True, text=True, timeout=120))
    bitis = simdi() + d.timedelta(minutes=SURE_DK)
    y = komut("gh", "workflow", "run", "fiyat-bekcisi.yml", "--repo", os.environ.get("R", ""), "--ref", "main")
    print("Halef sıraya kondu." if y.returncode == 0 else f"Halef sıraya konamadı: {y.stderr[:200]}")
    if y.returncode != 0 and os.environ.get("ORTAVADE_TELEGRAM_TOKEN"):
        gonder("📌 ORTA VADE\n⚠️ Fiyat botu bir sonraki nöbeti başlatamadı, yaklaşık 2,5 saat sonra durabilir. Claude'a haber ver.",
               os.environ.get("ORTAVADE_SOHBET", ""))
    while True:
        hedef = sonraki_tur(simdi())
        if hedef >= bitis + d.timedelta(minutes=6):   # geçişe denk gelen turu bu iş yapar, atlanmaz
            uyu(max(0, (bitis - simdi()).total_seconds()))
            break
        uyu(max(0, (hedef - simdi()).total_seconds()))
        try:                                      # seviyeler gün içinde değişmişse yeni listeyi al
            komut("git", "fetch", "-q", "--depth", "1", "origin", "main")
            komut("git", "checkout", "-q", "FETCH_HEAD", "--", "bekci")
            tur()
        except Exception as e:                    # tek turdaki hata nöbeti bitirmesin
            print(f"{simdi():%H:%M} tur hatası: {type(e).__name__}")
        sys.stdout.flush()
    print(f"Nöbet bitti {simdi():%d.%m %H:%M}, halef devralıyor.")


# ---------- kurulum ----------
def kur():
    from nacl.encoding import Base64Encoder
    if not os.environ.get("ORTAVADE_TELEGRAM_TOKEN"):
        print("ORTAVADE_TELEGRAM_TOKEN henüz GitHub'a girilmemiş.")
        return
    ben = tg("getMe")
    print("Anahtar geçerli mi:", bool(ben.get("ok")))
    if not ben.get("ok"):
        return
    os.makedirs(os.path.dirname(ANAHTAR), exist_ok=True)
    with open(ANAHTAR, "w", encoding="utf-8") as f:
        f.write(gizli_anahtar().public_key.encode(Base64Encoder).decode() + "\n")
    print("Açık anahtar yazıldı.")
    tamam = gonder("📌 ORTA VADE\n✅ Orta vade fiyat botu çalışıyor.\n\n"
                   "🟡 alım fiyatına yaklaştı\n🟢 alım fiyatına geldi\n🟠 alamadan yükseliyor\n"
                   "⛔ plan bozuldu, alma\n⚠️ elindeki hisse uyarı seviyesinde\n🔴 elindeki hisse satış seviyesinde\n"
                   "💰 elindeki hisse kâr seviyesinde\n🌍 petrol, altın, borsa\n\n"
                   "🟢 gelince hemen alma; mesajı Claude'a at.", os.environ.get("ORTAVADE_SOHBET", ""))
    print("Kurulum mesajı gitti mi:", tamam)


if __name__ == "__main__":
    mod = sys.argv[1] if len(sys.argv) > 1 else "tara"
    if mod == "sifrele":
        with open(sys.argv[2], encoding="utf-8") as f:
            sifrele(json.dumps(json.load(f), ensure_ascii=False), LISTE)
        print("Liste şifrelendi.")
    else:
        {"tara": tara, "nobet": nobet, "kur": kur, "kontrol": kontrol}[mod]()
