import json
from pathlib import Path

import streamlit as st

from core.chunking import Chunker
from core.embedding import Embedder
from core.risk_classifier import RiskClassifier
from core.risk_aggregator import RiskAggregator
from core.risk_scorer import RiskScorer

from utils.settings import DATA_DIR


def show_risk_analysis():
    st.title("Risk Analysis")
    st.caption("SEC filing processing and risk intelligence")

    result = st.session_state.get("selected_filing")
    if not result:
        sec_dir = DATA_DIR / "sec"
        metadata_files = sorted(
            sec_dir.glob("*/*/metadata.json"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )

        if metadata_files:
            metadata_path = metadata_files[0]

            with metadata_path.open("r", encoding="utf-8") as file:
                metadata = json.load(file)

            sections_dir = metadata_path.parent / "sections"

            sections = [
                {"name": path.stem, "path": str(path)}
                for path in sorted(sections_dir.glob("*.md"))
            ] if sections_dir.exists() else []

            result = {
                "metadata": metadata,
                "sections": sections,
                "sections_dir": str(sections_dir),
                "output_dir": str(metadata_path.parent),
            }

            st.session_state["selected_filing"] = result

    if not result:
        st.error(f"No SEC filings found in: {DATA_DIR / 'sec'}")
        return

    metadata = result.get("metadata", {})

    company = metadata.get("company") or metadata.get("company_name") or metadata.get("name") or "Unknown"

    form_type = metadata.get("form_type") or metadata.get("form") or "Unknown"

    accession_number = metadata.get("accession_number") or metadata.get("accession_no") or metadata.get("accession") or "Unknown"

    filing_date = metadata.get("filing_date") or "Unknown"
    period_end = metadata.get("period_end") or "Unknown"
    cik = metadata.get("cik") or "Unknown"
    ticker = metadata.get("ticker") or "Unknown"

    st.subheader("Selected Filing")

    col1, col2, col3 = st.columns(3)

    col1.metric("Company", company)
    col2.metric("Form", form_type)
    col3.metric("Sections", len(result.get("sections", [])))

    col1, col2, col3 = st.columns(3)

    col1.metric("Ticker", ticker)
    col2.metric("CIK", cik)
    col3.metric("Filing Date", filing_date)

    st.write("**Accession Number:**", accession_number)
    st.write("**Period End:**", period_end)

    with st.expander("Full filing metadata"):
        st.json(metadata)

    st.markdown("---")
    st.subheader("Document Processing")

    sections_dir = Path(result["sections_dir"])
    chunks_dir = sections_dir / "chunks"

    chunk_result = st.session_state.get("chunk_result")
    if chunk_result:
        saved_chunks_dir = Path(chunk_result["chunks_dir"]).resolve()

        if saved_chunks_dir != chunks_dir.resolve():
            for key in (
                "chunk_result", "classification_result", "aggregation_result", "assessment_result", "embedding_result",
            ):
                st.session_state.pop(key, None)
            chunk_result = None

    # Restore chunking result after refresh
    if not chunk_result and (chunks_dir / "metadata.json").exists():
        with (chunks_dir / "metadata.json").open("r", encoding="utf-8") as file:
            chunk_metadata = json.load(file)

        chunk_result = {
            "chunks_dir": str(chunks_dir),
            "metadata_path": str(chunks_dir / "metadata.json"),
            "total_chunks": chunk_metadata.get("total_chunks", 0),
            "chunks": chunk_metadata.get("chunks", []),
        }

        st.session_state["chunk_result"] = chunk_result

    if st.button("Run Chunking", type="primary"):
        try:
            with st.spinner("Splitting document into chunks..."):
                chunker = Chunker()
                chunk_result = chunker.chunk(sections_dir)

            st.session_state["chunk_result"] = chunk_result

            for key in ("classification_result", "aggregation_result", "assessment_result", "embedding_result"):
                st.session_state.pop(key, None)

            for filename in ("chunk_risks.json", "risk_profile.json", "risk_assessment.json"):
                old_file = chunks_dir / filename
                if old_file.exists():
                    old_file.unlink()

            st.success(f"Chunking completed: {chunk_result['total_chunks']} chunks created.")
        except Exception as exc:
            st.error(f"Chunking failed: {exc}")

    chunk_result = st.session_state.get("chunk_result")
    if not chunk_result:
        st.info("Run chunking to start risk analysis.")
        return

    chunks_dir = Path(chunk_result["chunks_dir"])
    st.metric("Total Chunks", chunk_result["total_chunks"])
    st.write("**Chunks directory:**", chunks_dir)

    st.markdown("---")
    st.subheader("Risk Classification")
    classification_path = chunks_dir / "chunk_risks.json"

    classification_result = st.session_state.get("classification_result")

    if not classification_result and classification_path.exists():
        with classification_path.open("r", encoding="utf-8") as file:
            saved_classification = json.load(file)

        classification_result = {
            "classified_chunks": saved_classification.get("classified_chunks", 0),
            "total_risks": saved_classification.get("total_risks", 0),
            "failed_chunks": saved_classification.get("failed_chunks", 0),
            "results": saved_classification.get("results", []),
            "errors": saved_classification.get("errors", []),
        }

        st.session_state["classification_result"] = classification_result
    if st.button("Run Risk Classification", type="primary"):
        try:
            with st.spinner("Qwen is analyzing document chunks. This may take a while..."):
                classifier = RiskClassifier(model_name="qwen3:latest", api_url="http://localhost:11434/api/chat")
                classification_result = classifier.classify(chunks_dir)

            st.session_state["classification_result"] = classification_result

            for key in ("aggregation_result", "assessment_result"):
                st.session_state.pop(key, None)

            # Classification changed: old aggregation and score are invalid.
            for filename in ("risk_profile.json", "risk_assessment.json" ):
                old_file = chunks_dir / filename
                if old_file.exists():
                    old_file.unlink()

            st.success(
                f"Classification completed: {classification_result['classified_chunks']} chunks, {classification_result['total_risks']} risks found."
            )

            if classification_result["failed_chunks"] > 0:
                st.warning(f"{classification_result['failed_chunks']} chunks could not be classified.")
        except Exception as exc:
            st.error(f"Risk classification failed: {exc}")

    classification_result = st.session_state.get("classification_result")

    if classification_result:
        col1, col2, col3 = st.columns(3)

        col1.metric("Classified chunks", classification_result["classified_chunks"])
        col2.metric("Identified risks", classification_result["total_risks"])
        col3.metric("Failed chunks", classification_result["failed_chunks"])

        with st.expander("View extracted risks"):
            for item in classification_result["results"]:
                if item.get("risks"):
                    st.markdown(f"**{item['chunk_id']}**")
                    st.json(item["risks"])

        if classification_result["errors"]:
            with st.expander("Classification errors"):
                st.json(classification_result["errors"])

        st.markdown("---")
        st.subheader("Risk Aggregation")

        risk_profile_path = chunks_dir / "risk_profile.json"

        aggregation_result = st.session_state.get("aggregation_result")

        # Restore aggregation after refresh
        if not aggregation_result and risk_profile_path.exists():
            with risk_profile_path.open("r", encoding="utf-8") as file:
                saved_profile = json.load(file)

            aggregation_result = {
                "total_candidates": saved_profile.get("total_candidates", 0),
                "total_risks": saved_profile.get("total_risks", 0),
                "risks": saved_profile.get("risks", []),
                "output_path": str(risk_profile_path),
            }
            st.session_state["aggregation_result"] = aggregation_result

        if st.button("Aggregate Company Risks", type="primary"):
            try:
                with st.spinner("Qwen is consolidating risks across the entire filing..."):
                    aggregator = RiskAggregator(
                        model_name="qwen3:latest",
                        api_url="http://localhost:11434/api/chat",
                    )

                    aggregation_result = aggregator.aggregate(
                        chunks_dir
                    )

                st.session_state["aggregation_result"] = (
                    aggregation_result
                )

                # New aggregation invalidates the old assessment.
                st.session_state.pop("assessment_result", None)

                assessment_path = chunks_dir / "risk_assessment.json"

                if assessment_path.exists():
                    assessment_path.unlink()

                st.success(
                    f"Aggregation completed: {aggregation_result['total_candidates']} findings "
                    f"consolidated into {aggregation_result['total_risks']} risks."
                )

            except Exception as exc:
                st.error(f"Risk aggregation failed: {exc}")

        aggregation_result = st.session_state.get("aggregation_result")

        if aggregation_result:
            col1, col2 = st.columns(2)

            col1.metric("Original risk findings", aggregation_result["total_candidates"])
            col2.metric("Consolidated company risks", aggregation_result["total_risks"])

            with st.expander("View consolidated company risk profile", expanded=True):
                for risk in aggregation_result["risks"]:
                    st.markdown(f"### {risk['risk_id']}")

                    categories = risk.get("categories", [])

                    if not categories and risk.get("category"):
                        categories = [risk["category"]]

                    st.write("**Categories:**", ", ".join(categories) or "Unknown")
                    st.write("**Description:**", risk.get("description", ""))

                    col1, col2, col3 = st.columns(3)

                    col1.write(f"**Severity:** {risk.get('severity', 'Unknown')}")
                    col2.write(f"**Likelihood:** {risk.get('likelihood', 'Unknown')}")
                    col3.write(f"**Status:** {risk.get('risk_status', 'Unknown')}")
                    st.write(f"**Source findings:** {risk.get('source_count', 0)}")

                    with st.expander("Evidence and source chunks"):
                        for evidence in risk.get("evidence", []):
                            st.write(f"**Chunk:** {evidence.get('chunk_id', 'Unknown')}")
                            st.write(f"> {evidence.get('quote', '')}")
                    st.markdown("---")

        # COMPANY RISK ASSESSMENT
        st.markdown("---")
        st.subheader("Company Risk Assessment")

        assessment_path = chunks_dir / "risk_assessment.json"
        risk_profile_path = chunks_dir / "risk_profile.json"

        assessment_result = st.session_state.get("assessment_result")

        # Restore assessment after refresh
        if not assessment_result and assessment_path.exists():
            with assessment_path.open("r", encoding="utf-8") as file:
                assessment_result = json.load(file)

            st.session_state["assessment_result"] = assessment_result

        # Recalculate if the risk profile is newer than assessment.
        needs_update = (
            risk_profile_path.exists()
            and (not assessment_path.exists() or risk_profile_path.stat().st_mtime > assessment_path.stat().st_mtime)
        )

        if needs_update:
            st.session_state.pop("assessment_result", None)
            assessment_result = None

        if st.button("Calculate Company Risk Assessment", type="primary",) or needs_update:
            try:
                with st.spinner("Calculating company risk assessment..."):
                    scorer = RiskScorer()
                    assessment_result = scorer.score(chunks_dir)

                st.session_state["assessment_result"] = assessment_result
                st.success("Company risk assessment calculated.")
            except Exception as exc:
                st.error(f"Risk assessment failed: {exc}")

        assessment_result = st.session_state.get("assessment_result")
        if assessment_result:
            overall = assessment_result["overall"]

            st.markdown("### Overall Company Risk")

            col1, col2, col3, col4 = st.columns(4)

            score = overall.get("score")
            risk_level = overall.get("risk_level") or "Insufficient data"

            col1.metric("Overall Risk Score", f"{score}/100" if score is not None else "N/A", risk_level)
            col2.metric("Total Risks", overall.get("total_risks", 0))
            col3.metric("High / Critical Risks", overall.get("high_critical_risks", 0))
            col4.metric("Score Coverage",f'{overall.get("score_coverage_pct", 0)}%')

            if score is not None:
                st.progress(min(max(score / 100, 0.0), 1.0))
            else:
                st.info(
                    "The overall score cannot be calculated because "
                    "there are no active risks with sufficient severity and likelihood data."
                )

            st.caption(
                f'Active risks: {overall.get("active_risks", 0)} | '
                f'Resolved risks: {overall.get("resolved_risks", 0)} | '
                f'Scored risks: {overall.get("scored_active_risks", 0)} | '
                f'Unscored risks: {overall.get("unscored_active_risks", 0)}'
            )

            st.markdown("### Risk by Category")

            for category in assessment_result.get("categories", []):
                st.markdown(f"**{category['category']}**")

                category_score = category.get("score")

                if category_score is not None:
                    col1, col2, col3 = st.columns(3)

                    col1.metric("Risk Score", f"{category_score}/100", category.get("risk_level"))
                    col2.metric("Active Risks", category.get("active_risks", 0))
                    col3.metric("High / Critical", category.get("high_critical_risks", 0))
                    st.progress(min(max(category_score / 100, 0.0), 1.0))
                else:
                    st.caption(
                        f'No score available: '
                        f'{category.get("assessment_status", "unknown")}. '
                        f'Active risks: {category.get("active_risks", 0)}, '
                        f'Unscored risks: {category.get("unscored_risks", 0)}.'
                    )

            with st.expander("Detailed Risk Scores"):
                for risk in assessment_result.get("risk_details", []):
                    risk_title = f'{risk.get("risk_id") or "Unknown ID"} — {risk.get("description", "")}'
                    with st.container():
                        st.markdown(f"**{risk_title}**")

                        col1, col2, col3, col4 = st.columns(4)

                        col1.write(f'Category: {risk.get("category") or "Unclassified"}')
                        col2.write(f'Severity: {risk.get("severity", "Unknown")}')
                        col3.write(f'Likelihood: {risk.get("likelihood", "Unknown")}')
                        col4.write(f'Status: {risk.get("risk_status", "Unknown")}')

                        risk_score = risk.get("risk_score")

                        st.write("Risk score:",
                            (
                                f"{risk_score}/100"
                                if risk_score is not None
                                else "Not calculated"
                            ),
                        )

                        if risk.get("evidence"):
                            with st.expander("Evidence"):
                                st.json(risk["evidence"])

                        st.divider()

            with st.expander("Scoring Methodology"):
                st.write("Individual risk score = (Severity × Likelihood / 12) × 100.")
                st.write("Category score = arithmetic mean of scored active risks in that category.")
                st.write("Overall score = arithmetic mean of category scores for categories with available scores.")
                st.write(
                    "Risks with unknown severity or likelihood are not assigned an estimated score. Resolved risks are excluded from current exposure."
                )
                st.warning(
                    "This assessment measures risks disclosed in the "
                    "analyzed SEC filing. It is not a probability of bankruptcy or financial failure."
                )
            st.caption(f"Assessment saved to: {assessment_path}")
    else:
        st.info("Run risk classification before aggregating company risks.")

    # Vector Embeddings
    st.markdown("---")
    st.subheader("Vector Embeddings")

    if st.button("Generate Embeddings and Upload to Qdrant"):
        try:
            with st.spinner("Generating embeddings and uploading vectors..."):
                embedder = Embedder()
                embedding_result = embedder.embed(chunks_dir)

            st.session_state["embedding_result"] = embedding_result
            st.success("Embeddings successfully uploaded to Qdrant.")
        except Exception as exc:
            st.error(f"Embedding failed: {exc}")

    embedding_result = st.session_state.get("embedding_result")

    if embedding_result:
        st.markdown("---")
        st.subheader("Embedding Results")
        st.json(embedding_result)
