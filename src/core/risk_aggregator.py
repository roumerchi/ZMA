import json
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import URLError, HTTPError


class RiskAggregator:
    API_URL = "http://localhost:11434/api/chat"
    MODEL_NAME = "qwen3:latest"

    def __init__(self, model_name: str = MODEL_NAME, api_url: str = API_URL):
        self.model_name = model_name
        self.api_url = api_url

    def _call_ollama(self, risks: list, company: str) -> dict:
        prompt = f"""
You are a senior financial risk analyst.

Your task is to aggregate risk findings extracted from a company's SEC 10-Q filing.

Company: {company}

The input contains risk findings extracted from individual document chunks.
Some findings may describe the same underlying risk using different wording.

Your tasks:
1. Identify findings that describe the same underlying risk.
2. Merge those findings into one consolidated risk.
3. Keep genuinely different risks separate.
4. Do not invent risks or facts.
5. Do not merge risks only because they belong to the same category.
6. Preserve the source candidate IDs for every merged risk.
7. Assign a concise, informative description to each consolidated risk.
8. Determine overall severity and likelihood using the supplied findings.
9. If severity or likelihood cannot be determined, use "unknown".
10. Use only the following severity values: low, medium, high, critical, unknown.
11. Use only the following likelihood values: low, medium, high, unknown.
12. Use only the following statuses: ongoing, potential, resolved, unknown.
13. A risk may have multiple categories if the evidence justifies it.

Risk categories:
- Financial
- Operational
- Market
- Regulatory & Legal
- Geopolitical
- Cybersecurity & Technology

Return valid JSON only, without Markdown or explanations.

Required structure:
{{
  "risks": [
    {{
      "candidate_ids": ["R0001", "R0004"],
      "categories": ["Financial"],
      "description": "Consolidated description of the underlying risk",
      "severity": "high",
      "likelihood": "medium",
      "risk_status": "ongoing"
    }}
  ]
}}

IMPORTANT:
- Every input candidate ID must appear in exactly one output group.
- Never invent candidate IDs.
- Do not omit a candidate.
- If a finding is unrelated to all others, keep it as a group containing only its own ID.

INPUT RISK FINDINGS:
{json.dumps(risks, ensure_ascii=False)}
"""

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
            self.api_url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urlopen(request, timeout=600) as response:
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
        except json.JSONDecodeError as exc:
            raise RuntimeError(
                f"Qwen returned invalid JSON:\n{content}"
            ) from exc

    def aggregate(self, chunks_dir: str | Path) -> dict:
        chunks_dir = Path(chunks_dir)
        input_path = chunks_dir / "chunk_risks.json"

        if not input_path.exists():
            raise FileNotFoundError(
                f"Classification results not found: {input_path}"
            )

        with input_path.open("r", encoding="utf-8") as file:
            classification_data = json.load(file)

        filing_metadata_path = chunks_dir.parent.parent / "metadata.json"
        company = classification_data.get("company") or "Unknown"

        if filing_metadata_path.exists():
            with filing_metadata_path.open("r", encoding="utf-8") as file:
                filing_metadata = json.load(file)

            company = (
                filing_metadata.get("company")
                or filing_metadata.get("company_name")
                or company
            )

        # Flatten risks from all chunks and assign stable IDs.
        candidates = []

        for item in classification_data.get("results", []):
            chunk_id = item.get("chunk_id")

            for risk in item.get("risks", []):
                candidates.append({
                    "candidate_id": f"R{len(candidates) + 1:04d}",
                    "chunk_id": chunk_id,
                    "category": risk.get("category", "Unknown"),
                    "description": risk.get("description", ""),
                    "severity": risk.get("severity", "unknown"),
                    "likelihood": risk.get("likelihood", "unknown"),
                    "risk_status": risk.get("risk_status", "unknown"),
                    "evidence": risk.get("evidence", ""),
                })

        if not candidates:
            output = {
                "model": self.model_name,
                "company": company,
                "total_candidates": 0,
                "total_risks": 0,
                "risks": [],
                "classification_errors": classification_data.get("errors", []),
            }

            output_path = chunks_dir / "risk_profile.json"
            with output_path.open("w", encoding="utf-8") as file:
                json.dump(output, file, ensure_ascii=False, indent=2)

            return {
                "output_path": output_path,
                "total_candidates": 0,
                "total_risks": 0,
                "risks": [],
            }

        aggregation_response = self._call_ollama(candidates, company)
        groups = aggregation_response.get("risks", [])

        # Keep the original findings as the source of truth.
        candidates_by_id = {
            item["candidate_id"]: item for item in candidates
        }

        aggregated_risks = []
        assigned_ids = set()

        for group in groups:
            candidate_ids = group.get("candidate_ids", [])

            valid_ids = [
                candidate_id
                for candidate_id in candidate_ids
                if candidate_id in candidates_by_id
                and candidate_id not in assigned_ids
            ]

            if not valid_ids:
                continue

            source_findings = [
                candidates_by_id[candidate_id]
                for candidate_id in valid_ids
            ]

            assigned_ids.update(valid_ids)

            categories = group.get("categories", [])
            if not isinstance(categories, list):
                categories = []

            if not categories:
                categories = list(dict.fromkeys(
                    item["category"] for item in source_findings
                    if item["category"] != "Unknown"
                ))

            evidence = [
                {
                    "chunk_id": item["chunk_id"],
                    "quote": item["evidence"],
                }
                for item in source_findings
                if item["evidence"]
            ]

            aggregated_risks.append({
                "risk_id": f"RISK-{len(aggregated_risks) + 1:04d}",
                "categories": categories,
                "description": (
                    group.get("description")
                    or source_findings[0]["description"]
                ),
                "severity": group.get("severity", "unknown"),
                "likelihood": group.get("likelihood", "unknown"),
                "risk_status": group.get("risk_status", "unknown"),
                "source_candidate_ids": valid_ids,
                "source_count": len(source_findings),
                "evidence": evidence,
            })

        # If Qwen omitted any candidate, preserve it as a separate risk.
        for candidate in candidates:
            candidate_id = candidate["candidate_id"]

            if candidate_id in assigned_ids:
                continue

            aggregated_risks.append({
                "risk_id": f"RISK-{len(aggregated_risks) + 1:04d}",
                "categories": (
                    [candidate["category"]]
                    if candidate["category"] != "Unknown"
                    else []
                ),
                "description": candidate["description"],
                "severity": candidate["severity"],
                "likelihood": candidate["likelihood"],
                "risk_status": candidate["risk_status"],
                "source_candidate_ids": [candidate_id],
                "source_count": 1,
                "evidence": (
                    [{
                        "chunk_id": candidate["chunk_id"],
                        "quote": candidate["evidence"],
                    }]
                    if candidate["evidence"]
                    else []
                ),
            })

        output = {
            "model": self.model_name,
            "company": company,
            "total_candidates": len(candidates),
            "total_risks": len(aggregated_risks),
            "risks": aggregated_risks,
            "classification_errors": classification_data.get("errors", []),
        }

        output_path = chunks_dir / "risk_profile.json"

        with output_path.open("w", encoding="utf-8") as file:
            json.dump(output, file, ensure_ascii=False, indent=2)

        return {
            "output_path": output_path,
            "total_candidates": len(candidates),
            "total_risks": len(aggregated_risks),
            "risks": aggregated_risks,
        }
