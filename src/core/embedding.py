import json
import uuid

from pathlib import Path
from sentence_transformers import SentenceTransformer

from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct


class Embedder:
    def embed(
            self,
            chunks_dir: str | Path,
            qdrant_url: str = "http://localhost:6333",
            collection_name: str = "sec_10q_chunks",
            model_name: str = "BAAI/bge-small-en-v1.5",
            max_tokens_per_vector: int = 450,
            token_overlap: int = 50,
            upload_batch_size: int = 64,
            embed_batch_size: int = 32,
    ) -> dict:
        """
        Создает embeddings для чанков, добавляет метаданные рисков
        и загружает данные в Qdrant.
        """

        chunks_dir = Path(chunks_dir)

        metadata_path = chunks_dir / "metadata.json"
        filing_metadata_path = chunks_dir.parent.parent / "metadata.json"
        chunk_risks_path = chunks_dir / "chunk_risks.json"
        risk_profile_path = chunks_dir / "risk_profile.json"

        # metadata Loading
        if not filing_metadata_path.exists():
            raise FileNotFoundError(f"Filing metadata not found: {filing_metadata_path}")

        with filing_metadata_path.open("r", encoding="utf-8") as file:
            filing_metadata = json.load(file)

        # metadata chunks loading
        if not metadata_path.exists():
            raise FileNotFoundError(f"Metadata file not found: {metadata_path}")

        with metadata_path.open("r", encoding="utf-8") as file:
            metadata = json.load(file)

        chunks = metadata.get("chunks", [])

        if not chunks:
            raise ValueError("No chunks found in metadata.json")

        # classification results loading
        if not chunk_risks_path.exists():
            raise FileNotFoundError(
                f"Classification results not found: {chunk_risks_path}. Run Risk Classification first."
            )

        with chunk_risks_path.open("r", encoding="utf-8") as file:
            classification_data = json.load(file)

        classification_results = classification_data.get("results", [])

        # chunk_id -> классифицированные риски
        chunk_risks = {}

        for result in classification_results:
            chunk_id = result.get("chunk_id")
            if chunk_id:
                chunk_risks[chunk_id] = result.get("risks", [])

        # aggregated risks loading
        if not risk_profile_path.exists():
            raise FileNotFoundError(f"Risk profile not found: {risk_profile_path}. Run Risk Aggregation first.")

        with risk_profile_path.open("r", encoding="utf-8") as file:
            risk_profile = json.load(file)

        aggregated_risks = risk_profile.get("risks", [])

        # chunk_id -> агрегированные риски
        chunk_aggregated_risks = {}
        for risk in aggregated_risks:
            risk_id = risk.get("risk_id")
            for evidence in risk.get("evidence", []):
                chunk_id = evidence.get("chunk_id")
                quote = evidence.get("quote")

                if not chunk_id:
                    continue

                chunk_aggregated_risks.setdefault(chunk_id, []).append({
                    "risk_id": risk_id,
                    "category": risk.get("category"),
                    "description": risk.get("description"),
                    "severity": risk.get("severity"),
                    "likelihood": risk.get("likelihood"),
                    "risk_status": risk.get("risk_status"),
                    "evidence": quote,
                })

        # embedding model loading
        print("Loading embedding model...")

        model = SentenceTransformer(model_name)
        tokenizer = model.tokenizer

        vector_size = model.get_embedding_dimension()

        print(f"Model: {model_name}")
        print(f"Vector size: {vector_size}")
        print(f"Max sequence length: {model.max_seq_length}")

        # Connecting to Qdrant
        print("\nConnecting to Qdrant...")

        client = QdrantClient(url=qdrant_url)

        if not client.collection_exists(collection_name):
            print(f"Creating collection: {collection_name}")

            client.create_collection(
                collection_name=collection_name,
                vectors_config=VectorParams(size=vector_size, distance=Distance.COSINE),
            )

        else:
            collection_info = client.get_collection(collection_name)
            existing_size = collection_info.config.params.vectors.size
            if existing_size != vector_size:
                raise ValueError(
                    f"Collection vector size mismatch. Existing: {existing_size}, Model: {vector_size}. "
                    "Use another collection or recreate the existing one."
                )

            print(f"Using existing collection: {collection_name}")

        # Splitting text into embedding segments
        def split_for_embedding(text: str) -> list:
            text = text.strip()

            if not text:
                return []

            encoded = tokenizer(text, add_special_tokens=False, return_offsets_mapping=True, truncation=False)
            offsets = encoded["offset_mapping"]

            if not offsets:
                return []

            segments = []
            total_tokens = len(offsets)
            start = 0

            while start < total_tokens:
                end = min(start + max_tokens_per_vector, total_tokens)

                char_start = offsets[start][0]
                char_end = offsets[end - 1][1]

                segment = text[char_start:char_end].strip()

                if segment:
                    segments.append(segment)

                if end >= total_tokens:
                    break

                start = end - token_overlap

            return segments

        # Loading points into Qdrant
        def upload_points(points: list):
            if not points:
                return

            client.upsert(collection_name=collection_name, points=points, wait=True)

        # Processing one source chunk
        def process_chunk(chunk: dict) -> int:
            chunk_id = chunk["chunk_id"]
            text = chunk.get("text", "")

            if not text.strip():
                print(f"Skipping empty chunk: {chunk_id}")
                return 0

            segments = split_for_embedding(text)

            if not segments:
                return 0

            # risks of a specific chunk
            classified_risks = chunk_risks.get(chunk_id, [])
            aggregated_chunk_risks = chunk_aggregated_risks.get(chunk_id, [])

            points = []
            for batch_start in range(0, len(segments), embed_batch_size):
                batch_segments = segments[
                    batch_start:batch_start + embed_batch_size
                ]

                embeddings = model.encode(
                    batch_segments,
                    batch_size=embed_batch_size,
                    normalize_embeddings=True,
                    convert_to_numpy=True,
                    show_progress_bar=False,
                )

                for i, (segment, embedding) in enumerate(zip(batch_segments, embeddings)):
                    segment_index = batch_start + i
                    point_id = str(
                        uuid.uuid5(uuid.NAMESPACE_URL, f"{collection_name}:{chunk_id}:{segment_index}")
                    )

                    payload = {
                        # Filing metadata
                        "cik": filing_metadata.get("cik"),
                        "company": filing_metadata.get("company"),
                        "ticker": filing_metadata.get("ticker"),
                        "accession_number": filing_metadata.get("accession_number"),
                        "form_type": filing_metadata.get("form_type"),
                        "filing_date": filing_metadata.get("filing_date"),
                        "period_end": filing_metadata.get("period_end"),

                        # Chunk metadata
                        "chunk_id": chunk_id,
                        "embedding_part": segment_index,
                        "embedding_parts": len(segments),
                        "category": chunk.get("category"),
                        "page": chunk.get("page"),
                        "chunk_index": chunk.get("chunk_index"),
                        "text": segment,

                        # Classification metadata
                        "classified_risks": classified_risks,

                        # Aggregated risk metadata
                        "risks": aggregated_chunk_risks,
                        "risk_ids": [
                            risk.get("risk_id")
                            for risk in aggregated_chunk_risks
                            if risk.get("risk_id")
                        ],

                        # Risk presence
                        "has_risks": bool(aggregated_chunk_risks),
                    }

                    points.append(PointStruct(id=point_id, vector=embedding.tolist(), payload=payload))
                    if len(points) >= upload_batch_size:
                        upload_points(points)
                        points.clear()

            upload_points(points)

            return len(segments)

        # INDEXING
        total_source_chunks = len(chunks)
        total_vectors = 0
        skipped = 0

        chunks_with_risks = 0
        chunks_without_risks = 0

        print("\nStarting embedding and indexing...\n")

        for index, chunk in enumerate(chunks, start=1):
            chunk_id = chunk.get("chunk_id", f"unknown_{index}")
            try:
                vector_count = process_chunk(chunk)
                if vector_count == 0:
                    skipped += 1

                total_vectors += vector_count
                if chunk_aggregated_risks.get(chunk_id):
                    chunks_with_risks += 1
                else:
                    chunks_without_risks += 1
            except Exception as error:
                print(f"ERROR processing {chunk_id}: {error}")
                raise

        # indexation result
        collection_info = client.get_collection(collection_name)
        result = {
            "collection_name": collection_name,
            "model_name": model_name,
            "vector_size": vector_size,
            "source_chunks": total_source_chunks,
            "vectors_created": total_vectors,
            "skipped_chunks": skipped,
            "chunks_with_risks": chunks_with_risks,
            "chunks_without_risks": chunks_without_risks,
            "total_aggregated_risks": len(aggregated_risks),
            "qdrant_points": collection_info.points_count,
        }
        client.close()

        return result
