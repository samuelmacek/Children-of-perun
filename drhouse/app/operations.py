"""Session-scoped incident replay and evidence access."""
from dataclasses import replace
import pandas as pd
import streamlit as st
from drhouse.app.model import run

EVENTS = {'hero_dsl': [('tickets', 'time', 'line_id'), ('nms_alarms', 'time', 'dslam')],
          'cell_gps': [('oss_alarms', 'time', 'site')], 'churn_sms': [('churn', 'churn_time', 'customer_id')]}

@st.cache_data
def arrivals(ds):
    frames = []
    for table, time, entity in EVENTS[ds.scenario]:
        frame = ds.tables[table].copy()
        frame = frame.rename(columns={time: 'when', entity: 'entity'})
        frame['table'] = table
        frames.append(frame[['when', 'entity', 'table']])
    return pd.concat(frames, ignore_index=True).sort_values('when').reset_index(drop=True)

@st.cache_resource(show_spinner=False)
def at_time(ds, cutoff, unavailable):
    tables = {}
    for name, frame in ds.tables.items():
        source = ds.source_of(name)
        col = source.time_cols.get(name) if source else None
        if not col:
            col = ds.meta.get('timeline', {}).get(name, {}).get('time')
        tables[name] = frame.loc[pd.to_datetime(frame[col]) <= cutoff].copy() if col and col in frame else frame
    sources = {k: v for k, v in ds.sources.items() if k not in unavailable}
    return run(replace(ds, tables=tables, sources=sources))

def state(scenario):
    key = 'incident::' + scenario
    if key not in st.session_state:
        st.session_state[key] = {'status': 'New', 'round': 0, 'clock': 0, 'playing': False, 'unavailable': [], 'log': [], 'feedback': ''}
    return st.session_state[key]

def log(state, when, actor, action):
    state['log'].append({'Time': str(when), 'Who': actor, 'What': action})
