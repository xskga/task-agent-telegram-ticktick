"""
Configuration constants for Task Manager Bot.
"""

# Bot settings
IDLE_TIMEOUT_SECONDS = 120  # Time before disconnecting inactive client (2 minutes)
SYNC_INTERVAL_SECONDS = 10  # Telegram sync interval
SESSION_TIMEOUT_SECONDS = 1800  # Time to consider session as "new" (30 minutes)

# Memory settings
CONVERSATION_HISTORY_DAYS = 2  # Days of conversation history to load
MAX_CONVERSATION_MESSAGES = 40  # Maximum messages to load from history
MAX_CONVERSATION_MESSAGES_IN_RAM = 60  # Maximum messages to keep in RAM (30 pairs)
MAX_CONTEXT_DISPLAY_LENGTH = 1000  # Max characters for displaying message content

# Message settings
TELEGRAM_MAX_MESSAGE_LENGTH = 4096  # Telegram's maximum message length

# Logging
LOG_FORMAT = '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
LOG_DATE_FORMAT = '%Y-%m-%d %H:%M:%S'
