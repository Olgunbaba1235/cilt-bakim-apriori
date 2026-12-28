from zipfile import ZipFile, ZIP_DEFLATED
from analiz import ARCHIVE, ROOT

backup=ROOT.parent/"backups"/"odev2812"
out=ROOT.parent/"DermaAI-Odev-Final.zip"
files=["app.py","analiz.py","rapor.py","requirements.txt","README.md","BASLAT.cmd",
       ".streamlit/config.toml","Proje-Raporu.pdf","Sunum.pptx","Soru-Cevap.md"]
with ZipFile(out,"w",ZIP_DEFLATED) as z:
    for file in files:
        z.write(ROOT/file,file)
    z.write(ARCHIVE,ARCHIVE.name)
    for wheel in (backup/"wheels").glob("*.whl"):
        if not wheel.name.startswith(("python_pptx","pypdf","xlsxwriter","lxml")):
            z.write(wheel,"wheels/"+wheel.name)
with ZipFile(out) as z:
    assert z.testzip() is None
    print(out,len(z.namelist()),out.stat().st_size)
