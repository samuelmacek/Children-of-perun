"""Incident operations workspace."""
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
import streamlit as st
from drhouse.app import views
st.set_page_config(page_title='Dr. House', layout='wide')
st.markdown(views.STYLE, unsafe_allow_html=True)
# Keep presenter controls and replay positions when their widgets are off-page.
for key in list(st.session_state):
    if key == 'presenter' or key.startswith(('clock_widget_', 'speed_')):
        st.session_state[key] = st.session_state[key]
logo = Path(__file__).parent / 'assets' / 'logo.png'
if logo.exists():
    st.logo(str(logo), size='large')
st.navigation([st.Page('pages/cases.py', title='Incident queue', default=True),
               st.Page('pages/investigation.py', title='Incident'),
               st.Page('pages/proof.py', title='Proof and limits')], position='top').run()
