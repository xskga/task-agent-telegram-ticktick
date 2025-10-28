"""
Memory management for conversation history and user knowledge base.
"""

import os
import json
import time
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional
from pathlib import Path

logger = logging.getLogger(__name__)


class MemoryManager:
    """Manages the agent's memory system."""

    def __init__(self, memory_dir: str = "memory"):
        self.memory_dir = Path(memory_dir)
        self.conversations_dir = self.memory_dir / "conversations"

        # Ensure directories exist
        self.conversations_dir.mkdir(parents=True, exist_ok=True)

    def load_conversation_context(
        self,
        user_id: int,
        days: int = 2,
        max_messages_per_day: Optional[int] = None
    ) -> str:
        """
        Ładuje kontekst konwersacji z ostatnich N dni dla Claude

        Args:
            user_id: User ID
            days: Liczba dni do załadowania (domyślnie 2: wczoraj + dziś)
            max_messages_per_day: Limit wiadomości per dzień (None = wszystkie)

        Returns:
            Sformatowany kontekst konwersacji jako tekst
        """
        today = datetime.now().date()
        conversation_text = ""

        # Iteruj przez ostatnie N dni (od najstarszego do najnowszego)
        for day_offset in range(days - 1, -1, -1):
            date = today - timedelta(days=day_offset)
            filepath = self.conversations_dir / str(user_id) / f"{date}.json"

            if not filepath.exists():
                continue

            try:
                with open(filepath, 'r', encoding='utf-8') as f:
                    data = json.load(f)

                messages = data.get("messages", [])

                # Limit messages jeśli podano
                if max_messages_per_day and len(messages) > max_messages_per_day:
                    messages = messages[-max_messages_per_day:]  # Ostatnie N

                if not messages:
                    continue

                # Header dla dnia
                day_name = self._get_day_name(date, today)
                conversation_text += f"\n## {date} ({day_name}) - {len(messages)} wiadomości\n\n"

                # Formatuj wiadomości
                for msg in messages:
                    role = "Użytkownik" if msg["from"] == "user" else "Asystent"
                    time = msg["timestamp"].split("T")[1][:5]  # HH:MM
                    content = msg["content"]
                    msg_type = msg.get("type", "text")

                    # Oznacz transkrypcje głosówek
                    if msg_type == "transcription":
                        conversation_text += f"{time} | {role} [GŁOSÓWKA]: {content}\n"
                    else:
                        conversation_text += f"{time} | {role}: {content}\n"

                    conversation_text += "\n"

            except (json.JSONDecodeError, KeyError) as e:
                logger.error(f"Error loading conversation file {filepath}: {e}")
                continue

        if not conversation_text:
            return "(Brak historii konwersacji)"

        return conversation_text.strip()

    def _get_day_name(self, date, today) -> str:
        """Return day name relative to today."""
        if date == today:
            return "Dziś"
        elif date == today - timedelta(days=1):
            return "Wczoraj"
        elif date == today - timedelta(days=2):
            return "Przedwczoraj"
        else:
            days_ago = (today - date).days
            return f"{days_ago} dni temu"

    def detect_session_status(
        self,
        user_id: int,
        threshold_minutes: int = 30
    ) -> Dict[str, any]:
        """
        Wykrywa czy to nowa sesja czy kontynuacja rozmowy.

        Args:
            user_id: User ID
            threshold_minutes: Próg w minutach definiujący nową sesję (domyślnie 30)

        Returns:
            Dict z:
            - is_new_session: bool
            - minutes_elapsed: int
            - last_message_time: str (HH:MM)
            - session_type: str ("NOWA SESJA" lub "KONTYNUACJA")
        """
        from datetime import timezone

        today = datetime.now().date()
        filepath = self.conversations_dir / str(user_id) / f"{today}.json"

        # Edge case: brak pliku = pierwsza sesja dzisiaj
        if not filepath.exists():
            return {
                "is_new_session": True,
                "minutes_elapsed": 0,
                "last_message_time": "00:00",
                "session_type": "NOWA SESJA (pierwsza dziś)"
            }

        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                data = json.load(f)

            messages = data.get("messages", [])

            # Edge case: brak wiadomości
            if not messages:
                return {
                    "is_new_session": True,
                    "minutes_elapsed": 0,
                    "last_message_time": "00:00",
                    "session_type": "NOWA SESJA (brak wiadomości)"
                }

            # Znajdź ostatnią wiadomość
            last_message = messages[-1]
            last_timestamp_str = last_message["timestamp"]

            # Parse timestamp (ISO 8601: "2025-10-26T12:24:09+00:00")
            # Handle timezone format (+00:00 -> +0000 for strptime)
            ts_str = last_timestamp_str.replace("+00:00", "+0000")

            if "." in ts_str:
                # Ma milisekundy
                last_timestamp = datetime.strptime(ts_str, "%Y-%m-%dT%H:%M:%S.%f%z")
            else:
                # Bez milisekund
                last_timestamp = datetime.strptime(ts_str, "%Y-%m-%dT%H:%M:%S%z")

            # Oblicz różnicę
            now = datetime.now(timezone.utc)
            time_diff = now - last_timestamp
            minutes_elapsed = int(time_diff.total_seconds() / 60)

            # Ustal czy nowa sesja
            is_new_session = minutes_elapsed > threshold_minutes

            # Format czasu ostatniej wiadomości
            last_time_str = last_timestamp.strftime("%H:%M")

            # Określ typ sesji
            if is_new_session:
                session_type = f"NOWA SESJA ({minutes_elapsed} min przerwy)"
            else:
                session_type = f"KONTYNUACJA ({minutes_elapsed} min temu)"

            return {
                "is_new_session": is_new_session,
                "minutes_elapsed": minutes_elapsed,
                "last_message_time": last_time_str,
                "session_type": session_type
            }

        except (json.JSONDecodeError, KeyError, ValueError) as e:
            logger.error(f"Error detecting session status: {e}")
            # Safe default: treat as new session
            return {
                "is_new_session": True,
                "minutes_elapsed": 0,
                "last_message_time": "??:??",
                "session_type": "NEW SESSION (detection error)"
            }

    def get_conversation_file_path(self, user_id: int, date) -> Path:
        """Return conversation file path for a given date."""
        user_dir = self.conversations_dir / str(user_id)
        user_dir.mkdir(parents=True, exist_ok=True)
        return user_dir / f"{date}.json"

    def load_conversation_as_messages(
        self,
        user_id: int,
        days: int = 2,
        max_messages: int = 40
    ) -> List[tuple]:
        """
        Ładuje historię konwersacji jako lista tuples dla conversations dict.

        Args:
            user_id: User ID
            days: Liczba dni do załadowania
            max_messages: Maksymalna liczba wiadomości (limit całkowity, nie per dzień)

        Returns:
            Lista tuples: [(role, content, timestamp), ...]
            role: "user" lub "assistant"
            content: tekst wiadomości
            timestamp: Unix timestamp (float)
        """
        today = datetime.now().date()
        messages = []

        # Iteruj przez ostatnie N dni (od najstarszego do najnowszego)
        for day_offset in range(days - 1, -1, -1):
            date = today - timedelta(days=day_offset)
            filepath = self.conversations_dir / str(user_id) / f"{date}.json"

            if not filepath.exists():
                continue

            try:
                with open(filepath, 'r', encoding='utf-8') as f:
                    data = json.load(f)

                day_messages = data.get("messages", [])

                for msg in day_messages:
                    role = msg["from"]  # "user" lub "assistant"
                    content = msg["content"]

                    # Parse timestamp do Unix timestamp (float)
                    timestamp_str = msg["timestamp"]
                    # Handle timezone format
                    ts_str = timestamp_str.replace("+00:00", "+0000")

                    try:
                        if "." in ts_str:
                            dt = datetime.strptime(ts_str, "%Y-%m-%dT%H:%M:%S.%f%z")
                        else:
                            dt = datetime.strptime(ts_str, "%Y-%m-%dT%H:%M:%S%z")

                        unix_timestamp = dt.timestamp()
                    except ValueError:
                        # Fallback: use current time
                        unix_timestamp = time.time()

                    messages.append((role, content, unix_timestamp))

            except (json.JSONDecodeError, KeyError) as e:
                logger.error(f"Error loading conversation file {filepath}: {e}")
                continue

        # Limit to max_messages (last N)
        if len(messages) > max_messages:
            messages = messages[-max_messages:]

        return messages

    def get_last_message_time(self, user_id: int) -> Optional[float]:
        """
        Return Unix timestamp of user's last message.

        Args:
            user_id: Telegram user ID

        Returns:
            Unix timestamp (float) or None if no messages
        """
        today = datetime.now().date()
        filepath = self.conversations_dir / str(user_id) / f"{today}.json"

        if not filepath.exists():
            return None

        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                data = json.load(f)

            messages = data.get("messages", [])

            if not messages:
                return None

            # Ostatnia wiadomość
            last_message = messages[-1]
            timestamp_str = last_message["timestamp"]

            # Parse do Unix timestamp
            ts_str = timestamp_str.replace("+00:00", "+0000")

            try:
                if "." in ts_str:
                    dt = datetime.strptime(ts_str, "%Y-%m-%dT%H:%M:%S.%f%z")
                else:
                    dt = datetime.strptime(ts_str, "%Y-%m-%dT%H:%M:%S%z")

                return dt.timestamp()
            except ValueError:
                return None

        except (json.JSONDecodeError, KeyError) as e:
            logger.error(f"Error getting last message time: {e}")
            return None
