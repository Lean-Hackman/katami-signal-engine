"""Evidence-first Form 4 connections. Calendar windows; never inferred coordination."""
import hashlib
import json
from collections import defaultdict
from datetime import date, timedelta, datetime, timezone
from decimal import Decimal, InvalidOperation
from .ingest import parse_form4

VERSION = 1


def candidates(documents, as_of=None):
    as_of = as_of or datetime.now(timezone.utc).date()
    groups = defaultdict(list)
    coverage = defaultdict(list)
    seen = set()
    amended_issuers = {str(d['payload_json'].get('issuer_cik', '')).lstrip('0') for d in documents if d['payload_json'].get('form_type') == '4/A'}
    for doc in documents:
        p = doc['payload_json']
        issuer = str(p.get('issuer_cik', '')).lstrip('0')
        if not issuer or issuer in amended_issuers: continue
        coverage[issuer].append(doc['published_at'][:10])
        # Reparse retained XML to recover stable owner identifiers for old records.
        if 'owner_details' not in p:
            try: p = parse_form4(doc['source_text'], doc['external_id'], doc['source_url'], doc['published_at'])['payload_json']
            except Exception: continue
        owners = p.get('owner_details', [])
        if p.get('form_type') != '4' or p.get('scheduled_plan') or len(owners) != 1: continue
        owner = owners[0]
        owner_id = str(owner.get('cik', '')).lstrip('0')
        if not owner_id: continue
        for t in p.get('transactions', []):
            if t.get('code') != 'P' or t.get('acquired_disposed') != 'A' or t.get('ownership') != 'D': continue
            try:
                when = date.fromisoformat(t['date'])
                shares, price = Decimal(str(t['shares'])), Decimal(str(t['price']))
                if not shares.is_finite() or not price.is_finite() or shares <= 0 or price <= 0: continue
            except (ValueError, KeyError, InvalidOperation): continue
            if not as_of-timedelta(days=29) <= when <= as_of: continue
            fingerprint = (issuer, owner_id, str(when), t.get('security', '').lower(), shares, price)
            if fingerprint in seen: continue
            seen.add(fingerprint)
            groups[issuer].append(dict(document=doc, owner_id=owner_id, owner=owner['name'], date=str(when), value=float(shares*price)))
    result = []
    for issuer, trades in groups.items():
        latest = max(t['date'] for t in trades)
        end = date.fromisoformat(latest)
        cluster = [t for t in trades if date.fromisoformat(t['date']) >= end-timedelta(days=6)]
        patterns = []
        if len({t['owner_id'] for t in cluster}) >= 2: patterns.append(('cluster_buying', cluster, 7))
        by_owner = defaultdict(list)
        for t in trades: by_owner[t['owner_id']].append(t)
        for owner_trades in by_owner.values():
            if len({t['date'] for t in owner_trades}) >= 2: patterns.append(('repeated_buying', owner_trades, 30))
        for kind, selected, window in patterns:
            docs = {t['document']['external_id']: t['document'] for t in selected}
            if len(docs) < 2: continue
            # Keep the evidence packet bounded; never silently truncate a candidate.
            if len(docs) > 8: continue
            evidence = [dict(external_id=d['external_id'], filed_at=d['published_at'], source_url=d['source_url']) for d in sorted(docs.values(), key=lambda d:d['external_id'])]
            facts = dict(kind=kind, issuer_cik=issuer, ticker=selected[0]['document']['ticker'],
                         company=selected[0]['document']['payload_json'].get('company'),
                         start=min(t['date'] for t in selected), end=max(t['date'] for t in selected), calendar_days=window,
                         distinct_buyers=len({t['owner_id'] for t in selected}), purchase_dates=len({t['date'] for t in selected}),
                         total_value=round(sum(t['value'] for t in selected), 2),
                         owners=sorted({t['owner'] for t in selected}), evidence=evidence,
                         observed_filing_from=min(coverage[issuer]), observed_filing_through=max(coverage[issuer]),
                         limitations='Stored filings only; direct, non-derivative P/A purchases with one reporting owner. Issuers with stored amendments in the scan, indirect holdings, and disclosed plans excluded. Matching transaction rows deduplicated conservatively. Timing does not establish coordination or predict returns.')
            key = hashlib.sha256(json.dumps([VERSION, kind, issuer, facts['owners'], facts['start'], facts['end'], evidence, facts['total_value']], sort_keys=True).encode()).hexdigest()
            result.append(dict(key=key, facts=facts, documents=list(docs.values())))
    return sorted(result, key=lambda c:c['facts']['end'], reverse=True)


def refresh(db):
    # Indexed filing-date query bounds work; transaction-date windows are checked separately.
    cutoff = str(date.today()-timedelta(days=90))
    rows = db.execute("SELECT * FROM documents WHERE source_type='sec' AND (purchase_value>0 OR document_type='4/A') AND published_at>=%s ORDER BY published_at DESC,id DESC LIMIT 10001", (cutoff,)).fetchall()
    if len(rows)>10000: raise RuntimeError('Connection scan exceeds limit; partition scan before proceeding')
    found = candidates([db.decode(r) for r in rows])
    db.execute('UPDATE filing_connections SET active=0')
    for c in found:
        db.execute("INSERT INTO filing_connections(connection_key,ticker,facts_json,status,active) VALUES (%s,%s,%s,'pending',1) ON CONFLICT(connection_key) DO UPDATE SET active=1", (c['key'], c['facts']['ticker'], json.dumps(c['facts'])))
    db.conn.commit()
    return found


def enrich_candidates(db, allowance):
    from .enrich import enrich, CodexInvocationError
    found = refresh(db)
    attempted = 0
    for c in found:
        if attempted >= allowance: break
        row = db.execute('SELECT status FROM filing_connections WHERE connection_key=%s', (c['key'],)).fetchone()
        if row['status'] != 'pending': continue
        # Every quote must belong to an individual original source, not packet separators.
        budget = max(1, (15000 // len(c['documents'])) - 120)
        sources = {d['external_id']:d['source_text'][:budget] for d in sorted(c['documents'], key=lambda d:d['external_id'])}
        text = '\n\n'.join('FILING '+key+'\n'+value for key,value in sources.items())
        db.execute('INSERT INTO enrichment_attempts(document_id) VALUES (%s)', (c['documents'][0]['id'],))
        db.execute("UPDATE filing_connections SET status='failed' WHERE connection_key=%s", (c['key'],))
        db.conn.commit()
        attempted += 1
        try:
            analysis = enrich(dict(title='Cross-filing research: '+json.dumps(c['facts']), source_text=text,
                                  research_instruction='Explain this computed cross-filing pattern. Counts, dates and values are fixed facts. Separate interpretation from observed facts; do not infer coordinated decisions, motives or investment returns.'))
            cited = next((key for key, source in sources.items() if analysis['exact_quote'] in source), None)
            if not cited: raise ValueError('Unattributed quote')
            analysis['quote_filing'] = cited
            db.execute("UPDATE filing_connections SET status='enriched',analysis_json=%s WHERE connection_key=%s", (json.dumps(analysis),c['key']))
            print('Connection enriched: '+c['facts']['kind']+' / '+str(c['facts']['ticker']), flush=True)
        except Exception as exc:
            reason = exc.reason if isinstance(exc, CodexInvocationError) else type(exc).__name__
            db.conn.commit()
            print('Connection enrichment failed: '+reason, flush=True)
            # Stop the whole invocation on failure, preserving shared quota accounting.
            raise CodexInvocationError(reason) from exc
        db.conn.commit()
    return attempted
