from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    conversation_id: int = Field(..., description="ID of the conversation to send message to.")
    message: str = Field(..., min_length=1, description="Content of the user message.")
    mode: Optional[str] = Field(default="search", description="Mode of research: search or research")


class Source(BaseModel):
    title: str = Field(..., description="Title of the citation source.")
    url: str = Field(..., description="Web link location.")
    description: str = Field(..., description="Excerpt snippet.")
    source_score: Optional[int] = Field(default=None, description="Quality / credibility score of source.")


class ChatResponse(BaseModel):
    answer: str = Field(..., description="The generated textual reply.")
    sources: List[Source] = Field(default=[], description="List of search reference websites.")
    raw_data: dict = Field(default={}, description="Raw scraper payload metadata.")
    raw_data_id: Optional[int] = Field(default=None, description="Database ID of the search result record.")
    confidence: Optional[int] = Field(default=None, description="Calculated confidence score.")
    supporting_evidence: Optional[List[str]] = Field(default=[], description="List of supporting evidence claims.")


class MessageResponse(BaseModel):
    id: int
    conversation_id: int
    role: str
    content: str
    created_at: datetime
    sources_json: Optional[List[dict]] = None
    raw_data_id: Optional[int] = None
    confidence: Optional[int] = None
    supporting_evidence: Optional[List[str]] = None

    class Config:
        from_attributes = True


class ConversationResponse(BaseModel):
    id: int
    title: str
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class NewConversationResponse(BaseModel):
    conversation_id: int


class SearchHistoryResponse(BaseModel):
    id: int
    query: str
    created_at: datetime

    class Config:
        from_attributes = True
