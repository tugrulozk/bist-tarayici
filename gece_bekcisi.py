# Gece bekçisi (7 Ara 2026, altyapı, kural değil; kullanıcı onayı 18:58).
# GitHub zamanlayıcısı (schedule) bu depoda güvenilir değil (7 Ara'da nöbetçi hiç tetiklenmedi).
# Bu yüzden zamanlayıcı yerine kendini zincirleyen bir iş:
#  1) Başlar başlamaz kendi halefini (bir sonraki bekçiyi) sıraya koyar. Concurrency "tek çalışan + tek bekleyen"
#     tuttuğu için halef, bu iş bitince (ya da yarıda ölürse) kendiliğinden başlar.
#  2) Seans saatlerinde (hafta içi 09:20-17:50) 20 dakikada bir nöbetçiyi (nobetci.yml) çalıştırır:
#     nöbetçi botları sabah başlatır (⏰), gün içinde koparlarsa yeniden başlatır (🛟).
#  3) Seans dışında bir sonraki 09:20'ye kadar uyur. Her iş en çok ~165 dk sürer, sonra halef devralır.
#  4) Halef sıraya konamazsa ya da nöbetçi çalıştırılamazsa Telegram'a ⚠️ yazar.
#  5) 09:50 kontrolü: bugün botlardan biri hiç başlamamışsa ⚠️ yazar (elle başlat).
# Deneme: SIMDI="2026-12-08T09:10" DENEME=1 python3 gece_bekcisi.py  -> uyumaz, gh çağırmaz, ne yapacağını yazar.
import datetime as d, json, os, subprocess, time, urllib.parse, urllib.request, zoneinfo

TR = zoneinfo.ZoneInfo("Europe/Istanbul")
DENEME = os.environ.get("DENEME") == "1"
R = os.environ.get("R", "tugrulozk/bist-tarayici")
SURE_DK = 165                      # bir işin en uzun süresi (job timeout 180)
BASLA, BITIR = 9 * 60 + 20, 17 * 60 + 50
ARALIK_DK = 20
KONTROL_DK = 9 * 60 + 50           # bu saatten sonra "bugün botlar başladı mı" bir kez kontrol edilir

_sahte = os.environ.get("SIMDI")
_t0_gercek = time.time()
_t0_sahte = d.datetime.fromisoformat(_sahte).replace(tzinfo=TR) if _sahte else None
_kaydir = 0.0                      # denemede uyku yerine saati ileri alır


def simdi():
    if _t0_sahte:
        return _t0_sahte + d.timedelta(seconds=_kaydir)
    return d.datetime.now(TR)


def uyu(sn):
    global _kaydir
    sn = max(0, int(sn))
    if DENEME:
        _kaydir += sn
        print(f"  (uyku {sn // 60} dk)")
    else:
        time.sleep(sn)


def gh(*a):
    if DENEME:
        print("  gh", " ".join(a))
        return 0, "[]", ""
    r = subprocess.run(["gh", *a], capture_output=True, text=True)
    return r.returncode, r.stdout.strip(), r.stderr.strip()


def tg(metin):
    print("  Telegram:", metin)
    token, sohbet = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if DENEME or not token or not sohbet:
        return
    try:
        veri = urllib.parse.urlencode({"chat_id": sohbet, "text": metin}).encode()
        urllib.request.urlopen(f"https://api.telegram.org/bot{token}/sendMessage", veri, timeout=20)
    except Exception as e:
        print("Telegram hatası:", type(e).__name__)


def seansta(t):
    dk = t.hour * 60 + t.minute
    return t.weekday() < 5 and BASLA <= dk <= BITIR


def sonraki_baslangic(t):
    g = t.replace(hour=BASLA // 60, minute=BASLA % 60, second=0, microsecond=0)
    if g <= t:
        g += d.timedelta(days=1)
    while g.weekday() > 4:
        g += d.timedelta(days=1)
    return g


def bugun_basladi_mi(t):
    """İki botun da bugün en az bir işi var mı (çalışan ya da bitmiş)."""
    eksik = []
    for ad, yml in (("Kırılım botu", "bildirim.yml"), ("Destek botu", "destek-tara.yml")):
        k, cikti, hata = gh("run", "list", "--repo", R, "--workflow", yml, "--limit", "10", "--json", "createdAt")
        if k != 0:
            print(ad, "iş listesi alınamadı:", hata[:200])
            continue
        bugun = [i for i in json.loads(cikti or "[]")
                 if d.datetime.fromisoformat(i["createdAt"].replace("Z", "+00:00")).astimezone(TR).date() == t.date()]
        if not bugun:
            eksik.append(ad)
    return eksik


def main():
    t = simdi()
    print(f"Bekçi başladı: {t:%Y-%m-%d %H:%M} (TR)")
    # 1) halef
    k, _, hata = gh("workflow", "run", "gece-bekcisi.yml", "--repo", R, "--ref", "main")
    if k != 0:
        print("Halef sıraya konamadı:", hata[:300])
        tg("⚠️ Gece bekçisi bir sonraki nöbeti başlatamadı; zincir bu iş bitince duracak. "
           "Sabah botları elle başlat (BIST bildirim > dongu, Destek Tara > tara) ya da Actions > Gece bekçisi > Run workflow.")
    else:
        print("Halef sıraya kondu.")
    bitis = t + d.timedelta(minutes=SURE_DK)
    kontrol_yapildi = False
    while True:
        t = simdi()
        if t >= bitis:
            break
        if seansta(t):
            k, _, hata = gh("workflow", "run", "nobetci.yml", "--repo", R, "--ref", "main")
            print(f"{t:%H:%M} nöbetçi çalıştırıldı" if k == 0 else f"{t:%H:%M} nöbetçi çalıştırılamadı: {hata[:200]}")
            if k != 0:
                tg(f"⚠️ Gece bekçisi {t:%H:%M}'te nöbetçiyi çalıştıramadı. Botlar çalışmıyorsa elle başlat.")
            dk = t.hour * 60 + t.minute
            if not kontrol_yapildi and dk >= KONTROL_DK:
                kontrol_yapildi = True
                uyu(120)                              # nöbetçinin başlatması için kısa süre
                eksik = bugun_basladi_mi(simdi())
                if eksik:
                    tg(f"⚠️ Bugün başlamayan bot var: {', '.join(eksik)}. "
                       "GitHub > Actions > BIST bildirim (dongu) / Destek Tara (tara) ile elle başlat.")
                else:
                    print("Kontrol: iki bot da bugün başlamış.")
            # bir sonraki 20 dk dilimi
            t = simdi()
            uyu(min(ARALIK_DK * 60 - (t.minute % ARALIK_DK) * 60 - t.second, (bitis - t).total_seconds()))
        else:
            hedef = sonraki_baslangic(t)
            uyu(min((hedef - t).total_seconds(), (bitis - t).total_seconds()))
    print(f"Bekçi bitti: {simdi():%Y-%m-%d %H:%M}; halef devralıyor.")


if __name__ == "__main__":
    main()
