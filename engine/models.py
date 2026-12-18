from pydantic import BaseModel, ConfigDict, Field


class Enrichment(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    materiality_score: int = Field(ge=0, le=100)
    summary: str = Field(min_length=20, max_length=800)
    exact_quote: str = Field(min_length=15, max_length=700)
    risk_flags: list[str] = Field(max_length=8)


def validate_enrichment(data, source_text):
    result = Enrichment.model_validate(data)
    if result.exact_quote not in source_text:
        raise ValueError('Quote does not occur verbatim in supplied source text')
    return result.model_dump()


def gate(document):
    payload = document['payload_json']
    if document['source_type'] == 'federal_register':
        if payload.get('document_type') not in ('Rule', 'Proposed Rule'):
            return 'Routine notice or other document type'
        if len(document['source_text']) < 80:
            return 'Insufficient source abstract'
        return None
    purchases = [t for t in payload.get('transactions', []) if t['code'] == 'P' and t['acquired_disposed'] == 'A']
    if not purchases:
        return 'No non-derivative purchase reported'
    if sum(t['value'] for t in purchases) < 100_000:
        return 'Purchases below $100,000 enrichment threshold'
    if payload.get('scheduled_plan'):
        return 'Reported 10b5-1 plan; retained without enrichment'
    return None
