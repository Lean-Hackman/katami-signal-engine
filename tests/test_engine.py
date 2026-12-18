import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from engine.db import Database
from engine.ingest import parse_form4, Sources
from engine.models import gate, validate_enrichment
from api.index import response_for

XML = '''<ownershipDocument><documentType>4</documentType><issuer><issuerCik>123</issuerCik><issuerName>Example Corp</issuerName><issuerTradingSymbol>EXM</issuerTradingSymbol></issuer><reportingOwner><reportingOwnerId><rptOwnerName>Owner</rptOwnerName></reportingOwnerId></reportingOwner><nonDerivativeTable><nonDerivativeTransaction><transactionCoding><transactionCode>P</transactionCode></transactionCoding><transactionAmounts><transactionShares><value>10000</value></transactionShares><transactionPricePerShare><value>12</value></transactionPricePerShare><transactionAcquiredDisposedCode><value>A</value></transactionAcquiredDisposedCode></transactionAmounts></nonDerivativeTransaction></nonDerivativeTable><aff10b5One>0</aff10b5One></ownershipDocument>'''


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {'DATABASE_URL': '', 'SQLITE_PATH': str(Path(self.temp.name)/'test.sqlite'), 'VERCEL': ''})
        self.env.start()
        self.db = Database()
        self.db.initialize()

    def tearDown(self):
        self.db.close()
        self.env.stop()
        self.temp.cleanup()

    def doc(self):
        d = parse_form4(XML, 'accession-1', 'https://www.sec.gov/example', '2026-12-17')
        d.update(status='pending', gate_reason=None)
        return d

    def test_purchase_value_and_threshold(self):
        d = self.doc()
        self.assertEqual(d['payload_json']['transactions'][0]['value'], 120000)
        self.assertIsNone(gate(d))
        d['payload_json']['transactions'][0]['value'] = 99999
        self.assertIn('below', gate(d))

    def test_scheduled_plan_and_non_purchase(self):
        d = self.doc()
        d['payload_json']['scheduled_plan'] = True
        self.assertIn('10b5-1', gate(d))
        d['payload_json']['transactions'][0]['code'] = 'S'
        self.assertIn('No non-derivative', gate(d))

    def test_routine_notice_retained_without_enrichment(self):
        d = {'source_type': 'federal_register', 'payload_json': {'document_type':'Notice'}, 'source_text':'a'*100}
        self.assertIsNotNone(gate(d))
        d['payload_json']['document_type'] = 'Rule'
        self.assertIsNone(gate(d))

    def test_duplicate_ingestion_does_not_reset_state(self):
        d = self.doc()
        self.assertEqual(self.db.insert(d), 1)
        self.db.execute("UPDATE documents SET status='enriched'")
        self.db.conn.commit()
        self.assertEqual(self.db.insert(d), 0)
        self.assertEqual(self.db.documents()[0]['status'], 'enriched')

    def test_quote_must_be_contiguous_and_score_bounded(self):
        valid = dict(materiality_score=70, summary='A source-grounded description of the filing.', exact_quote='This exact source passage exists.', risk_flags=[])
        self.assertEqual(validate_enrichment(valid, 'Before. This exact source passage exists. After.'), valid)
        with self.assertRaises(ValueError):
            validate_enrichment(valid, 'This exact source\npassage exists.')
        with self.assertRaises(ValueError):
            validate_enrichment(dict(valid, materiality_score=101), valid['exact_quote'])

    def test_api_filters_and_hides_raw_text(self):
        self.db.insert(self.doc())
        status, data = response_for('/api/filings/EXM?limit=500')
        self.assertEqual(status, 200)
        self.assertEqual(data['limit'], 100)
        self.assertEqual(len(data['documents']), 1)
        self.assertNotIn('source_text', data['documents'][0])
        self.assertEqual(response_for('/api/filings/OTHER')[1]['documents'], [])
        self.assertEqual(response_for('/api/feed?limit=oops')[0], 400)
        self.assertEqual(response_for('/api/policy/bad%27filter')[0], 400)

    def test_metrics_reconcile(self):
        self.db.insert(self.doc())
        totals = self.db.metrics()['sources']['sec']
        self.assertEqual(totals['total_ingested'], totals['pending'])

    def test_federal_register_unmapped_subagency(self):
        source = Sources('Test contact@example.com', self.db)
        record = {'document_number':'test-rule','title':'Example rule','publication_date':'2026-12-18',
                  'html_url':'https://www.federalregister.gov/example','type':'Rule','abstract':'a'*100,
                  'agencies':[{'name':'Defense Department','slug':'defense-department'},{'raw_name':'Office of the Secretary'}]}
        response = type('Response', (), {'json': lambda _: {'results':[record]}})()
        with patch.object(source, 'get', return_value=response):
            documents = list(source.federal_register(1))
        self.assertEqual(documents[0]['payload_json']['agencies'], ['Defense Department','Office of the Secretary'])
        self.assertEqual(documents[0]['agency'], 'defense-department')
        source.client.close()


if __name__ == '__main__':
    unittest.main()
