#!/bin/bash
# Check MCP OAuth tokens in local Redis
# Usage: ./scripts/check_local_mcp_tokens.sh [session_id]
#
# If no session_id is provided, scans all sessions for MCP tokens.

REDIS_HOST="${REDIS_HOST:-localhost}"
REDIS_PORT="${REDIS_PORT:-6379}"
TOKEN_KEYS=("slack_access_token" "glean_access_token" "atlassian_access_token" "gitlab_mcp_access_token" "gitlab_mcp_refresh_token" "gitlab_mcp_expires_at" "gitlab_mcp_client_id")

redis_cmd() {
    redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" "$@" 2>/dev/null
}

check_token_format() {
    local key="$1"
    local value="$2"
    if [ -z "$value" ] || [ "$value" = "(nil)" ]; then
        echo "not set"
    elif echo "$value" | grep -q '"n":' && echo "$value" | grep -q '"c":'; then
        echo "encrypted"
    elif echo "$value" | grep -qE '^xox[pboa]-'; then
        echo "UNENCRYPTED (plain token)"
    elif [[ "$key" == *"_expires_at" ]]; then
        # Unix timestamp — show human-readable expiry
        NOW=$(date +%s)
        DIFF=$(echo "$value - $NOW" | bc 2>/dev/null || echo "")
        if [ -n "$DIFF" ] && [ "$DIFF" -gt 0 ] 2>/dev/null; then
            printf "set (expires in %ss)" "$DIFF"
        elif [ -n "$DIFF" ]; then
            printf "set (EXPIRED %ss ago)" "$(echo "$DIFF * -1" | bc)"
        else
            echo "set ($value)"
        fi
    elif [[ "$key" == *"_client_id" ]]; then
        printf "set (%s...)" "${value:0:12}"
    else
        echo "unknown format"
    fi
}

if [ -n "$1" ]; then
    SESSION_ID="$1"
    echo "Session: $SESSION_ID"
    echo "---"

    USERNAME=$(redis_cmd HGET "$SESSION_ID" "username")
    echo "Username: ${USERNAME:-(not found)}"
    echo ""

    for key in "${TOKEN_KEYS[@]}"; do
        VALUE=$(redis_cmd HGET "$SESSION_ID" "$key")
        STATUS=$(check_token_format "$key" "$VALUE")
        printf "%-30s %s" "$key:" "$STATUS"
        if [ "$STATUS" = "encrypted" ]; then
            printf " (%d chars)" "${#VALUE}"
        elif [ "$STATUS" = "UNENCRYPTED (plain token)" ]; then
            printf " [%s...]" "${VALUE:0:20}"
        fi
        echo ""
    done
else
    echo "Scanning Redis for sessions with MCP tokens..."
    echo "Host: $REDIS_HOST:$REDIS_PORT"
    echo "---"

    CURSOR=0
    FOUND=0
    while true; do
        RESULT=$(redis_cmd SCAN "$CURSOR" COUNT 100)
        CURSOR=$(echo "$RESULT" | head -1)
        KEYS=$(echo "$RESULT" | tail -n +2)

        for KEY in $KEYS; do
            KEY_TYPE=$(redis_cmd TYPE "$KEY")
            [ "$KEY_TYPE" != "hash" ] && continue

            HAS_TOKEN=false
            for token_key in "${TOKEN_KEYS[@]}"; do
                VALUE=$(redis_cmd HGET "$KEY" "$token_key")
                if [ -n "$VALUE" ] && [ "$VALUE" != "(nil)" ]; then
                    if ! $HAS_TOKEN; then
                        USERNAME=$(redis_cmd HGET "$KEY" "username")
                        echo ""
                        echo "Session: $KEY"
                        echo "Username: ${USERNAME:-(unknown)}"
                        HAS_TOKEN=true
                        FOUND=$((FOUND + 1))
                    fi
                    STATUS=$(check_token_format "$token_key" "$VALUE")
                    printf "  %-30s %s\n" "$token_key:" "$STATUS"
                fi
            done
        done

        [ "$CURSOR" = "0" ] && break
    done

    echo ""
    echo "Found $FOUND session(s) with MCP tokens."
fi
