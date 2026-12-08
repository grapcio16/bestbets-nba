"""Safe bootstrap: no application imports, credentials, data calls or writes."""
import streamlit as st

st.set_page_config(page_title="Hoopzaro Preview")
st.title("Hoopzaro Preview")
st.info("Environment setup in progress. Application is not enabled.")
