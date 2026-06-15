#!/usr/bin/env bash

set -euo pipefail

echo "=== OmniAgent Tile Creator ==="

# Ensure we are in the omniagent-web package root
if [ ! -f "package.json" ] || ! grep -q '"name": "omniagent-web"' package.json; then
  echo "ERROR: Please run this script from the omniagent-web directory (web-app/packages/omniagent-web)."
  exit 1
fi

if ! command -v git >/dev/null 2>&1; then
  echo "ERROR: git is required to run this script."
  exit 1
fi

# Optional: allow skipping git branch & pull behaviour for local testing only
SKIP_GIT_OPERATIONS="${OMNIAGENT_TILE_SKIP_GIT:-0}"

# Find a Python interpreter for helper edits (only needed for chat tiles)
PYTHON_BIN="$(command -v python3 || command -v python || true)"

REPO_ROOT="$(git rev-parse --show-toplevel 2>/dev/null || true)"
if [ -z "$REPO_ROOT" ]; then
  echo "ERROR: This directory is not inside a git repository."
  exit 1
fi

cd "$REPO_ROOT"

if [ "$SKIP_GIT_OPERATIONS" != "1" ]; then
  echo "Checking git working tree..."
  if [ -n "$(git status --porcelain)" ]; then
    echo "ERROR: Your working tree has uncommitted changes."
    echo " - Please commit, stash, or discard local changes before running this script."
    echo " - This ensures new feature branches are always created from a clean 'master'."
    exit 1
  fi

  CURRENT_BRANCH="$(git rev-parse --abbrev-ref HEAD)"
  if [ "$CURRENT_BRANCH" != "master" ]; then
    echo "Switching to master branch..."
    git checkout master
  fi

  echo "Pulling latest master..."
  git pull --rebase origin master
else
  echo "OMNIAGENT_TILE_SKIP_GIT=1 → skipping branch switch and 'git pull'; using current branch: $(git rev-parse --abbrev-ref HEAD)"
fi

cd "web-app/packages/omniagent-web"

read -rp "Enter new tile display name (e.g. 'Test Tile'): " TILE_NAME
if [ -z "$TILE_NAME" ]; then
  echo "ERROR: Tile name cannot be empty."
  exit 1
fi

# Enforce naming convention:
# - Each word starts with a capital letter (Title Case)
# - Words are separated by single spaces only
# - No hyphens/dashes/underscores or other special characters
# - Examples of VALID names:   'Test Tile', 'Agent Support Compass'
# - Examples of INVALID names: 'test tile', 'test-tile', 'Test_Tile', 'test tile 1'
NAME_PATTERN='^[A-Z][a-zA-Z]*( [A-Z][a-zA-Z]*)*$'
if ! [[ "$TILE_NAME" =~ $NAME_PATTERN ]]; then
  echo "ERROR: Invalid tile name: '${TILE_NAME}'"
  echo
  echo "Naming convention:"
  echo "  - Use Title Case words separated by spaces only."
  echo "  - First letter of each word must be uppercase (A-Z)."
  echo "  - Only alphabetic characters are allowed (no numbers or symbols)."
  echo "  - Do NOT use hyphens, dashes, underscores, or other special characters."
  echo
  echo "Examples:"
  echo "  VALID:   'Test Tile', 'Agent Support Compass'"
  echo "  INVALID: 'test tile', 'test-tile', 'Test_Tile', 'test tile 1'"
  exit 1
fi

echo "Select tile type:"
echo "  1) Chat-like tile (Enigma-style, uses shared chat UI)"
echo "  2) Basic page tile (non-chat, simple page like Funnelytics shell)"
read -rp "Enter 1 or 2: " TILE_TYPE

if [ "$TILE_TYPE" != "1" ] && [ "$TILE_TYPE" != "2" ]; then
  echo "ERROR: Invalid choice. Please run the script again and choose 1 or 2."
  exit 1
fi

# Create a URL-friendly slug from the tile name: lower-kebab-case
TILE_SLUG_RAW="$(echo "$TILE_NAME" | tr '[:upper:]' '[:lower:]' | tr ' ' '-' )"
TILE_SLUG="$(echo "$TILE_SLUG_RAW" | tr -cd 'a-z0-9-')"

if [ -z "$TILE_SLUG" ]; then
  echo "ERROR: Could not derive a valid slug from the tile name."
  exit 1
fi

# PascalCase component name from slug
COMPONENT_BASE_NAME="$(echo "$TILE_SLUG" | sed -E 's/(^|-)([a-z])/\U\2/g')"

# Upper snake for constants
UPPER_SNAKE="$(echo "$TILE_SLUG" | tr '[:lower:]' '[:upper:]' | tr '-' '_' )"

# Date suffix for feature branch names (YYYYMMDD)
DATE_STR="$(date +%Y%m%d)"

if [ "$TILE_TYPE" = "1" ]; then
  PATH_CONST_NAME="${UPPER_SNAKE}_CHAT_PATH"
  ROUTE_PATH="/${TILE_SLUG}"
  COMPONENT_NAME="${COMPONENT_BASE_NAME}ChatPage"
  BRANCH_NAME="feature/omniagent-chat-${TILE_SLUG}-${DATE_STR}"
else
  PATH_CONST_NAME="${UPPER_SNAKE}_PATH"
  ROUTE_PATH="/${TILE_SLUG}"
  COMPONENT_NAME="${COMPONENT_BASE_NAME}Page"
  BRANCH_NAME="feature/omniagent-page-${TILE_SLUG}-${DATE_STR}"
fi

if [ "$SKIP_GIT_OPERATIONS" != "1" ]; then
  echo "Creating feature branch: ${BRANCH_NAME}"
  git checkout -b "$BRANCH_NAME"
else
  echo "OMNIAGENT_TILE_SKIP_GIT=1 → not creating a new branch; staying on current branch."
fi

ROUTE_DIR="src/routes/${TILE_SLUG}"
if [ -d "$ROUTE_DIR" ]; then
  echo "ERROR: Route directory '${ROUTE_DIR}' already exists. Aborting."
  exit 1
fi

mkdir -p "$ROUTE_DIR"

if [ "$TILE_TYPE" = "1" ]; then
  echo "Scaffolding chat-like route in ${ROUTE_DIR}/index.tsx ..."
  cat > "${ROUTE_DIR}/index.tsx" <<EOF
import type { App } from '@src/components/Chat/Sidebar';

export const ${PATH_CONST_NAME} = '${ROUTE_PATH}';

// Default app for ${TILE_NAME}
export const defaultApp: App = {
  name: '${TILE_NAME}',
  icon: (
    <span
      className="inline-flex items-center justify-center bg-blue-100 rounded-full border border-blue-200 mr-1 align-middle"
      style={{ color: '#2563EB', width: 22, height: 22 }}
    >
      {/* TODO: choose an appropriate icon for ${TILE_NAME} */}
      📊
    </span>
  ),
  active: true,
  description: 'TODO: short description for ${TILE_NAME}.',
  suggested: [
    'Example prompt 1 for ${TILE_NAME}',
    'Example prompt 2 for ${TILE_NAME}',
  ],
};

// Welcome screen configuration for ${TILE_NAME}
export const welcomeConfig = {
  agentName: '${TILE_NAME}',
  agentDescription: 'TODO: describe what ${TILE_NAME} helps users do.',
  agentIcon: '📊',
  samplePrompts: [
    {
      icon: '💡',
      text: 'Example prompt 1',
      description: 'Explain what this prompt does',
    },
    {
      icon: '📈',
      text: 'Example prompt 2',
      description: 'Explain what this prompt does',
    },
  ],
  quickActions: [
    {
      icon: '➡️',
      label: 'Quick action 1',
      action: 'Help me with ',
    },
  ],
};

// Chat route component – ChatLayout handles rendering based on route config
export default function ${COMPONENT_NAME}() {
  return null;
}
EOF
else
  echo "Scaffolding basic (non-chat) page route in ${ROUTE_DIR}/index.tsx ..."
  cat > "${ROUTE_DIR}/index.tsx" <<EOF
import React from 'react';

export const ${PATH_CONST_NAME} = '${ROUTE_PATH}';

export default function ${COMPONENT_NAME}() {
  return (
    <div className="min-h-screen flex flex-col bg-gradient-to-br from-gray-50 via-white to-gray-100 dark:from-gray-900 dark:via-gray-800 dark:to-gray-900">
      <div className="container mx-auto px-6 py-12">
        <h1 className="text-3xl font-bold text-gray-900 dark:text-white mb-4">
          ${TILE_NAME}
        </h1>
        <p className="text-gray-700 dark:text-gray-300">
          This is a new OmniAgent page created for <strong>${TILE_NAME}</strong>.
          Update this file at <code>src/routes/${TILE_SLUG}/index.tsx</code> to build your UI.
        </p>
      </div>
    </div>
  );
}
EOF
fi

if [ "$TILE_TYPE" = "1" ]; then
  # Guard: ensure we have Python available before attempting auto-wiring
  if [ -z "$PYTHON_BIN" ]; then
    echo "WARNING: python3/python not found on PATH; skipping automatic route/home/shared-chat/useChatPage wiring."
    echo "The new chat tile files were created, but you must follow the printed NEXT STEPS to wire them manually."
    exit 0
  fi

  echo "Updating router, home tiles, and chat mappings for chat-like tile..."

  SLUG_UNDERSCORE="${TILE_SLUG//-/_}"

  # 1) Update src/routes/routes.tsx: import + chat route child
  ROUTES_FILE="src/routes/routes.tsx"
  if [ -f "$ROUTES_FILE" ]; then
    "$PYTHON_BIN" <<PY
from pathlib import Path

routes_path = Path(r"$ROUTES_FILE")
text = routes_path.read_text()

import_block = "import ${COMPONENT_NAME}, { ${PATH_CONST_NAME}, defaultApp as ${SLUG_UNDERSCORE}DefaultApp, welcomeConfig as ${SLUG_UNDERSCORE}WelcomeConfig } from './${TILE_SLUG}';\\n"

if import_block not in text:
    marker = "// Funnelytics uses custom layout"
    if marker in text:
        text = text.replace(marker, import_block + marker)

route_block = """      {
        path: ${PATH_CONST_NAME},
        element: <${COMPONENT_NAME} />,
        handle: {
          chatConfig: {
            appName: '${TILE_NAME}',
            defaultAgentType: AgentType.INSIGHTS_GENERATION,
            recentSessionsKey: '${TILE_SLUG}_recent_sessions',
            adkSessionIdsKey: '${TILE_SLUG}_adk_session_ids',
            pageType: '${TILE_SLUG}',
            defaultApp: ${SLUG_UNDERSCORE}DefaultApp,
            welcomeConfig: ${SLUG_UNDERSCORE}WelcomeConfig,
          }
        }
      },

"""

marker_child = "      {\n        path: DATA_QUALITY_GENERATOR_CHAT_PATH,"
if marker_child in text and route_block not in text:
    text = text.replace(marker_child, route_block + marker_child)

routes_path.write_text(text)
PY
  fi

  # 2) Update src/routes/home/index.tsx: import + applications entry
  HOME_FILE="src/routes/home/index.tsx"
  if [ -f "$HOME_FILE" ]; then
    "$PYTHON_BIN" <<PY
from pathlib import Path

home_path = Path(r"$HOME_FILE")
text = home_path.read_text()

import_line = "import { ${PATH_CONST_NAME} } from '@src/routes/${TILE_SLUG}';\\n"

if import_line not in text:
    marker = "import { DATA_QUALITY_GENERATOR_CHAT_PATH } from '@src/routes/data-quality-generator';\\n"
    if marker in text:
        text = text.replace(marker, marker + import_line)

app_block = """
{
\tid: 999, // TODO: choose a unique numeric id
\tname: '${TILE_NAME}',
\tdescription: 'TODO: short description for ${TILE_NAME}.',
\ticon: '🧩',
\tpath: ${PATH_CONST_NAME},
\tisActive: true
},
"""

if app_block not in text:
    apps_marker = "const applications = ["
    if apps_marker in text:
        start = text.index(apps_marker)

        # Try to insert before the first hidden tile (Root Cause Analysis / hidden apps)
        still_marker = "name: 'Root Cause Analysis'"
        still_idx = text.find(still_marker, start)

        insert_index = None
        if still_idx != -1:
            # Walk backwards to find the start of that object ("{")
            brace_idx = text.rfind("{", start, still_idx)
            if brace_idx != -1:
                insert_index = brace_idx

        # Fallback: append before the closing applications array "];"
        if insert_index is None:
            close_index = text.find("];", start)
            if close_index != -1:
                insert_index = close_index

        if insert_index is not None:
            before = text[:insert_index]
            after = text[insert_index:]
            text = before + app_block + "\\n" + after

home_path.write_text(text)
PY
  fi

  # 3) Update src/routes/shared-chat/index.tsx: icon mapping
  SHARED_CHAT_FILE="src/routes/shared-chat/index.tsx"
  if [ -f "$SHARED_CHAT_FILE" ]; then
    "$PYTHON_BIN" <<PY
from pathlib import Path

shared_path = Path(r"$SHARED_CHAT_FILE")
text = shared_path.read_text()

icon_entry = "    '${TILE_NAME}': <span className=\\"text-lg\\">🧩</span>,\\n"

if icon_entry not in text:
    marker = "    'Funnelytics': <span className=\"text-lg\">📈</span>,\\n"
    if marker in text:
        text = text.replace(marker, marker + icon_entry)

shared_path.write_text(text)
PY
  fi

  # 4) Update src/hooks/useChatPage.ts: AgentType mapping
  USE_CHAT_FILE="src/hooks/useChatPage.ts"
  if [ -f "$USE_CHAT_FILE" ]; then
    "$PYTHON_BIN" <<PY
from pathlib import Path

hook_path = Path(r"$USE_CHAT_FILE")
text = hook_path.read_text()

case_block = "    case '${TILE_NAME}':\\n      return AgentType.INSIGHTS_GENERATION;\\n"

if case_block not in text:
    marker = "    case 'StatSig':\\n      return AgentType.STATSIG;\\n"
    if marker in text:
        replacement = marker + case_block
        text = text.replace(marker, replacement)

hook_path.write_text(text)
PY
  fi
fi

# Auto-wiring for basic (non-chat) tiles where Python is available
if [ "$TILE_TYPE" = "2" ] && [ -n "$PYTHON_BIN" ]; then
  echo "Updating router and home tiles for basic (non-chat) tile..."

  # 1) Update src/routes/routes.tsx: import + top-level route using HomeLayout
  ROUTES_FILE="src/routes/routes.tsx"
  if [ -f "$ROUTES_FILE" ]; then
    "$PYTHON_BIN" <<PY
from pathlib import Path

routes_path = Path(r"$ROUTES_FILE")
text = routes_path.read_text()

import_block = "import ${COMPONENT_BASE_NAME}, { ${PATH_CONST_NAME} } from './${TILE_SLUG}';\\n"

if import_block not in text:
    marker = "// Chat routes use ChatLayout with per-route handle configs"
    if marker in text:
        text = text.replace(marker, import_block + marker)

route_block = """  {
    path: ${PATH_CONST_NAME},
    element: <ProtectedRoute element={<HomeLayout />} />,
    children: [
      {
        index: true,
        element: <${COMPONENT_BASE_NAME} />,
      },
    ],
  },

"""

marker_routes = "  {\n    element: <ProtectedRoute element={<ChatLayout />} />,"
if marker_routes in text and route_block not in text:
    text = text.replace(marker_routes, route_block + marker_routes)

routes_path.write_text(text)
PY
  fi

  # 2) Update src/routes/home/index.tsx: import + applications entry
  HOME_FILE="src/routes/home/index.tsx"
  if [ -f "$HOME_FILE" ]; then
    "$PYTHON_BIN" <<PY
from pathlib import Path

home_path = Path(r"$HOME_FILE")
text = home_path.read_text()

import_line = "import { ${PATH_CONST_NAME} } from '@src/routes/${TILE_SLUG}';\\n"

if import_line not in text:
    marker = "import { DATA_QUALITY_GENERATOR_CHAT_PATH } from '@src/routes/data-quality-generator';\\n"
    if marker in text:
        text = text.replace(marker, marker + import_line)

app_block = """
{
\tid: 999, // TODO: choose a unique numeric id
\tname: '${TILE_NAME}',
\tdescription: 'TODO: short description for ${TILE_NAME}.',
\ticon: '🧩',
\tpath: ${PATH_CONST_NAME},
\tisActive: true
},
"""

if app_block not in text:
    apps_marker = "const applications = ["
    if apps_marker in text:
        start = text.index(apps_marker)

        # Try to insert before the first hidden tile (Root Cause Analysis / hidden apps)
        still_marker = "name: 'Root Cause Analysis'"
        still_idx = text.find(still_marker, start)

        insert_index = None
        if still_idx != -1:
            # Walk backwards to find the start of that object ("{")
            brace_idx = text.rfind("{", start, still_idx)
            if brace_idx != -1:
                insert_index = brace_idx

        # Fallback: append before the closing applications array "];"
        if insert_index is None:
            close_index = text.find("];", start)
            if close_index != -1:
                insert_index = close_index

        if insert_index is not None:
            before = text[:insert_index]
            after = text[insert_index:]
            text = before + app_block + "\\n" + after

home_path.write_text(text)
PY
  fi
fi

echo
echo "=== NEXT STEPS (copy-paste guidance) ==="
echo
echo "# What the script already did (frontend)"
if [ "$TILE_TYPE" = "1" ]; then
  echo "- Created chat route at src/routes/${TILE_SLUG}/index.tsx for '${TILE_NAME}'."
  if [ -n "$PYTHON_BIN" ]; then
    echo "- Registered chat route + chatConfig in src/routes/routes.tsx."
    echo "- Added home tile entry in src/routes/home/index.tsx (last active tile, before still-baking tiles)."
    echo "- Added shared-chat icon mapping in src/routes/shared-chat/index.tsx."
    echo "- Added AgentType mapping for '${TILE_NAME}' in src/hooks/useChatPage.ts."
  else
    echo "- NOTE: python3/python not found, so routes.tsx/home/shared-chat/useChatPage were NOT auto-updated."
  fi
else
  echo "- Created basic page route at src/routes/${TILE_SLUG}/index.tsx for '${TILE_NAME}'."
  if [ -n "$PYTHON_BIN" ]; then
    echo "- Registered basic page route in src/routes/routes.tsx (using HomeLayout)."
    echo "- Added home tile entry in src/routes/home/index.tsx (last active tile, before still-baking tiles)."
  else
    echo "- NOTE: python3/python not found, so routes.tsx/home were NOT auto-wired; see manual steps below."
  fi
fi

echo
echo "# What you still need to do"
if [ "$TILE_TYPE" = "1" ]; then
  cat <<EOF
NOTE: The steps below apply only to chat-based tiles created with option 1.

1) Frontend – 'src/routes/home/index.tsx':
   - Change the temporary id=999 for '${TILE_NAME}' to a unique integer.
   - Update the description and icon emoji to something user-friendly.

2) Frontend – 'src/routes/${TILE_SLUG}/index.tsx':
   - Customize 'description', 'suggested' prompts, and 'welcomeConfig' texts for '${TILE_NAME}'.

3) Backend (analytics-portal):
   - Create system prompt entry for agent_name:
       $(echo "$TILE_NAME" | tr '[:upper:]' '[:lower:]' | tr ' ' '_')
   - Add model-selection, extended-thinking and temperature permissions for this agent_name.
   - Ensure /api/system-prompts/ and related permissions endpoints return this agent so it appears in:
       - Settings → System Prompts dropdown
       - Model & temperature controls in the chat UI.

4) Run omniagent-web checks:
   - yarn lint
   - yarn test --watch=false
   - yarn build

EOF
else
  if [ -n "$PYTHON_BIN" ]; then
    cat <<EOF
NOTE: The steps below apply only to basic (non-chat) tiles created with option 2.

1) Frontend – 'src/routes/home/index.tsx':
   - Change the temporary id=999 for '${TILE_NAME}' to a unique integer.
   - Update the description and icon emoji to something user-friendly.

2) Frontend – 'src/routes/${TILE_SLUG}/index.tsx':
   - Build out/customize the page UI for '${TILE_NAME}' as needed.

3) Run omniagent-web checks:
   - yarn lint
   - yarn test --watch=false
   - yarn build

EOF
  else
    cat <<EOF
NOTE: The steps below apply only to basic (non-chat) tiles created with option 2.
python3/python was not found, so routes.tsx/home were not auto-wired.

1) Frontend routing – 'src/routes/routes.tsx':
   - Add import:
       import ${COMPONENT_BASE_NAME}, { ${PATH_CONST_NAME} } from './${TILE_SLUG}';
   - Add a new route (after the HOME route is recommended):
       {
         path: ${PATH_CONST_NAME},
         element: <ProtectedRoute element={<HomeLayout />} />,
         children: [
           {
             index: true,
             element: <${COMPONENT_BASE_NAME} />,
           },
         ],
       },

2) Frontend home tile – 'src/routes/home/index.tsx':
   - Add import:
       import { ${PATH_CONST_NAME} } from '@src/routes/${TILE_SLUG}';
   - Add a new entry at the end of active tiles (before hidden tiles):
       {
         id: 999, // choose a unique numeric id
         name: '${TILE_NAME}',
         description: 'TODO: short description for ${TILE_NAME}.',
         icon: '🧩',
         path: ${PATH_CONST_NAME},
         isActive: true,
       },

3) Customize 'src/routes/${TILE_SLUG}/index.tsx' as needed for the page UI.

4) Run omniagent-web checks:
   - yarn lint
   - yarn test --watch=false
   - yarn build

EOF
  fi
fi

echo "DONE."
