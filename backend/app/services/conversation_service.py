import logging
from typing import List, Optional
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.conversation import Conversation
from app.models.message import Message
from app.services.openai_service import OpenAIService

logger = logging.getLogger(__name__)


class ConversationService:
    """
    Service class managing conversation state, message logs, and automatic titles.
    """

    def __init__(self, db: AsyncSession, openai_service: OpenAIService) -> None:
        self.db = db
        self.openai_service = openai_service

    async def create_conversation(self, title: str = "New Conversation") -> Conversation:
        """
        Creates a new conversation record.
        """
        conversation = Conversation(title=title)
        self.db.add(conversation)
        await self.db.commit()
        await self.db.refresh(conversation)
        return conversation

    async def get_conversations(self) -> List[Conversation]:
        """
        Retrieves all conversations sorted by latest activity (updated_at desc).
        """
        stmt = select(Conversation).order_by(Conversation.updated_at.desc())
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def get_conversation_by_id(self, conversation_id: int) -> Optional[Conversation]:
        """
        Finds a single conversation by primary key.
        """
        stmt = select(Conversation).where(Conversation.id == conversation_id)
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_conversation_messages(self, conversation_id: int) -> List[Message]:
        """
        Retrieves all messages for a specific conversation in chronological order.
        """
        stmt = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.asc())
        )
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def add_message(self, conversation_id: int, role: str, content: str) -> Message:
        """
        Saves a chat message and updates the updated_at timestamp on the conversation.
        """
        conversation = await self.get_conversation_by_id(conversation_id)
        if not conversation:
            raise ValueError(f"Conversation with ID {conversation_id} does not exist.")

        message = Message(conversation_id=conversation_id, role=role, content=content)
        self.db.add(message)
        
        # Touch updated_at timestamp
        conversation.updated_at = func.now()
        
        await self.db.commit()
        await self.db.refresh(message)
        return message

    async def auto_generate_title(self, conversation_id: int, first_user_message: str) -> None:
        """
        Uses OpenAI to generate a short title summarizing the user's initial message.
        Falls back to a cropped snippet of the message if the API fails.
        """
        conversation = await self.get_conversation_by_id(conversation_id)
        if not conversation or conversation.title != "New Conversation":
            return

        try:
            prompt = [
                {
                    "role": "system",
                    "content": (
                        "You are a helpful assistant. Generate a brief title (3-5 words, no quotation marks) "
                        "summarizing the user's message. Reply ONLY with the title."
                    ),
                },
                {"role": "user", "content": first_user_message},
            ]
            generated_title = await self.openai_service.get_chat_completion(
                prompt, temperature=0.5
            )
            title = generated_title.strip().strip('"').strip("'")
            if len(title) > 50:
                title = title[:47] + "..."
        except Exception as e:
            logger.warning(f"Failed to generate title via OpenAI: {e}. Falling back to text snippet.")
            title = first_user_message[:40] + "..." if len(first_user_message) > 40 else first_user_message

        conversation.title = title
        await self.db.commit()

    async def delete_conversation(self, conversation_id: int) -> bool:
        """
        Deletes a conversation record and all its associated messages.
        """
        conversation = await self.get_conversation_by_id(conversation_id)
        if not conversation:
            return False
            
        await self.db.delete(conversation)
        await self.db.commit()
        return True

