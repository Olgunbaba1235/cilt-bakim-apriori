import streamlit as st
import plotly.express as px
from analiz import ARCHIVE, read, apriori, comments, num, group
from rapor import excel, summary

st.set_page_config(page_title="DermaAI • Trendyol", page_icon="🌿", layout="wide")
pages=["Genel Bakış","Ürün İnceleme","Marka Karşılaştırma","Veri Analizi ve Apriori","Raporlar"]
with st.sidebar:
    st.title(":green[DermaAI]")
    st.caption("TRENDYOL  /  ÜRÜN ARAŞTIRMASI")
    page=st.radio("Sayfalar",pages,label_visibility="collapsed")
    st.divider()
    with st.expander("Veri güncelle"):
        st.caption("Yalnızca izinli Trendyol kozmetik ve bakım dışa aktarımını seçin. Biçim README dosyasında. Dosya yalnız bu oturumda kullanılır.")
        upload=st.file_uploader("Günlük arşiv",type=["jsonl"],max_upload_size=5)
        approved=st.checkbox("Veri kullanım iznim var")
    full,date,bad,dup=read(ARCHIVE.read_bytes())
    kind="Trendyol • yerel arşiv"
    if approved and upload:
        try:
            new=read(upload.getvalue())
            if new[2]:
                raise ValueError
            full,date,bad,dup=new
            kind="Trendyol • kullanıcı aktarımı"
        except ValueError:
            st.warning("Dosya doğrulanamadı. Yerel arşiv açık.")
    st.subheader("Seçimi daralt")
    cats=st.multiselect("Kategori",sorted(full.Kategori.unique()),placeholder="Tüm kategoriler")
    brands=st.multiselect("Marka",sorted(full.Marka.unique()),placeholder="Tüm markalar")
    maximum=st.number_input("En yüksek fiyat (TL)",min_value=0.,value=float(full.Fiyat.max()))
    reviews=st.number_input("En az değerlendirme",min_value=0,value=0)
    st.caption(f"{len(full)} ürün · {bad} geçersiz · {dup} yinelenen kimlik · {full.duplicated(['Ürün','Marka']).sum()} ad benzerliği")

d=full[(full.Fiyat<=maximum)&(full.Değerlendirme>=reviews)]
if cats:
    d=d[d.Kategori.isin(cats)]
if brands:
    d=d[d.Marka.isin(brands)]
source=f"{kind}  •  {date}"
st.caption(source+"  /  Kozmetik ve cilt bakımı")
st.title(page)
if d.empty:
    st.info("Eşleşen ürün yok. Soldaki filtreleri genişletin.")
    st.stop()


def chart(fig):
    fig.update_layout(height=340,margin=dict(l=5,r=12,t=15,b=10),separators=",.")
    st.plotly_chart(fig,config={"displayModeBar":False,"scrollZoom":False})


def bars(table,x,y):
    chart(px.bar(table.head(8).iloc[::-1],x=x,y=y,orientation="h",text_auto=".2f" if x!="Adet" else True,
                 color_discrete_sequence=["#33977D"]))


def table(frame):
    st.dataframe(frame.round(4 if "Lift" in frame else 2),hide_index=True,
                 column_config={"Ürün":st.column_config.TextColumn(width="large")})


def products(frame):
    table(frame[["Marka","Ürün","Kategori","Fiyat","Puan","Değerlendirme","Fayda","Kimlik"]])


s,c=.05,.60
if page==pages[3]:
    with st.expander("Kural eşikleri"):
        s=st.slider("En az destek (%)",1,100,5)/100
        c=st.slider("En az güven (%)",1,100,60)/100
rules=apriori(d,s,c)
notes=comments(d,rules)
a,b,e,f=st.columns(4)
for block,key,value in zip([a,b,e,f],["Ürün","Marka","Ortalama fiyat","Medyan fiyat"],
                            [len(d),d.Marka.nunique(),num(d.Fiyat.mean())+" TL",num(d.Fiyat.median())+" TL"]):
    block.metric(key,value,border=True)
st.caption(f"{d.Kategori.nunique()} alt kategori · Fiyatlar TL cinsinden. Değerlendirme sayısı satış adedi değildir.")
if page==pages[0]:
    st.write(notes[1])
    for col,field in zip(st.columns(2),["Kategori","Marka"]):
        with col:
            st.subheader(field+" başına ürün")
            bars(group(d,field),"Adet",field)
    st.subheader("En çok değerlendirilen ürünler")
    products(d.nlargest(10,"Değerlendirme"))
elif page==pages[1]:
    query=st.text_input("Ürün adında ara")
    field=st.radio("Sıralama",["Değerlendirme","Puan","Fayda","Fiyat"],horizontal=True)
    selected=d[d.Ürün.str.casefold().str.contains(query.casefold(),regex=False)]
    selected=selected.sort_values([field,"Kimlik"],ascending=[field=="Fiyat",True])
    st.write("Fayda, 100 TL başına puandır (100 × puan / fiyat). Ucuz ürünler öne çıkar. Benzer hacim ve kategoride karşılaştırın.")
    if selected.empty:
        st.info("Bu adla ürün bulunamadı.")
    else:
        top=selected.head(8).copy()
        top["Ürün adı"]=[f"{i+1}. {x[:26]}" for i,x in enumerate(top.Ürün)]
        bars(top,field,"Ürün adı")
        products(selected)
elif page==pages[2]:
    st.write("Soldan karşılaştırmak istediğiniz markaları seçin. Puan ortalamasında her puanlı ürün eşit ağırlıktadır.")
    metric=st.selectbox("Karşılaştırma ölçütü",["Adet","Puan","Medyan","Değerlendirme","Ortalama"])
    grouped=group(d,"Marka").sort_values(metric,ascending=False)
    bars(grouped,metric,"Marka")
    table(grouped)
elif page==pages[3]:
    st.subheader("Fiyat ve puan")
    st.write(notes[3]+" Korelasyon neden göstermez.")
    chart(px.scatter(d,x="Fiyat",y="Puan",hover_name="Ürün",hover_data=["Marka","Kategori","Değerlendirme"],opacity=.55,render_mode="svg"))
    st.subheader("Apriori ile birlikte görülen özellikler")
    st.write("Her ürün bir işlem. Gerçek sepet bilgisi yok. Destek iki özelliğin tüm ürünlerdeki ortak oranıdır. Güven, koşulu sağlayanlarda sonucun oranıdır. Lift bu oranı sonucun genel oranına böler. 1 üzeri, beklenenden sık birliktelik gösterir.")
    st.info(notes[4])
    if len(rules):
        table(rules)
    st.subheader("Kategoriye göre fiyatlar")
    table(group(d,"Kategori"))
else:
    for line in notes:
        st.write(line)
    st.caption("Tek tarih bulunduğu için fiyat değişimi ve yükselen ürünler hesaplanamaz. Apriori eşikleri %5 destek ve %60 güvendir.")
    left,right=st.columns(2)
    left.download_button("PDF indir",summary(d,rules,source),"DermaAI.pdf","application/pdf",type="primary",width="stretch")
    right.download_button("Excel indir",excel(d,rules,source),"DermaAI.xlsx","application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",width="stretch")
    st.subheader("En geniş kategorilerde medyan fiyat")
    categories=group(d,"Kategori")
    bars(categories,"Medyan","Kategori")
    table(categories)
