from datetime import datetime

def growth(first, second):
    if first['filesystem'] != second['filesystem']:
        raise ValueError('filesystem identity changed')
    a = datetime.fromisoformat(first['time'])
    b = datetime.fromisoformat(second['time'])
    if a.utcoffset() is None or b.utcoffset() is None:
        raise ValueError('timestamps require timezone offsets')
    seconds = (b-a).total_seconds()
    if seconds <= 0:
        raise ValueError('second observation must be later')
    for row in (first, second):
        if type(row['used']) is not int or type(row['capacity']) is not int:
            raise ValueError('byte values must be integers')
        if not 0 <= row['used'] <= row['capacity']:
            raise ValueError('invalid byte values')
    if first['capacity'] != second['capacity']:
        raise ValueError('capacity changed; start a new comparison')
    rate = (second['used']-first['used']) / seconds
    headroom = second['capacity']-second['used']
    return {'bytes_per_second': rate, 'headroom_bytes': headroom,
            'linear_days_to_full': headroom/rate/86400 if rate>0 else None,
            'warning': 'two-sample illustration, not a forecast'}

if __name__ == '__main__':
    a={'filesystem':'lab-fs','time':'2026-12-01T00:00:00+00:00','used':100,'capacity':1000}
    b={**a,'time':'2026-12-02T00:00:00+00:00','used':200}
    print(growth(a,b))
