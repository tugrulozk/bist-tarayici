# Yabancı payı veri seti (7 Ara 2026, araştırma; kural değil). Kaynak: İş Yatırım "Günlük Yabancı Oranları" PDF'leri (açık erişim).
# Her rapor sabah yayımlanır; 2. sayfadaki "CARİ HİSSE YABANCI ORANLARI (2.0 bps'den büyük olanlar)" tablosu okunur.
# Kayıt tarihi = raporun YAYIN günü (bilgi o gün açılıştan itibaren bilinir; ileriye bakma olmasın diye testlerde böyle kullanılır).
# Çıktı: raporlar/lab_yabanci_veri.csv.gz (tarih, sembol, yabanci_pay) + raporlar/lab_yabanci_eksik.txt (bulunamayan günler).
import datetime as dt, io, os, re, sys, time
from concurrent.futures import ThreadPoolExecutor
import pandas as pd, requests, pdfplumber

BAS = dt.date(2025, 1, 2)
BIT = dt.date.today()
KALIPLAR = ["https://arastirma.isyatirim.com.tr/wp-content/uploads/{fy}/{fm:02d}/Gunluk-Yabanci_Raporu_{d:02d}{m:02d}{y}.pdf",
            "https://arastirma.isyatirim.com.tr/wp-content/uploads/{fy}/{fm:02d}/Yabanci_Oran_Rapor_{y}{m:02d}{d:02d}.pdf"]
H = {"User-Agent": "Mozilla/5.0"}
SEM = re.compile(r"^[A-Z0-9]{3,6}$")


def indir(t):
    klasorler = [(t.year, t.month)]
    onceki = t.replace(day=1) - dt.timedelta(days=1)
    klasorler.append((onceki.year, onceki.month))
    for fy, fm in klasorler:
        for k in KALIPLAR:
            url = k.format(fy=fy, fm=fm, y=t.year, m=t.month, d=t.day)
            for den in range(3):
                try:
                    r = requests.get(url, headers=H, timeout=30)
                    if r.status_code == 200 and r.content[:4] == b"%PDF":
                        return r.content
                    if r.status_code == 404:
                        break
                except Exception:
                    time.sleep(2 * (den + 1))
    return None


def oku(t):
    pdf = indir(t)
    if pdf is None:
        return t, None
    satir = []
    try:
        with pdfplumber.open(io.BytesIO(pdf)) as p:
            for sayfa in p.pages[:4]:
                txt = sayfa.extract_text() or ""
                if "CARİ HİSSE YABANCI ORANLARI" not in txt:
                    continue
                for tb in sayfa.extract_tables():
                    for r in tb:
                        r = [c for c in r if c is not None]
                        for i in range(0, len(r) - 1, 2):
                            s, v = (r[i] or "").strip(), (r[i + 1] or "").strip()
                            if SEM.match(s):
                                try:
                                    satir.append((t.isoformat(), s, float(v.replace(",", "."))))
                                except ValueError:
                                    pass
                break
    except Exception as e:
        print("okuma hatası", t, type(e).__name__)
    return t, satir


def main():
    gunler = [BAS + dt.timedelta(days=i) for i in range((BIT - BAS).days + 1)]
    gunler = [g for g in gunler if g.weekday() < 5]
    t0 = time.time()
    tum, eksik = [], []
    with ThreadPoolExecutor(6) as ex:
        for t, s in ex.map(oku, gunler):
            if not s:
                eksik.append(t.isoformat())
            else:
                tum += s
    d = pd.DataFrame(tum, columns=["tarih", "sembol", "yabanci_pay"]).sort_values(["tarih", "sembol"])
    os.makedirs("raporlar", exist_ok=True)
    d.to_csv("raporlar/lab_yabanci_veri.csv.gz", index=False)
    with open("raporlar/lab_yabanci_eksik.txt", "w") as f:
        f.write(f"{len(gunler)} iş günü denendi · bulunan {d.tarih.nunique()} · eksik {len(eksik)} (tatil ya da rapor yok)\n" + "\n".join(eksik) + "\n")
    print(f"Bitti {(time.time() - t0) / 60:.1f} dk · {d.tarih.nunique()} gün · {d.sembol.nunique()} hisse · {len(d)} satır · eksik {len(eksik)}")
    print(d.groupby("tarih").size().describe())


if __name__ == "__main__":
    main()
