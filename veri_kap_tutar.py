import pandas as pd,re,gzip,csv,collections
S=pd.read_csv('raporlar/veri_kap_sozlesme.csv.gz');S=S[~S.duzeltme&S.tutar.notna()].copy()
KUR={'TL':1,'USD':43.,'EUR':50.,'GBP':57.}   # yalnız sayım için kaba kur
def sayi(s):
    s=s.strip('.,')
    if re.fullmatch(r'\d{1,3}(\.\d{3})+(,\d+)?',s): return float(s.replace('.','').replace(',','.'))
    if re.fullmatch(r'\d{1,3}(,\d{3})+(\.\d+)?',s): return float(s.replace(',',''))
    try: return float(s.replace('.','').replace(',','.')) if ',' in s else float(s)
    except ValueError: return None
def para(t):
    b=(0,None)
    for m in re.finditer(r'(\d[\d\.,]*)\s*(milyon|milyar|bin)?\s*(?:\+\s*KDV\s*)?(TL|TRY|₺|Türk Lirası|USD|ABD [Dd]oları|[Dd]olar|\$|EUR|Euro|EURO|[Aa]vro|€|GBP|Sterlin)|(TL|USD|EUR|\$|€)\s*(\d[\d\.,]*)',t):
        x,c,k=(m[1],m[2],m[3]) if m[1] else (m[5],None,m[4]); v=sayi(x)
        if v is None: continue
        v*={'milyon':1e6,'milyar':1e9,'bin':1e3}.get(c,1)
        k='TL' if k in('TL','TRY','₺','Türk Lirası') else 'EUR' if k.lower() in('eur','euro','avro','€') else 'GBP' if k in('GBP','Sterlin') else 'USD'
        if v*KUR[k]>b[0]: b=(v*KUR[k],f'{v:,.0f} {k}')
    return b
S[['tl','oku']]=[para(t) for t in S.tutar]
P={}
for r in csv.DictReader(gzip.open('raporlar/fiyat_deneme.csv.gz','rt')): P[r['sembol']]=float(r['kapanis'])
T=pd.read_csv('raporlar/lab_temel_veri.csv.gz').dropna(subset=['sermaye']).sort_values('ceyrek').groupby('sembol').sermaye.last()
S['kod']=S.kodlar.astype(str).str.split(r'[,; ]+').str[0]
S['pd']=S.kod.map(P)*S.kod.map(T);S['oran']=S.tl/S.pd
if __name__=='__main__':
    for x in S.sample(40,random_state=11).itertuples(): print(x.kod,'|',x.oku,'|',x.tutar[:330])
    print(len(S),'piyasa degeri olan',S.pd.notna().sum(),'>=%5',(S.oran>=.05).sum(),'hisse',S[S.oran>=.05].kod.nunique())
    b=S[S.oran>=.05].sort_values('idx');print(b[['yayin','kod','oku','oran']].to_string()[:5000])
