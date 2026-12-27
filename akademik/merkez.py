import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import json
import sqlite3
from contextlib import closing
import pandas as pd
import streamlit as st
from akademik.bulgular import DB, ROOT, read

PAGES = ['Veri seti ve kaynakları','Veri toplama durumu','Veri ön işleme',
         'Araştırma soruları ve yanıtları','Birliktelik kuralları','Kümeleme',
         'Sınıflandırma','Anomali tespiti','Ürün önerileri','Sonuçlar ve raporlar']


@st.cache_data(show_spinner=False)
def data(version):
    with closing(sqlite3.connect(DB.as_uri()+'?mode=ro',uri=True)) as con:
        frame = pd.read_sql('select barkod,ad,marka,sinif,adet,Küme,Aykırılık,kaynak,tarih from urun order by barkod',con)
    return read(),frame


@st.cache_resource(show_spinner='İçerik vektörleri hazırlanıyor…')
def vectors(version):
    from akademik.analiz import vector
    with closing(sqlite3.connect(DB.as_uri()+'?mode=ro',uri=True)) as con:
        rows = [json.loads(r[0]) for r in con.execute('select inci from urun where adet>=3 order by barkod')]
    return vector(rows),rows


def card(i,cards):
    q,method,n,value,meaning,limit,unit,chart = cards[i]
    st.subheader(q)
    st.caption(f'{method}   /   {n:,} ürün   /   {unit}')
    st.write(value)
    st.echarts_chart({
        'grid':{'left':8,'right':48,'top':12,'bottom':12,'containLabel':True},
        'tooltip':{'trigger':'axis','renderMode':'richText'},
        'xAxis':{'type':'value'},
        'yAxis':{'type':'category','inverse':True,'data':list(chart),
                 'axisLabel':{'width':160,'overflow':'truncate','interval':0}},
        'series':[{'type':'bar','data':list(chart.values()),'color':'#08786f',
                   'label':{'show':True,'position':'right'},'barMaxWidth':22}]
    },height=max(170,len(chart)*38),alt=q+' '+value)
    st.info(meaning)
    st.caption('Sınırlılık · '+limit)


def render():
    st.sidebar.markdown('### DermaAI  /  Araştırma')
    page = PAGES.index(st.sidebar.radio('Çalışma alanı',PAGES))
    st.sidebar.caption('Open Beauty Facts • 13 Aralık 2026  \nODbL 1.0 · DbCL 1.0')
    st.title('Akademik Araştırma Merkezi')
    if not DB.is_file():
        st.warning('Akademik kesit bulunamadı. Rehberdeki aktarımı çalıştırın.')
        return
    version = DB.stat().st_mtime_ns
    (a,cards,rules,top),df = data(version)
    d = df[df.adet>=3].reset_index(drop=True)
    cols = st.columns(3)
    for col,key,val in zip(cols,['Katalog','Analiz grubu','Kategori eşleşmesi'],[len(df),len(d),a['train']+a['test']]):
        col.metric(key,f'{val:,}'.replace(',','.'))
    st.divider()
    st.header(PAGES[page])
    if page==0:
        st.markdown('[Open Beauty Facts](https://world.openbeautyfacts.org) verisi içerir. Türetilen veritabanı [ODbL](https://opendatacommons.org/licenses/odbl/1-0/), içerik [DbCL](https://opendatacommons.org/licenses/dbcl/1-0/) kapsamındadır.')
        left,right = st.columns(2)
        cat = left.selectbox('Kategori',['Tümü',*a['classes'],'Belirsiz'])
        term = right.text_input('Ürün, marka veya barkod')
        if cat!='Tümü':
            df = df[df.sinif==cat]
        if term:
            df = df[(df.ad+' '+df.marka+' '+df.barkod).str.contains(term,case=False,regex=False)]
        st.caption(f'{len(df)} eşleşme · ilk 500 ürün')
        st.dataframe(df.head(500),hide_index=True)
        if len(df):
            code = st.selectbox('Bileşenleri incele',df.barkod.head(500))
            with closing(sqlite3.connect(DB.as_uri()+'?mode=ro',uri=True)) as con:
                st.text(con.execute('select icerik from urun where barkod=?',(code,)).fetchone()[0] or 'Beyan eksik')
    elif page==1:
        st.success('Yerel arşiv doğrulandı · 82.896 satır okundu · 29.000 satır kabul edilmedi.')
        st.write('Barkod ve ad denetiminden geçen 53.896 ürün var. 23.518 ham içerik alanı dolu. Yeni ağ kaydı yok.')
        st.warning('Trendyol taraması kapalı. Satıcı ve Buybox canlı doğrulaması yok. Karantinadaki 864 kayıt kapsam dışında.')
        st.text((ROOT/'LISANS.md').read_text('utf8'))
    elif page==2:
        st.write('Unicode, boşluk ve harf standardizasyonu → eş ad birleştirme → ürün içinde tekilleştirme → en az üç öğe.')
        st.dataframe(pd.DataFrame({'Kontrol':['Ham içerik eksik','Ham marka eksik','Ham kategori eksik','Yinelenen barkod','Tekrarlanan formül (ilk hariç)','İçerikli olup elenen'],
                                   'Adet':[30378,11105,27506,0,a['repeated'],23518-len(d)]}),hide_index=True)
        st.caption('İletişim benzeri metinlerin temizliği sonrası dört içerik alanı daha boşaldı.')
        card(7,cards)
    elif page==3:
        i = st.selectbox('Araştırma sorusu',range(10),format_func=lambda j:f'{j+1}. {cards[j][0]}')
        card(i,cards)
    elif page==4:
        card(1,cards)
        lift = st.slider('En düşük lift',0.,25.,1.)
        table = pd.DataFrame(rules,columns=['Öncül','Sonuç','Birlikte','Destek','Güven','Lift'])
        st.dataframe(table[table.Lift>=lift],hide_index=True)
    elif page==5:
        card(3,cards)
        k = st.selectbox('Küme',list(a['clusters']))
        st.write(', '.join(a['clusters'][k][1]))
        st.dataframe(d[d.Küme==int(k)].head(250),hide_index=True)
    elif page==6:
        card(4,cards)
        st.write('Karışıklık matrisi · satır gerçek, sütun tahmin')
        st.dataframe(pd.DataFrame(a['matrix'],index=a['classes'],columns=a['classes']))
        st.dataframe(pd.DataFrame({k:a['metrics'][k] for k in a['classes']}).T)
    elif page==7:
        card(6,cards)
        st.dataframe(d[d.Aykırılık>0].sort_values('Aykırılık',ascending=False),hide_index=True)
        with st.expander('İlk 10 adayın içerikleri'):
            for name,_,_,items in top:
                st.text(name+' · '+', '.join(json.loads(items)))
    elif page==8:
        from akademik.analiz import alternatives
        cat = st.selectbox('Kategori',['Saç',*[k for k in a['classes'] if k!='Saç']])
        pool = d[d.sinif==cat]
        query = st.text_input('Ad veya marka ile daralt')
        pool = pool[(pool.ad+' '+pool.marka).str.contains(query,case=False,regex=False)]
        if pool.empty:
            st.info('Eşleşme yok.')
            return
        i = st.selectbox('Referans ürün',pool.index.tolist(),format_func=lambda j:d.ad[j]+' · '+d.barkod[j])
        x,rows = vectors(version)
        matches = alternatives(x,i,d.sinif.tolist())
        st.write('Aynı kategorideki en yakın ürünler')
        st.dataframe(pd.DataFrame([{'Ürün':d.ad[j],'Marka':d.marka[j],'Kosinüs':s,'Ortak içerikler':', '.join(sorted(set(rows[i])&set(rows[j])))} for j,s in matches]),hide_index=True)
        card(8,cards)
    else:
        for path in sorted((ROOT/'belgeler').glob('*')):
            if path.is_file():
                st.download_button(path.name,path.read_bytes(),file_name=path.name)
        card(9,cards)
    st.caption('DermaAI   /   Akademik kesit   •   Olgun Dağdelen')


if __name__=='__main__':
    st.set_page_config(page_title='DermaAI · Araştırma',layout='wide')
    render()
