import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from collections import Counter
from akademik import analiz as m
from akademik.bulgular import read


class Research(unittest.TestCase):
    def test_data(self):
        with closing(sqlite3.connect(m.DB.as_uri()+'?mode=ro',uri=True)) as c:
            self.assertEqual(c.execute('pragma integrity_check').fetchone()[0],'ok')
            self.assertEqual(c.execute('select count(distinct barkod),min(kaynak),max(kaynak),min(tarih),max(tarih),sum(adet>=3) from urun').fetchone(),
                             (53896,'Open Beauty Facts','Open Beauty Facts','2026-12-13','2026-12-13',21068))

    def test_normalization(self):
        self.assertEqual(m.clean('Aqua, Water (Aqua), 1,2-Hexanediol, Glycerol, glycerin'),['1,2-hexanediol','aqua','glycerin'])
        self.assertEqual(m.category('Hair,Shampoos'),'Saç')
        self.assertEqual(m.category(''),'Belirsiz')

    def test_rules(self):
        rows = ['ab','ac','abc']
        self.assertEqual(m.fp_pairs(rows,Counter('abacabc'),2),{('a','b'):2,('a','c'):2})
        a,_,rules,_ = read()
        self.assertEqual(len(rules),2*a['fp'])
        for _,_,n,s,conf,lift in rules:
            self.assertEqual(s,round(n/a['n'],4))
            self.assertTrue(0<conf<=1 and lift>0)

    def test_results(self):
        a,c,_,_ = read()
        self.assertEqual(len(c),10)
        self.assertEqual(sum(sum(row) for row in a['matrix']),a['test'])
        self.assertAlmostEqual(sum(row[i] for i,row in enumerate(a['matrix']))/a['test'],a['metrics']['accuracy'])
        self.assertEqual(sum(v[0] for v in a['clusters'].values()),a['n'])
        self.assertEqual(len(a['near']),6)

    def test_atomic(self):
        import shutil
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)/'test.db'
            shutil.copyfile(m.DB,target)
            before = target.read_bytes()
            with patch.object(m,'analyze',side_effect=RuntimeError('Kesinti')):
                with self.assertRaises(RuntimeError):
                    m.build(target,target)
            self.assertEqual(before,target.read_bytes())

    def test_near(self):
        x=m.vector([['a','b'],['a','b'],['a','c']])
        self.assertEqual([i for i,_ in m.alternatives(x,0,['A','B','A'])],[2])


if __name__=='__main__':
    unittest.main()
