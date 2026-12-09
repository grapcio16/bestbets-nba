"""Standalone prelaunch entrypoint. No live analytics, auth or billing.

Deploy this file only as an independently approved preview; app.py is unchanged.
"""
import streamlit as st


def main():
    st.set_page_config(page_title="HOOPZARO | Prelaunch", page_icon="🏀", layout="centered")
    language = st.radio("Language / Język", ("English", "Polski"), horizontal=True)
    st.title("HOOPZARO")
    if language == "Polski":
        st.subheader("Analityka koszykówki — przedpremiera")
        st.info("Aplikacja jest w przygotowaniu. Analizy, konta i zakupy nie są dostępne w tej wersji.")
        st.write("Pracujemy nad narzędziami do analizy meczów, zawodników i symulacji statystycznych.")
    else:
        st.subheader("Basketball analytics — prelaunch")
        st.info("The application is in preparation. Analytics, accounts and purchases are not available in this preview.")
        st.write("We are developing tools for game analysis, player analysis and statistical simulations.")


if __name__ == "__main__":
    main()
