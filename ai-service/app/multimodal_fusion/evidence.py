"""Evidence-level aggregation, not learned fusion or clinical diagnosis."""
def aggregate(context):
    measurements, imaging = [], []
    for item in context.get('analyses', []):
        data = item.get('result_data') or {}
        for finding in data.get('findings', []) if isinstance(data, dict) else []:
            measurements.append({**finding, 'source_id':item['id']})
        if isinstance(data,dict) and data.get('predicted_class'):
            imaging.append({'label':data['predicted_class'], 'confidence':data.get('confidence'), 'source_id':item['id'], 'experimental':True})
    return {'method':'evidence_level_aggregation', 'measurements':measurements, 'imaging':imaging,
            'notice':'Different measurements may be from different dates. No diagnosis, reference range or learned cross-modal conclusion is inferred.'}
