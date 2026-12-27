"""Yerel arşivin doğrulanmış DermaAI aktarıcısıyla yeniden işlenmesi."""
from hashlib import file_digest
from pathlib import Path
from akademik.analiz import SHA, ROOT, build
from dermaai.acik_veri.obf import ice_aktar


def main():
    archive = ROOT.parent/'data/acik_lisans/indirme/obf.csv.gz'
    with archive.open('rb') as f:
        if file_digest(f, 'sha256').hexdigest() != SHA:
            raise ValueError('Arşiv özeti beklenen kesitle uyuşmuyor')
    print(ice_aktar(archive, {'DERMAAI_ACIK_VERI_DB':str(ROOT/'ham.db')}, '2026-12-13'))
    build()


if __name__=='__main__':
    main()