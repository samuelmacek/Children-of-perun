from copy import deepcopy
from web.api import SITUATIONS, investigate_situation, _situation_dataset, inventory_spec
from web.history import LABEL, incidents, history_view


def test_history_determinism_inventory_and_redaction():
    for identifier, (_, _, case, scenario, seed, _, _) in SITUATIONS.items():
        items = incidents(identifier)
        assert items == incidents(identifier)
        assert 5 <= len(items) <= 8
        ds = _situation_dataset(case, scenario, seed)
        inventory = ds.tables[inventory_spec(ds.case)['table']].fillna('').astype(str)
        assert all(item['element'] in set(inventory[item['element_type']]) for item in items)
        state = investigate_situation(identifier, 0)
        before = deepcopy(state)
        result = history_view(identifier, state)
        assert state == before
        assert result['label'] == LABEL
        if state['step'] < state['max_step']:
            assert all(not {'cause', 'cause_id', 'action', 'resolution'} & item.keys() for item in result['cases'])
        assert investigate_situation(identifier, 0) == before


def test_finished_history_reveals_causes():
    state = investigate_situation('a7', 999)
    result = history_view('a7', state)
    assert result['completed']
    assert all(item['cause'] and item['action'] for item in result['cases'])
    assert result['notice'] == 'Podobnosť s minulosťou nie je dôkaz príčiny.'


def test_history_api_and_download():
    import io
    import json
    from web.server import Handler

    def request(path):
        handler = Handler.__new__(Handler)
        handler.path = path
        handler.wfile = io.BytesIO()
        handler.send_response = lambda code: None
        handler.send_header = lambda *args: None
        handler.end_headers = lambda: None
        handler.do_GET()
        return handler.wfile.getvalue().decode('utf-8')

    payload = json.loads(request('/api/place-history?situation=a7&step=0'))
    assert all('cause' not in case and 'action' not in case for case in payload['cases'])
    report = request('/api/analytics-report?situation=a7&step=0')
    assert LABEL in report
    assert 'príčina sa zobrazí po vyšetrení' in report
