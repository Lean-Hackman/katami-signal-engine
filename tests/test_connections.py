import copy
import json
import os
import tempfile
import unittest
from datetime import date
from unittest.mock import patch
from engine.connections import candidates, enrich_candidates
from engine.db import Database


def doc(n, owner='1', day='2026-12-18', **changes):
    p=dict(issuer_cik='00099',company='Example',owners=['Owner '+owner],owner_details=[dict(cik=owner,name='Owner '+owner)],form_type='4',scheduled_plan=False,
           transactions=[dict(code='P',acquired_disposed='A',ownership='D',date=day,shares=100,price=10,security='Common',value=1000)])
    p.update(changes)
    return dict(id=n,external_id=str(n),source_type='sec',ticker='EXM',title='Example',agency=None,published_at=day,source_url='https://www.sec.gov/'+str(n),source_text='Original evidence of a reported purchase.',payload_json=p,status='skipped',gate_reason=None)


class ConnectionTests(unittest.TestCase):
    def find(self, docs):return candidates(docs, date(2026,12,18))
    def test_cluster_counts_people_and_transaction_dates(self):
        result=self.find([doc(1,'1','2026-12-12'),doc(2,'2')])
        self.assertEqual(len(result),1)
        f=result[0]['facts'];self.assertEqual(f['distinct_buyers'],2);self.assertEqual(f['total_value'],2000)
        self.assertEqual(len(f['evidence']),2)
    def test_repeated_requires_separate_days_and_filings(self):
        self.assertEqual(self.find([doc(1),doc(2)]),[])
        result=self.find([doc(1,day='2026-12-01'),doc(2)])
        self.assertEqual(result[0]['facts']['kind'],'repeated_buying')
        d=doc(1);d['payload_json']['transactions'].append(doc(2,day='2026-12-01')['payload_json']['transactions'][0])
        self.assertEqual(self.find([d]),[])
    def test_exclusions_and_window_boundaries(self):
        for changes in [dict(scheduled_plan=True),dict(form_type='4/A'),dict(owner_details=[]),dict(owner_details=[dict(cik='1',name='A'),dict(cik='2',name='B')])]:
            self.assertEqual(self.find([doc(1,'1',**changes),doc(2,'2')]),[])
        for key,value in [('ownership','I'),('code','M'),('acquired_disposed','D'),('price',0),('date','2026-12-19')]:
            a=doc(1);a['payload_json']['transactions'][0][key]=value
            self.assertEqual(self.find([a,doc(2,'2')]),[])
        self.assertEqual(self.find([doc(1,'1','2026-12-11'),doc(2,'2')]),[])
        self.assertEqual(self.find([doc(1,day='2026-11-18'),doc(2)]),[])
    def test_keys_stable_and_issuer_ids_separate_tickers(self):
        a,b=doc(1),doc(2,'2');b['ticker']='RENAMED'
        self.assertEqual(self.find([a,b])[0]['key'],self.find([b,a])[0]['key'])
        b['payload_json']['issuer_cik']='100'
        self.assertEqual(self.find([a,b]),[])
    def test_persistence_quota_and_attribution(self):
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{'SQLITE_PATH':tmp+'/test.sqlite','DATABASE_URL':''}):
            db=Database();db.initialize()
            for d in [doc(1),doc(2,'2')]:db.insert(d)
            analysis=dict(summary='Two separate owners reported purchases.',materiality_score=50,exact_quote='Original evidence of a reported purchase.',risk_flags=[])
            with patch('engine.connections.date') as clock,patch('engine.connections.datetime') as instant,patch('engine.enrich.enrich',return_value=analysis) as model:
                clock.today.return_value=date(2026,12,18);clock.fromisoformat=date.fromisoformat
                instant.now.return_value.date.return_value=date(2026,12,18)
                self.assertEqual(enrich_candidates(db,0),0);model.assert_not_called()
                self.assertEqual(enrich_candidates(db,1),1)
                self.assertEqual(enrich_candidates(db,1),0)
            self.assertEqual(db.execute('SELECT COUNT(*) AS n FROM enrichment_attempts').fetchone()['n'],1)
            self.assertEqual(db.connections('EXM')[0]['analysis_json']['quote_filing'],'1')
            db.close()

    def test_unattributed_quote_fails_without_retry(self):
        from engine.enrich import CodexInvocationError
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{'SQLITE_PATH':tmp+'/test.sqlite','DATABASE_URL':''}):
            db=Database();db.initialize()
            for d in [doc(1),doc(2,'2')]:db.insert(d)
            bad=dict(summary='An unsupported interpretation.',materiality_score=50,exact_quote='Not in either original source.',risk_flags=[])
            with patch('engine.connections.date') as clock,patch('engine.connections.datetime') as instant,patch('engine.enrich.enrich',return_value=bad):
                clock.today.return_value=date(2026,12,18);clock.fromisoformat=date.fromisoformat
                instant.now.return_value.date.return_value=date(2026,12,18)
                with self.assertRaises(CodexInvocationError):enrich_candidates(db,1)
                self.assertEqual(enrich_candidates(db,1),0)
            self.assertEqual(db.connections('EXM')[0]['status'],'failed')
            self.assertIsNone(db.connections('EXM')[0]['analysis_json'])
            db.close()
