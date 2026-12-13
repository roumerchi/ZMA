import json
import re
import time
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError


class RiskClassifier:
    API_URL = "http://localhost:11434/api/chat"
    MODEL_NAME = "qwen3:latest"

    RISK_CATEGORIES = [
        "Financial",
        "Operational",
        "Market",
        "Regulatory & Legal",
        "Geopolitical",
        "Cybersecurity & Technology",
    ]

    def __init__(self, model_name: str = MODEL_NAME, api_url: str = API_URL, context_chars: int = 1200):
        self.model_name = model_name
        self.api_url = api_url
        self.context_chars = context_chars

    def _build_prompt(self, chunk: dict, previous_text: str = "", next_text: str = "", company: str = "Unknown") -> str:
        return f"""
You are a financial risk analyst reviewing a company's SEC 10-Q filing.

Company: {company}
SEC section: {chunk.get("category") or "Unknown"}
Chunk ID: {chunk.get("chunk_id")}

Identify only material business risks: uncertain events or conditions
that could cause adverse consequences for the company.

The previous and next chunks are provided only to help you understand context.
Do not extract risks from neighboring chunks. Extract risks only when supported
by the current chunk.

Risk categories:
- Financial: debt, liquidity, cash flows, credit risks
- Operational: production, supply chain, infrastructure, personnel
- Market: competition, demand, prices, market conditions
- Regulatory & Legal: laws, litigation, investigations, fines
- Geopolitical: sanctions, trade restrictions, political instability
- Cybersecurity & Technology: cyberattacks, data breaches, technology failures

For each risk:
- category: one of the six categories above
- description: concise description of the underlying risk
- severity: low, medium, high, or critical
- likelihood: low, medium, high, or unknown
- risk_status: ongoing, potential, or resolved
- evidence: exact quotation copied from the CURRENT CHUNK

Rules:
- Extract only actual risks, not ordinary business or financial events.
- Acquisitions, debt repayments, accounting gains, completed transactions,
  and changes in financial figures are not risks by themselves.
- Extract these events only when the text identifies a related adverse
  exposure or potential negative consequence.
- Severity describes the potential impact, not the monetary transaction size.
- Likelihood describes the probability of the adverse event, not the
  certainty that a transaction occurred.
- Never invent risks, severity, or likelihood.
- Use "unknown" when severity or likelihood cannot be determined.
- Do not treat generic business descriptions as risks.
- Evidence must be an exact quotation from the current chunk.
- Return an empty risks array if no material risk is identified.
- Return valid JSON only.

Required JSON structure:
{{
  "chunk_id": "{chunk.get("chunk_id")}",
  "risks": [
    {{
      "category": "Financial",
      "description": "Description of the risk",
      "severity": "medium",
      "likelihood": "unknown",
      "risk_status": "ongoing",
      "evidence": "Exact quotation from the current chunk"
    }}
  ]
}}

PREVIOUS CHUNK CONTEXT:
{previous_text}

CURRENT CHUNK:
{chunk.get("text", "")}

NEXT CHUNK CONTEXT:
{next_text}
"""

    def _call_ollama(self, prompt: str) -> dict:
        payload = {
            "model": self.model_name,
            "messages": [
                {
                    "role": "user",
                    "content": prompt,
                }
            ],
            "stream": False,
            "format": "json",
            "think": False,
            "options": {
                "temperature": 0.1,
            },
        }

        request = Request(
            self.api_url, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"},
            method="POST"
        )

        try:
            with urlopen(request, timeout=300) as response:
                result = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            error_body = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(
                f"Ollama API error ({exc.code}): {error_body}"
            ) from exc
        except URLError as exc:
            raise RuntimeError(
                f"Cannot connect to Ollama at {self.api_url}: {exc}"
            ) from exc

        content = result.get("message", {}).get("content", "").strip()
        if not content:
            raise RuntimeError("Ollama returned an empty response.")

        try:
            return json.loads(content)
        except json.JSONDecodeError:
            match = re.search(r"\{.*\}", content, re.DOTALL)
            if not match:
                raise RuntimeError(f"Qwen returned invalid JSON:\n{content}")
            return json.loads(match.group(0))

    def _get_neighbor_context(self, chunks: list, index: int) -> tuple:
        current = chunks[index]
        current_section = current.get("category")

        previous_text = ""
        next_text = ""

        if index > 0:
            previous = chunks[index - 1]
            if previous.get("category") == current_section:
                previous_text = previous.get("text", "")[-self.context_chars:]

        if index + 1 < len(chunks):
            following = chunks[index + 1]
            if following.get("category") == current_section:
                next_text = following.get("text", "")[:self.context_chars]

        return previous_text, next_text

    def classify(self, chunks_dir: str | Path) -> dict:
        chunks_dir = Path(chunks_dir)
        metadata_path = chunks_dir / "metadata.json"

        if not metadata_path.exists():
            raise FileNotFoundError(f"Chunk metadata not found: {metadata_path}")

        with metadata_path.open("r", encoding="utf-8") as file:
            chunk_data = json.load(file)

        chunks = chunk_data.get("chunks", [])
        if not chunks:
            raise RuntimeError("No chunks found to classify.")

        filing_metadata_path = chunks_dir.parent.parent / "metadata.json"
        company = "Unknown"

        if filing_metadata_path.exists():
            with filing_metadata_path.open("r", encoding="utf-8") as file:
                filing_metadata = json.load(file)
            company = filing_metadata.get("company") or "Unknown"

        results = []
        errors = []
        for index, chunk in enumerate(chunks):
            previous_text, next_text = self._get_neighbor_context(chunks, index)

            prompt = self._build_prompt(
                chunk=chunk, previous_text=previous_text, next_text=next_text, company=company,
            )

            chunk_id = chunk.get("chunk_id")
            try:
                response = self._call_ollama(prompt)
                risks = response.get("risks", [])
                if not isinstance(risks, list):
                    raise ValueError("Response field 'risks' must be a list.")

                results.append({
                    "chunk_id": chunk_id,
                    "category": chunk.get("category"),
                    "risks": risks,
                })
            except Exception as exc:
                errors.append({
                    "chunk_id": chunk_id,
                    "error": str(exc),
                })
            time.sleep(0.1)

        output = {
            "model": self.model_name,
            "company": company,
            "total_chunks": len(chunks),
            "classified_chunks": len(results),
            "failed_chunks": len(errors),
            "total_risks": sum(len(item["risks"]) for item in results),
            "results": results,
            "errors": errors,
        }

        output_path = chunks_dir / "chunk_risks.json"
        with output_path.open("w", encoding="utf-8") as file:
            json.dump(output, file, ensure_ascii=False, indent=2)

        return {
            "output_path": output_path,
            "total_chunks": len(chunks),
            "classified_chunks": len(results),
            "failed_chunks": len(errors),
            "total_risks": output["total_risks"],
            "results": results,
            "errors": errors,
        }
