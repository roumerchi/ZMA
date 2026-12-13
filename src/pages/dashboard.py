import json

import streamlit as st
from utils.settings import DATA_DIR


def show_dashboard():
    st.title("Financial Report Dashboard")
    st.caption("Overview of SEC filings and processing")

    sec_dir = DATA_DIR / "sec"

    documents = []
    if sec_dir.exists():
        for metadata_path in sec_dir.glob("**/metadata.json"):
            try:
                with open(metadata_path, "r", encoding="utf-8") as file:
                    documents.append(json.load(file))
            except Exception:
                continue

    total_documents = len(documents)

    companies = len({
        doc.get("cik")
        for doc in documents
        if doc.get("cik")
    })

    total_sections = sum(
        doc.get("section_count", 0)
        for doc in documents
    )

    st.markdown("---")

    col1, col2, col3, col4 = st.columns(4)

    col1.metric("SEC Filings", total_documents)
    col2.metric("Companies", companies)
    col3.metric("Extracted Sections", total_sections)
    col4.metric("Risk Analysis", "Not connected")

    st.markdown("---")

    st.subheader("Recent SEC Filings")

    if not documents:
        st.info("No SEC filings have been downloaded yet.")
        return

    documents.sort(key=lambda doc: doc.get("filing_date") or "", reverse=True)

    st.dataframe(
        [
            {
                "Company": doc.get("company"),
                "Ticker": doc.get("ticker"),
                "Form": doc.get("form_type"),
                "Filing Date": doc.get("filing_date"),
                "Period End": doc.get("period_end"),
                "Sections": doc.get("section_count", 0),
            }
            for doc in documents
        ],
        width="stretch",
        hide_index=True
    )
