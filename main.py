"""
Task Manager - Telegram Bot Version 2
Full Claude Agent SDK integration with MCP servers
"""

import os
import asyncio
import time
import logging
from datetime import datetime
from pathlib import Path
from dataclasses import dataclass
from typing import Optional, List, Tuple

from dotenv import load_dotenv
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    filters,
    ContextTypes
)

from claude_agent_sdk import ClaudeSDKClient
from claude_agent_sdk.types import ClaudeAgentOptions
from tools.memory_manager import MemoryManager
from tools.telegram_sync import TelegramSyncService
from tools.ticktick_helper import TickTickHelper
import config


# Load environment variables
load_dotenv()

# Setup logging
logging.basicConfig(
    format=config.LOG_FORMAT,
    datefmt=config.LOG_DATE_FORMAT,
    level=logging.INFO
)
logger = logging.getLogger(__name__)


@dataclass
class ClientState:
    """State for a persistent Claude SDK client."""
    client: ClaudeSDKClient
    idle_task: Optional[asyncio.Task]


class TaskManagerBot:
    """Main bot class with Claude SDK integration."""

    def __init__(self):
        self.memory = MemoryManager()
        self.ticktick_helper = TickTickHelper()

        # Client lifecycle management
        self.clients: dict[int, ClientState] = {}
        self.conversations: dict[int, List[Tuple[str, str, float]]] = {}
        self.idle_timeout = config.IDLE_TIMEOUT_SECONDS

        # Initialize Telegram bot
        bot_token = os.getenv("TELEGRAM_BOT_TOKEN")
        self.chat_id = os.getenv("TELEGRAM_CHAT_ID")

        if not bot_token or not self.chat_id:
            raise ValueError(
                "TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID must be set in .env"
            )

        self.app = Application.builder().token(bot_token).build()

        # Initialize Telegram Sync Service (background task)
        self.sync_service = TelegramSyncService(
            bot=self.app.bot,
            authorized_user_id=self.chat_id,
            sync_interval=config.SYNC_INTERVAL_SECONDS
        )
        self.sync_task = None  # Will be started in run()

        logger.info("Task Manager Bot initialized")
        logger.info(f"System prompt: .claude/CLAUDE.md")
        logger.info(f"MCP config: .mcp.json")
        logger.info(f"Conversations RAM: ready")
        logger.info(f"Idle timeout: {self.idle_timeout}s")

    async def start_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /start command."""
        if not self._is_authorized(update):
            await update.message.reply_text("Unauthorized user.")
            return

        # Note: Nie resetujemy konwersacji - historia w plikach zostaje!

        welcome_message = (
            "🎯 **Task Manager - Morning Ritual**\n\n"
            "Dzień dobry! Jestem Twoim asystentem zarządzania zadaniami.\n\n"
            "**Jak działam:**\n"
            "1. Wyślij mi zadania na dziś (tekst lub głosówka)\n"
            "2. Pomogę Ci ustalić konkretne pierwsze kroki\n"
            "3. Stworzę plan dnia w TickTick\n\n"
            "**Przykład:**\n"
            "_\"Muszę skończyć raport, odpisać na maila, i zacząć projekt X\"_\n\n"
            "**Komendy:**\n"
            "/start - Reset rozmowy (zacznij od nowa)\n"
            "/help - Pomoc\n\n"
            "Gotowy? Wyślij mi listę zadań! 💪"
        )

        await update.message.reply_text(welcome_message, parse_mode='Markdown')

    async def help_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /help command."""
        if not self._is_authorized(update):
            return

        help_text = (
            "**Jak używać:**\n\n"
            "1️⃣ **Wyślij zadania**\n"
            "_\"Muszę skończyć prezentację, odpisać na maila, i zacząć projekt X\"_\n\n"
            "2️⃣ **Odpowiadaj na pytania**\n"
            "Zapytam o pierwszy krok dla każdego zadania.\n"
            "Pamiętaj: 5-15 minut, konkretny!\n\n"
            "3️⃣ **Wybierz strategię**\n"
            "• **A) Eat the Frog** - trudne pierwsze\n"
            "• **B) Momentum First** - quick wins pierwsze\n\n"
            "4️⃣ **Dostajesz plan**\n"
            "Wszystkie zadania trafią do TickTick!\n\n"
            "**Komendy:**\n"
            "/start - Nowa rozmowa od zera\n"
            "/help - Ta pomoc\n\n"
            "**Tips:**\n"
            "❌ Unikaj: \"Poczytam dokumentację\"\n"
            "✅ Lepiej: \"Przeczytam Quick Start i uruchomię przykład\"\n"
        )

        await update.message.reply_text(help_text, parse_mode='Markdown')

    async def handle_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle incoming text or voice messages."""
        if not self._is_authorized(update):
            await update.message.reply_text("Unauthorized user.")
            return

        user_id = update.effective_user.id

        # Send "typing" indicator
        await update.message.chat.send_action("typing")

        # Save user's message to file (via sync service)
        await self.sync_service.save_message(update.message)

        # If voice message - wait for transcription
        if update.message.voice:
            logger.info("Voice message detected - waiting for transcription...")
            # Wait for sync service to process and save transcription
            await asyncio.sleep(3)

        # Get content from saved file (with transcription if voice)
        message_text = await self.sync_service.get_latest_message_content(
            message_id=update.message.message_id,
            max_wait=10
        )

        if not message_text:
            await update.message.reply_text(
                "Przepraszam, nie udało się odczytać wiadomości. Spróbuj ponownie."
            )
            return

        logger.info(f"Message content: {message_text}")

        try:
            # Get response from Claude SDK
            logger.info("Sending to Claude SDK...")

            response_text = await self._get_claude_response(
                user_id,
                message_text
            )

            logger.info(f"Response: {response_text[:100]}...")  # Log first 100 chars

            # Send response (handle long messages)
            sent_message = None
            if len(response_text) > config.TELEGRAM_MAX_MESSAGE_LENGTH:
                # Split into chunks
                chunks = [response_text[i:i+4096] for i in range(0, len(response_text), 4096)]
                for chunk in chunks:
                    sent_message = await update.message.reply_text(chunk, parse_mode='Markdown')
            else:
                sent_message = await update.message.reply_text(response_text, parse_mode='Markdown')

            # Save bot's response to file
            if sent_message:
                await self.sync_service.save_message(sent_message)

        except Exception as e:
            logger.error(f"Error handling message: {e}", exc_info=True)

            await update.message.reply_text(
                "Przepraszam, wystąpił błąd. Spróbuj ponownie lub użyj /start żeby zresetować. 🙏"
            )

    async def _get_or_create_client(self, user_id: int) -> ClaudeSDKClient:
        """
        Get or create a persistent Claude SDK client for the user.

        Args:
            user_id: Telegram user ID

        Returns:
            ClaudeSDKClient instance
        """
        # Check if client already exists
        if user_id in self.clients:
            logger.info(f"Reusing existing client for user {user_id}")

            # CRITICAL: Cancel idle timer if exists (user sent new message)
            if self.clients[user_id].idle_task and not self.clients[user_id].idle_task.done():
                self.clients[user_id].idle_task.cancel()
                self.clients[user_id].idle_task = None
                logger.info("Cancelled idle timer (user active)")

            return self.clients[user_id].client

        # Client doesn't exist - create new
        logger.info(f"Creating new client for user {user_id}")

        # Load system context
        system_prompt_path = Path(".claude/CLAUDE.md")
        with open(system_prompt_path, "r", encoding="utf-8") as f:
            base_system_prompt = f.read()

        # MCP environment variables
        mcp_env = {
            "TICKTICK_CLIENT_ID": os.getenv("TICKTICK_CLIENT_ID", ""),
            "TICKTICK_CLIENT_SECRET": os.getenv("TICKTICK_CLIENT_SECRET", ""),
            "TICKTICK_ACCESS_TOKEN": os.getenv("TICKTICK_ACCESS_TOKEN", ""),
        }

        # Create client options
        options = ClaudeAgentOptions(
            system_prompt=base_system_prompt,
            mcp_servers=".mcp.json",
            permission_mode="bypassPermissions",
            max_turns=30,
            env=mcp_env,
        )

        # Create client
        client = ClaudeSDKClient(options=options)
        await client.connect()

        logger.info("Client connected (MCP servers ready)")

        # Save to dict
        self.clients[user_id] = ClientState(
            client=client,
            idle_task=None
        )

        # Load conversation to RAM (if not exists)
        if user_id not in self.conversations:
            logger.info("Loading conversation history from JSON...")
            try:
                conversation_messages = self.memory.load_conversation_as_messages(
                    user_id=user_id,
                    days=config.CONVERSATION_HISTORY_DAYS,
                    max_messages=config.MAX_CONVERSATION_MESSAGES
                )
                self.conversations[user_id] = conversation_messages
                logger.info(f"Loaded {len(conversation_messages)} messages from history")
            except Exception as e:
                logger.error(f"Error loading conversation history: {e}")
                self.conversations[user_id] = []

        return client

    async def _schedule_disconnect(self, user_id: int):
        """
        Schedule client disconnect after idle timeout period.

        Args:
            user_id: Telegram user ID
        """
        async def idle_disconnect():
            """Disconnect after timeout."""
            try:
                await asyncio.sleep(self.idle_timeout)

                if user_id in self.clients:
                    logger.info(f"Disconnecting user {user_id} (idle {self.idle_timeout}s)")

                    # Remove from dict without await - GC will handle cleanup
                    del self.clients[user_id]
                    logger.info(f"Client for user {user_id} removed from RAM")

                    # Conversations remain in RAM (intentional)

            except asyncio.CancelledError:
                # Timer was cancelled (user sent new message)
                logger.info(f"Idle timer cancelled for user {user_id} (new message)")
                raise
            except Exception as e:
                logger.error(f"Error in idle_disconnect: {e}")

        # Cancel previous timer if exists
        if user_id in self.clients and self.clients[user_id].idle_task:
            old_task = self.clients[user_id].idle_task
            if not old_task.done():
                old_task.cancel()
                logger.info(f"Cancelled previous idle timer for user {user_id}")

        # Start new timer
        task = asyncio.create_task(idle_disconnect())

        if user_id in self.clients:
            self.clients[user_id].idle_task = task
            logger.info(f"Idle timer started: disconnect in {self.idle_timeout}s")

    def _is_workflow_complete(self, response: str) -> bool:
        """
        Detect if response contains workflow completion markers.

        Args:
            response: Claude's response text

        Returns:
            True if workflow is complete (tasks in TickTick)
        """
        end_markers = [
            "✅ W TickTick",
            "Powodzenia! 💪",
            "Lecisz? 🚀"
        ]

        return any(marker in response for marker in end_markers)

    def _format_conversation_as_context(self, conversation: List[Tuple[str, str, float]]) -> str:
        """
        Format conversation history as readable text for Claude.

        Args:
            conversation: List of tuples [(role, content, timestamp), ...]

        Returns:
            Formatted conversation history text
        """
        # Limit to last N messages
        recent = conversation[-config.MAX_CONVERSATION_MESSAGES:] if len(conversation) > config.MAX_CONVERSATION_MESSAGES else conversation

        lines = []
        for role, content, timestamp in recent:
            dt = datetime.fromtimestamp(timestamp)
            time_str = dt.strftime("%Y-%m-%d %H:%M:%S")

            # Shorten very long messages
            display_content = content
            if len(content) > config.MAX_CONTEXT_DISPLAY_LENGTH:
                display_content = content[:config.MAX_CONTEXT_DISPLAY_LENGTH - 3] + "..."

            role_label = "User" if role == "user" else "Assistant"
            lines.append(f"[{time_str}] {role_label}: {display_content}")

        return "\n\n".join(lines)

    async def _get_claude_response(self, user_id: int, message: str) -> str:
        """
        Get response from Claude SDK using persistent client.

        Args:
            user_id: User ID for conversation tracking
            message: User's message

        Returns:
            Claude's response
        """
        # 1. Get or create client (loads history from JSON if new)
        client = await self._get_or_create_client(user_id)

        # 2. Get conversation from RAM
        conversation = self.conversations.get(user_id, [])

        # 3. Detect session status
        if conversation:
            last_msg_time = conversation[-1][2]
            time_since = time.time() - last_msg_time
            is_new_session = time_since > config.SESSION_TIMEOUT_SECONDS
            minutes_elapsed = int(time_since / 60)
        else:
            is_new_session = True
            minutes_elapsed = 0

        logger.info(f"Session: {'NEW' if is_new_session else 'CONTINUATION'} ({minutes_elapsed} min ago)")

        # 4. If client is fresh - send historical context
        if not hasattr(client, '_conversation_initialized'):
            if conversation:
                logger.info(f"Sending historical context ({len(conversation)} messages)...")

                history_text = self._format_conversation_as_context(conversation)

                context_message = f"""
[LOADING HISTORICAL CONTEXT - DO NOT RESPOND TO THESE MESSAGES, JUST REMEMBER THEM]

Below is the history of your conversation with the user from the last {len(conversation)} messages.

IMPORTANT: This is CONTEXT to remember. DO NOT generate responses to these messages - they already happened and the user already received your responses.

After this block you will receive a NEW message from the user - respond to that one normally.

---

CONVERSATION HISTORY:

{history_text}

---

[END OF HISTORICAL CONTEXT]

Confirmation: Reply briefly "Context remembered, waiting for new message."
"""

                # Send context
                await client.query(context_message)

                # Receive ACK (ignore - don't save)
                async for msg in client.receive_response():
                    pass  # Ignore ACK

                logger.info("Context loaded to client")

            # Mark as initialized
            client._conversation_initialized = True

        # 5. Przygotuj nową wiadomość (z session info)
        message_with_context = f"""
INFORMACJA O SESJI:
- Typ: {"NOWA SESJA" if is_new_session else "KONTYNUACJA"} ({minutes_elapsed} min przerwy)
- is_new_session: {is_new_session}

---

{message}
"""

        # 6. Dodaj nową wiadomość do konwersacji w RAM
        conversation.append(("user", message, time.time()))
        self.conversations[user_id] = conversation

        # 7. Send new message to Claude
        logger.info("Sending message to Claude...")
        await client.query(message_with_context)

        # 8. Receive response
        response_text = ""
        async for msg in client.receive_response():
            msg_type = type(msg).__name__

            # Ignore system messages (init, result)
            if msg_type in ['SystemMessage', 'ResultMessage']:
                continue

            # AssistantMessage with TextBlock - this is what we want!
            if hasattr(msg, 'content') and isinstance(msg.content, list):
                for block in msg.content:
                    block_type = type(block).__name__

                    # TextBlock has text
                    if block_type == 'TextBlock' and hasattr(block, 'text'):
                        response_text += block.text

        logger.info(f"Received response ({len(response_text)} chars)")

        # 9. Add response to conversation
        conversation.append(("assistant", response_text, time.time()))

        # 10. Trim conversations (keep last N pairs)
        if len(conversation) > config.MAX_CONVERSATION_MESSAGES_IN_RAM:
            self.conversations[user_id] = conversation[-config.MAX_CONVERSATION_MESSAGES_IN_RAM:]
            logger.info(f"Trimmed conversation to {config.MAX_CONVERSATION_MESSAGES_IN_RAM} messages")
        else:
            self.conversations[user_id] = conversation

        # 11. Async save to JSON (non-blocking)
        # Note: Sync service automatically saves in handle_message()

        # 12. Detect workflow end and schedule disconnect
        if self._is_workflow_complete(response_text):
            logger.info("Workflow complete - scheduling disconnect...")
            await self._schedule_disconnect(user_id)

        return response_text if response_text else "Przepraszam, nie otrzymałem odpowiedzi. Spróbuj ponownie."

    def _is_authorized(self, update: Update) -> bool:
        """Check if the user is authorized."""
        return str(update.effective_chat.id) == self.chat_id

    def setup_handlers(self):
        """Setup message handlers."""
        # Commands
        self.app.add_handler(CommandHandler("start", self.start_command))
        self.app.add_handler(CommandHandler("help", self.help_command))

        # Messages (text and voice)
        self.app.add_handler(
            MessageHandler(
                filters.TEXT & ~filters.COMMAND,
                self.handle_message
            )
        )
        self.app.add_handler(
            MessageHandler(
                filters.VOICE,
                self.handle_message
            )
        )

    async def _start_sync_service(self, application):
        """Startuje sync service jako background task"""
        self.sync_task = asyncio.create_task(self.sync_service.start())

    def run(self):
        """Start the bot."""
        self.setup_handlers()

        # Add sync service as background task
        self.app.post_init = self._start_sync_service

        logger.info("Task Manager V2 - Bot is running!")
        logger.info(f"Authorized Chat ID: {self.chat_id}")
        logger.info("Using Claude Agent SDK")
        logger.info("MCP Servers: TickTick")
        logger.info("Uses Claude Pro subscription (no API key needed)")
        logger.info("Telegram Sync Service: enabled")
        logger.info("Send a message to your bot in Telegram to begin!")

        self.app.run_polling(allowed_updates=Update.ALL_TYPES)


def main():
    """Main entry point."""
    try:
        bot = TaskManagerBot()
        bot.run()
    except KeyboardInterrupt:
        logger.info("Bot stopped by user")
    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)
        raise


if __name__ == "__main__":
    main()
