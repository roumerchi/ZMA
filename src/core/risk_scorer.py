import json
from pathlib import Path


class RiskScorer:
    CATEGORIES = [
        "Financial",
        "Operational",
        "Market",
        "Regulatory & Legal",
        "Geopolitical",
        "Cybersecurity & Technology",
    ]

    SEVERITY_POINTS = {
        "low": 1,
        "medium": 2,
        "high": 3,
        "critical": 4,
    }

    LIKELIHOOD_POINTS = {
        "low": 1,
        "medium": 2,
        "high": 3,
    }

    def _normalize_level(self, value: str | None) -> str:
        if not value:
            return "unknown"

        value = str(value).strip().lower()

        if value == "moderate":
            return "medium"

        if value in self.SEVERITY_POINTS or value in self.LIKELIHOOD_POINTS:
            return value

        return "unknown"

    def _normalize_status(self, value: str | None) -> str:
        if not value:
            return "unknown"

        value = str(value).strip().lower()

        if value in {"resolved", "closed"}:
            return "resolved"

        if value in {"ongoing", "potential"}:
            return value

        return "unknown"

    def _normalize_category(self, value: str | None) -> str | None:
        if not value:
            return None

        normalized = (
            str(value)
            .strip()
            .lower()
            .replace("&", "and")
            .replace("/", " ")
        )

        normalized = " ".join(normalized.split())

        aliases = {
            "financial": "Financial",
            "operational": "Operational",
            "market": "Market",
            "regulatory and legal": "Regulatory & Legal",
            "legal and regulatory": "Regulatory & Legal",
            "regulatory legal": "Regulatory & Legal",
            "geopolitical": "Geopolitical",
            "cybersecurity and technology": "Cybersecurity & Technology",
            "cyber security and technology": "Cybersecurity & Technology",
            "technology and cybersecurity": "Cybersecurity & Technology",
        }

        return aliases.get(normalized)

    def _calculate_risk_score(
        self,
        severity: str,
        likelihood: str,
    ) -> float | None:
        severity_points = self.SEVERITY_POINTS.get(severity)
        likelihood_points = self.LIKELIHOOD_POINTS.get(likelihood)

        if severity_points is None or likelihood_points is None:
            return None

        score = (severity_points * likelihood_points / 12) * 100

        return round(score, 2)

    def _get_score_level(self, score: float | None) -> str | None:
        if score is None:
            return None

        if score < 25:
            return "Low"

        if score < 50:
            return "Moderate"

        if score < 75:
            return "High"

        return "Critical"

    def _prepare_risks(self, risks: list) -> list:
        prepared = []
        for risk in risks:
            if not isinstance(risk, dict):
                continue

            severity = self._normalize_level(risk.get("severity"))
            likelihood = self._normalize_level(risk.get("likelihood"))

            status = self._normalize_status(
                risk.get("risk_status") or risk.get("status")
            )

            # Поддерживаем оба формата:
            # categories: ["Financial", "Market"]
            # category: "Financial"
            raw_categories = risk.get("categories")

            if not isinstance(raw_categories, list):
                raw_categories = [risk.get("category")]

            categories = list(dict.fromkeys(
                normalized
                for value in raw_categories
                if (normalized := self._normalize_category(value)) is not None
            ))

            score = self._calculate_risk_score(
                severity,
                likelihood,
            )

            prepared.append({
                "risk_id": risk.get("risk_id"),
                "category": categories[0] if categories else None,
                "categories": categories,
                "original_categories": raw_categories,
                "description": risk.get("description", ""),
                "severity": severity,
                "likelihood": likelihood,
                "risk_status": status,
                "risk_score": score,
                "risk_level": self._get_score_level(score),
                "is_active": status != "resolved",
                "included_in_assessment": (
                        status != "resolved"
                        and bool(categories)
                        and score is not None
                ),
                "evidence": risk.get("evidence", []),
            })

        return prepared

    def _calculate_category(
        self,
        category: str,
        risks: list,
    ) -> dict:
        category_risks = [
            risk for risk in risks
            if category in risk["categories"]
        ]

        active_risks = [
            risk for risk in category_risks
            if risk["is_active"]
        ]

        resolved_risks = [
            risk for risk in category_risks
            if not risk["is_active"]
        ]

        scored_risks = [
            risk for risk in active_risks
            if risk["risk_score"] is not None
        ]

        unscored_risks = [
            risk for risk in active_risks
            if risk["risk_score"] is None
        ]

        if scored_risks:
            score = round(
                sum(risk["risk_score"] for risk in scored_risks)
                / len(scored_risks),
                2,
            )
        else:
            score = None

        severity_distribution = {
            level: sum(
                1 for risk in active_risks
                if risk["severity"] == level
            )
            for level in ("low", "medium", "high", "critical", "unknown")
        }

        likelihood_distribution = {
            level: sum(
                1 for risk in active_risks
                if risk["likelihood"] == level
            )
            for level in ("low", "medium", "high", "unknown")
        }

        high_critical_count = (
            severity_distribution["high"]
            + severity_distribution["critical"]
        )

        if not category_risks:
            assessment_status = "no_identified_risks"
        elif not active_risks:
            assessment_status = "only_resolved_risks"
        elif not scored_risks:
            assessment_status = "insufficient_scoring_data"
        else:
            assessment_status = "scored"

        return {
            "category": category,
            "score": score,
            "risk_level": self._get_score_level(score),
            "assessment_status": assessment_status,
            "total_risks": len(category_risks),
            "active_risks": len(active_risks),
            "resolved_risks": len(resolved_risks),
            "scored_risks": len(scored_risks),
            "unscored_risks": len(unscored_risks),
            "high_critical_risks": high_critical_count,
            "severity_distribution": severity_distribution,
            "likelihood_distribution": likelihood_distribution,
        }

    def score(self, chunks_dir: str | Path) -> dict:
        """
        Рассчитывает общий индекс рискованности компании
        и оценки по шести категориям на основе risk_profile.json.

        Результат сохраняется в risk_assessment.json.
        """

        chunks_dir = Path(chunks_dir)

        risk_profile_path = chunks_dir / "risk_profile.json"
        filing_metadata_path = chunks_dir.parent.parent / "metadata.json"
        output_path = chunks_dir / "risk_assessment.json"

        if not risk_profile_path.exists():
            raise FileNotFoundError(f"Risk profile not found: {risk_profile_path}. Run Risk Aggregation first.")

        if not filing_metadata_path.exists():
            raise FileNotFoundError(
                f"Filing metadata not found: {filing_metadata_path}"
            )

        with risk_profile_path.open("r", encoding="utf-8") as file:
            risk_profile = json.load(file)

        with filing_metadata_path.open("r", encoding="utf-8") as file:
            filing_metadata = json.load(file)

        aggregated_risks = risk_profile.get("risks", [])

        prepared_risks = self._prepare_risks(aggregated_risks)

        # Оценка каждой категории
        category_assessments = [
            self._calculate_category(category, prepared_risks)
            for category in self.CATEGORIES
        ]

        # В общий индекс входят только категории,
        # по которым удалось рассчитать оценки.
        scored_categories = [
            category for category in category_assessments
            if category["score"] is not None
        ]

        if scored_categories:
            overall_score = round(
                sum(category["score"] for category in scored_categories)
                / len(scored_categories),
                2,
            )
        else:
            overall_score = None

        total_risks = len(prepared_risks)

        active_risks = [
            risk for risk in prepared_risks
            if risk["is_active"]
        ]

        resolved_risks = [
            risk for risk in prepared_risks
            if not risk["is_active"]
        ]

        scored_active_risks = [
            risk for risk in active_risks
            if risk["included_in_assessment"]
        ]

        unscored_active_risks = [
            risk for risk in active_risks
            if not risk["included_in_assessment"]
        ]

        if active_risks:
            score_coverage = round(
                len(scored_active_risks) / len(active_risks) * 100,
                2,
            )
        else:
            score_coverage = 0.0

        high_critical_count = sum(
            1 for risk in active_risks
            if risk["severity"] in {"high", "critical"}
        )

        unclassified_risks = [
            risk for risk in prepared_risks
            if not risk["categories"]
        ]

        company = {
            "name": (
                filing_metadata.get("company")
                or filing_metadata.get("company_name")
                or risk_profile.get("company")
            ),
            "ticker": filing_metadata.get("ticker"),
            "cik": filing_metadata.get("cik"),
            "accession_number": filing_metadata.get("accession_number"),
            "form_type": filing_metadata.get("form_type"),
            "filing_date": filing_metadata.get("filing_date"),
            "period_end": filing_metadata.get("period_end"),
        }

        assessment = {
            "scoring_method": "severity_likelihood_matrix_v1",
            "scoring_formula": (
                "(severity_points * likelihood_points / 12) * 100"
            ),
            "category_aggregation": (
                "Arithmetic mean of scored active risks in each category"
            ),
            "overall_aggregation": (
                "Equal-weight arithmetic mean of scored category scores"
            ),
            "company": company,
            "overall": {
                "score": overall_score,
                "risk_level": self._get_score_level(overall_score),
                "total_risks": total_risks,
                "active_risks": len(active_risks),
                "resolved_risks": len(resolved_risks),
                "scored_active_risks": len(scored_active_risks),
                "unscored_active_risks": len(unscored_active_risks),
                "high_critical_risks": high_critical_count,
                "score_coverage_pct": score_coverage,
                "categories_included": len(scored_categories),
            },
            "categories": category_assessments,
            "risk_details": prepared_risks,
            "unclassified_risks": unclassified_risks,
            "notes": [
                "This score measures risks disclosed in the analyzed filing.",
                "It is not a probability of bankruptcy or financial failure.",
                "Risks with unknown severity or likelihood are not assigned a score.",
                "Resolved risks are excluded from the current exposure score.",
                "Categories without scored active risks are excluded from the overall average.",
                "The overall score uses equal weights for categories with available scores.",
            ],
        }

        with output_path.open("w", encoding="utf-8") as file:
            json.dump(assessment, file, ensure_ascii=False, indent=2)

        return {
            "output_path": str(output_path),
            **assessment,
        }
