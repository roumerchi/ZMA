import streamlit as st

from edgar import set_identity
from utils.settings import SEC_IDENTITY

set_identity(SEC_IDENTITY)

st.set_page_config(
    page_title="FinSight AI",
    layout="wide",
    initial_sidebar_state="expanded"
)

st.sidebar.title("📊 FinSight AI")
st.sidebar.caption("Financial Risk Intelligence")

st.sidebar.markdown("---")
st.sidebar.markdown("### Navigation")

page = st.sidebar.radio(
    "Go to",
    ["Documents", "Risk Analysis", "Dashboard"],
    label_visibility="collapsed"
)

st.sidebar.markdown("---")
st.sidebar.caption("Local AI • Qwen")

if page == "Dashboard":
    from pages.dashboard import show_dashboard
    show_dashboard()
elif page == "Risk Analysis":
    from pages.risk_analysis import show_risk_analysis
    show_risk_analysis()
elif page == "Documents":
    from pages.documents import show_documents
    show_documents()
