# -*- coding: utf-8 -*-
"""📰 KAP detay denemesi (1 Oca 2027): sözleşme metni ve endeks değişikliği listesi çekilebiliyor mu, ne kadar sürüyor? Yalnız okur; canlıya dokunmaz."""
import re
import time

from kap_client import Kap
from kap_client._endpoints import MEMBER_DISCLOSURE_QUERY_URL, MemberDisclosureQueryBody

SAT = []


def yaz(s=""):
    print(s, flush=True)
    SAT.append(str(s))


def sorgu(k, bas, bit, **kw):
    t = time.time()
    r = k._require_http().post(MEMBER_DISCLOSURE_QUERY_URL, MemberDisclosureQueryBody(fromDate=bas, toDate=bit, **kw)) or []
    return r, time.time() - t


def main():
    with Kap(timeout=60) as k:
        for bas, bit, kw in (("2026-11-02", "2026-11-06", {"disclosureClass": "ODA"}), ("2021-03-01", "2021-03-05", {"disclosureClass": "ODA"}), ("2019-05-06", "2019-05-10", {"disclosureClass": "ODA"})):
            try:
                r, s = sorgu(k, bas, bit, **kw)
                is_ = [x for x in r if "yeni iş" in (x.get("subject") or "").lower() or "ihale süreci" in (x.get("subject") or "").lower()]
                yaz(f"\n### {bas}→{bit} {kw}: {len(r)} bildirim, {s:.1f} sn, yeni iş/ihale {len(is_)}")
                for x in is_[:3]:
                    t = time.time()
                    try:
                        d = k.fetch_disclosure_detail(x["disclosureIndex"], as_text=True, use_export=True)
                    except Exception as e:  # noqa: BLE001
                        d = f"HATA {type(e).__name__}: {e}"
                    yaz(f"--- {x['disclosureIndex']} {x.get('stockCodes')} | {x.get('subject')} | {x.get('publishDate')} | {time.time() - t:.1f} sn | {len(d)} harf\n{d[:1800]}")
            except Exception as e:  # noqa: BLE001
                yaz(f"### {bas}: HATA {type(e).__name__}: {str(e)[:200]}")
        for bas, bit in (("2026-12-14", "2026-12-23"), ("2026-09-16", "2026-09-24"), ("2021-06-14", "2021-06-25"), ("2019-06-14", "2019-06-28")):
            try:
                r, s = [], 0
                import datetime as dt
                g, son = dt.date.fromisoformat(bas), dt.date.fromisoformat(bit)
                while g <= son:
                    a, b = sorgu(k, str(g), str(g))
                    r += a
                    s += b
                    g += dt.timedelta(days=1)
                e = [x for x in r if re.search(r"endeks", ((x.get("subject") or "") + " " + (x.get("summary") or "")).replace("İ", "i").lower())]
                yaz(f"\n### ENDEKS {bas}→{bit}: {len(r)} bildirim, {s:.0f} sn, 'endeks' geçen {len(e)}")
                for x in e[:15]:
                    yaz(f"  {x['disclosureIndex']} | {x.get('publishDate')} | {x.get('kapTitle')} | {x.get('stockCodes')} | {x.get('subject')} | {(x.get('summary') or '')[:120]} | ek {x.get('attachmentCount')}")
                aday = [x for x in e if re.search(r"dönem|değişik|kapsam", ((x.get("subject") or "") + (x.get("summary") or "")).lower())][:2]
                for x in aday:
                    d = k.fetch_disclosure_detail(x["disclosureIndex"], as_text=True, use_export=True)
                    yaz(f"--- {x['disclosureIndex']} {len(d)} harf\n{d[:2500]}")
            except Exception as ex:  # noqa: BLE001
                yaz(f"### ENDEKS {bas}: HATA {type(ex).__name__}: {str(ex)[:200]}")


try:
    main()
finally:
    open("raporlar/kap_deneme.txt", "w", encoding="utf-8").write("\n".join(SAT) + "\n")
