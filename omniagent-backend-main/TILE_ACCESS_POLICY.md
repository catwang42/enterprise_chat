# Tile Access Policy - Complete Documentation

## Overview

The Analytics Portal implements a comprehensive access control system for tiles with multiple layers:

1. **Dashboard Visibility** - Controls which tiles appear in the UI
2. **API Access Control** - Enforces backend restrictions on chat functionality
3. **Configuration Permissions** - Controls who can change and lock settings (model, temperature, MCP)

### Permission Levels

The system supports three distinct permission levels:

1. **View/Use Permission** - Can see the tile and use the agent
2. **Change Permission** - Can change settings when unlocked (model, temperature, MCP)
3. **Lock Permission** - Can lock/unlock settings for all users (admin only)

---

## Configuration Lock/Unlock System

### How Locks Work

The platform allows admins to **lock** configuration settings (model, temperature, MCP servers) to enforce consistency across all users.

#### Unlocked Settings
- ✅ **Anyone with view access** can change settings
- ✅ User-only roles can select their preferred model/temperature
- ✅ Regular users can change settings on public tiles
- 🔓 Settings panel is **interactive and editable**

#### Locked Settings  
- 🔒 Settings are **locked by an admin** with a specific value
- ✅ **Only admins** can change locked settings
- ❌ **User-only roles** cannot modify locked settings
- ❌ **Regular users** cannot modify locked settings
- 🔒 Settings panel shows **locked state** (read-only)

### Permission Model Summary

```
┌─────────────────────────────────────────────────────────────┐
│                    Configuration Permissions                 │
├─────────────────────────────────────────────────────────────┤
│                                                               │
│  1. View/Change Permission (when unlocked)                   │
│     • Anyone who can VIEW the agent can CHANGE settings      │
│     • Applies to: User-only roles, Regular users (public)    │
│     • Function: can_change_model() returns TRUE              │
│                                                               │
│  2. Lock/Unlock Permission (admin only)                      │
│     • Only ADMINS can LOCK/UNLOCK settings                   │
│     • Once locked, only admins can change                    │
│     • Function: can_edit_agent() returns TRUE                │
│                                                               │
└─────────────────────────────────────────────────────────────┘
```

### Example Workflow

1. **Initial State**: Model is unlocked
   - Cortana user: Can select any model ✅
   - Cortana admin: Can select any model ✅

2. **Admin locks model to "Claude Sonnet 4"**
   - Cortana user: Sees locked model, cannot change ❌
   - Cortana admin: Can unlock or change to different model ✅

3. **Admin unlocks model**
   - Cortana user: Can select any model again ✅
   - Cortana admin: Can select any model ✅

---

## Access Control Flags

### 1. `hidden: bool`
**Purpose**: Controls dashboard UI visibility

**Effect**:
- `hidden: False` → Tile visible to all users in dashboard
- `hidden: True` → Tile hidden from dashboard for regular users (admins can still see it)

**Scope**: Frontend/UI level only

---

### 2. `restricted: bool`
**Purpose**: Enforces API-level access control

**Effect**:
- `restricted: False` → Anyone can use the agent (no API blocking)
- `restricted: True` → API returns 403 Forbidden for unauthorized users

**Scope**: Backend/API level enforcement

---

## Complete Behavior Matrix

### Dashboard Visibility & API Access

| Tile Type | `hidden` | `restricted` | **Dashboard Visibility** | **API Access** | **Use Case** |
|-----------|----------|--------------|--------------------------|----------------|--------------|
| | | | Regular | User-Only | Tile Admin | Global Admin | Regular | User-Only | Tile Admin | Global Admin | |
| **Public** | `False` | `False` | ✅ Show | ✅ Show | ✅ Show | ✅ Show | ✅ Allow | ✅ Allow | ✅ Allow | ✅ Allow | Production-ready features for all users |
| **Hidden** | `True` | `False` | ❌ Hide | ✅ **Show** | ✅ **Show** | ✅ **Show** | ⚠️ **Allow** | ✅ Allow | ✅ Allow | ✅ Allow | Soft launch, beta testing, direct link sharing |
| **Restricted** | `True` | `True` | ❌ Hide | ✅ **Show** | ✅ **Show** | ✅ **Show** | 🚫 **403** | ✅ Allow | ✅ Allow | ✅ Allow | Sensitive features, admin tools, secure access |

### Configuration Change Permissions

| User Type | **View Settings Panel** | **Change Unlocked** | **Change Locked** | **Lock/Unlock** |
|-----------|------------------------|---------------------|-------------------|-----------------|
| **Regular User** (public tiles) | ✅ Yes | ✅ Yes | ❌ No | ❌ No |
| **User-Only Role** | ✅ Yes | ✅ Yes | ❌ No | ❌ No |
| **Tile Admin** | ✅ Yes | ✅ Yes | ✅ Yes | ✅ Yes |
| **Global Admin** | ✅ Yes (all) | ✅ Yes (all) | ✅ Yes (all) | ✅ Yes (all) |

**Configuration Types**: Model selection, Temperature, Extended thinking, MCP servers

---

## User Role Definitions

### Regular User
**Groups**: `ti-plf-analytics-portal-users`, or any non-admin group

**Permissions**:
- ✅ Can view and use **public tiles** (non-restricted, non-hidden)
- ✅ Can change settings (model/temp/MCP) when **unlocked** on public tiles
- ❌ Cannot see **hidden/restricted tiles** in dashboard
- ⚠️ Can access **hidden (non-restricted) tiles** via direct URL
- 🚫 Blocked from **restricted tiles** with 403 Forbidden error
- ❌ Cannot lock settings for other users
- ❌ Cannot edit system prompts

**Example Groups**:
```json
["ti-plf-analytics-portal-users"]
```

---

### User-Only Role (Tile-Specific User)
**Groups**: Tile-specific user group (e.g., `ti-plf-analytics-portal-cortana-user`)

**Permissions**:
- ✅ Can view their specific tile in dashboard (even if hidden)
- ✅ Can chat with their specific agent (even if restricted)
- ✅ Can change settings (model/temp/MCP) when **unlocked**
- ❌ Cannot change settings when **locked by admin**
- ❌ Cannot lock/unlock settings
- ❌ Cannot edit system prompts
- ❌ Cannot access other hidden/restricted tiles

**Example Groups**:
```json
["ti-plf-analytics-portal-users", "ti-plf-analytics-portal-cortana-user"]
```

**Configuration**:
```python
# Add to USER_ONLY_ROLES in tile_config.py
USER_ONLY_ROLES: dict[str, list[str]] = {
    "ti-plf-analytics-portal-cortana-user": ["cortana"],
}
```

**Use Case**: Give users access to use a tile without granting admin privileges.

---

### Tile-Specific Admin
**Groups**: Tile-specific admin group (e.g., `ti-plf-analytics-portal-cortana-admin`)

**Permissions**:
- ✅ Can view their specific tile in dashboard (even if hidden)
- ✅ Can chat with their specific agent (even if restricted)
- ✅ Can change settings (model/temp/MCP) **even when locked**
- ✅ Can **lock/unlock** settings for all users
- ✅ Can edit system prompts for their tile
- ❌ Cannot access other hidden/restricted tiles

**Example Groups**:
```json
["ti-plf-analytics-portal-users", "ti-plf-analytics-portal-cortana-admin"]
```

**Configuration**:
```python
# Add to TILE_ADMIN_ROLES in tile_config.py
TILE_ADMIN_ROLES: dict[str, list[str]] = {
    "ti-plf-analytics-portal-cortana-admin": ["cortana"],
}
```

**How to Grant**:
- Add user to tile-specific OIDC group in OAuth
- Or add username to `HARDCODED_TILE_ADMINS` for quick access

---

### Global Admin
**Groups**: `ti-plf-analytics-portal-superadmin`

**Permissions**:
- ✅ Can view **ALL tiles** (public, hidden, restricted)
- ✅ Can chat with **ALL agents** (no restrictions)
- ✅ Can change settings on **ALL tiles** (even when locked)
- ✅ Can **lock/unlock** settings on **ALL tiles**
- ✅ Can edit **ALL system prompts**
- ✅ Full platform access

**Example Groups**:
```json
["ti-plf-analytics-portal-superadmin", "ti-plf-analytics-portal-users"]
```

---

## Configuration Examples

### Example 1: Public Tile (Default)

```python
AgentType.COUNTRY_INSIGHTS: {
    "prompt_file": "country_insights_instructions.md",
    "agent_name": "country_insights",
    "display_name": "Country Insights",
    "mcp_servers": {"grab-data", "hubble"},
    "editable": True,
    "model_selection_open": False,
    "hidden": False,      # ✅ Visible in dashboard to everyone
    "restricted": False,  # ✅ Anyone can use the API
}
```

**Who can use it?**
- ✅ All authenticated users (regular users, tile admins, global admins)

**Dashboard**: Visible to everyone  
**API Access**: No restrictions

**When to use**: Stable, production-ready features that all users should have access to.

---

### Example 2: Hidden Tile (Soft Launch)

```python
AgentType.DATA_QUALITY_GENERATOR: {
    "prompt_file": "data_quality_generator_instructions.md",
    "agent_name": "data_quality_generator",
    "display_name": "Data Quality Generator",
    "mcp_servers": {"grab-data", "hubble"},
    "editable": True,
    "model_selection_open": False,
    "hidden": True,       # 🔒 Hidden from dashboard for regular users
    "restricted": False,  # ✅ But anyone with URL can still use it
}
```

**Who can see in dashboard?**
- ❌ Regular users
- ✅ Tile-specific admins (if configured)
- ✅ Global admins

**Who can use via API?**
- ✅ Everyone (if they have the direct URL)

**Dashboard**: Hidden for regular users, visible for admins  
**API Access**: No blocking (anyone with URL can use)

**When to use**:
- Beta testing new features
- Soft launching to specific user groups
- Sharing direct links without cluttering main dashboard
- **⚠️ Not suitable for sensitive features** (no API enforcement)

---

### Example 3: Restricted Tile with User-Only Access (Cortana)

```python
AgentType.CORTANA: {
    "prompt_file": "cortana_instructions.md",
    "agent_name": "cortana",
    "display_name": "Cortana",
    "mcp_servers": {"grab-data", "hubble", "cortana"},
    "editable": True,
    "model_selection_open": False,
    "hidden": True,       # 🔒 Hidden from dashboard for regular users
    "restricted": True,   # 🚫 API blocks unauthorized users (403)
    "redact_conversation_message": True,  # Additional security
}

# User-only role configuration
USER_ONLY_ROLES: dict[str, list[str]] = {
    "ti-plf-analytics-portal-cortana-user": ["cortana"],
}

# Admin role configuration
TILE_ADMIN_ROLES: dict[str, list[str]] = {
    "ti-plf-analytics-portal-cortana-admin": ["cortana"],
}
```

**Who can see in dashboard?**
- ❌ Regular users
- ✅ Cortana users (user-only role)
- ✅ Cortana admins
- ✅ Global admins

**Who can use via API?**
- 🚫 Regular users (403 Forbidden error)
- ✅ Cortana users (user-only role)
- ✅ Cortana admins
- ✅ Global admins

**Who can change settings when unlocked?**
- ✅ Cortana users (model, temperature, MCP)
- ✅ Cortana admins
- ✅ Global admins

**Who can lock settings?**
- ❌ Cortana users (cannot lock)
- ✅ Cortana admins
- ✅ Global admins

**Dashboard**: Hidden for regular users, visible for authorized users  
**API Access**: Blocked with 403 for unauthorized users  
**Configuration**: Users can change when unlocked, only admins can lock

**When to use**:
- Sensitive data access with controlled user base
- Advanced functionality with user + admin tiers
- Must enforce security at API level
- Want to give users flexibility while maintaining admin control

---

## Permission Configuration

### 1. User-Only Role Access (View & Use Only)

**Purpose**: Give users access to a tile without granting admin privileges

**File**: `app/agents/config/tile_config.py`

```python
# Lines ~366-368
USER_ONLY_ROLES: dict[str, list[str]] = {
    "ti-plf-analytics-portal-cortana-user": ["cortana"],
    # Add more user-only roles here
}
```

**Then**: Assign users to the `ti-plf-analytics-portal-cortana-user` group in OAuth OIDC.

**Effect**: Users in this group can:
- ✅ See the Cortana tile (even if hidden)
- ✅ Chat with Cortana (even if restricted)
- ✅ Change settings when unlocked
- ❌ Cannot lock settings
- ❌ Cannot edit system prompts

---

### 2. Tile-Specific Admin Access (Full Control)

**Purpose**: Give users full control over a specific tile

**File**: `app/agents/config/tile_config.py`

```python
# Lines ~381-392
TILE_ADMIN_ROLES: dict[str, list[str]] = {
    # Tile-specific admin roles
    "ti-plf-analytics-portal-cortana-admin": ["cortana"],
    # Add more admin roles here
}
```

**Then**: Assign users to the `ti-plf-analytics-portal-cortana-admin` group in OAuth OIDC.

**Effect**: Users in this group can:
- ✅ See the Cortana tile (even if hidden)
- ✅ Chat with Cortana (even if restricted)
- ✅ Change settings (even when locked)
- ✅ Lock/unlock settings for all users
- ✅ Edit system prompts

---

### 3. Global Admin Access (Full Platform)

**File**: `app/agents/config/tile_config.py`

```python
# Lines ~372-374
GLOBAL_ADMIN_GROUPS: list[str] = [
    "ti-plf-analytics-portal-superadmin",
]
```

**Effect**: Users in `ti-plf-analytics-portal-superadmin` group get full access to all tiles.

---

### 4. Quick User Access (Hardcoded - No OIDC Setup)

**File**: `app/agents/config/tile_config.py`

```python
# Lines ~320-322
HARDCODED_TILE_ADMINS: dict[str, list[str]] = {
    "geo_poi": ["aishan.low"],
    "cortana": ["john.doe", "jane.smith"],  # Add usernames here
}
```

**Effect**: Specified users get immediate access without needing OIDC group assignment.

**⚠️ Note**: This bypasses OIDC and grants direct access. Use sparingly.

---

## API Endpoints

### 1. Dashboard Tile Visibility

```bash
GET /api/tiles/visibility
```

**Response**:
```json
{
  "viewable_agent_names": [
    "funnelytics",
    "compass", 
    "chatreplay",
    "insights_generation",
    "country_insights",
    "cortana"  // Only if user has permission
  ],
  "username": "john.doe",
  "is_admin": false,
  "groups": ["ti-plf-analytics-portal-users", "ti-plf-analytics-portal-cortana-admin"]
}
```

**Usage**: Frontend calls this on dashboard load to filter which tiles to display.

---

### 2. Chat API (With Restriction Check)

```bash
POST /api/agent/adk/chat
Content-Type: application/json

{
  "agent_type": "CORTANA",
  "user_input": "hello",
  "session_id": "",
  "user_id": "user_1"
}
```

**Success Response (Authorized User)**:
```
HTTP 200 OK
Content-Type: application/x-ndjson

{"event":"on_chat_model_stream","data":{"chunk":"Hello"}}
```

**Error Response (Unauthorized User - Restricted Tile)**:
```json
HTTP 403 Forbidden

{
  "detail": "Access denied. You do not have permission to use 'Cortana'. Contact your administrator if you need access."
}
```

---

### 3. System Prompts

```bash
GET /api/system-prompts/
```

**Response**: Only includes agents the user has permission to view (respects `hidden` flag).

---

## Implementation Details

### Backend Permission Check (API Level)

**File**: `app/routes/adk_agent.py`

```python
@adk_agent_router.post("/agent/adk/chat")
async def chat_adk_agent(
    request: ADKAgentChatRequest,
    user_info: Annotated[tuple[str, list[str]], Depends(get_current_user_info)],
):
    username, groups = user_info
    agent_name = request.agent_type.get_agent_name()
    
    # 🚫 Check if agent is restricted and user has permission
    if request.agent_type.is_restricted():
        if not can_view_agent(username, groups, agent_name):
            raise HTTPException(
                status_code=403,
                detail=f"Access denied. You do not have permission to use '{request.agent_type.get_display_name()}'..."
            )
    
    # ... rest of chat logic
```

**Effect**: Restricted tiles return 403 for unauthorized users at the API level.

---

### Frontend Visibility Check (Dashboard)

**File**: `app/routes/dashboard_tiles.py`

```python
@router.get("/tiles/visibility")
async def get_dashboard_tile_visibility(user_info):
    username, groups = user_info
    is_admin = "ti-plf-analytics-portal-superadmin" in groups
    
    viewable_agents = ["funnelytics", "compass", "chatreplay"]  # Always visible
    
    for agent_type in AgentType:
        agent_name = agent_type.get_agent_name()
        
        # Admins can see everything
        if is_admin:
            viewable_agents.append(agent_name)
            continue
        
        # For non-admins, check if they can view this agent
        if can_view_agent(username, groups, agent_name):
            viewable_agents.append(agent_name)
    
    return TileVisibilityResponse(viewable_agent_names=viewable_agents, ...)
```

**Effect**: Dashboard only shows tiles the user has permission to view.

---

### Permission Logic

**File**: `app/agents/config/tile_config.py`

```python
def can_view_agent(username: str, groups: list[str], agent_name: str) -> bool:
    """Check if user can view a specific agent."""
    
    # Non-agent tiles (external links) are always visible
    if agent_name in ["funnelytics", "compass", "chatreplay"]:
        return True
    
    agent_type = AgentType.from_agent_name(agent_name)
    
    # If agent is not hidden, everyone can view it
    if not agent_type.is_hidden():
        return True
    
    # For hidden/restricted agents, check if user is tile-specific admin
    return is_tile_admin(username, groups, agent_name)


def is_tile_admin(username: str, groups: list[str], agent_name: str) -> bool:
    """Check if user is admin for a specific tile."""
    
    # Check hardcoded tile-specific admin usernames
    if agent_name in HARDCODED_TILE_ADMINS:
        if username in HARDCODED_TILE_ADMINS[agent_name]:
            return True
    
    # Check OIDC tile-specific admin groups from ROLE_PERMISSIONS
    return agent_name in get_editable_agents_for_groups(groups)
```

---

## Testing Access Control

### Test as Regular User

```python
from app.agents.config.permissions import can_view_agent

# Regular user with no special permissions
username = "test.user"
groups = ["ti-plf-analytics-portal-users"]

# Test public tile
print(can_view_agent(username, groups, "country_insights"))
# Output: True (public tile)

# Test restricted tile
print(can_view_agent(username, groups, "cortana"))
# Output: False (restricted, no permission)
```

---

### Test as Tile-Specific Admin

```python
# User with Cortana admin permission
username = "cortana.admin"
groups = ["ti-plf-analytics-portal-users", "ti-plf-analytics-portal-cortana-admin"]

# Test restricted tile
print(can_view_agent(username, groups, "cortana"))
# Output: True (has tile-specific permission)

# Test other restricted tile
print(can_view_agent(username, groups, "data_quality_generator"))
# Output: False (no permission for this tile)
```

---

### Test as Global Admin

```python
# Global admin
username = "admin.user"
groups = ["ti-plf-analytics-portal-superadmin"]

# Test any tile
print(can_view_agent(username, groups, "cortana"))
# Output: True (admin can view all)

print(can_view_agent(username, groups, "data_quality_generator"))
# Output: True (admin can view all)
```

---

## Decision Tree: Which Configuration to Use?

```
┌─────────────────────────────────────────┐
│ Is this feature production-ready        │
│ for all users?                          │
└────────────┬────────────────────────────┘
             │
      Yes ───┴─── No
       │           │
       ▼           ▼
  hidden: False   ┌────────────────────────────┐
  restricted:     │ Does it access sensitive   │
  False           │ data or have security      │
                  │ concerns?                   │
                  └──────┬──────────────────────┘
                         │
                  Yes ───┴─── No
                   │           │
                   ▼           ▼
              hidden: True    hidden: True
              restricted:     restricted: False
              True            (soft launch)
```

### Use Public Tile When:
- ✅ Feature is stable and production-ready
- ✅ All authenticated users should have access
- ✅ No sensitive data or security concerns
- **Example**: Country Insights, Medallion Architecture

### Use Hidden Tile When:
- ✅ Soft launching a feature (beta testing)
- ✅ Want to share with specific users via direct link
- ✅ Not ready for main dashboard visibility
- ✅ **No security concerns** (anyone with URL can access)
- **Example**: New experimental analysis tool

### Use Restricted Tile When:
- 🔒 Feature accesses sensitive data
- 🔒 Advanced/dangerous functionality
- 🔒 Internal admin tools
- 🔒 **Must enforce security at API level**
- **Example**: Cortana, admin diagnostic tools, data deletion features

---

## Security Best Practices

### ✅ DO:
1. **Always use `restricted: True`** for features with sensitive data
2. **Test permissions** before deploying to production
3. **Use tile-specific admin groups** for granular access control
4. **Document access requirements** in the agent's prompt file
5. **Audit access logs** for restricted tiles

### ❌ DON'T:
1. **Don't rely on `hidden` alone** for security-sensitive features
2. **Don't hardcode usernames** for production access (use OIDC groups)
3. **Don't assume frontend hiding equals security** (always enforce at API level)
4. **Don't give users `ti-plf-analytics-portal-superadmin`** unless they need full platform access
5. **Don't forget to restart the server** after config changes

---

## Quick Reference Table

| Need | Configuration |
|------|---------------|
| Everyone sees and uses | `hidden: False`, `restricted: False` |
| Hide from dashboard, allow URL access | `hidden: True`, `restricted: False` |
| Hide and block API access | `hidden: True`, `restricted: True` |
| User-only access (view/use) | Add to `USER_ONLY_ROLES` |
| Admin access (full control) | Add to `TILE_ADMIN_ROLES` |
| Quick user access | Add to `HARDCODED_TILE_ADMINS` |
| Check if restricted | `agent_type.is_restricted()` |
| Check if hidden | `agent_type.is_hidden()` |
| Check view permission | `can_view_agent(username, groups, agent_name)` |
| Check change permission | `can_change_model(groups, agent_name)` |
| Check lock permission | `can_edit_agent(groups, agent_name)` |

---

## Troubleshooting

### User Can't See Tile in Dashboard

**Check**:
1. Is `hidden: True`? → Only users with access can see hidden tiles
2. Is user in USER_ONLY_ROLES? → Check user-only group membership
3. Is user in TILE_ADMIN_ROLES? → Check admin group membership  
4. Is user in `HARDCODED_TILE_ADMINS`? → Quick access check
5. Is user a global admin? → Check `ti-plf-analytics-portal-superadmin` membership

**Solution**: 
- For view-only access: Add user to USER_ONLY_ROLES group
- For admin access: Add user to TILE_ADMIN_ROLES group
- For quick access: Add to `HARDCODED_TILE_ADMINS`

---

### User Can See Tile But Cannot Change Settings

**Check**:
1. Are settings locked? → Check if admin has locked the configuration
2. Is user in USER_ONLY_ROLES? → They can only change when unlocked
3. Does user have admin access? → Check TILE_ADMIN_ROLES membership

**Solution**:
- If settings are locked: Only admins can change - either unlock or promote user to admin
- If user needs lock access: Add to TILE_ADMIN_ROLES group
- If user just needs to use: USER_ONLY_ROLES is sufficient when unlocked

---

### User Gets 403 Error When Using Tile

**Check**:
1. Is `restricted: True`? → Tile is API-blocked for non-authorized users
2. Does user have user-only access? → Check USER_ONLY_ROLES
3. Does user have tile-specific admin permission? → Check TILE_ADMIN_ROLES
4. Is user a global admin?

**Solution**: 
- Add user to USER_ONLY_ROLES (for view/use access)
- Or add user to TILE_ADMIN_ROLES (for admin access)
- Or add user to `HARDCODED_TILE_ADMINS`
- Or make tile non-restricted if appropriate

---

### User-Only Role Cannot Lock Settings (Expected Behavior)

**Check**:
1. Is user in USER_ONLY_ROLES? → This is expected - they cannot lock
2. Does user need lock permission? → They need admin access

**Solution**:
- This is working as designed - USER_ONLY_ROLES cannot lock
- To grant lock permission: Move user from USER_ONLY_ROLES to TILE_ADMIN_ROLES
- Document: User-only roles are for usage, not administration

---

### Admin Can't See Restricted Tile

**Check**:
1. Is user in `ti-plf-analytics-portal-superadmin` group?
2. Has server been restarted after config changes?
3. Check browser cache (hard refresh)

**Solution**: Verify OIDC group membership and restart server.

---

## Summary

✅ **Multi-layer access control system**  
✅ **Three permission tiers**: Regular users, User-only roles, Admins  
✅ **`hidden` controls dashboard visibility**  
✅ **`restricted` enforces API-level security**  
✅ **Lock/unlock system** for configuration management  
✅ **User-only roles** can view and change unlocked settings  
✅ **Admins** can lock settings and edit prompts  
✅ **Flexible permission system** (global, tile-specific, user-only, hardcoded)  
✅ **Security enforced at both frontend and backend levels**

### Key Concepts

1. **View Permission**: Who can see the tile and use the agent
2. **Change Permission**: Who can modify settings when unlocked
3. **Lock Permission**: Who can lock/unlock settings (admins only)
4. **Hidden Tiles**: Visible only to users with explicit access
5. **Restricted Tiles**: API blocks unauthorized users with 403
6. **User-Only Roles**: Can use and configure, but cannot lock or edit prompts
7. **Admin Roles**: Full control including locking and prompt editing

---

**Last Updated**: December 2024  
**Maintained By**: Analytics Portal Team

