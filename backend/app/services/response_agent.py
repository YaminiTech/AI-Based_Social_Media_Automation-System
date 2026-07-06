import logging
from typing import Dict, Any, List
from app.services.openai_service import OpenAIService
from app.services.logging_service import StructuredLogger

logger = StructuredLogger("app.services.response_agent")


class ResponseAgent:
    """
    Agent responsible for synthesizing the final research-grade report answers,
    combining findings, sources context, and evidence points.
    """

    def __init__(self, openai_service: OpenAIService) -> None:
        self.openai_service = openai_service

    async def generate_report(
        self,
        query: str,
        scored_sources: List[Dict[str, Any]],
        agreements: List[str],
        disagreements: List[str],
        supporting_evidence: List[str],
        confidence_score: int,
        task_type: str
    ) -> str:
        """
        Synthesizes the final textual research summary.
        """
        logger.info(f"Synthesizing report for task type: {task_type}")

        sources_context = ""
        for idx, src in enumerate(scored_sources):
            sources_context += f"Source [{idx + 1}] (Credibility: {src.get('source_score', 60)}):\nTitle: {src['title']}\nSnippet: {src['content'][:1200]}\n\n"

        agreements_str = "\n".join(f"- {a}" for a in agreements)
        disagreements_str = "\n".join(f"- {d}" for d in disagreements)
        evidence_str = "\n".join(f"- {e}" for e in supporting_evidence)

        prompt = [
            {
                "role": "system",
                "content": (
                    "You are a Senior Response Agent. Your role is to write a detailed, professional, research-grade final report answering the query.\n"
                    "RULES:\n"
                    "1. Rely strictly on the facts from the provided sources context, agreements, and evidence. Do not invent details.\n"
                    "2. Cite your sources inline using numbers matching the source index, e.g. [1], [2], placed at the end of statements they support.\n"
                    "3. Your response MUST be a single clean, valid JSON object. Do not include any markdown code fences (like ```json or ```), conversational greeting, summary text, introduction, or explanations outside the JSON structure. The output must parse as valid JSON.\n"
                    "   Format the JSON object to include the following keys:\n"
                    "   - \"report_metadata\": {\n"
                    "       \"query\": \"<the original user query>\",\n"
                    "       \"task_type\": \"<deep_research | comparative_analysis | fact_verification>\",\n"
                    "       \"confidence_score\": <numeric confidence score, e.g. 85>\n"
                    "     }\n"
                    "   - \"key_findings\": [\n"
                    "       {\n"
                    "         \"topic\": \"<the topic name or title of the finding>\",\n"
                    "         \"description\": \"<detailed analysis with citations, e.g., [2]>\",\n"
                    "         \"supporting_evidence\": [\"<specific fact or metric>\"],\n"
                    "         \"citations\": [2]\n"
                    "       }\n"
                    "     ]\n"
                    "   - \"factual_agreements\": [\n"
                    "       \"<confirmed factual claims agreed upon by multiple sources with citations, e.g. [1][3]>\"\n"
                    "     ]\n"
                    "   - \"factual_disagreements\": [\n"
                    "       \"<contradictory claims or conflicting metrics reported across sources with citations, e.g. [2] vs [4]>\"\n"
                    "     ]\n"
                    "4. Links should not be written directly in the JSON values; they must be referenced only as supporting sources (e.g. [1]).\n"
                    "5. DO NOT limit the amount of detailed information. Extract and present ALL relevant factual data, statistics, comparative parameters, and listings found in the sources context. Do not summarize/truncate to just 2 or 3 items if more details are available. Provide comprehensive coverage of all compiled findings."
                )
            },
            {
                "role": "user",
                "content": (
                    f"User Query: {query}\n\n"
                    f"Task Type: {task_type}\n"
                    f"Confidence Score: {confidence_score}%\n\n"
                    f"Factual Agreements:\n{agreements_str}\n\n"
                    f"Factual Disagreements/Contradictions:\n{disagreements_str}\n\n"
                    f"Supporting Evidence:\n{evidence_str}\n\n"
                    f"Web Sources Context:\n{sources_context}"
                )
            }
        ]

        try:
            report_text = await self.openai_service.get_chat_completion(prompt, temperature=0.3, json_mode=True)
            report_text = f"```json\n{report_text.strip()}\n```"
            logger.info("Final report synthesized successfully.")
            return report_text
        except Exception as e:
            logger.error(f"Failed to generate final report text: {e}")
            return f"I gathered and verified research inputs but encountered an error synthesizing the final report: {str(e)}"
