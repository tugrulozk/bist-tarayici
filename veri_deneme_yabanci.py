# Veri denemesi (7 Ara 2026, araştırma; kural değil): İş Yatırım "Günlük Yabancı Oranları" PDF'leri indirilebiliyor mu,
# hisse bazında tablo okunabiliyor mu? Birkaç tarih ve iki dosya adı kalıbı denenir; bulunan ilk PDF'in ilk sayfaları yazdırılır.
import datetime as dt, io, sys
import requests

KALIPLAR = [
    "https://arastirma.isyatirim.com.tr/wp-content/uploads/{y}/{m:02d}/Gunluk-Yabanci_Raporu_{d:02d}{m:02d}{y}.pdf",
    "https://arastirma.isyatirim.com.tr/wp-content/uploads/{y}/{m:02d}/Gunluk-YabanciRaporu{d:02d}{m:02d}{y}.pdf",
    "https://arastirma.isyatirim.com.tr/wp-content/uploads/{y}/{m:02d}/Gunluk-Yabanci-Raporu_{d:02d}{m:02d}{y}.pdf",
    "https://arastirma.isyatirim.com.tr/wp-content/uploads/{y}/{m:02d}/Yabanci_Oran_Rapor_{y}{m:02d}{d:02d}.pdf",
]
TARIHLER = [dt.date(2025, 3, 18), dt.date(2025, 6, 16), dt.date(2025, 10, 15), dt.date(2026, 3, 10),
            dt.date(2026, 6, 16), dt.date(2026, 11, 2), dt.date(2026, 12, 4), dt.date(2026, 12, 7)]
H = {"User-Agent": "Mozilla/5.0"}
bulunan = None
for t in TARIHLER:
    for k in KALIPLAR:
        url = k.format(y=t.year, m=t.month, d=t.day)
        try:
            r = requests.get(url, headers=H, timeout=20)
            ok = r.status_code == 200 and r.content[:4] == b"%PDF"
        except Exception as e:
            print("HATA", url, type(e).__name__); continue
        print(("VAR  " if ok else f"yok {r.status_code}"), url, len(r.content))
        if ok and bulunan is None:
            bulunan = r.content
if not bulunan:
    print("Hiç PDF bulunamadı."); sys.exit(0)
import pdfplumber
with pdfplumber.open(io.BytesIO(bulunan)) as pdf:
    print("Sayfa:", len(pdf.pages))
    for i, p in enumerate(pdf.pages[:4]):
        txt = p.extract_text() or ""
        print(f"--- sayfa {i + 1} (ilk 1500 karakter)\n{txt[:1500]}")
        tb = p.extract_tables()
        print(f"    tablo sayısı {len(tb)}; ilk tablonun ilk 5 satırı: {tb[0][:5] if tb else '-'}")
