import uuid
from fastapi import WebSocket
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.logging import logger
from app.models.conversation import Conversation
from app.models.message import Message
from app.models.outbox import OutboxEvent
from app.services.prompt_injection_guard import detect_prompt_injection


class ChatController:
    @staticmethod
    async def handle_message(
        websocket: WebSocket,
        data: dict,
        db: AsyncSession,
        user_id: uuid.UUID,
        on_conversation_ready=None,
    ) -> str:
        try:
            conversation_id = data.get("conversation_id")
            message_id = data.get("message_id")
            content = data["content"]
            is_new_conversation = False

            # Give the client immediate feedback while the durable outbox and
            # Kafka pipeline dispatches the message to the AI worker.
            await websocket.send_json(
                {
                    "type": "thought",
                    "node": "message_received",
                    "message": "Processing your request...",
                }
            )

            if not message_id:
                message_id = str(uuid.uuid4())

            message_id = uuid.UUID(message_id)

            if await detect_prompt_injection(content):
                await websocket.send_json(
                    {
                        "type": "error",
                        "error": "Message blocked because it may contain a prompt injection.",
                    }
                )
                return None

            if conversation_id:
                logger.info(
                    f"conversation_id exists in the payload and the id is {conversation_id}"
                )
                conversation_id = uuid.UUID(conversation_id)

                result = await db.execute(
                    select(Conversation).where(Conversation.id == conversation_id)
                )
                conversation = result.scalar_one_or_none()

                if conversation is None:
                    await websocket.send_json(
                        {
                            "type": "error",
                            "error": "Conversation not found",
                        }
                    )
                    return None

                if str(conversation.user_id) != str(user_id):
                    logger.warning(
                        f"User {user_id} attempted to post to conversation {conversation_id} owned by {conversation.user_id}"
                    )
                    await websocket.send_json(
                        {
                            "type": "error",
                            "error": "Conversation not found",
                        }
                    )
                    return None
            else:
                conversation = Conversation(user_id=user_id)
                db.add(conversation)
                await db.flush()

                conversation_id = conversation.id
                is_new_conversation = True
                logger.info(
                    f"Created new conversation {conversation_id} for user {user_id}"
                )

            # Subscribe before committing the outbox event. Otherwise the AI
            # worker can publish to Redis before the WebSocket bridge exists.
            if on_conversation_ready:
                await on_conversation_ready(str(conversation_id))

            message = Message(
                id=message_id,
                conversation_id=conversation_id,
                role="user",
                content=content,
            )
            db.add(message)
            event = OutboxEvent(
                event_type="message.created",
                conversation_id=conversation_id,
                payload={
                    "message_id": str(message_id),
                    "conversation_id": str(conversation_id),
                    "user_id": str(user_id),
                    "content": content,
                    "is_new_conversation": is_new_conversation,
                },
            )
            db.add(event)

            await db.commit()

            await websocket.send_json(
                {
                    "type": "ack",
                    "message_id": str(message_id),
                    "conversation_id": str(conversation_id),
                }
            )

            return str(conversation_id)

        except KeyError as e:
            logger.error(f"Missing required field: {e}")
            await websocket.send_json(
                {"type": "error", "error": f"Missing required field: {e}"}
            )
            return None
        except ValueError as e:
            logger.error(f"Invalid UUID format: {e}")
            await websocket.send_json({"type": "error", "error": "Invalid ID format"})
            return None
        except Exception as e:
            logger.error(f"Error handling message: {e}")
            await websocket.send_json(
                {"type": "error", "error": "Internal server error"}
            )
            await db.rollback()
            raise
