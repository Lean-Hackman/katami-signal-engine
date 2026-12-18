import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from unittest.mock import MagicMock
from datetime import date, timedelta
from engine.db import Database, encode_cursor
from engine.ingest import Sources
from api.index import response_for


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.env=patch.dict(os.environ,{'DATABASE_URL':'','SQLITE_PATH':str(Path(self.temp.name)/'archive.sqlite'),'VERCEL':''})
        self.env.start()
        self.db=Database();self.db.initialize()

    def tearDown(self):
        self.db.close();self.env.stop();self.temp.cleanup()

    def sec(self, i, ticker='EXM', published='2026-12-17', amount=120000, owner='Example Owner'):
        return dict(source_type='sec',external_id=f'accession-{i}',title=f'{ticker} company transactions',ticker=ticker,agency=None,
                    published_at=published,source_url='https://www.sec.gov/example',source_text='<ownershipDocument/>',status='pending',gate_reason=None,
                    payload_json={'company':ticker+' Company','form_type':'4','owners':[owner],'scheduled_plan':False,
                                  'transactions':[{'code':'P','acquired_disposed':'A','shares':100,'price':amount/100,'value':amount}]})

    def policy(self,i,agency='energy-department',kind='Rule'):
        return dict(source_type='federal_register',external_id=f'policy-{i}',title=f'Energy rule {i}',ticker=None,agency=agency,
                    published_at='2026-12-17',source_url='https://www.federalregister.gov/example',source_text='Public policy abstract',status='pending',gate_reason=None,
                    payload_json={'document_type':kind,'agencies':['Department of Energy'],'abstract':'Public policy abstract'})

    def test_search_reaches_beyond_first_loaded_page(self):
        for i in range(65): self.db.insert(self.sec(i,owner='Rare Reporting Owner' if i==0 else 'Routine Owner'))
        self.assertNotIn('accession-0',[d['external_id'] for d in response_for('/api/filings')[1]['documents']])
        status,data=response_for('/api/filings?q=Rare%20Reporting%20Owner')
        self.assertEqual(status,200);self.assertEqual(data['total'],1)
        self.assertEqual(data['documents'][0]['external_id'],'accession-0')

    def test_cursor_pages_same_date_without_duplicates(self):
        for i in range(57): self.db.insert(self.sec(i))
        seen=[];url='/api/filings?limit=20'
        while True:
            status,data=response_for(url);self.assertEqual(status,200)
            seen.extend(d['external_id'] for d in data['documents'])
            if not data['next_cursor']:break
            url='/api/filings?limit=20&cursor='+data['next_cursor']
        self.assertEqual(len(seen),57);self.assertEqual(len(set(seen)),57)

    def test_value_sort_cursor(self):
        for i in range(7):self.db.insert(self.sec(i,amount=i*1000))
        first=response_for('/api/filings?sort=value&limit=3')[1]
        second=response_for('/api/filings?sort=value&limit=3&cursor='+first['next_cursor'])[1]
        self.assertEqual([d['purchase_value'] for d in first['documents']+second['documents']],[6000,5000,4000,3000,2000,1000])

    def test_date_filters_include_entire_end_day(self):
        self.db.insert(self.sec(1,published='2026-12-17T23:59:59-05:00'))
        self.db.insert(self.sec(2,published='2026-12-18T00:00:00-05:00'))
        data=response_for('/api/filings?after=2026-12-17&before=2026-12-17')[1]
        self.assertEqual(data['total'],1)

    def test_sections_and_document_types_are_isolated(self):
        self.db.insert(self.sec(1));self.db.insert(self.policy(1));self.db.insert(self.policy(2,kind='Notice'))
        data=response_for('/api/policy?kind=Rule')[1]
        self.assertEqual(data['total'],1);self.assertEqual(data['documents'][0]['source_type'],'federal_register')
        self.assertEqual(response_for('/api/filings')[1]['total'],1)
        self.assertEqual(response_for('/api/policy?kind=purchases')[0],400)

    def test_directory_aggregates_all_records(self):
        self.db.insert(self.sec(1));self.db.insert(self.sec(2));self.db.insert(self.sec(3,ticker='OTHER'))
        data=response_for('/api/filings/directory?q=EXM')[1]
        self.assertEqual(data['total'],1);self.assertEqual(data['entities'][0]['records'],2)
        self.assertEqual(data['entities'][0]['purchase_value'],240000)
        self.assertEqual(response_for('/api/filings/company/OTHER')[1]['total'],1)

    def test_document_page_is_source_scoped_and_hides_raw_source(self):
        self.db.insert(self.policy(1))
        status,data=response_for('/api/policy/documents/policy-1')
        self.assertEqual(status,200);self.assertNotIn('source_text',data['document']);self.assertNotIn('search_text',data['document'])
        self.assertEqual(response_for('/api/filings/documents/policy-1')[0],404)

    def test_invalid_cursor_and_query_are_rejected(self):
        self.assertEqual(response_for('/api/filings?cursor=garbage')[0],400)
        cursor=encode_cursor({'value':'2026-12-17','id':1,'sort':'newest'})
        self.assertEqual(response_for('/api/filings?sort=value&cursor='+cursor)[0],400)
        self.assertEqual(response_for('/api/policy?after=not-a-date')[0],400)
        self.assertEqual(response_for('/api/policy?after=2026-12-18&before=2026-12-17')[0],400)
        self.assertEqual(response_for('/api/filings?q='+'x'*161)[0],400)

    def test_search_percent_is_literal(self):
        self.db.insert(self.sec(1,owner='Owner 10% interest'));self.db.insert(self.sec(2,owner='Owner'))
        self.assertEqual(response_for('/api/filings?q=%25')[1]['total'],1)

    def test_source_stats_are_full_archive_aggregates(self):
        self.db.insert(self.sec(1,amount=500000));self.db.insert(self.sec(2,amount=200000))
        self.db.insert(self.policy(1))
        summary=response_for('/api/filings/stats')[1]
        self.assertEqual(summary['records'],2);self.assertEqual(summary['purchase_value'],700000)
        self.assertEqual(summary['entities'],1)

    def test_reinitialization_preserves_enrichment_and_backfill_checkpoint(self):
        self.db.insert(self.sec(1));self.db.execute("UPDATE documents SET status='enriched'");self.db.conn.commit()
        self.db.save_state('archive.sec.next_day','2026-12-01');self.db.initialize()
        self.assertEqual(self.db.document('sec','accession-1')['status'],'enriched')
        self.assertEqual(self.db.state('archive.sec.next_day'),'2026-12-01')

    def test_policy_pagination_follows_source_next_url(self):
        source=Sources('Test contact@example.com',self.db)
        record={'document_number':'1','title':'Rule','publication_date':'2026-12-17','html_url':'https://www.federalregister.gov/example','type':'Rule','abstract':'a'*100,'agencies':[]}
        def response(data):return type('Response',(),{'json':lambda _:data})()
        next_url='https://www.federalregister.gov/api/v1/documents.json?cursor=next'
        with patch.object(source,'get',side_effect=[response({'results':[record],'next_page_url':next_url}),response({'results':[dict(record,document_number='2')]})]) as get:
            docs=list(source.federal_register(2))
        self.assertEqual(len(docs),2);self.assertEqual(get.call_args_list[1].args[0],next_url)
        self.assertIsNone(get.call_args_list[1].kwargs['params'])
        source.client.close()

    def test_partial_first_backfill_saves_day_before_midnight_can_advance(self):
        import backfill
        source=MagicMock()
        source.sec_day.return_value=iter([self.sec(1),self.sec(2)])
        with patch('sys.argv',['backfill.py','--source','sec','--days','1','--limit','1']), patch.dict(os.environ,{'EDGAR_IDENTITY':'Test contact@example.com'}), patch.object(backfill,'Sources',return_value=source):
            backfill.main()
        self.assertEqual(self.db.state('archive.sec.next_day'),str(date.today()-timedelta(days=1)))
        self.assertEqual(self.db.source_stats('sec')['records'],1)

    def test_policy_daily_cap_does_not_silently_claim_completion(self):
        source=Sources('Test contact@example.com',self.db)
        record={'document_number':'1','title':'Rule','publication_date':'2026-12-17','html_url':'https://www.federalregister.gov/example','type':'Rule','abstract':'a'*100,'agencies':[]}
        response=type('Response',(),{'json':lambda _: {'results':[record],'next_page_url':'https://www.federalregister.gov/api/v1/documents.json?page=2'}})()
        with patch.object(source,'get',return_value=response), self.assertRaises(ValueError):
            list(source.federal_register(1,require_complete=True))
        source.client.close()

    def test_sec_paginates_short_source_pages_using_actual_entry_count(self):
        source=Sources('Test contact@example.com',self.db)
        ids=['0000000001-26-000001','0000000001-26-000002']
        for i,accession in enumerate(ids):
            doc=self.sec(i);doc['external_id']=accession;self.db.insert(doc)
        def feed(accession=None):
            entry=f'<entry><title>4 - Example</title><id>{accession}</id><link href="https://www.sec.gov/example"/></entry>' if accession else ''
            return type('Response',(),{'text':'<feed xmlns="http://www.w3.org/2005/Atom">'+entry+'</feed>'})()
        with patch.object(source,'get',side_effect=[feed(ids[0]),feed(ids[1]),feed()]) as get:
            self.assertEqual(list(source.sec(100)),[])
        self.assertEqual([call.kwargs['params']['start'] for call in get.call_args_list],[0,1,2])
        source.client.close()

    def test_fixed_archive_floor_finishes_at_exact_day(self):
        import backfill
        source=MagicMock();source.sec_day.return_value=[]
        floor=date.today()-timedelta(days=2)
        with patch('sys.argv',['backfill.py','--source','sec','--since',str(floor)]),patch.dict(os.environ,{'EDGAR_IDENTITY':'Test contact@example.com'}),patch.object(backfill,'Sources',return_value=source):
            backfill.main()
        self.assertEqual(self.db.state('archive.sec.next_day'),str(floor-timedelta(days=1)))
        self.assertEqual(self.db.state('archive.sec.floor'),str(floor))
        self.assertEqual(source.sec_day.call_count,2)

    def test_storage_budget_pauses_before_request_and_retains_checkpoint(self):
        import backfill
        source=MagicMock()
        wrapper=MagicMock(wraps=self.db);wrapper.postgres=True;wrapper.conn=self.db.conn;wrapper.close=MagicMock()
        def execute(sql,args=()):
            if 'pg_try_advisory_lock' in sql:return MagicMock(fetchone=lambda:{'acquired':True})
            if 'pg_database_size' in sql:return MagicMock(fetchone=lambda:{'bytes':400*1024*1024})
            return self.db.execute(sql,args)
        wrapper.execute.side_effect=execute
        with patch('sys.argv',['backfill.py','--source','sec','--since','1994-01-01']),patch.dict(os.environ,{'EDGAR_IDENTITY':'Test contact@example.com'}),patch.object(backfill,'Database',return_value=wrapper),patch.object(backfill,'Sources',return_value=source):
            backfill.main()
        source.sec_day.assert_not_called()
        self.assertEqual(self.db.state('archive.sec.next_day'),str(date.today()-timedelta(days=1)))
        self.assertEqual(self.db.state('archive.sec.paused'),'storage_limit')


if __name__=='__main__':unittest.main()
