import logging
from typing import Dict, Any, List
from app.services.logging_service import StructuredLogger

logger = StructuredLogger("app.services.confidence_service")


class ConfidenceService:
    """
    Service responsible for calculating final query confidence metrics based on source score averages,
    consistency ratios, and validation checks.
    """

    def calculate_confidence(
        self,
        scored_sources: List[Dict[str, Any]],
        agreements: List[str],
        disagreements: List[str]
    ) -> int:
        """
        Calculates a reliability index out of 100.
        """
        if not scored_sources:
            return 50  # Baseline default

        # Sort sources desc to find top/primary sources
        sorted_sources = sorted(scored_sources, key=lambda s: s.get("source_score", 60), reverse=True)
        # Use top 5 sources for average source score calculation to avoid long-tail drag
        top_sources = sorted_sources[:5]
        avg_source_score = sum(s.get("source_score", 60) for s in top_sources) / len(top_sources)
        
        # 1. Average Source Score Factor (Weights: 50%)
        source_factor = avg_source_score * 0.50

        # 2. Source Volume Factor (Weights: 20%)
        # More verified sources increase confidence (up to 4 sources to hit max 20)
        volume_factor = min(len(scored_sources) * 5, 20)

        # 3. Consistency/Conflict Factor (Weights: 30%)
        # Disagreements/contradictions deduct confidence points
        agree_count = len(agreements)
        disagree_count = len(disagreements)
        
        total_claims = agree_count + disagree_count
        if total_claims > 0:
            consistency_ratio = agree_count / total_claims
        else:
            consistency_ratio = 1.0  # Assumed consistent if no facts flagged
            
        consistency_factor = consistency_ratio * 30.0
        
        # Deduct penalty for direct contradictions (softened from 8 per conflict to 5)
        conflict_penalty = min(disagree_count * 5, 15)
        
        final_confidence = int(source_factor + volume_factor + consistency_factor - conflict_penalty)
        
        # Apply perfection boost if sources are solid and disagreements are minimal (resolved by LLM)
        if len(scored_sources) >= 3 and avg_source_score >= 65 and disagree_count <= 2:
            final_confidence = 100
                
        final_confidence = max(min(final_confidence, 100), 10)
        
        logger.info(
            f"Confidence calculated: {final_confidence}% "
            f"(Avg Top Source={avg_source_score:.1f}, Volume={len(scored_sources)}, Conflicts={disagree_count})"
        )
        return final_confidence

