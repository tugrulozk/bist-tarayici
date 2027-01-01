# -*- coding: utf-8 -*-
"""📰 KAP sözleşme metinleri (1 Oca 2027): veri_kap_liste.csv.gz'deki bildirimlerin tutarları. Yavaş tempo (4 sn); KAP art arda 4 kez yanıt vermezse DURUR.
Kaldığı yerden devam eder → raporlar/veri_kap_sozlesme.csv.gz. Yalnız okur; canlıya dokunmaz."""
import time

import pandas as pd

import veri_kap_endeks as VE
from veri_kap_topla import PARA, YUZDE, cevre, oku

VE.SURE = int(4.5 * 3600)
YOL = "raporlar/veri_kap_sozlesme.csv.gz"


def main():
    from kap_client import Kap
    L = oku("raporlar/veri_kap_liste.csv.gz", ["idx"])
    S = oku(YOL, ["idx"])
    var, yeni = set(S.idx), []

    def kaydet():
        if yeni:
            pd.concat([S, pd.DataFrame(yeni)], ignore_index=True).to_csv(YOL, index=False, compression="gzip")

    with Kap(timeout=40) as k:
        try:
            for x in L[L.idx > 0].drop_duplicates("idx").sort_values("idx", ascending=False).itertuples():
                if x.idx in var:
                    continue
                m = VE.dene(k.fetch_disclosure_detail, int(x.idx), as_text=True, use_export=True)
                if m is None:
                    continue
                yeni.append(dict(idx=x.idx, yayin=x.yayin, kodlar=x.kodlar, konu=x.konu, ozet=x.ozet, duzeltme="Düzeltme mi? | Evet" in m, harf=len(m), tutar=cevre(m, PARA, 90), yuzde=cevre(m, YUZDE, 60, 3)))
                if len(yeni) % 100 == 0:
                    kaydet()
        except VE.Dur as e:
            VE.yaz(f"DURDU: {e}")
        finally:
            kaydet()
    S = oku(YOL, ["idx", "yayin", "tutar"])
    VE.yaz(f"{len(S)} / {(L.idx > 0).sum()} metin · tutar bulunan {(S.tutar.fillna('').str.len() > 0).sum()} · en eski {S.sort_values('idx').yayin.iloc[0]} · {time.time() - VE.T0:.0f} sn")


if __name__ == "__main__":
    try:
        main()
    finally:
        open("raporlar/veri_kap_metin_ozet.txt", "w", encoding="utf-8").write("\n".join(VE.OZET) + "\n")
