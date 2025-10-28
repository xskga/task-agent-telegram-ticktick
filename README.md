# Task Manager Bot

Intelligent AI agent for structured daily task planning via Telegram, built with Claude Agent SDK and TickTick integration.

## Overview

Task Manager is a Telegram bot powered by Claude AI that helps users organize and execute daily tasks efficiently. It breaks down complex tasks into actionable steps, suggests optimal task ordering strategies, and automatically syncs with TickTick for seamless task management.

**Key Features:**
- Automatic task classification (simple, normal, project-level)
- Intelligent first-step decomposition to prevent analysis paralysis
- Context-aware strategy recommendations (Eat the Frog vs Momentum First)
- Voice message transcription (OpenAI Whisper)
- Persistent conversation history with no message limits
- TickTick integration via MCP protocol

## Tech Stack

- **Python 3.10+** with async/await
- **[Claude Agent SDK](https://github.com/anthropics/claude-code)** - Latest AI agent capabilities
- **[python-telegram-bot](https://github.com/python-telegram-bot/python-telegram-bot) 21.0+** - Telegram Bot API
- **[TickTick MCP Server](https://github.com/modelcontextprotocol/servers)** - Task management via Model Context Protocol
- **OpenAI Whisper API** - Voice transcription
- **File-based persistence** - JSON storage for conversation history

## Quick Start

### Prerequisites

- Python 3.10+
- Node.js (for MCP servers)
- Telegram Bot Token ([create via @BotFather](https://t.me/botfather))
- TickTick Account
- Claude Pro subscription OR Anthropic API key
- OpenAI API key (for voice transcription)

### Installation

```bash
# Clone repository
git clone https://github.com/xskga/task-bot-telegram-ticktick-agent.git
cd task-bot-telegram-ticktick-agent

# Run setup script
chmod +x setup.sh
./setup.sh

# OR manual setup:
python3 -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt

# Configure credentials
cp .env.example .env
# Edit .env with your credentials
```

### Configuration

Create `.env` file with:

```env
# Telegram Bot
TELEGRAM_BOT_TOKEN=your-telegram-bot-token
TELEGRAM_CHAT_ID=your-telegram-chat-id

# TickTick Integration
TICKTICK_CLIENT_ID=your-client-id
TICKTICK_CLIENT_SECRET=your-client-secret
TICKTICK_ACCESS_TOKEN=your-access-token

# OpenAI (for voice transcription)
OPENAI_API_KEY=sk-your-openai-api-key

# Optional: Anthropic API (uses Claude Pro if not set)
# ANTHROPIC_API_KEY=sk-ant-api03-your-key
```

See `SETUP_CREDENTIALS.md` for detailed setup instructions.

### Running

```bash
source venv/bin/activate
python main.py
```

Expected output:
```
Task Manager V2 - Bot is running!
Uses Claude Pro/Max subscription (no API key needed)
Send a message to your bot in Telegram to begin!
```

## Usage

### Basic Workflow

1. **Send tasks** to bot (text or voice):
   ```
   Muszę skończyć raport, odpisać na maila, i zacząć projekt X
   ```

2. **Bot classifies tasks** automatically:
   - **Ultra simple** (<5 min): Immediate creation, no interview
   - **Normal** (15-30 min): Prompts for actionable first step
   - **Projects** (>30 min): Plans checkpoints in ~30 min blocks

3. **Bot proposes strategy**:
   - **Eat the Frog**: Hard tasks first (high energy morning)
   - **Momentum First**: Quick wins first (fatigue detection)

4. **Tasks created in TickTick** with structured subtasks/checkpoints

### Commands

- `/start` - Welcome and instructions
- `/help` - Usage guide

## Architecture

### System Design

```
┌─────────────┐     ┌──────────────┐     ┌─────────────┐
│  Telegram   │────▶│  Main Bot    │────▶│   Claude   │
│    User     │     │  (main.py)   │     │ Agent SDK   │
└─────────────┘     └──────────────┘     └─────────────┘
                           │                      │
                           │                      ▼
                    ┌──────▼──────┐      ┌─────────────┐
                    │   Memory    │      │  TickTick   │
                    │  (JSON)     │      │  MCP Server │
                    └─────────────┘      └─────────────┘
```

### Core Components

- **`main.py`**: Bot entry point, Telegram handlers, Claude SDK lifecycle management
- **`.claude/CLAUDE.md`**: System prompt defining agent behavior and decision logic
- **`tools/memory_manager.py`**: Conversation persistence and history loading
- **`tools/telegram_sync.py`**: Message processing and voice transcription
- **`tools/ticktick_helper.py`**: TickTick context formatting
- **`config.py`**: Configuration constants

### Data Flow

1. User sends message → Telegram
2. Bot saves to JSON via `telegram_sync.py`
3. Bot loads conversation history → `memory_manager.py`
4. Bot sends context to Claude SDK
5. Claude processes and calls MCP tools → creates TickTick tasks
6. Bot replies to user → conversation continues

## Project Structure

```
task-bot-telegram-ticktick-agent/
├── .claude/
│   ├── CLAUDE.md          # System prompt
│   └── settings.json      # Model configuration
├── .mcp.json              # MCP server configuration
├── memory/
│   └── conversations/     # Conversation history by user_id/date
├── tools/
│   ├── memory_manager.py
│   ├── telegram_sync.py
│   └── ticktick_helper.py
├── config.py              # Configuration constants
├── main.py                # Bot entry point
├── requirements.txt
└── README.md
```

## Development

### Testing

```bash
# Run bot with debug logging
python main.py
```

### Key Technical Notes

**TickTick MCP Integration:**
- Credentials passed via `env` parameter in `ClaudeAgentOptions`
- Permission mode: `bypassPermissions` (auto-accept MCP tools)

**Conversation Context:**
- RAM-based: `conversations` dict per user
- File-based: JSON files in `memory/conversations/{user_id}/{date}.json`
- Loads last 2 days on session start
- Session detection: >30 min gap = new session

**Voice Transcription:**
- Telegram voice → `.ogg` file → OpenAI Whisper API (`whisper-1`, language: `pl`)

## Task Optimization Patterns

The agent detects and optimizes common anti-patterns:

| Pattern | Before | After |
|---------|--------|-------|
| **Over-analysis** | "I'll read the whole documentation first" | "Read Quick Start and run hello world" |
| **Over-planning** | "Design the full system architecture" | "Draw 3 boxes: frontend, backend, database" |
| **Too big steps** | "Complete the entire presentation" | "Open template and write 3-slide outline" |

## Known Limitations

- Multi-user support works but not extensively tested
- Designed primarily for single-user personal task management
- TickTick MCP connection requires valid OAuth tokens (expires periodically)

## Roadmap

**Current (v3):**
- ✅ Intelligent task classification
- ✅ File-based conversation context
- ✅ Voice transcription
- ✅ TickTick integration

**Future:**
- Task completion tracking
- Pattern detection over weeks
- Proactive check-ins
- Calendar integration
- Pomodoro timer

## License

MIT License - see [LICENSE](LICENSE) file

## Credits

- [Claude Agent SDK](https://github.com/anthropics/claude-code) - Anthropic
- [TickTick MCP Server](https://github.com/modelcontextprotocol/servers) - @alexarevalo.ai
- [python-telegram-bot](https://github.com/python-telegram-bot/python-telegram-bot) - python-telegram-bot team

---

**Note:** This is a personal productivity tool. For production use, consider adding authentication, rate limiting, and error monitoring.
