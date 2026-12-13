import re
import unicodedata

from edgar import get_by_accession_number, Company

from utils.settings import DATA_DIR


class Loader:
    SECTIONS = [
        ("Part I", "Item 1", "Financial Statements and Notes"),
        ("Part I", "Item 2", "Management Discussion and Analysis"),
        ("Part I", "Item 3", "Quantitative and Qualitative Disclosures About Market Risk"),
        ("Part I", "Item 4", "Controls and Procedures"),
        ("Part II", "Item 1", "Legal Proceedings"),
        ("Part II", "Item 1A", "Risk Factors"),
        ("Part II", "Item 2", "Unregistered Sales of Equity Securities"),
        ("Part II", "Item 5", "Other Information"),
        ("Part II", "Item 6", "Exhibits"),
    ]

    @staticmethod
    def normalize_markdown(markdown: str) -> str:
        if not markdown:
            return ""

        markdown = unicodedata.normalize("NFKC", markdown)
        markdown = markdown.replace("\r\n", "\n").replace("\r", "\n")
        markdown = re.sub(r"[\u200b\u200c\u200d\ufeff]", "", markdown)

        lines = []
        for line in markdown.split("\n"):
            line = "".join(
                " " if unicodedata.category(char) == "Zs" else char
                for char in line
            )
            line = re.sub(r"[ \t]+", " ", line).strip()
            lines.append(line)

        output = []
        paragraph = []
        in_code_block = False
        in_table = False

        def flush_paragraph():
            if paragraph:
                output.append(" ".join(paragraph).strip())
                paragraph.clear()

        def is_table_separator(line):
            if "|" not in line:
                return False

            cells = line.strip().strip("|").split("|")
            return (
                len(cells) >= 2
                and all(
                    re.fullmatch(r":?-{3,}:?", cell.strip())
                    for cell in cells
                )
            )

        def is_plain_table_line(line):
            if re.search(r"(?:\$?\s*[\d,.]+%?|(?:\([\d,.]+\))|—)\s*$", line):
                if not line.endswith("."):
                    return True

            return bool(
                re.fullmatch(
                    r"(?:ASSETS|LIABILITIES.*|Shareholders' equity:?|"
                    r"Current assets:?|Current liabilities:?)",
                    line,
                    re.IGNORECASE
                )
            )

        def is_block_line(line):
            return bool(
                re.match(r"^(#{1,6}\s|[-*+]\s|\d+[.)]\s|>\s|<)", line) or re.match(r"^([-*_])\1{2,}$", line)
            )

        i = 0
        while i < len(lines):
            line = lines[i]
            if line.startswith(("```", "~~~")):
                flush_paragraph()
                in_code_block = not in_code_block
                output.append(line)
                i += 1
                continue

            if in_code_block:
                output.append(line)
                i += 1
                continue

            if not in_table and i + 1 < len(lines) and "|" in line and is_table_separator(lines[i + 1]):
                flush_paragraph()
                in_table = True

            if in_table:
                if "|" in line:
                    output.append(line)
                    i += 1
                    continue

                in_table = False

            if not line:
                flush_paragraph()
                if output and output[-1] != "":
                    output.append("")

                i += 1
                continue

            if is_block_line(line) or is_plain_table_line(line):
                flush_paragraph()
                output.append(line)
            else:
                paragraph.append(line)

            i += 1

        flush_paragraph()

        compact = []
        for line in output:
            if line == "" and (not compact or compact[-1] == ""):
                continue
            compact.append(line)

        result = "\n".join(compact).strip()

        return result + "\n" if result else ""

    @staticmethod
    def safe_filename(value: str) -> str:
        value = value.lower().replace(" ", "_")
        value = re.sub(r"[^a-z0-9_-]+", "_", value)
        return value.strip("_") or "section"

    @staticmethod
    def get_attribute(obj, *attributes):
        for attribute in attributes:
            try:
                value = getattr(obj, attribute, None)
                if callable(value):
                    value = value()

                if value is not None and str(value).strip():
                    return value
            except Exception:
                continue
        return None

    @staticmethod
    def plain_value(value):
        if value is None:
            return None

        if isinstance(value, (str, int, float, bool)):
            return value

        return str(value)

    def extract_metadata(self, filing, accession_number):
        company = self.get_attribute(filing, "company", "company_name", "name")

        if company is not None and not isinstance(company, str):
            company = self.get_attribute(company, "name", "company_name") or str(company)

        company_data = Company(filing.cik)
        tickers = company_data.tickers
        ticker = ", ".join(tickers) if tickers else None

        return {
            "accession_number": accession_number,
            "company": self.plain_value(company),
            "cik": self.plain_value(
                self.get_attribute(filing, "cik")
            ),
            "ticker": self.plain_value(ticker),
            "form_type": self.plain_value(
                self.get_attribute(filing, "form")
            ),
            "filing_date": self.plain_value(
                self.get_attribute(filing, "filing_date")
            ),
            "period_end": self.plain_value(
                self.get_attribute(
                    filing,
                    "period_of_report",
                    "period_end",
                    "report_date"
                )
            ),
        }

    def load(self, accession_number: str) -> dict:
        accession_number = accession_number.strip()

        if not re.fullmatch(r"\d{10}-\d{2}-\d{6}", accession_number):
            raise ValueError("Invalid Accession Number format. Expected: 0000104169-26-000102")

        # Get filing
        filing = get_by_accession_number(accession_number)
        if filing is None:
            raise RuntimeError(f"Filing not found: {accession_number}")

        form = str(filing.form).upper()
        if form not in {"10-Q", "10-Q/A"}:
            raise ValueError(f"Expected 10-Q or 10-Q/A, received: {form}")

        # Extract metadata before creating directories:
        # CIK is needed to determine the storage path.
        metadata = self.extract_metadata(filing, accession_number)

        cik = str(metadata.get("cik") or "").strip()
        if not cik:
            raise RuntimeError(f"Could not extract CIK for filing: {accession_number}")

        cik = cik.zfill(10)
        metadata["cik"] = cik

        filing_id = accession_number.replace("-", "")

        document_dir = DATA_DIR / "sec" / cik / filing_id
        raw_dir = document_dir / "raw"
        sections_dir = document_dir / "sections"

        raw_dir.mkdir(parents=True, exist_ok=True)
        sections_dir.mkdir(parents=True, exist_ok=True)

        # Save complete filing Markdown
        full_markdown = filing.markdown()

        raw_path = None
        if full_markdown:
            raw_path = raw_dir / f"{filing_id}.md"
            raw_path.write_text(self.normalize_markdown(full_markdown), encoding="utf-8")

        # Extract filing sections
        filing_obj = filing.obj()
        if filing_obj is None:
            raise RuntimeError("EdgarTools returned an empty filing object.")

        saved_sections = []
        warnings = []
        for part, item, description in self.SECTIONS:
            section_id = f"{part.lower().replace(' ', '_')}_{item.lower().replace(' ', '_')}"

            try:
                section_markdown = filing_obj.get_item_with_part(part, item, markdown=True)
            except Exception as exc:
                warnings.append({
                    "section": section_id,
                    "error": str(exc)
                })
                continue

            if not section_markdown:
                continue

            section_markdown = self.normalize_markdown(section_markdown)
            if not section_markdown.strip():
                continue

            filename = self.safe_filename(section_id) + ".md"
            section_path = sections_dir / filename

            section_path.write_text(section_markdown, encoding="utf-8")

            saved_sections.append({
                "section_id": section_id,
                "part": part,
                "item": item,
                "description": description,
                "filename": filename,
                "path": str(section_path),
                "character_count": len(section_markdown),
                "word_count": len(section_markdown.split()),
            })

        if not saved_sections:
            raise RuntimeError("No sections were extracted from the filing.")

        metadata["section_count"] = len(saved_sections)
        metadata["warnings"] = warnings

        return {
            "metadata": metadata,
            "sections": saved_sections,
            "raw_path": str(raw_path) if raw_path else None,
            "output_dir": str(document_dir),
            "sections_dir": str(sections_dir),
        }
