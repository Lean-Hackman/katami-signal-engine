import re
import time
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from urllib.parse import urlparse

import httpx


class Sources:
    def __init__(self, identity, db):
        self.db = db
        self.client = httpx.Client(headers={'User-Agent': identity, 'Accept-Encoding': 'gzip, deflate'}, timeout=30, follow_redirects=False)

    def get(self, url, params=None):
        parsed = urlparse(url)
        if parsed.scheme != 'https' or parsed.hostname not in ('www.sec.gov', 'data.sec.gov', 'www.federalregister.gov'):
            raise ValueError('Unexpected source host')
        for attempt in range(3):
            time.sleep(0.25)
            response = self.client.get(url, params=params)
            if response.status_code in (429, 500, 502, 503, 504) and attempt < 2:
                time.sleep(2 ** (attempt + 1))
                continue
            response.raise_for_status()
            if len(response.content) > 8_000_000:
                raise ValueError('Source exceeds size limit')
            return response

    def federal_register(self, max_records=100, start_date=None, end_date=None, require_complete=False):
        page_size = min(100, max_records)
        url = 'https://www.federalregister.gov/api/v1/documents.json'
        params = {
                'per_page': page_size, 'page': 1, 'order': 'newest',
                'conditions[publication_date][gte]': str(start_date or date.today() - timedelta(days=7)),
        }
        params['page'] = 1
        if end_date: params['conditions[publication_date][lte]'] = str(end_date)
        for _ in range(100):
            data = self.get(url, params=params).json()
            for item_index, item in enumerate(data['results']):
                agencies = item.get('agencies') or []
                text = item.get('abstract') or ''
                yield dict(source_type='federal_register', external_id=item['document_number'], title=item['title'], ticker=None,
                           agency=next((a.get('slug') for a in agencies if a.get('slug')), 'other'), published_at=item['publication_date'],
                           source_url=item['html_url'], source_text=text,
                           payload_json={'document_type': item['type'], 'agencies': [a.get('name') or a.get('raw_name') or 'Unmapped agency' for a in agencies], 'agency_slugs': [a.get('slug') for a in agencies if a.get('slug')], 'abstract': text,
                                         'effective_on': item.get('effective_on'), 'comments_close_on': item.get('comments_close_on')})
                max_records -= 1
                if max_records <= 0:
                    if require_complete and (item_index+1<len(data['results']) or data.get('next_page_url')):
                        raise ValueError('Daily policy cap reached; retain checkpoint for review')
                    return
            url = data.get('next_page_url')
            params = None
            if not url:
                return
        if require_complete:
            raise ValueError('Daily policy pagination cap reached; retain checkpoint for review')

    def sec_day(self, day):
        quarter = (day.month-1)//3+1
        url = f'https://www.sec.gov/Archives/edgar/daily-index/{day.year}/QTR{quarter}/master.{day:%Y%m%d}.idx'
        try:
            index = self.get(url).text
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 404:
                return
            raise
        for line in index.splitlines():
            fields = line.split('|')
            if len(fields)!=5 or fields[2] not in ('4','4/A'):
                continue
            filename = fields[4]
            accession_match = re.search(r'\d{10}-\d{2}-\d{6}',filename)
            if not accession_match or self.db.exists('sec',accession_match.group()):
                continue
            original = 'https://www.sec.gov/Archives/'+filename
            submission = self.get(original).text
            documents = re.findall(r'<XML>\s*(.*?)\s*</XML>',submission,re.S|re.I)
            xml = next((x for x in documents if '<ownershipDocument' in x), None)
            if xml:
                yield parse_form4(xml,accession_match.group(),original,str(day))
            else:
                raise ValueError('Ownership XML missing from daily-index submission')

    def sec(self, max_records=100):
        # Paginate the current ownership feed; persist every accession before enrichment.
        emitted = 0
        start, previous_page = 0, None
        while start < 1000:
            feed = ET.fromstring(self.get('https://www.sec.gov/cgi-bin/browse-edgar', params={
                'action': 'getcurrent', 'type': '4', 'owner': 'only', 'count': '100', 'start': start, 'output': 'atom',
            }).text)
            ns = {'a': 'http://www.w3.org/2005/Atom'}
            entries = feed.findall('a:entry', ns)
            page_ids = tuple(entry.findtext('a:id', '', ns) for entry in entries)
            if not entries or page_ids == previous_page:
                return
            previous_page = page_ids
            for entry in entries:
                title = entry.findtext('a:title', '', ns)
                if not title.startswith(('4 - ', '4/A - ')):
                    continue
                accession_match = re.search(r'\d{10}-\d{2}-\d{6}', entry.findtext('a:id', '', ns))
                if not accession_match:
                    continue
                accession = accession_match.group()
                if self.db.exists('sec', accession):
                    continue
                href = entry.find('a:link', ns).get('href')
                base = href.rsplit('/', 1)[0]
                files = self.get(base + '/index.json').json()['directory']['item']
                candidates = [f['name'] for f in files if f['name'].endswith('.xml') and not f['name'].startswith(('FilingSummary', 'R'))]
                for name in candidates[:5]:
                    xml = self.get(base + '/' + name).text
                    if '<ownershipDocument' in xml:
                        yield parse_form4(xml, accession, href, entry.findtext('a:updated', '', ns))
                        emitted += 1
                        if emitted >= max_records:
                            return
                        break
            start += len(entries)


def number(text):
    try:
        value = Decimal(text or '0')
        return float(value) if value.is_finite() and value >= 0 else 0.0
    except InvalidOperation:
        return 0.0


def parse_form4(xml, accession, url, published):
    root = ET.fromstring(xml)
    # Strip namespaces while retaining all original XML as source evidence.
    for node in root.iter():
        node.tag = node.tag.split('}')[-1]
    ticker = root.findtext('issuer/issuerTradingSymbol', '').upper().strip()
    company = root.findtext('issuer/issuerName', '')
    owners = [o.findtext('reportingOwnerId/rptOwnerName', '') for o in root.findall('reportingOwner')]
    transactions = []
    for node in root.findall('nonDerivativeTable/nonDerivativeTransaction'):
        shares = number(node.findtext('transactionAmounts/transactionShares/value'))
        price = number(node.findtext('transactionAmounts/transactionPricePerShare/value'))
        transactions.append({'code': node.findtext('transactionCoding/transactionCode', ''), 'shares': shares, 'price': price,
                             'value': round(shares * price, 2), 'date': node.findtext('transactionDate/value', ''),
                             'acquired_disposed': node.findtext('transactionAmounts/transactionAcquiredDisposedCode/value', ''),
                             'security': node.findtext('securityTitle/value', ''), 'ownership': node.findtext('ownershipNature/directOrIndirectOwnership/value', '')})
    checkbox = root.findtext('aff10b5One', '').strip().lower() in ('1', 'true')
    footnotes = ' '.join(''.join(n.itertext()) for n in root.findall('footnotes/footnote'))
    scheduled = checkbox or bool(re.search(r'10b5[\s–—-]*1', footnotes, re.I))
    return dict(source_type='sec', external_id=accession, title=f'{company} · Insider transactions', ticker=ticker or None, agency=None,
                published_at=published, source_url=url, source_text=xml,
                payload_json={'company': company, 'issuer_cik': root.findtext('issuer/issuerCik', ''), 'owners': owners,
                              'owner_details': [{'cik': o.findtext('reportingOwnerId/rptOwnerCik', ''), 'name': o.findtext('reportingOwnerId/rptOwnerName', '')} for o in root.findall('reportingOwner')],
                              'transactions': transactions, 'scheduled_plan': scheduled, 'footnotes': footnotes,
                              'form_type': root.findtext('documentType', '4')})
