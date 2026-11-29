"""Briefing texts: template offline, validated PERUN, safe fallbacks. No network."""
import json
import time

import pytest

from web import briefing


def _state(confirmed=True):
    if confirmed:
        return {
            'title': 'Bratislava · Večerné výpadky internetu',
            'action': 'Zapnúť ochranu pred impulzným rušením na dotknutých linkách.',
            'next_source': None,
            'report': {
                'status': 'DIAGNOSED',
                'verdict_name': 'Elektrické impulzné rušenie z nového pouličného osvetlenia',
                'support': [{'text': 'Zhoda 17 z 20 okien; korelácia 0,98.'}],
                'next_action': 'Overené všetkými dostupnými zdrojmi.',
            },
        }
    return {
        'title': 'Bratislava · Večerné výpadky internetu',
        'action': None,
        'next_source': 'Diagnostika liniek DSL',
        'report': {
            'status': 'UNDETERMINED',
            'verdict_name': 'Voda v káblovej spojke',
            'support': [{'text': 'Zhoda v 17 z 20 okien.'}],
            'next_action': 'Pred záverom preverte zostávajúce zdroje.',
        },
    }


@pytest.fixture(autouse=True)
def fake_investigation(monkeypatch):
    monkeypatch.setattr(briefing, 'investigate_situation', lambda *args, **kwargs: _state(True))


def _json(dispatcher, customer):
    return json.dumps({'dispatcher': dispatcher, 'customer_message': customer}, ensure_ascii=False)


def _fake_chat(monkeypatch, output):
    seen = {}

    def chat(messages, **kwargs):
        seen['messages'] = messages
        seen['kwargs'] = kwargs
        if isinstance(output, Exception):
            raise output
        if callable(output):
            return output()
        return output

    monkeypatch.setattr(briefing.llm, 'chat', chat)
    return seen


def test_template_works_offline_and_never_leaks_the_error(monkeypatch):
    _fake_chat(monkeypatch, RuntimeError('secret PERUN_API_KEY=sk-test'))

    result = briefing.briefing('a7', 4)
    assert result['source'] == 'template'
    assert 'sk-test' not in result['dispatcher'] + result['customer_message']
    assert 'PERUN_API_KEY' not in result['dispatcher'] + result['customer_message']
    assert 'potvrdená' in result['dispatcher']
    assert 'príčinu problému' in result['customer_message']
    assert '%' not in result['customer_message']


def test_unconfirmed_cause_is_never_revealed_to_the_customer(monkeypatch):
    monkeypatch.setattr(briefing, 'investigate_situation', lambda *args, **kwargs: _state(False))
    _fake_chat(monkeypatch, RuntimeError('offline'))

    result = briefing.briefing('a7', 1)
    assert result['source'] == 'template'
    assert 'nie je potvrdená' in result['dispatcher']
    customer = result['customer_message']
    assert 'nie je potvrdená' not in customer
    for word in ('voda', 'káblovej', 'spojke', 'impulzné', 'rušenie'):
        assert word not in customer.lower()
    assert not any(ch.isdigit() for ch in customer)
    assert '%' not in customer


def test_valid_perun_answer_is_used_and_prompt_forbids_new_facts(monkeypatch):
    output = _json(
        'V lokalite Bratislava je príčina potvrdená: elektrické impulzné rušenie. '
        'Zhoda 17 z 20 okien podporuje záver. Odporúčaný krok: zapnúť ochranu pred rušením.',
        'Dobrý deň, v lokalite Bratislava sme zistili príčinu problému. '
        'Na náprave pracujeme. Ďakujeme za trpezlivosť.',
    )
    seen = _fake_chat(monkeypatch, output)

    result = briefing.briefing('a7', 4)
    assert result['source'] == 'perun'
    assert result['dispatcher'] == json.loads(output)['dispatcher']
    assert result['customer_message'] == json.loads(output)['customer_message']
    system = seen['messages'][0]['content']
    assert 'Nepridávaj' in system
    assert 'customer_message' in system
    assert seen['kwargs']['retries'] == 0
    assert seen['kwargs']['timeout'] <= 12


def test_valid_perun_unconfirmed_answer_must_say_it_is_unconfirmed(monkeypatch):
    monkeypatch.setattr(briefing, 'investigate_situation', lambda *args, **kwargs: _state(False))
    output = _json(
        'V lokalite Bratislava príčina nie je potvrdená. '
        'Vedúce podozrenie je voda v káblovej spojke; zhoda 17 z 20 okien na potvrdenie nestačí. '
        'Odporúčaný krok: preveriť ďalší zdroj.',
        'Dobrý deň, v lokalite Bratislava preverujeme príčinu problému. '
        'Zatiaľ ju nemáme potvrdenú. Ďakujeme za trpezlivosť.',
    )
    _fake_chat(monkeypatch, output)

    result = briefing.briefing('a7', 1)
    assert result['source'] == 'perun'
    assert 'nie je potvrdená' in result['dispatcher']


@pytest.mark.parametrize('output', [
    'toto nie je JSON',
    _json('V lokalite Bratislava je príčina potvrdená. Zhoda 95 % je istá. Ďakujeme.',
          'Dobrý deň, príčinu sme odstránili.'),
    _json('Príčina nie je potvrdená. Zatiaľ zbierame údaje. Preverte ďalší zdroj.',
          'Dobrý deň, príčina je voda v kábli. Potvrdili sme ju.'),
    _json('Krátke.', 'Krátke.'),
])
def test_bad_output_falls_back_to_template(monkeypatch, output):
    monkeypatch.setattr(briefing, 'investigate_situation', lambda *args, **kwargs: _state(False))
    _fake_chat(monkeypatch, output)

    result = briefing.briefing('a7', 1)
    assert result['source'] == 'template'
    assert 'nie je potvrdená' in result['dispatcher']


def test_timeout_falls_back_to_template(monkeypatch):
    monkeypatch.setattr(briefing, 'investigate_situation', lambda *args, **kwargs: _state(True))
    monkeypatch.setenv('PERUN_BRIEFING_BUDGET', '0.05')
    _fake_chat(monkeypatch, lambda: time.sleep(0.5) or '{}')

    started = time.monotonic()
    result = briefing.briefing('a7', 4)
    elapsed = time.monotonic() - started
    assert elapsed < 0.4
    assert result['source'] == 'template'
