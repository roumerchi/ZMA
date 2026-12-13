import streamlit as st
import json
import traceback
from pathlib import Path

from core.data_loader import Loader
from utils.settings import DATA_DIR


SEC_DIR = DATA_DIR / "sec"


def get_documents():
    documents = []
    if not SEC_DIR.exists():
        return documents

    for metadata_path in SEC_DIR.glob("**/metadata.json"):
        try:
            with open(metadata_path, "r", encoding="utf-8") as file:
                metadata = json.load(file)
            documents.append(metadata)
        except Exception:
            continue
    return documents


def show_documents():
    st.title("SEC Document Manager")
    st.caption("Download and manage SEC financial filings.")

    st.markdown("---")
    st.subheader("Download SEC Filing")

    accession_number = st.text_input(
        "SEC Accession Number",
        placeholder="0000104169-26-000102",
        help="Enter the accession number of a 10-Q or 10-Q/A filing."
    )

    if st.button("Download Filing", type="primary"):
        if not accession_number.strip():
            st.warning("Enter an SEC Accession Number.")
        else:
            try:
                with st.spinner("Downloading and parsing SEC filing..."):
                    loader = Loader()
                    result = loader.load(accession_number)

                # Save metadata for the document registry.
                output_dir = Path(result["output_dir"])
                metadata_path = output_dir / "metadata.json"

                with open(metadata_path, "w", encoding="utf-8") as file:
                    json.dump(result["metadata"], file, ensure_ascii=False, indent=4)

                st.session_state["selected_filing"] = result
                st.success("SEC filing successfully downloaded.")
            except Exception as exc:
                traceback.print_exc()
                st.error("Download failed. Full traceback:")
                st.code(traceback.format_exc(), language="python")

    st.markdown("---")
    result = st.session_state.get("selected_filing")
    if result:
        metadata = result["metadata"]
        st.subheader("Downloaded Filing")

        col1, col2, col3 = st.columns(3)

        col1.metric("Company", metadata.get("company") or "Unknown")
        col2.metric("Form", metadata.get("form_type") or "Unknown")
        col3.metric("Sections", metadata.get("section_count", len(result["sections"])))

        left, right = st.columns(2)
        with left:
            st.write("**CIK:**", metadata.get("cik"))
            st.write("**Ticker:**", metadata.get("ticker"))
            st.write("**Accession Number:**", metadata.get("accession_number"))
        with right:
            st.write("**Filing Date:**", metadata.get("filing_date"))
            st.write("**Period End:**", metadata.get("period_end"))

        st.write("**Storage:**", result["output_dir"])
        st.subheader("Extracted Sections")

        for section in result["sections"]:
            with st.expander(f"{section['item']} — {section['description']}"):
                st.write("**File:**", section["filename"])
                st.write("**Characters:**", section["character_count"])
                st.write("**Words:**", section["word_count"])

                section_path = Path(section["path"])
                if section_path.exists():
                    with st.expander("Preview Markdown"):
                        st.markdown(section_path.read_text(encoding="utf-8")[:5000])
        if metadata.get("warnings"):
            with st.expander("Extraction warnings"):
                for warning in metadata["warnings"]:
                    st.warning(f"{warning['section']}: {warning['error']}")

    st.markdown("---")
    st.subheader("Document Library")

    documents = get_documents()
    if not documents:
        st.info("No SEC filings downloaded yet.")
        return

    st.dataframe(
        [
            {
                "Company": doc.get("company"),
                "Ticker": doc.get("ticker"),
                "CIK": doc.get("cik"),
                "Form": doc.get("form_type"),
                "Filing Date": doc.get("filing_date"),
                "Period End": doc.get("period_end"),
                "Accession Number": doc.get("accession_number"),
            }
            for doc in documents
        ],
        width="stretch",
        hide_index=True
    )
