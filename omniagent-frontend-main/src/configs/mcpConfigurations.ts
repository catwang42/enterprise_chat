/**
 * MCP CONFIGURATIONS (DEPRECATED)
 *
 * ⚠️ This file is now deprecated. All MCP configurations are managed by the backend.
 *
 * 🔄 Migration Notes:
 * - DEFAULT_MCP_STATE has been removed - backend provides defaults per agent
 * - CONFIG_TEMPLATES have been removed - backend manages all configuration
 * - PAGE_CONFIGURATIONS have been removed - backend provides agent-specific defaults
 *
 * 📍 Where configuration happens now:
 * - Backend: Provides default MCP servers and ranking per agent
 * - Backend: Manages user settings, locks, and permissions
 * - Frontend: Only stores UI metadata (names, icons, descriptions) in mcpElements.tsx
 *
 * 🔧 To add a new MCP server:
 * 1. Add server configuration to backend
 * 2. Add UI metadata to baseMcpElements in mcpElements.tsx
 * 3. Configure default servers per agent in backend
 *
 * 📝 This file is kept for reference only and may be removed in the future.
 */

// This file intentionally left mostly empty.
// All MCP configuration is now backend-driven.
