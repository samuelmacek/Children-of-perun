"""Dr. House incident investigation. Run with streamlit run drhouse/app/streamlit_app.py."""
from __future__ import annotations
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
import streamlit as st
from drhouse.app import views

st.set_page_config(page_title="Dr. House", layout="wide")
st.markdown(views.STYLE, unsafe_allow_html=True)
logo = Path(__file__).parent / "assets" / "logo.png"
if logo.exists():
    st.logo(str(logo), size="large")

# Preserve case controls when their page is not being rendered.
for key in list(st.session_state):
    if key in {"data_mode", "scenario", "noise", "seed", "presenter", "variant", "show_truth"} or key.startswith(("real_case_", "round::", "playing::", "sources::")):
        st.session_state[key] = st.session_state[key]

pages = [st.Page("pages/cases.py", title="Cases", default=True),
         st.Page("pages/investigation.py", title="Investigation"),
         st.Page("pages/evidence.py", title="Evidence"),
         st.Page("pages/what_if.py", title="What-if"),
         st.Page("pages/proof.py", title="Proof")]
st.navigation(pages, position="top").run()
