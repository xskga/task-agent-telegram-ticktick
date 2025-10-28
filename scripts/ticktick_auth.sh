#!/bin/bash
# TickTick OAuth Authentication Script
# This script properly exports credentials before running OAuth flow
# to avoid issues with special characters in Client Secret

# Load credentials from .env file
if [ -f .env ]; then
    export $(grep -v '^#' .env | xargs)
else
    echo "❌ Error: .env file not found!"
    exit 1
fi

# Verify credentials are set
if [ -z "$TICKTICK_CLIENT_ID" ] || [ -z "$TICKTICK_CLIENT_SECRET" ]; then
    echo "❌ Error: TICKTICK_CLIENT_ID or TICKTICK_CLIENT_SECRET not set in .env"
    exit 1
fi

echo "🔐 Starting TickTick OAuth flow..."
echo "📋 Client ID: $TICKTICK_CLIENT_ID"
echo ""

# Run OAuth authentication
npx -y @alexarevalo.ai/mcp-server-ticktick ticktick-auth

echo ""
echo "✅ If successful, the access token was saved to your .env file!"
echo "📝 You can now run: python main_bot.py"
