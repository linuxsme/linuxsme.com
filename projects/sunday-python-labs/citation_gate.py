def validate_answer(answer, allowed_ids):
    if type(answer) is not dict or set(answer) != {'answer', 'citations'}:
        raise ValueError('unexpected answer fields')
    text, citations = answer['answer'], answer['citations']
    if type(text) is not str or not 1 <= len(text) <= 2000:
        raise ValueError('invalid answer length')
    if type(citations) is not list or not 1 <= len(citations) <= 3:
        raise ValueError('one to three citations required')
    if any(type(item) is not str for item in citations):
        raise ValueError('citation IDs must be strings')
    if len(set(citations)) != len(citations):
        raise ValueError('duplicate citation IDs')
    if not set(citations) <= set(allowed_ids):
        raise ValueError('unknown or unauthorized citation ID')
    return {'answer':text, 'citations':citations.copy(),
            'review_required':True}

if __name__ == '__main__':
    print(validate_answer({'answer':'Check the approved service logs.',
                           'citations':['runbook-1']}, {'runbook-1'}))
