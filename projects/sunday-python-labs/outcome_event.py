import math, uuid

def event(request_id, model_label, status, duration_ms):
    if str(uuid.UUID(request_id)) != request_id:
        raise ValueError('canonical application-generated UUID required')
    if model_label not in {'local-demo', 'approved-deployment'}:
        raise ValueError('unapproved model label')
    if status not in {'responded', 'rejected', 'timeout', 'provider-error'}:
        raise ValueError('unapproved outcome')
    if type(duration_ms) not in (int, float) or not math.isfinite(duration_ms) or duration_ms < 0:
        raise ValueError('invalid duration')
    return {'request_id':request_id,'model_label':model_label,
            'status':status,'duration_ms':round(duration_ms,2)}

if __name__ == '__main__':
    print(event(str(uuid.uuid4()), 'local-demo', 'responded', 12.5))
