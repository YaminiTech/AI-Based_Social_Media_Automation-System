import json
import logging
from typing import List
from fastapi import APIRouter, Depends, HTTPException, status, WebSocket, WebSocketDisconnect
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.connection import get_db
from app.schemas.chat import (
    ChatRequest,
    ChatResponse,
    ConversationResponse,
    MessageResponse,
    NewConversationResponse,
    SearchHistoryResponse,
)
from app.services.openai_service import OpenAIService
from app.services.conversation_service import ConversationService
from app.services.router_service import RouterService
from app.services.search_service import SearchService
from app.services.research_service import ResearchService
from app.services.search_history_service import SearchHistoryService
from app.services.websocket_manager import WebSocketManager
from app.services.search_queue import SearchQueue, QueueItem
from app.services.cache_service import CacheService
from app.services.analytics_service import AnalyticsService

logger = logging.getLogger(__name__)
router = APIRouter()


# Service dependencies injection
def get_openai_service() -> OpenAIService:
    return OpenAIService()


def get_conversation_service(
    db: AsyncSession = Depends(get_db),
    openai_service: OpenAIService = Depends(get_openai_service),
) -> ConversationService:
    return ConversationService(db, openai_service)


def get_router_service(
    openai_service: OpenAIService = Depends(get_openai_service),
) -> RouterService:
    return RouterService(openai_service)


def get_search_service(
    openai_service: OpenAIService = Depends(get_openai_service),
) -> SearchService:
    return SearchService(openai_service)


def get_research_service(
    openai_service: OpenAIService = Depends(get_openai_service),
) -> ResearchService:
    return ResearchService(openai_service)


def get_search_history_service(
    db: AsyncSession = Depends(get_db),
) -> SearchHistoryService:
    return SearchHistoryService(db)


def get_websocket_manager() -> WebSocketManager:
    return WebSocketManager()


def get_search_queue() -> SearchQueue:
    return SearchQueue()


def get_cache_service() -> CacheService:
    return CacheService()


def get_analytics_service() -> AnalyticsService:
    return AnalyticsService()


@router.post("/new", response_model=NewConversationResponse, status_code=status.HTTP_201_CREATED)
async def create_new_chat(
    conv_service: ConversationService = Depends(get_conversation_service),
):
    """
    Creates a new conversation and returns its ID.
    """
    conversation = await conv_service.create_conversation()
    return {"conversation_id": conversation.id}


@router.post("", response_model=ChatResponse)
async def send_chat_message(
    payload: ChatRequest,
    conv_service: ConversationService = Depends(get_conversation_service),
    openai_service: OpenAIService = Depends(get_openai_service),
    router_service: RouterService = Depends(get_router_service),
    search_service: SearchService = Depends(get_search_service),
    research_service: ResearchService = Depends(get_research_service),
    history_service: SearchHistoryService = Depends(get_search_history_service),
    cache_service: CacheService = Depends(get_cache_service),
    analytics_service: AnalyticsService = Depends(get_analytics_service),
):
    """
    Standard HTTP Post Endpoint (Fallback query path).
    """
    import time
    start_time = time.time()
    
    conversation_id = payload.conversation_id
    user_prompt = payload.message

    # 1. Verify conversation exists
    conversation = await conv_service.get_conversation_by_id(conversation_id)
    if not conversation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Conversation with ID {conversation_id} not found",
        )

    # Check if OpenAI API Key is missing
    if openai_service.client.api_key == "EMPTY_API_KEY_PLACEHOLDER":
        # Save user message
        await conv_service.add_message(
            conversation_id=conversation_id, role="user", content=user_prompt
        )

        search_results = await search_service.search_agent.perform_search(user_prompt, None)
        if not search_results:
            answer = (
                "⚠️ **OpenAI API Key is missing.**\n\n"
                "I performed a search but could not retrieve any relevant web pages. Please try another query."
            )
            sources_response = []
        else:
            urls = [res["url"] for res in search_results[:5]]
            scrape_tasks = [search_service.web_scraper.scrape_url(url) for url in urls]
            import asyncio
            html_contents = await asyncio.gather(*scrape_tasks)

            scraped_sources = []
            for i, html in enumerate(html_contents):
                url = urls[i]
                if not html:
                    continue
                parsed = search_service.content_extractor.extract_content(html)
                if parsed["content"]:
                    scraped_sources.append({
                        "title": parsed["title"],
                        "url": url,
                        "content": parsed["content"]
                    })

            ranked_sources = search_service.source_ranker.rank_sources(user_prompt, scraped_sources)
            if not ranked_sources:
                ranked_sources = search_service.source_ranker.rank_sources(
                    user_prompt, 
                    [{"title": r["title"], "url": r["url"], "content": r["description"]} for r in search_results]
                )

            sources_response = []
            for idx, src in enumerate(ranked_sources):
                desc = src.get("content", "")[:180] + "..." if len(src.get("content", "")) > 180 else src.get("content", "")
                sources_response.append({
                    "title": f"[{idx + 1}] {src['title']}",
                    "url": src["url"],
                    "description": desc
                })

            answer = (
                "⚠️ **OpenAI API Key is missing.** Conversational synthesis is disabled, but live web search and scraping were completed successfully.\n\n"
                "### Real-Time Search Results:\n\n"
            )
            for idx, src in enumerate(ranked_sources[:5]):
                snippet = src.get("content", "")[:350].strip()
                answer += f"**{idx + 1}. [{src['title']}]({src['url']})**\n"
                if snippet:
                    answer += f"> {snippet}...\n\n"

        raw_data_payload = {
            "answer": answer,
            "sources": sources_response,
            "raw_data": {
                "search_query": user_prompt,
                "api_key_missing": True
            }
        }

        raw_data_id = await history_service.save_search(
            query=user_prompt,
            answer=answer,
            response_json=raw_data_payload
        )

        assistant_message = await conv_service.add_message(
            conversation_id=conversation_id, role="assistant", content=answer
        )
        if sources_response or raw_data_id:
            assistant_message.sources_json = sources_response
            assistant_message.raw_data_id = raw_data_id
            await conv_service.db.commit()

        if conversation.title == "New Conversation":
            words_query = user_prompt.split()
            conversation.title = " ".join(words_query[:4]) + ("..." if len(words_query) > 4 else "")
            await conv_service.db.commit()

        execution_time = time.time() - start_time
        await analytics_service.log_search(user_prompt, execution_time)

        return {
            "answer": answer,
            "sources": sources_response,
            "raw_data": {},
            "raw_data_id": raw_data_id,
            "confidence": None,
            "supporting_evidence": []
        }

    # Classify query routing intent
    route_intent = await router_service.determine_routing(user_prompt)
    is_deep_research = (payload.mode == "research") or route_intent in ["deep_research", "comparative_analysis", "fact_verification"]

    # Select cache key
    cache_key = f"research_cache:{user_prompt.lower().strip()}" if is_deep_research else f"search_cache:{user_prompt.lower().strip()}"
    cached_payload = await cache_service.get(cache_key)
    if cached_payload:
        logger.info(f"HTTP Cache HIT for query: '{user_prompt}'")
        
        # Save user message
        await conv_service.add_message(
            conversation_id=conversation_id, role="user", content=user_prompt
        )
        
        # Save assistant message
        assistant_message = await conv_service.add_message(
            conversation_id=conversation_id, role="assistant", content=cached_payload["answer"]
        )
        
        if is_deep_research:
            raw_data_id = await history_service.save_research(
                query=user_prompt,
                report_json=cached_payload,
                confidence_score=cached_payload.get("confidence", 80),
                sources=cached_payload.get("sources", [])
            )
        else:
            raw_data_id = await history_service.save_search(
                query=user_prompt,
                answer=cached_payload["answer"],
                response_json=cached_payload
            )
        
        if cached_payload.get("sources") or raw_data_id:
            assistant_message.sources_json = cached_payload["sources"]
            assistant_message.raw_data_id = -raw_data_id if is_deep_research else raw_data_id
            await conv_service.db.commit()
            
        return {
            "answer": cached_payload["answer"],
            "sources": cached_payload.get("sources", []),
            "raw_data": cached_payload.get("raw_data", {}),
            "raw_data_id": -raw_data_id if is_deep_research else raw_data_id,
            "confidence": cached_payload.get("confidence"),
            "supporting_evidence": cached_payload.get("supporting_evidence", [])
        }

    # Save user message
    await conv_service.add_message(
        conversation_id=conversation_id, role="user", content=user_prompt
    )

    sources = []
    raw_data = {}
    raw_data_id = None
    confidence = None
    supporting_evidence = []

    if is_deep_research:
        # Execute research flow
        research_payload = await research_service.execute_research_flow(user_prompt, force_deep=(payload.mode == "research"))
        answer = research_payload["answer"]
        sources = research_payload["sources"]
        raw_data = research_payload["raw_data"]
        confidence = research_payload.get("confidence")
        supporting_evidence = research_payload.get("supporting_evidence", [])

        # Cache result
        await cache_service.set(cache_key, research_payload, expire_seconds=3600)

        # Log results
        raw_data_id = await history_service.save_research(
            query=user_prompt,
            report_json=research_payload,
            confidence_score=confidence or 80,
            sources=sources
        )
    elif payload.mode == "search" or route_intent == "search":
        # Execute search flow
        search_payload = await search_service.execute_search_flow(user_prompt)
        answer = search_payload["answer"]
        sources = search_payload["sources"]
        raw_data = search_payload["raw_data"]

        # Cache result
        await cache_service.set(cache_key, search_payload, expire_seconds=3600)

        # Log results
        raw_data_id = await history_service.save_search(
            query=user_prompt,
            answer=answer,
            response_json=search_payload
        )
    else:
        # Fallback: static history-based completions
        history = await conv_service.get_conversation_messages(conversation_id)
        openai_messages = [{"role": msg.role, "content": msg.content} for msg in history]

        try:
            answer = await openai_service.get_chat_completion(openai_messages)
        except ValueError as e:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=str(e),
            )
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"AI completion failed: {str(e)}",
            )

    # Save assistant reply
    assistant_message = await conv_service.add_message(
        conversation_id=conversation_id, role="assistant", content=answer
    )

    # Map citations
    if sources or raw_data_id:
        assistant_message.sources_json = sources
        assistant_message.raw_data_id = -raw_data_id if is_deep_research else raw_data_id
        await conv_service.db.commit()

    # Dynamic title generation
    if conversation.title == "New Conversation":
        await conv_service.auto_generate_title(conversation_id, user_prompt)

    # Log search analytics
    execution_time = time.time() - start_time
    await analytics_service.log_search(user_prompt, execution_time)

    return {
        "answer": answer,
        "sources": sources,
        "raw_data": raw_data,
        "raw_data_id": -raw_data_id if is_deep_research else raw_data_id,
        "confidence": confidence,
        "supporting_evidence": supporting_evidence
    }


@router.websocket("/ws/{conversation_id}")
async def websocket_chat_endpoint(
    websocket: WebSocket,
    conversation_id: int,
    mode: str = "search",
    conv_service: ConversationService = Depends(get_conversation_service),
    search_service: SearchService = Depends(get_search_service),
    router_service: RouterService = Depends(get_router_service),
    history_service: SearchHistoryService = Depends(get_search_history_service),
    ws_manager: WebSocketManager = Depends(get_websocket_manager),
    search_queue: SearchQueue = Depends(get_search_queue),
    cache_service: CacheService = Depends(get_cache_service),
    analytics_service: AnalyticsService = Depends(get_analytics_service),
):
    """
    WebSocket endpoint supporting progress feedback and token streaming.
    """
    conversation = await conv_service.get_conversation_by_id(conversation_id)
    if not conversation:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    await ws_manager.connect(websocket, conversation_id)
    
    try:
        while True:
            data = await websocket.receive_text()
            payload = json.loads(data)
            message = payload.get("message", "").strip()
            if not message:
                continue

            active_mode = payload.get("mode", mode)

            queue_item = QueueItem(
                conversation_id=conversation_id,
                query=message,
                websocket_manager=ws_manager,
                conv_service=conv_service,
                search_service=search_service,
                history_service=history_service,
                analytics_service=analytics_service,
                cache_service=cache_service,
                router_service=router_service,
                mode=active_mode,
            )
            await search_queue.enqueue(queue_item)
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket, conversation_id)
    except Exception as e:
        logger.error(f"WebSocket session error: {e}", exc_info=True)
        ws_manager.disconnect(websocket, conversation_id)


@router.get("/analytics")
async def get_analytics_metrics(
    analytics_service: AnalyticsService = Depends(get_analytics_service),
):
    """
    Returns analytics summary reports.
    """
    return await analytics_service.get_metrics()


@router.get("/search-history", response_model=List[SearchHistoryResponse])
async def get_search_history(
    history_service: SearchHistoryService = Depends(get_search_history_service),
):
    """
    Returns search history logs.
    """
    return await history_service.get_history()


@router.get("/history/{conversation_id}", response_model=List[MessageResponse])
async def get_chat_history(
    conversation_id: int,
    conv_service: ConversationService = Depends(get_conversation_service),
):
    """
    Returns all messages for a specific conversation.
    """
    conversation = await conv_service.get_conversation_by_id(conversation_id)
    if not conversation:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Conversation with ID {conversation_id} not found",
        )
    messages = await conv_service.get_conversation_messages(conversation_id)
    
    # Pre-fetch all research results to avoid N+1 queries
    research_ids = [-msg.raw_data_id for msg in messages if msg.raw_data_id is not None and msg.raw_data_id < 0]
    
    research_results_map = {}
    if research_ids:
        from app.models.research_result import ResearchResult
        from sqlalchemy import select
        stmt = select(ResearchResult).where(ResearchResult.id.in_(research_ids))
        res = await conv_service.db.execute(stmt)
        for r in res.scalars().all():
            research_results_map[-r.id] = r

    response_messages = []
    for msg in messages:
        msg_dict = {
            "id": msg.id,
            "conversation_id": msg.conversation_id,
            "role": msg.role,
            "content": msg.content,
            "created_at": msg.created_at,
            "sources_json": msg.sources_json,
            "raw_data_id": msg.raw_data_id,
            "confidence": None,
            "supporting_evidence": []
        }
        
        if msg.raw_data_id in research_results_map:
            rr = research_results_map[msg.raw_data_id]
            msg_dict["confidence"] = rr.confidence_score
            msg_dict["supporting_evidence"] = rr.report.get("supporting_evidence", [])
            
        response_messages.append(msg_dict)
        
    return response_messages


@router.get("/conversations", response_model=List[ConversationResponse])
async def get_all_conversations(
    conv_service: ConversationService = Depends(get_conversation_service),
):
    """
    Returns all conversations.
    """
    return await conv_service.get_conversations()


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(
    conversation_id: int,
    conv_service: ConversationService = Depends(get_conversation_service),
):
    """
    Deletes a conversation by its ID.
    """
    success = await conv_service.delete_conversation(conversation_id)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Conversation with ID {conversation_id} not found",
        )
    return



