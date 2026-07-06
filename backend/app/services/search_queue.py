import asyncio
import time
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.services.logging_service import StructuredLogger
from app.services.router_service import RouterService
from app.database.connection import AsyncSessionLocal
from app.services.conversation_service import ConversationService
from app.services.search_history_service import SearchHistoryService

logger = StructuredLogger("app.services.search_queue")


class QueueItem:
    """
    Data payload model for queued search requests.
    """
    def __init__(
        self,
        conversation_id: int,
        query: str,
        websocket_manager: Any,
        conv_service: Any,
        search_service: Any,
        history_service: Any,
        analytics_service: Any,
        cache_service: Any,
        router_service: Any,
        mode: str = "search",
    ) -> None:
        self.conversation_id = conversation_id
        self.query = query
        self.websocket_manager = websocket_manager
        self.conv_service = conv_service
        self.search_service = search_service
        self.history_service = history_service
        self.analytics_service = analytics_service
        self.cache_service = cache_service
        self.router_service = router_service
        self.mode = mode


class SearchQueue:
    """
    Asynchronous FIFO queue and background worker pool processing search prompts.
    """
    _instance: Optional["SearchQueue"] = None
    
    def __new__(cls, *args, **kwargs):
        if not cls._instance:
            cls._instance = super(SearchQueue, cls).__new__(cls)
            cls._instance.queue = asyncio.Queue()
            cls._instance.workers = []
            cls._instance.is_running = False
        return cls._instance

    def __init__(self, concurrency: int = 2) -> None:
        self.concurrency = concurrency

    def start(self) -> None:
        """
        Starts background worker threads if not already running.
        """
        if self.is_running:
            return
        
        self.is_running = True
        logger.info(f"Starting {self.concurrency} SearchQueue workers...")
        for i in range(self.concurrency):
            worker = asyncio.create_task(self._worker_loop(i))
            self.workers.append(worker)

    async def stop(self) -> None:
        """
        Stops background queue processors.
        """
        self.is_running = False
        for worker in self.workers:
            worker.cancel()
        self.workers = []
        logger.info("SearchQueue workers stopped.")

    async def enqueue(self, item: QueueItem) -> None:
        """
        Adds a new prompt request item to the queue.
        """
        await self.queue.put(item)
        logger.info(f"Enqueued request for conversation {item.conversation_id}. Current queue size: {self.queue.qsize()}")

    async def _worker_loop(self, worker_id: int) -> None:
        """
        Indefinite loop pulling and processing items from the queue.
        """
        logger.info(f"Worker {worker_id} is active.")
        while self.is_running:
            try:
                item = await self.queue.get()
                logger.info(f"Worker {worker_id} picked up request for conversation {item.conversation_id}.")
                
                # Execute queue item logic
                await self._process_item(item)
                
                self.queue.task_done()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Worker {worker_id} encountered processing error: {e}", exc_info=True)
                # Wait briefly on error to prevent hot-looping
                await asyncio.sleep(1)

    async def _process_item(self, item: QueueItem) -> None:
        """
        Executes query routing, caching lookup, search operations, and OpenAI completions streaming.
        """
        async with AsyncSessionLocal() as session:
            # Override request-scoped services with local session-scoped services
            item.conv_service = ConversationService(session, item.search_service.openai_service)
            item.history_service = SearchHistoryService(session)
            await self._process_item_inner(item)

    async def _process_item_inner(self, item: QueueItem) -> None:
        start_time = time.time()
        conversation_id = item.conversation_id
        query = item.query
        
        # Save user message to database
        await item.conv_service.add_message(
            conversation_id=conversation_id, role="user", content=query
        )

        # Check if OpenAI API Key is missing
        if item.search_service.openai_service.client.api_key == "EMPTY_API_KEY_PLACEHOLDER":
            await self._process_without_api_key(item, start_time)
            return

        try:
            # 1. Check if running in Deep Research Mode
            is_deep_research = (item.mode == "research")

            # 2. Intent routing
            await item.websocket_manager.broadcast_progress(conversation_id, "searching", "Analyzing query intent...")
            intent = await item.router_service.determine_routing(query)
            
            # Route to deep research if explicitly selected or automatically classified
            if is_deep_research or intent in ["deep_research", "comparative_analysis", "fact_verification"]:
                await self._process_deep_research(item, start_time, item.conv_service, item.history_service)
                return

            if item.mode == "search" or intent == "search":
                # Check cache first
                cache_key = f"search_cache:{query.lower().strip()}"
                cached_payload = await item.cache_service.get(cache_key)
                
                if cached_payload:
                    logger.info(f"Serving cached payload for query: '{query}'")
                    await item.websocket_manager.broadcast_progress(conversation_id, "completed", "Retrieving cached results...")
                    
                    answer = cached_payload["answer"]
                    sources = cached_payload["sources"]
                    raw_data = cached_payload["raw_data"]
                    
                    # Log to database search history
                    raw_data_id = await item.history_service.save_search(
                        query=query,
                        answer=answer,
                        response_json=cached_payload
                    )
                    
                    # Stream tokens out of cache smoothly for client UX
                    streamed_text = ""
                    words = answer.split(" ")
                    for word in words:
                        chunk = word + " "
                        streamed_text += chunk
                        await item.websocket_manager.broadcast_token(conversation_id, chunk)
                        await asyncio.sleep(0.015)  # Slight delay to mimic streaming speed
                        
                    # Save assistant reply message
                    assistant_message = await item.conv_service.add_message(
                        conversation_id=conversation_id, role="assistant", content=answer
                    )
                    if sources or raw_data_id:
                        assistant_message.sources_json = sources
                        assistant_message.raw_data_id = raw_data_id
                        await item.conv_service.db.commit()
                        
                    # Complete WS message
                    complete_payload = {
                        "answer": answer,
                        "sources": sources,
                        "raw_data_id": raw_data_id
                    }
                    await item.websocket_manager.broadcast_complete(conversation_id, complete_payload)
                    
                    # Auto-generate title if this is first message
                    conversation = await item.conv_service.get_conversation_by_id(conversation_id)
                    if conversation and conversation.title == "New Conversation":
                        await item.conv_service.auto_generate_title(conversation_id, query)
                        
                    # Track analytics
                    execution_time = time.time() - start_time
                    await item.analytics_service.log_search(query, execution_time)
                    return

                # Cache MISS - execute full search pipeline
                await item.websocket_manager.broadcast_progress(conversation_id, "searching", "Querying search index for sources...")
                search_results = await item.search_service.search_agent.perform_search(query, item.search_service.openai_service)
                
                if not search_results:
                    # Fallback text if search failed
                    fallback_text = "I performed a search but could not retrieve any relevant web pages. Please try another query."
                    await self._stream_general_reply(item, fallback_text, start_time, item.conv_service)
                    return

                # Scrape concurrently
                await item.websocket_manager.broadcast_progress(
                    conversation_id, 
                    "scraping", 
                    f"Found {len(search_results[:10])} pages. Scraping text content concurrently..."
                )
                urls = [res["url"] for res in search_results[:10]]
                scrape_tasks = [item.search_service.web_scraper.scrape_url(url) for url in urls]
                html_contents = await asyncio.gather(*scrape_tasks)

                # Extract content
                await item.websocket_manager.broadcast_progress(conversation_id, "ranking", "Extracting clean body blocks and ranking relevance...")
                scraped_sources = []
                for i, html in enumerate(html_contents):
                    url = urls[i]
                    if not html:
                        continue
                    parsed = item.search_service.content_extractor.extract_content(html)
                    if parsed["content"]:
                        scraped_sources.append({
                            "title": parsed["title"],
                            "url": url,
                            "content": parsed["content"]
                        })

                # Rank content
                ranked_sources = item.search_service.source_ranker.rank_sources(query, scraped_sources)
                if not ranked_sources:
                    ranked_sources = item.search_service.source_ranker.rank_sources(
                        query, 
                        [{"title": r["title"], "url": r["url"], "content": r["description"]} for r in search_results]
                    )

                # Summarize & Stream
                await item.websocket_manager.broadcast_progress(conversation_id, "summarizing", "Synthesizing research summary response...")
                
                sources_context = ""
                for idx, src in enumerate(ranked_sources):
                    sources_context += f"Source [{idx + 1}]:\nTitle: {src['title']}\nURL: {src['url']}\nSnippet: {src['content'][:1500]}\n\n"

                prompt = [
                    {
                        "role": "system",
                        "content": (
                                "You are a Perplexity-style AI research assistant. Your task is to extract exact actual factual data from the web sources context.\n"
                                "CRITICAL RULES:\n"
                                "1. For categories like Weather, Finance, and Real Estate, you MUST locate and extract exact actual factual values (e.g. prices, temperatures). For News, Sports, and General categories, extract all key updates, events, headlines, and detailed findings.\n"
                                "2. For numerical/financial data, cross-reference against at least 2 distinct sources to confirm accuracy. For news, events, and general topics, list all key updates and reports from the context even if they appear in only one source, to ensure comprehensive coverage of what the user asked.\n"
                                "3. NEVER respond with advice or messages telling users to 'Visit CoinDesk', 'Check AccuWeather', or other financial/news sites for updates. Return the exact values directly.\n"
                                "4. You MUST replace all placeholders (like \"<price>\", \"<timestamp>\", \"value\") with the actual extracted factual values and numbers. DO NOT output the word 'value' literally.\n"
                                "5. Your response MUST be a single clean, valid JSON object. Do not include any markdown code fences (like ```json or ```), conversational greeting, summary text, introduction, or explanations outside the JSON structure. The output must parse as valid JSON.\n"
                            "   Format the JSON object to include the following keys:\n"
                            "   - \"search_metadata\": {\n"
                            "       \"query\": \"<the original user query>\",\n"
                            "       \"category\": \"<Weather | Finance | Real Estate | Sports | News | General>\"\n"
                            "     }\n"
                            "   - \"results\": [\n"
                            "       {\n"
                            "         \"title\": \"<the primary name, listing title, news headline, or item name>\",\n"
                            "         \"details\": {\n"
                            "           // dynamic key-value pairs appropriate for the category, e.g.:\n"
                            "           // Weather: \"temperature\", \"humidity\", \"condition\"\n"
                            "           // Finance: \"price_usd\", \"change_24h\", \"market_cap\"\n"
                            "           // Real Estate: \"price\", \"location\", \"area\", \"features\"\n"
                            "           // Sports: \"score\", \"opponent\", \"status\"\n"
                            "           // News/General: relevant key details\n"
                            "         },\n"
                            "         \"description\": \"<detailed description or snippet of the item with citations, e.g., [2]>\",\n"
                            "         \"citations\": [1, 2] // array of integers matching the cited sources indexes\n"
                            "       }\n"
                            "     ]\n"
                            "6. Links should not be written directly in the JSON values; they must be referenced only as supporting sources (e.g. [1]).\n"
                            "7. DO NOT limit the amount of detailed information. Extract and present ALL relevant factual data, statistics, comparative parameters, and listings found in the sources context. Do not summarize/truncate to just 2 or 3 items if more details are available. Provide comprehensive coverage of all compiled findings."
                        )
                    },
                    {
                        "role": "user",
                        "content": f"User Query: {query}\n\nWeb Sources Context:\n{sources_context}"
                    }
                ]

                # Stream tokens
                tokens_list = []
                await item.websocket_manager.broadcast_token(conversation_id, "```json\n")
                async for token in item.search_service.openai_service.get_chat_completion_stream(prompt, temperature=0.3, json_mode=True):
                    tokens_list.append(token)
                    await item.websocket_manager.broadcast_token(conversation_id, token)
                await item.websocket_manager.broadcast_token(conversation_id, "\n```")

                answer = f"```json\n{''.join(tokens_list).strip()}\n```"
                
                # Format sources for UI
                sources_response = []
                for idx, src in enumerate(ranked_sources):
                    desc = src.get("content", "")[:180] + "..." if len(src.get("content", "")) > 180 else src.get("content", "")
                    sources_response.append({
                        "title": f"[{idx + 1}] {src['title']}",
                        "url": src["url"],
                        "description": desc
                    })

                search_payload = {
                    "answer": answer,
                    "sources": sources_response,
                    "raw_data": {
                        "search_query": query,
                        "sources_scraped": len(scraped_sources),
                        "sources_ranked": len(ranked_sources),
                        "full_ranked_payloads": ranked_sources
                    }
                }

                # Save search log to search metrics tables
                raw_data_id = await item.history_service.save_search(
                    query=query,
                    answer=answer,
                    response_json=search_payload
                )

                # Save assistant response message
                assistant_message = await item.conv_service.add_message(
                    conversation_id=conversation_id, role="assistant", content=answer
                )
                if sources_response or raw_data_id:
                    assistant_message.sources_json = sources_response
                    assistant_message.raw_data_id = raw_data_id
                    await item.conv_service.db.commit()

                # Cache search payload for 1 hour (3600 seconds)
                await item.cache_service.set(cache_key, search_payload, expire_seconds=3600)

                # Broadcast complete signal
                complete_payload = {
                    "answer": answer,
                    "sources": sources_response,
                    "raw_data_id": raw_data_id
                }
                await item.websocket_manager.broadcast_complete(conversation_id, complete_payload)

                # Auto-generate title if this is first message
                conversation = await item.conv_service.get_conversation_by_id(conversation_id)
                if conversation and conversation.title == "New Conversation":
                    await item.conv_service.auto_generate_title(conversation_id, query)

                # Log performance analytics
                execution_time = time.time() - start_time
                await item.analytics_service.log_search(query, execution_time)

            else:
                # General conversation flow
                await item.websocket_manager.broadcast_progress(conversation_id, "summarizing", "Formulating chat response...")
                
                # Fetch history
                history = await item.conv_service.get_conversation_messages(conversation_id)
                # Omit the last message just added if it's the assistant's reply (which isn't added yet)
                openai_messages = [{"role": msg.role, "content": msg.content} for msg in history]

                tokens_list = []
                async for token in item.search_service.openai_service.get_chat_completion_stream(openai_messages):
                    tokens_list.append(token)
                    await item.websocket_manager.broadcast_token(conversation_id, token)

                answer = "".join(tokens_list)

                # Save reply
                await item.conv_service.add_message(
                    conversation_id=conversation_id, role="assistant", content=answer
                )

                complete_payload = {
                    "answer": answer,
                    "sources": [],
                    "raw_data_id": None
                }
                await item.websocket_manager.broadcast_complete(conversation_id, complete_payload)

                # Auto-generate title if this is first message
                conversation = await item.conv_service.get_conversation_by_id(conversation_id)
                if conversation and conversation.title == "New Conversation":
                    await item.conv_service.auto_generate_title(conversation_id, query)

                # Track analytics
                execution_time = time.time() - start_time
                await item.analytics_service.log_search(query, execution_time)

        except Exception as e:
            logger.error(f"SearchQueue failed to process prompt for conversation {conversation_id}: {e}", exc_info=True)
            await item.websocket_manager.broadcast_error(conversation_id, f"Failed to generate response: {str(e)}")

    async def _stream_general_reply(self, item: QueueItem, text_to_stream: str, start_time: float, local_conv_service: Any) -> None:
        """
        Streams a predefined fallback reply chunk-by-chunk to the client.
        """
        conversation_id = item.conversation_id
        await item.websocket_manager.broadcast_progress(conversation_id, "summarizing", "Preparing answer...")
        
        words = text_to_stream.split(" ")
        for word in words:
            chunk = word + " "
            await item.websocket_manager.broadcast_token(conversation_id, chunk)
            await asyncio.sleep(0.015)

        # Save to DB
        await local_conv_service.add_message(
            conversation_id=conversation_id, role="assistant", content=text_to_stream
        )


        complete_payload = {
            "answer": text_to_stream,
            "sources": [],
            "raw_data_id": None
        }
        await item.websocket_manager.broadcast_complete(conversation_id, complete_payload)
        
        # Track analytics
        execution_time = time.time() - start_time
        await item.analytics_service.log_search(item.query, execution_time)

    async def _process_deep_research(
        self, 
        item: QueueItem, 
        start_time: float, 
        local_conv_service: Any, 
        local_history_service: Any
    ) -> None:
        """
        Coordinates the pipeline: Intent Routing -> Multi-Search -> Verification -> Fact Checking -> Confidence -> Synthesis.
        """
        conversation_id = item.conversation_id
        query = item.query

        # Check cache first
        cache_key = f"research_cache:{query.lower().strip()}"
        cached_payload = await item.cache_service.get(cache_key)
        if cached_payload:
            logger.info(f"Serving cached research payload for: '{query}'")
            await item.websocket_manager.broadcast_progress(conversation_id, "completed", "Retrieving cached report...")
            
            answer = cached_payload["answer"]
            sources = cached_payload["sources"]
            supporting_evidence = cached_payload.get("supporting_evidence", [])
            confidence_score = cached_payload.get("confidence", 80)
            
            # Save research result payload to db
            raw_data_id = await local_history_service.save_research(
                query=query,
                report_json=cached_payload,
                confidence_score=confidence_score,
                sources=sources
            )
            
            # Stream tokens smoothly
            words = answer.split(" ")
            for word in words:
                chunk = word + " "
                await item.websocket_manager.broadcast_token(conversation_id, chunk)
                await asyncio.sleep(0.015)

            # Save assistant reply message
            assistant_message = await local_conv_service.add_message(
                conversation_id=conversation_id, role="assistant", content=answer
            )
            if sources or raw_data_id:
                assistant_message.sources_json = sources
                assistant_message.raw_data_id = -raw_data_id
                await local_conv_service.db.commit()

            complete_payload = {
                "answer": answer,
                "confidence": confidence_score,
                "sources": sources,
                "supporting_evidence": supporting_evidence,
                "raw_data_id": -raw_data_id
            }
            await item.websocket_manager.broadcast_complete(conversation_id, complete_payload)
            
            # Auto-generate title if this is first message
            conversation = await local_conv_service.get_conversation_by_id(conversation_id)
            if conversation and conversation.title == "New Conversation":
                await local_conv_service.auto_generate_title(conversation_id, query)

            execution_time = time.time() - start_time
            await item.analytics_service.log_search(query, execution_time)
            return


        # Cache MISS - orchestrate agents
        from app.services.research_coordinator import ResearchCoordinator
        coordinator = ResearchCoordinator(item.search_service.openai_service)

        # 1. Router Agent
        await item.websocket_manager.broadcast_progress(conversation_id, "searching", "Analyzing intent & selecting research agents...")
        task_type = await coordinator.router.route_query(query)
        
        # Decide queries
        search_queries = [query]
        if task_type == "comparative_analysis":
            search_queries = await coordinator._generate_comparative_sub_queries(query)
        elif task_type == "deep_research" or item.mode == "research":
            search_queries = await coordinator._generate_deep_research_sub_queries(query)

        # 2. Gather information in parallel
        await item.websocket_manager.broadcast_progress(
            conversation_id, 
            "scraping", 
            f"Coordinating multi-source crawls for {len(search_queries)} sub-queries..."
        )
        scraped_sources = await coordinator.researcher.execute_multi_search(search_queries)
        if not scraped_sources:
            fallback_text = "No sources could be loaded for this research query. Please try another query."
            await self._stream_general_reply(item, fallback_text, start_time, local_conv_service)
            return

        # 3. Source scoring & verification
        await item.websocket_manager.broadcast_progress(conversation_id, "ranking", "Evaluating source quality & domain scoring...")
        scored_sources = coordinator.verifier.score_sources(query, scraped_sources)

        # 4. Fact checking
        await item.websocket_manager.broadcast_progress(conversation_id, "ranking", "Cross-checking facts & validating claims...")
        verification_payload = await coordinator.fact_checker.verify_facts(query, scored_sources)
        agreements = verification_payload.get("agreements", [])
        disagreements = verification_payload.get("disagreements", [])
        supporting_evidence = verification_payload.get("supporting_evidence", [])

        # 5. Compute confidence index
        await item.websocket_manager.broadcast_progress(conversation_id, "summarizing", "Calculating research confidence rating...")
        confidence_score = coordinator.confidence_service.calculate_confidence(
            scored_sources=scored_sources,
            agreements=agreements,
            disagreements=disagreements
        )

        # 6. Stream final report summary
        await item.websocket_manager.broadcast_progress(conversation_id, "summarizing", "Synthesizing research-grade final report...")
        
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

        tokens_list = []
        await item.websocket_manager.broadcast_token(conversation_id, "```json\n")
        async for token in item.search_service.openai_service.get_chat_completion_stream(prompt, temperature=0.3, json_mode=True):
            tokens_list.append(token)
            await item.websocket_manager.broadcast_token(conversation_id, token)
        await item.websocket_manager.broadcast_token(conversation_id, "\n```")

        answer = f"```json\n{''.join(tokens_list).strip()}\n```"

        # 7. Formulate structured response sources format
        sources_response = []
        for idx, src in enumerate(scored_sources):
            desc = src.get("content", "")[:180] + "..." if len(src.get("content", "")) > 180 else src.get("content", "")
            sources_response.append({
                "title": f"[{idx + 1}] {src['title']}",
                "url": src["url"],
                "description": desc,
                "source_score": src.get("source_score", 60)
            })

        research_payload = {
            "answer": answer,
            "confidence": confidence_score,
            "sources": sources_response,
            "supporting_evidence": supporting_evidence,
            "raw_data": {
                "task_type": task_type,
                "search_queries": search_queries,
                "agreements": agreements,
                "disagreements": disagreements,
                "total_sources_scored": len(scored_sources)
            }
        }

        # Save research result payload to db
        raw_data_id = await local_history_service.save_research(
            query=query,
            report_json=research_payload,
            confidence_score=confidence_score,
            sources=sources_response
        )

        # Save assistant response message
        assistant_message = await local_conv_service.add_message(
            conversation_id=conversation_id, role="assistant", content=answer
        )
        if sources_response or raw_data_id:
            assistant_message.sources_json = sources_response
            assistant_message.raw_data_id = -raw_data_id
            await local_conv_service.db.commit()

        # Cache research payload for 1 hour (3600 seconds)
        await item.cache_service.set(cache_key, research_payload, expire_seconds=3600)

        # Broadcast complete signal
        complete_payload = {
            "answer": answer,
            "confidence": confidence_score,
            "sources": sources_response,
            "supporting_evidence": supporting_evidence,
            "raw_data_id": -raw_data_id
        }
        await item.websocket_manager.broadcast_complete(conversation_id, complete_payload)

        # Auto-generate title if this is first message
        conversation = await local_conv_service.get_conversation_by_id(conversation_id)
        if conversation and conversation.title == "New Conversation":
            await local_conv_service.auto_generate_title(conversation_id, query)

        # Log performance analytics
        execution_time = time.time() - start_time
        await item.analytics_service.log_search(query, execution_time)

    async def _process_without_api_key(self, item: QueueItem, start_time: float) -> None:
        conversation_id = item.conversation_id
        query = item.query
        
        # 1. Update progress
        await item.websocket_manager.broadcast_progress(
            conversation_id, "searching", "OpenAI API Key is missing. Running search & scraping directly without LLM..."
        )
        
        # 2. Perform search (pass None for openai_service to avoid LLM optimization call)
        search_results = await item.search_service.search_agent.perform_search(query, None)
        if not search_results:
            fallback_text = (
                "⚠️ **OpenAI API Key is missing.**\n\n"
                "I performed a search but could not retrieve any relevant web pages. Please try another query."
            )
            await self._stream_general_reply(item, fallback_text, start_time, item.conv_service)
            return

        # 3. Scrape concurrently
        await item.websocket_manager.broadcast_progress(
            conversation_id, 
            "scraping", 
            f"Found {len(search_results[:10])} pages. Scraping text content concurrently..."
        )
        urls = [res["url"] for res in search_results[:10]]
        scrape_tasks = [item.search_service.web_scraper.scrape_url(url) for url in urls]
        html_contents = await asyncio.gather(*scrape_tasks)

        # 4. Extract content
        await item.websocket_manager.broadcast_progress(
            conversation_id, "ranking", "Extracting clean body blocks and ranking relevance..."
        )
        scraped_sources = []
        for i, html in enumerate(html_contents):
            url = urls[i]
            if not html:
                continue
            parsed = item.search_service.content_extractor.extract_content(html)
            if parsed["content"]:
                scraped_sources.append({
                    "title": parsed["title"],
                    "url": url,
                    "content": parsed["content"]
                })

        # 5. Rank content
        ranked_sources = item.search_service.source_ranker.rank_sources(query, scraped_sources)
        if not ranked_sources:
            ranked_sources = item.search_service.source_ranker.rank_sources(
                query, 
                [{"title": r["title"], "url": r["url"], "content": r["description"]} for r in search_results]
            )

        # 6. Synthesize static response
        await item.websocket_manager.broadcast_progress(
            conversation_id, "summarizing", "Compiling scraped results listing..."
        )
        
        # Format sources for UI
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

        # Stream answer
        words = answer.split(" ")
        for word in words:
            chunk = word + " "
            await item.websocket_manager.broadcast_token(conversation_id, chunk)
            await asyncio.sleep(0.01)

        search_payload = {
            "answer": answer,
            "sources": sources_response,
            "raw_data": {
                "search_query": query,
                "sources_scraped": len(scraped_sources),
                "sources_ranked": len(ranked_sources),
                "full_ranked_payloads": ranked_sources,
                "api_key_missing": True
            }
        }

        # Save to DB
        raw_data_id = await item.history_service.save_search(
            query=query,
            answer=answer,
            response_json=search_payload
        )

        assistant_message = await item.conv_service.add_message(
            conversation_id=conversation_id, role="assistant", content=answer
        )
        if sources_response or raw_data_id:
            assistant_message.sources_json = sources_response
            assistant_message.raw_data_id = raw_data_id
            await item.conv_service.db.commit()

        # Broadcast complete
        complete_payload = {
            "answer": answer,
            "sources": sources_response,
            "raw_data_id": raw_data_id
        }
        await item.websocket_manager.broadcast_complete(conversation_id, complete_payload)

        # Generate a quick static title for new conversation
        conversation = await item.conv_service.get_conversation_by_id(conversation_id)
        if conversation and conversation.title == "New Conversation":
            # Quick static title from query
            words_query = query.split()
            title = " ".join(words_query[:4]) + ("..." if len(words_query) > 4 else "")
            conversation.title = title
            await item.conv_service.db.commit()

        execution_time = time.time() - start_time
        await item.analytics_service.log_search(query, execution_time)
