"""Transparent one-step forecasts evaluated only on earlier observations."""
from datetime import date, timedelta
from statistics import mean, median


def _errors(values, predictor, start=7):
    return [abs(values[i] - predictor(values[:i])) for i in range(start, len(values))]


def counts(daily):
    if not daily:
        return {'available': False, 'reason': 'Zdroj príznakov ešte nebol preverený alebo neobsahuje záznamy.'}
    by_day = {date.fromisoformat(row['date']): row['count'] for row in daily}
    start, end = min(by_day), max(by_day)
    if len(by_day) != (end-start).days+1:
        return {'available': False, 'reason': 'V denných údajoch chýbajú dni; bez úplného radu nemožno predpoveď spoľahlivo overiť.'}
    values = [by_day[start + timedelta(days=i)] for i in range((end-start).days+1)]
    if len(values) < 15:
        return {'available': False, 'reason': 'Na priebežné overenie treba aspoň 15 dní; dostupných je %d.' % len(values)}
    model = lambda xs: mean(xs[-7:])
    errors = _errors(values, model)
    naive = _errors(values, lambda xs: xs[-1])
    weekly = _errors(values, lambda xs: xs[-7])
    mae, last_mae, week_mae = map(mean, (errors, naive, weekly))
    # Empirical absolute-error interval, not a formal coverage guarantee.
    radius = sorted(errors)[min(len(errors)-1, int(.9*len(errors)))]
    estimate = model(values)
    good = mae < min(last_mae, week_mae)
    return {'available': good, 'reason': None if good else 'Metóda neprekonala oba jednoduché základy; spoľahlivú predpoveď nezobrazujeme.',
            'date': str(end + timedelta(days=1)), 'estimate': round(estimate, 1) if good else None,
            'low': max(0, round(estimate-radius, 1)) if good else None, 'high': round(estimate+radius, 1) if good else None,
            'backtest': {'n': len(errors), 'model_mae': round(mae, 2), 'last_mae': round(last_mae, 2), 'week_mae': round(week_mae, 2)}}


def onset(series, today=None, sunsets=None):
    today = today or date.today().isoformat()
    rows = sorted((r for r in series if r['date'] <= today), key=lambda r: r['date'])
    # Today's sunset is an input; today's onset is never used as training data.
    target = next((r for r in (sunsets if sunsets is not None else rows) if r['date'] == today), None)
    history = [r for r in rows if r['date'] < today]
    if len(history) < 15:
        return {'available': False, 'reason': 'Chýba aspoň 15 minulých dní meraní liniek a západu slnka.'}
    errors, last, sun = [], [], []
    for i in range(7, len(history)):
        train, actual = history[:i], history[i]
        offset = median(r['onset']-r['sunset'] for r in train[-7:])
        errors.append(abs(actual['onset']-(actual['sunset']+offset)))
        last.append(abs(actual['onset']-train[-1]['onset']))
        sun.append(abs(actual['onset']-actual['sunset']))
    mae, last_mae, sun_mae = map(mean, (errors, last, sun))
    good = mae < min(last_mae, sun_mae)
    result = {'available': bool(good and target), 'backtest': {'n':len(errors), 'model_mae':round(mae, 2), 'last_mae':round(last_mae, 2), 'sun_mae':round(sun_mae, 2)}}
    if not good:
        result['reason'] = 'Metóda neprekonala oba jednoduché základy; čas začiatku nezobrazujeme.'
    elif not target:
        result['reason'] = 'Pre dnešný deň nemáme preverený čas západu slnka.'
    else:
        minutes = round(target['sunset'] + median(r['onset']-r['sunset'] for r in history[-7:]))
        radius = sorted(errors)[min(len(errors)-1, int(.9*len(errors)))]
        result.update(minutes=minutes, low=round(minutes-radius), high=round(minutes+radius))
    return result


def prediction(data, today=None):
    result = {'counts': counts(data['daily'])}
    if data['case'] == 'hero_dsl':
        active = {s['id'] for s in data['sources'] if s['enabled'] and s['consulted']}
        result['onset'] = onset(data['sunset_series'], today, data.get('sunsets')) if {'line', 'env'} <= active else {'available': False, 'reason': 'Najprv treba preveriť diagnostiku liniek aj údaje o slnku.'}
    return result
