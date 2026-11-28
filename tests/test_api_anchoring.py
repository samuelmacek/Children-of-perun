import json
from io import BytesIO
from unittest.mock import Mock

import pytest

from drhouse.core import abduction
from web import api, sk
from web.server import Handler


@pytest.fixture(autouse=True)
def clear_abduction_cache():
    api.abduce_situation.cache_clear()
    yield
    api.abduce_situation.cache_clear()


def test_anchoring_tracks_the_current_step():
    assert api.investigate_situation('a7', -1)['report']['anchoring'] is None
    current = api.investigate_situation('a7', 0)['report']['anchoring']
    assert current['anchor_risk'] == 'LOW'
    assert current['why_changed'] == []

    result = api.investigate_situation('a7', 999)
    anchoring = json.loads(json.dumps(result, allow_nan=False))['report']['anchoring']
    assert anchoring['anchor_risk'] in {'HIGH', 'MEDIUM'}
    assert anchoring['headline']['first_impression'].startswith('Prvý dojem: ')
    assert anchoring['headline']['final_verdict'].startswith(f"Záver: {sk.NAMES['rein_led']} (")
    assert 'vyvrátil' in anchoring['headline']['why']
    for finding in anchoring['why_changed']:
        assert finding['question'] == sk.QUESTIONS[finding['obs']]
        assert finding['evidence'].startswith(finding['question'])
    for row in anchoring['ledger']:
        assert row['name'] == sk.NAMES[row['id']]
        assert all(question in sk.QUESTIONS.values() for question in row['support'] + row['against'])

    control = api.investigate_situation('b4', 999)['report']['anchoring']
    assert control['anchor_risk'] == 'LOW'
    assert control['headline']['bias_warning'] == ''


def test_anchoring_is_null_without_measurements():
    sources = api.investigate_situation('a7')['sources']
    result = api.investigate_situation('a7', 999, [source['id'] for source in sources])
    assert result['report']['anchoring'] is None


def test_anchoring_serializes_nonfinite_numbers_as_null(monkeypatch):
    core_report = api.anchoring_report

    def with_nonfinite_values(eng, inv):
        report = core_report(eng, inv)
        report['ads'] = float('nan')
        report['ledger'][0]['evidence_multiplier'] = float('inf')
        return report

    monkeypatch.setattr(api, 'anchoring_report', with_nonfinite_values)
    # bypass the result cache so the patched report is really computed
    monkeypatch.setattr(api, '_investigate_cached', api._investigate_cached.__wrapped__)
    result = api.investigate_situation('a7', 999)
    anchoring = json.loads(json.dumps(result, allow_nan=False))['report']['anchoring']
    assert anchoring['ads'] is None
    assert anchoring['ledger'][0]['evidence_multiplier'] is None


def test_abduction_adopts_and_translates_a_proposal(monkeypatch):
    chat = Mock(return_value=json.dumps([{
        'id': 'led_noise',
        'name': 'Impulzné rušenie z LED osvetlenia',
        'mechanism': 'LED drivers at dusk inject noise.',
        'chain': ['LED lights', 'noise', 'CRC errors'],
        'action': 'INP',
        'expects': {'line_errors': 0.95, 'onset_sunset': 0.9, 'conc_street': 0.88,
                    'works_electrical': 0.75, 'util_high': 0.15},
    }]))
    monkeypatch.setattr(abduction, 'chat', chat)
    result = api.abduce_situation('a7', 'rein_led')
    assert result['triggered'] and result['adopted'] == 'llm_led_noise'
    assert result['before']['verdict_name'] in sk.NAMES.values()
    assert result['after']['status'] == 'DIAGNOSED'
    assert result['after']['verdict_name'] == result['proposals'][0]['name']
    findings = result['proposals'][0]['confirmed_by']
    assert any(item['question'] == sk.QUESTIONS['line_errors'] and 'Áno.' in item['evidence']
               for item in findings)
    assert result['proposals'][0]['refuted_by'] == []
    assert result['llm_error'] is None

    handler = Handler.__new__(Handler)
    handler.path = '/api/abduce?situation=a7&remove=rein_led'
    handler.send_response = Mock()
    handler.send_header = Mock()
    handler.end_headers = Mock()
    handler.wfile = BytesIO()
    handler.do_GET()
    handler.send_response.assert_called_once_with(200)
    assert json.loads(handler.wfile.getvalue()) == result
    chat.assert_called_once()


def test_abduction_unknown_remove_returns_bad_request():
    with pytest.raises(ValueError, match='Unknown hypothesis'):
        api.abduce_situation('a7', 'invalid')

    handler = Handler.__new__(Handler)
    handler.path = '/api/abduce?situation=a7&remove=invalid'
    handler.send_error = Mock()
    handler.do_GET()
    handler.send_error.assert_called_once_with(400, 'Invalid request')


def test_abduction_handles_an_unavailable_llm_for_the_unknown_preset(monkeypatch):
    chat = Mock(side_effect=RuntimeError('offline'))
    monkeypatch.setattr(abduction, 'chat', chat)
    result = api.abduce_situation('j5')
    assert result['triggered']
    assert result['adopted'] is None
    assert result['proposals'] == []
    assert result['llm_error'] == 'offline'

    control = api.abduce_situation('b4')
    assert not control['triggered']
    assert control['after'] == control['before']
    assert control['llm_error'] is None
    chat.assert_called_once()
