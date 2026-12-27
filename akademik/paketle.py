"""Yalnızca akademik çalışma için izin listesiyle Windows teslim paketi üretir."""
import hashlib
import shutil
import sqlite3
import zipfile
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BASE = ROOT.parent
DEST = BASE/'DERMAAI_ODEV_FINAL'


def package():
    entries = []
    def copy(path, name):
        target = DEST/name
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(path,target)
        entries.append(target)
    for name in ['BASLAT.bat','REHBER.md','requirements.txt','TESTLER.md']:
        copy(ROOT/name,name)
    for name in ['analiz.py','bulgular.py','merkez.py','test_merkez.py','belge.py','tara.cjs','LISANS.md','merkez.db']:
        copy(ROOT/name,'akademik/'+name)
    for name in ['REHBER.md','Savunma.md','LISANS.md']:
        copy(ROOT/name,'akademik/belgeler/'+name)
    for name in ['Rapor.docx','Rapor.pdf','Sunum.pptx','Algoritmalar.md','Konusma.md']:
        copy(ROOT/'belgeler'/name,'akademik/belgeler/'+name)
    for name in ['dermaai/analytics/formulation.py','dermaai/ml/apriori.py','.streamlit/config.toml']:
        copy(BASE/name,name)
    with closing(sqlite3.connect(DEST/'akademik/merkez.db')) as c:
        assert c.execute('pragma integrity_check').fetchone()==('ok',)
        assert c.execute('select distinct kaynak,tarih from urun').fetchall()==[('Open Beauty Facts','2026-12-13')]
    sums=DEST/'SHA256.txt'
    sums.write_text(''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+p.relative_to(DEST).as_posix()+'\n' for p in entries),'utf8')
    entries.append(sums)
    path=DEST.with_suffix('.zip')
    with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED) as z:
        for p in entries:
            z.write(p,p.relative_to(BASE))
    with zipfile.ZipFile(path) as z:
        assert z.testzip() is None
        assert len(z.namelist())==len(entries)
        print(path,len(entries),path.stat().st_size,hashlib.sha256(path.read_bytes()).hexdigest())


if __name__=='__main__':
    package()
