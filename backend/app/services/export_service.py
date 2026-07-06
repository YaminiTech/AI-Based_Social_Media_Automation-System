import json
import re
from typing import Any
from fastapi import Response


class ExportService:
    """
    Utility service converting database models to downloadable JSON file attachments.
    """

    @staticmethod
    def export_result_as_json_file(result: Any) -> Response:
        """
        Formats search/research result model to downloadable JSON bytes, setting correct headers.
        """
        from app.models.research_result import ResearchResult
        
        # Check if research or search model
        if isinstance(result, ResearchResult):
            export_data = {
                "answer": result.report.get("answer", ""),
                "confidence": result.confidence_score,
                "sources": result.report.get("sources", []),
                "supporting_evidence": result.report.get("supporting_evidence", []),
                "research_summary": result.report.get("answer", ""),
                "raw_data": result.report.get("raw_data", {})
            }
            query = result.query
        else:
            # SearchResult or fallback
            response_json = getattr(result, "response_json", {}) or {}
            export_data = {
                "answer": getattr(result, "answer", ""),
                "confidence": 100,
                "sources": response_json.get("sources", []),
                "supporting_evidence": [],
                "research_summary": getattr(result, "answer", ""),
                "raw_data": response_json.get("raw_data", {})
            }
            query = getattr(result, "query", "search_export")

        formatted_json = json.dumps(export_data, indent=2, default=str)

        # Sanitize filename based on query string
        clean_name = re.sub(r"[^a-zA-Z0-9\s_-]", "", query).strip()
        clean_name = clean_name.replace(" ", "_")[:30].lower()
        if not clean_name:
            clean_name = "search_export"

        filename = f"{clean_name}_result.json"

        # Headers triggering browser download dialog box
        headers = {
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Content-Type": "application/json",
        }

        return Response(
            content=formatted_json,
            media_type="application/json",
            headers=headers
        )
