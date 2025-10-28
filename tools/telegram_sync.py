"""
Telegram Sync Service - synchronizes Telegram history to JSON files.
Background task fetching updates and transcribing voice messages.
"""

import os
import json
import asyncio
import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional

from telegram import Bot, Update
from telegram.error import TelegramError
import openai

logger = logging.getLogger(__name__)


class TelegramSyncService:
    """
    Background service synchronizing Telegram → JSON files.
    - Fetches updates from Telegram
    - Transcribes voice messages via OpenAI Whisper
    - Saves to memory/conversations/{user_id}/{date}.json
    """

    def __init__(
        self,
        bot: Bot,
        authorized_user_id: str,
        memory_dir: str = "memory",
        sync_interval: int = 10
    ) -> None:
        """
        Args:
            bot: Telegram Bot instance
            authorized_user_id: ID autoryzowanego użytkownika
            memory_dir: Katalog dla plików pamięci
            sync_interval: Interwał sync'u w sekundach
        """
        self.bot = bot
        self.authorized_user_id = int(authorized_user_id)
        self.sync_interval = sync_interval

        # Memory directories
        self.memory_dir = Path(memory_dir)
        self.conversations_dir = self.memory_dir / "conversations" / str(self.authorized_user_id)
        self.conversations_dir.mkdir(parents=True, exist_ok=True)

        # Sync state
        self.last_update_id: Optional[int] = None
        self.is_running = False

        # OpenAI client for Whisper
        openai_key = os.getenv("OPENAI_API_KEY")
        if not openai_key:
            logger.warning("OPENAI_API_KEY not set - voice messages won't be transcribed!")
            self.openai_client = None
        else:
            self.openai_client = openai.OpenAI(api_key=openai_key)

        logger.info("TelegramSyncService initialized")
        logger.info(f"User ID: {self.authorized_user_id}")
        logger.info(f"Conversations dir: {self.conversations_dir}")
        logger.info(f"Sync interval: {self.sync_interval}s")
        logger.info(f"Whisper API: {'enabled' if self.openai_client else 'disabled'}")

    async def start(self):
        """Dummy start - sync is now on-demand, not loop-based."""
        self.is_running = True
        logger.info("TelegramSyncService ready - will save messages on-demand")

    async def stop(self):
        """Stop the sync service."""
        self.is_running = False
        logger.info("TelegramSyncService stopped")

    async def save_message(self, message):
        """
        Zapisuje pojedynczą wiadomość do pliku (wywoływane z bot handler)

        Args:
            message: Telegram Message object
        """
        try:
            await self._process_message(message)
        except Exception as e:
            logger.error(f"Error saving message: {e}", exc_info=True)

    async def _process_message(self, message):
        """
        Przetwarza pojedynczą wiadomość i zapisuje do pliku
        """
        # Określ rolę
        from_role = "user" if message.from_user.id == self.authorized_user_id else "assistant"

        # Przygotuj message object
        message_obj = {
            "message_id": message.message_id,
            "timestamp": message.date.isoformat(),
            "from": from_role,
            "type": "text",  # default
            "content": ""
        }

        # Obsługa głosówki
        if message.voice:
            if self.openai_client:
                try:
                    # Pobierz plik głosówki
                    voice_file = await message.voice.get_file()
                    voice_bytes = await voice_file.download_as_bytearray()

                    # Transkrybuj
                    transcription = await self._transcribe_voice(voice_bytes)

                    message_obj["type"] = "transcription"
                    message_obj["content"] = transcription

                    logger.info(f"Transcribed voice message: {transcription[:50]}...")

                except Exception as e:
                    logger.error(f"Transcription failed: {e}")
                    message_obj["type"] = "transcription"
                    message_obj["content"] = "[Transcription failed]"
            else:
                message_obj["type"] = "transcription"
                message_obj["content"] = "[Voice message - Whisper API not configured]"

        # Obsługa tekstu
        elif message.text:
            message_obj["type"] = "text"
            message_obj["content"] = message.text

        # Obsługa caption (zdjęcia, dokumenty, etc.)
        elif message.caption:
            message_obj["type"] = "text"
            message_obj["content"] = message.caption

        # Zapisz do pliku dnia
        if message_obj["content"]:
            await self._append_to_day_file(
                date=message.date.date(),
                message=message_obj
            )

    async def _transcribe_voice(self, voice_bytes: bytes) -> str:
        """
        Transkrybuje głosówkę przez OpenAI Whisper API

        Args:
            voice_bytes: Bytes pliku audio

        Returns:
            Transkrypcja tekstu
        """
        if not self.openai_client:
            raise Exception("OpenAI client not initialized")

        # Zapisz tymczasowo do pliku (Whisper API wymaga pliku)
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".ogg", delete=False) as temp_file:
            temp_file.write(voice_bytes)
            temp_path = temp_file.name

        try:
            # Transkrybuj
            with open(temp_path, "rb") as audio_file:
                transcript = self.openai_client.audio.transcriptions.create(
                    model="whisper-1",
                    file=audio_file,
                    language="pl"  # Polski
                )

            return transcript.text.strip()

        finally:
            # Usuń tymczasowy plik
            if os.path.exists(temp_path):
                os.unlink(temp_path)

    async def _append_to_day_file(self, date, message: Dict):
        """
        Dodaje wiadomość do pliku dnia

        Args:
            date: Data (datetime.date)
            message: Message object do zapisania
        """
        filepath = self.conversations_dir / f"{date}.json"

        # Load lub utwórz
        if filepath.exists():
            with open(filepath, 'r', encoding='utf-8') as f:
                data = json.load(f)
        else:
            data = {
                "date": str(date),
                "user_id": self.authorized_user_id,
                "messages": []
            }

        # Sprawdź czy wiadomość już istnieje (po message_id)
        existing_ids = {msg["message_id"] for msg in data["messages"]}
        if message["message_id"] in existing_ids:
            return  # Już zapisana

        # Append
        data["messages"].append(message)
        data["last_sync"] = datetime.now().isoformat()

        # Save
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

        logger.info(f"Saved message {message['message_id']} to {filepath.name}")

    async def get_latest_message_content(self, message_id: int, max_wait: int = 10) -> Optional[str]:
        """
        Czeka aż wiadomość zostanie zsync'owana i zwraca jej content
        Używane przez bota żeby poczekać na transkrypcję głosówki

        Args:
            message_id: ID wiadomości Telegram
            max_wait: Maksymalny czas oczekiwania w sekundach

        Returns:
            Content wiadomości lub None jeśli timeout
        """
        today = datetime.now().date()
        filepath = self.conversations_dir / f"{today}.json"

        # Czekaj max_wait sekund
        for _ in range(max_wait * 2):  # Check co 0.5s
            if filepath.exists():
                try:
                    with open(filepath, 'r', encoding='utf-8') as f:
                        data = json.load(f)

                    # Znajdź wiadomość po message_id
                    for msg in reversed(data["messages"]):
                        if msg["message_id"] == message_id:
                            return msg["content"]

                except json.JSONDecodeError:
                    # Plik w trakcie zapisu, czekaj
                    pass

            await asyncio.sleep(0.5)

        return None
