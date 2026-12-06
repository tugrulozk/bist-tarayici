# -*- coding: utf-8 -*-
"""
🔎 Sektör verisi toplama (6 Aralık 2026) — canlı botlara DOKUNMAZ, test DEĞİL (yalnız veri).

Amaç: 🏭 sektör gücü laboratuvarı (lab-sk1) için her hissenin sektörünü ve alt sektörünü toplamak.
Kaynak: borsapy Ticker(sembol).info["sector"] / ["industry"] (İş Yatırım).
Çıktı: raporlar/lab_sektor.csv (sembol, sektor, alt_sektor) + raporlar/veri_deneme_sektor.txt (özet) + Telegram'a kısa "bitti".
"""
import collections
import os
import time
import traceback

import borsapy as bp

RAPOR = "raporlar"
SATIRLAR = []


def yaz(s=""):
    print(s, flush=True)
    SATIRLAR.append(str(s))


def bilgi(sembol):
    for deneme in range(3):
        try:
            i = bp.Ticker(sembol).info
            get = (i.get if hasattr(i, "get") else (lambda k, v=None: getattr(i, k, v)))
            return (get("sector") or "").strip(), (get("industry") or "").strip()
        except Exception as e:  # noqa: BLE001
            hata = f"{type(e).__name__}: {str(e)[:80]}"
            time.sleep(1.5 * (deneme + 1))
    return None, hata


def main():
    t0 = time.time()
    semboller = sorted(set(open("hisseler.txt", encoding="utf-8").read().split()))
    yaz(f"Sektör verisi · {len(semboller)} hisse · {time.strftime('%Y-%m-%d %H:%M')}")
    sonuc, hatalar = [], []
    os.makedirs(RAPOR, exist_ok=True)

    def kaydet():
        with open(os.path.join(RAPOR, "lab_sektor.csv"), "w", encoding="utf-8") as f:
            f.write("sembol,sektor,alt_sektor\n")
            for s, sek, alt in sorted(sonuc):
                f.write(f'{s},"{sek.replace(chr(34), "")}","{alt.replace(chr(34), "")}"\n')

    from concurrent.futures import ThreadPoolExecutor            # 6 Ara: sırayla çok yavaştı (30 dk sınırı) → 8 paralel, ara kayıt
    with ThreadPoolExecutor(max_workers=8) as havuz:
        for n, (s, (sek, alt)) in enumerate(zip(semboller, havuz.map(bilgi, semboller)), 1):
            if sek is None:
                hatalar.append(f"{s} ({alt})")
            else:
                sonuc.append((s, sek, alt))
            if n % 50 == 0:
                print(f"  {n}/{len(semboller)} · {time.time() - t0:.0f} sn", flush=True)
                kaydet()
    kaydet()
    bos = [s for s, sek, _ in sonuc if not sek]
    yaz(f"Alınan: {len(sonuc)} · hata: {len(hatalar)} · sektörü boş: {len(bos)} · süre {(time.time() - t0) / 60:.1f} dk")
    if hatalar:
        yaz("Hata örnekleri: " + ", ".join(hatalar[:10]))
    if bos:
        yaz("Sektörü boş: " + " ".join(bos[:40]))
    say = collections.Counter(sek for _, sek, _ in sonuc if sek)
    yaz("")
    yaz(f"Sektörler ({len(say)}):")
    for sek, k in say.most_common():
        yaz(f"  {sek}: {k}")
    say2 = collections.Counter(alt for _, _, alt in sonuc if alt)
    yaz("")
    yaz(f"Alt sektör sayısı: {len(say2)} · en kalabalık 15: " + " · ".join(f"{a} {k}" for a, k in say2.most_common(15)))
    with open(os.path.join(RAPOR, "veri_deneme_sektor.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(SATIRLAR) + "\n")
    tok, sohbet = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if tok and sohbet:
        try:
            import requests
            requests.post(f"https://api.telegram.org/bot{tok}/sendMessage",
                          data={"chat_id": sohbet, "text": "🔎 Sektör verisi toplandı. Ayrıntı: raporlar/veri_deneme_sektor.txt"}, timeout=20)
        except Exception as e:  # noqa: BLE001
            print("telegram hatası:", e)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        raise
