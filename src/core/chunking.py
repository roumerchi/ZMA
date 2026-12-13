import re
import json
from pathlib import Path


class Chunker:
    MAX_CHUNK_CHARS = 7000
    OVERLAP_CHARS = 600

    def chunk(self, sections_dir: str | Path) -> dict:
        sections_dir = Path(sections_dir)
        output_dir = sections_dir / "chunks"
        output_dir.mkdir(parents=True, exist_ok=True)

        input_files = sorted(sections_dir.glob("*.md"))

        if not input_files:
            raise FileNotFoundError(f"No Markdown files found in {sections_dir}")

        for old_file in output_dir.glob("*.md"):
            old_file.unlink()

        metadata_path = output_dir / "metadata.json"
        if metadata_path.exists():
            metadata_path.unlink()

        all_metadata = []
        for input_path in input_files:
            markdown = input_path.read_text(encoding="utf-8")

            lines = markdown.splitlines()
            category = lines[0].strip() if lines else None

            page_chunks = self._split_by_pages(markdown)
            final_chunks = []
            for page_chunk in page_chunks:
                if self.MAX_CHUNK_CHARS is not None:
                    final_chunks.extend(self._split_large_chunk(page_chunk, self.MAX_CHUNK_CHARS))
                else:
                    final_chunks.append(page_chunk)

            for index, chunk in enumerate(final_chunks, start=1):
                chunk_id = f"{input_path.stem}_{index:04d}"

                output_path = output_dir / f"{chunk_id}.md"
                output_path.write_text(chunk["text"] + "\n", encoding="utf-8")

                all_metadata.append({
                    "chunk_id": chunk_id,
                    "chunk_index": index,
                    "category": self._get_category(category),
                    "page": chunk["page"],
                    "text": chunk["text"],
                })
        metadata = {
            "total_chunks": len(all_metadata),
            "chunks": all_metadata,
        }

        metadata_path.write_text(json.dumps(metadata, indent=4, ensure_ascii=False), encoding="utf-8")

        return {
            "chunks_dir": output_dir,
            "metadata_path": metadata_path,
            "total_chunks": len(all_metadata),
            "chunks": all_metadata,
        }

    @staticmethod
    def _get_category(category: str | None) -> str | None:
        if not category:
            return None

        parts = category.split(".", 1)
        return parts[1].strip() if len(parts) > 1 else category.strip()

    @staticmethod
    def _is_page_number(line: str) -> bool:
        return bool(re.fullmatch(r"\d{1,4}", line.strip()))

    def _split_by_pages(self, markdown: str) -> list:
        lines = markdown.splitlines()
        if not lines:
            return []

        section_title = lines[0].strip()

        chunks = []
        current_lines = []
        current_page = None

        for line in lines[1:]:
            stripped = line.strip()
            if self._is_page_number(stripped):
                if current_lines:
                    chunks.append({
                        "section": section_title,
                        "page": current_page,
                        "text": "\n".join(current_lines).strip(),
                    })
                current_page = int(stripped)
                current_lines = []
            else:
                current_lines.append(line)

        if current_lines:
            chunks.append({
                "section": section_title,
                "page": current_page,
                "text": "\n".join(current_lines).strip(),
            })

        return chunks

    def _pack_units(self, units: list, max_chars: int, separator: str,) -> list:
        result = []
        current = []

        def save():
            if current:
                result.append(separator.join(current).strip())
                current.clear()

        for unit in units:
            unit = unit.strip()
            if not unit:
                continue

            if len(unit) > max_chars:
                save()
                result.extend(self._split_oversized_block(unit, max_chars))
                continue

            candidate = separator.join(current + [unit])
            if len(candidate) > max_chars and current:
                save()
            current.append(unit)
        save()
        return result

    def _split_oversized_block(self, block: str, max_chars: int,) -> list:
        block = block.strip()
        if len(block) <= max_chars:
            return [block]

        lines = [
            line.strip()
            for line in block.splitlines()
            if line.strip()
        ]

        if len(lines) > 1:
            return self._pack_units(lines, max_chars, "\n")

        sentences = [
            sentence.strip()
            for sentence in re.split(r"(?<=[.!?])\s+", block)
            if sentence.strip()
        ]

        if len(sentences) > 1:
            return self._pack_units(sentences, max_chars, " ")

        result = []
        remaining = block

        while len(remaining) > max_chars:
            before = remaining.rfind(" ", 0, max_chars + 1)
            after = remaining.find(" ", max_chars)

            if before == -1 and after == -1:
                split_at = max_chars
            elif before == -1:
                split_at = after
            elif after == -1:
                split_at = before
            elif max_chars - before <= after - max_chars:
                split_at = before
            else:
                split_at = after

            if split_at <= 0:
                split_at = max_chars

            result.append(remaining[:split_at].strip())
            remaining = remaining[split_at:].strip()

        if remaining:
            result.append(remaining)

        return result

    @staticmethod
    def _get_overlap(text: str, target: int) -> str:
        if target <= 0:
            return ""

        if len(text) <= target:
            return text.strip()

        desired_start = len(text) - target
        prefix = text[:desired_start]

        boundaries = []
        boundary_patterns = [
            r"\n\s*\n",
            r"\n",
            r"(?<=[.!?])\s+",
        ]

        for pattern in boundary_patterns:
            for match in re.finditer(pattern, prefix):
                boundaries.append(match.end())

        if boundaries:
            start = max(boundaries)
        else:
            space_before = prefix.rfind(" ")

            if space_before != -1:
                start = space_before + 1
            else:
                space_after = text.find(" ", desired_start)
                start = space_after + 1 if space_after != -1 else desired_start

        return text[start:].strip()

    def _split_large_chunk(self, chunk: dict, max_chars: int) -> list:
        text = chunk["text"].strip()

        if len(text) <= max_chars:
            return [chunk]

        overlap_size = min(self.OVERLAP_CHARS, max(1, max_chars // 10))

        target_size = max(1, max_chars - overlap_size)

        paragraphs = [
            paragraph.strip()
            for paragraph in re.split(r"\n\s*\n", text)
            if paragraph.strip()
        ]

        parts = self._pack_units(
            paragraphs,
            target_size,
            "\n\n"
        )

        result = []
        for index, part in enumerate(parts):
            if index > 0 and overlap_size > 0:
                overlap = self._get_overlap(parts[index - 1], overlap_size)
                if overlap:
                    part = overlap + "\n\n" + part

            result.append({
                **chunk,
                "text": part,
            })
        return result
