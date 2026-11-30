# API Contract (`docs/API_CONTRACT.md`)

Base URL: `NEXT_PUBLIC_API_URL` (e.g. `http://localhost:8000`).  
Auth: Supabase JWT via `Authorization: Bearer <token>` or session cookie (`credentials: "include"`).  
All tenant-scoped endpoints filter strictly by the authenticated user's active workspace (`workspace_id`).

---

## 1. Health & Identity

### `GET /health`
- **Used by:** Infrastructure health checks (`DEPLOY.md`, `docker-compose.yml`, `uptime-and-alerts.yml`)
- **Query params:** None
- **Request body:** None
- **Response (`200`):** `{"status": "ok"}`
- **Status codes:** `200`

### `GET /me`
- **Used by:** `AppShell` (`app-shell.tsx`)
- **Query params:** None
- **Request body:** None
- **Response (`200`):**
  ```json
  {
    "user": { "id": "uuid", "email": "string", "name": "string | null" },
    "workspaces": [{ "id": "uuid", "name": "string", "role": "owner | approver" }]
  }
  ```
- **Status codes:** `200`, `401`

---

## 2. Agents & Versions

### `GET /agents`
- **Used by:** `HomeActionCenter` (`/home`), `AgentsView` (`/agents`)
- **Query params:** None
- **Request body:** None
- **Response (`200`):**
  ```json
  [
    {
      "id": "uuid",
      "name": "string",
      "description": "string | null",
      "status": "draft | live | paused",
      "last_run_at": "iso8601 | null",
      "success_rate": 0.95
    }
  ]
  ```
- **Status codes:** `200`, `401`

### `POST /agents/propose`
- **Used by:** `AgentBuilder` (`/agents/new`)
- **Query params:** None
- **Request body:** `{"prompt": "string"}`
- **Response (`200`):**
  ```json
  {
    "name": "string",
    "steps": [
      {
        "id": "string",
        "type": "trigger | ai_task | tool_action | condition | human_approval | wait | end",
        "title": "string",
        "instructions": "string",
        "tool_name": "string | null",
        "requires_approval": true,
        "sends_or_spends": true
      }
    ]
  }
  ```
- **Status codes:** `200`, `400`, `401`, `422`

### `POST /agents`
- **Used by:** `AgentBuilder` (`/agents/new`)
- **Query params:** None
- **Request body:** `{"name": "string", "steps": [...]}`
- **Response (`201`):** `{"id": "uuid", "name": "string", "status": "draft"}`
- **Status codes:** `201`, `400`, `401`, `422`

### `PUT /agents/{agent_id}`
- **Used by:** `AgentBuilder` (`/agents/new`)
- **Query params:** None
- **Request body:** `{"name": "string", "steps": [...]}`
- **Response (`200`):** `{"id": "uuid", "name": "string", "status": "draft | live | paused"}`
- **Status codes:** `200`, `400`, `401`, `404`, `422`

### `POST /agents/{agent_id}/publish`
- **Used by:** `AgentBuilder` (`/agents/new`)
- **Query params:** None
- **Request body:** None
- **Response (`200`):** `{"id": "uuid", "status": "live", "version_number": 1}`
- **Status codes:** `200`, `400`, `401`, `404`, `422`

### `POST /agents/{agent_id}/pause` & `POST /agents/{agent_id}/resume`
- **Used by:** `AgentsView` (`/agents`)
- **Query params:** None
- **Request body:** None
- **Response (`200`):** `{"id": "uuid", "status": "paused | live"}`
- **Status codes:** `200`, `401`, `404`

### `POST /agents/{agent_id}/duplicate`
- **Used by:** `AgentsView` (`/agents`)
- **Query params:** None
- **Request body:** None
- **Response (`201`):** `{"id": "uuid", "name": "string", "status": "draft"}`
- **Status codes:** `201`, `401`, `404`

### `DELETE /agents/{agent_id}`
- **Used by:** `AgentsView` (`/agents`)
- **Query params:** None
- **Request body:** None
- **Response (`204`):** Empty
- **Status codes:** `204`, `401`, `404`

### `GET /agents/{agent_id}/versions`
- **Used by:** `AgentBuilder` (`/agents/new` version history drawer)
- **Query params:** None
- **Request body:** None
- **Response (`200`):**
  ```json
  [
    { "id": "uuid", "version_number": 1, "status": "draft | published", "created_at": "iso8601" }
  ]
  ```
- **Status codes:** `200`, `401`, `404`

---

## 3. Templates

### `GET /templates`
- **Used by:** `TemplatesView` (`/templates`)
- **Query params:** None
- **Request body:** None
- **Response (`200`):**
  ```json
  [
    {
      "id": "uuid",
      "slug": "string",
      "name": "string",
      "description": "string",
      "category": "string",
      "steps": [
        { "id": "string", "type": "string", "title": "string", "description": "string", "requires_approval": false }
      ]
    }
  ]
  ```
- **Status codes:** `200`, `401`

### `POST /templates/{template_id}/use`
- **Used by:** `TemplatesView` (`/templates`)
- **Query params:** None
- **Request body:** None
- **Response (`201`):** `{"id": "uuid", "name": "string", "status": "draft"}`
- **Status codes:** `201`, `401`, `404`

---

## 4. Approvals

### `GET /approvals`
- **Used by:** `AppShell` (badge + notifications), `HomeActionCenter` (`/home`), `ApprovalInbox` (`/approvals`)
- **Query params:** `filter=pending|decided|mine` (default: `pending`)
- **Request body:** None
- **Response (`200`):**
  ```json
  [
    {
      "id": "uuid",
      "run_id": "uuid",
      "agent_name": "string",
      "action_type": "string",
      "status": "pending | approved | rejected",
      "what": "string",
      "why": "string",
      "content": "string",
      "run_context": "string | null",
      "expires_at": "iso8601 | null",
      "created_at": "iso8601",
      "decisions": [
        {
          "id": "uuid",
          "decision": "approved | edited_and_approved | rejected",
          "decided_by": "string",
          "reason": "string | null",
          "decided_at": "iso8601"
        }
      ]
    }
  ]
  ```
- **Status codes:** `200`, `401`

### `POST /approvals/{approval_id}/approve`
- **Used by:** `HomeActionCenter` (`/home`), `ApprovalInbox` (`/approvals`)
- **Query params:** None
- **Request body:** `{"edited_content": "string"}` (optional)
- **Response (`200`):** `{"id": "uuid", "status": "approved", "run_id": "uuid"}`
- **Status codes:** `200`, `400`, `401`, `404`, `409`

### `POST /approvals/{approval_id}/reject`
- **Used by:** `HomeActionCenter` (`/home`), `ApprovalInbox` (`/approvals`)
- **Query params:** None
- **Request body:** `{"reason": "string"}`
- **Response (`200`):** `{"id": "uuid", "status": "rejected", "run_id": "uuid"}`
- **Status codes:** `200`, `400`, `401`, `404`, `409`

### `POST /approvals/bulk-approve`
- **Used by:** `ApprovalInbox` (`/approvals`)
- **Query params:** None
- **Request body:** `{"approval_ids": ["uuid"]}`
- **Response (`200`):** `{"approved_count": 2}`
- **Status codes:** `200`, `400`, `401`

---

## 5. Runs & Execution

### `GET /runs`
- **Used by:** `HomeActionCenter` (`/home`), `RunsView` (`/runs`)
- **Query params:** None
- **Request body:** None
- **Response (`200`):**
  ```json
  [
    {
      "id": "uuid",
      "agent_id": "uuid",
      "agent_name": "string",
      "status": "running | waiting_approval | succeeded | failed",
      "error_message": "string | null",
      "cost_usd": 0.0012,
      "created_at": "iso8601"
    }
  ]
  ```
- **Status codes:** `200`, `401`

### `GET /runs/{run_id}`
- **Used by:** `RunDetailView` (`/runs/[id]`)
- **Query params:** None
- **Request body:** None
- **Response (`200`):**
  ```json
  {
    "id": "uuid",
    "agent_name": "string",
    "status": "running | waiting_approval | succeeded | failed",
    "approval_id": "uuid | null",
    "cost_usd": 0.0012,
    "created_at": "iso8601",
    "steps": [
      {
        "id": "uuid",
        "step_index": 0,
        "title": "string",
        "step_type": "string",
        "status": "running | waiting_approval | succeeded | failed",
        "inputs": {},
        "outputs": {},
        "tool_calls": [],
        "model_used": "string | null",
        "tokens_total": 120,
        "cost_usd": 0.0005,
        "latency_ms": 420,
        "error_message": "string | null"
      }
    ]
  }
  ```
- **Status codes:** `200`, `401`, `404`

### `POST /runs/test`
- **Used by:** `AgentBuilder` (`/agents/new`)
- **Query params:** None
- **Request body:** `{"agent_id": "uuid | null", "steps": [...], "sample_input": "string"}`
- **Response (`200`):**
  ```json
  {
    "steps": [
      {
        "step_id": "string",
        "title": "string",
        "status": "running | waiting_approval | succeeded | failed",
        "output": "string | null",
        "error": "string | null"
      }
    ]
  }
  ```
- **Status codes:** `200`, `400`, `401`, `422`

### `POST /runs/{run_id}/retry` & `POST /runs/{run_id}/steps/{step_id}/retry`
- **Used by:** `HomeActionCenter` (`/home`), `RunDetailView` (`/runs/[id]`)
- **Query params:** None
- **Request body:** None
- **Response (`200`):** `{"id": "uuid", "status": "running"}`
- **Status codes:** `200`, `401`, `404`, `409`

---

## 6. Connections

### `GET /connections`
- **Used by:** `ConnectionsView` (`/connections`)
- **Query params:** None
- **Request body:** None
- **Response (`200`):**
  ```json
  [
    {
      "id": "uuid",
      "provider": "gmail | google_sheets | http | email_send",
      "name": "string",
      "description": "string",
      "status": "connected | needs_reconnect | disconnected",
      "permissions": ["string"],
      "used_by_agents": [{ "id": "uuid", "name": "string" }]
    }
  ]
  ```
- **Status codes:** `200`, `401`

### `POST /connections/{connection_id}/connect`
- **Used by:** `ConnectionsView` (`/connections`)
- **Query params:** None
- **Request body:** None
- **Response (`200`):** `{"auth_url": "https://..."}` or `{"status": "connected"}`
- **Status codes:** `200`, `401`, `404`

### `POST /connections/{connection_id}/disconnect`
- **Used by:** `ConnectionsView` (`/connections`)
- **Query params:** None
- **Request body:** None
- **Response (`200`):** `{"status": "disconnected"}`
- **Status codes:** `200`, `401`, `404`

### `POST /connections/{connection_id}/test`
- **Used by:** `ConnectionsView` (`/connections`)
- **Query params:** None
- **Request body:** None
- **Response (`200`):** `{"ok": true}`
- **Status codes:** `200`, `400`, `401`, `404`

---

## 7. Usage & Guardrails

### `GET /usage`
- **Used by:** `HomeActionCenter` (`/home`), `UsageView` (`/usage`)
- **Query params:** None
- **Request body:** None
- **Response (`200`):**
  ```json
  {
    "global_paused": false,
    "month_spend_usd": 0.0,
    "spend_cap_usd": 25.0,
    "month_tokens": 0,
    "max_steps_per_run": 20,
    "by_agent": [{ "name": "string", "spend_usd": 0.0, "tokens": 0 }],
    "by_model": [{ "name": "string", "spend_usd": 0.0, "tokens": 0 }]
  }
  ```
- **Status codes:** `200`, `401`

### `POST /usage/pause`
- **Used by:** `UsageView` (`/usage`)
- **Query params:** None
- **Request body:** `{"paused": true}`
- **Response (`200`):** `{"global_paused": true}`
- **Status codes:** `200`, `401`, `403`

### `PUT /usage/limits`
- **Used by:** `UsageView` (`/usage`)
- **Query params:** None
- **Request body:** `{"spend_cap_usd": 25.0, "max_steps_per_run": 20}`
- **Response (`200`):** `{"spend_cap_usd": 25.0, "max_steps_per_run": 20}`
- **Status codes:** `200`, `400`, `401`, `403`, `422`

---

## 8. Settings, Team, API Keys & Account

### `GET /settings`
- **Used by:** `SettingsView` (`/settings`)
- **Query params:** None
- **Request body:** None
- **Response (`200`):**
  ```json
  {
    "workspace": { "id": "uuid", "name": "string" },
    "members": [{ "id": "uuid", "email": "string", "name": "string | null", "role": "owner | approver" }],
    "api_keys": [{ "id": "uuid", "name": "string", "prefix": "string", "created_at": "iso8601" }],
    "audit_logs": [{ "id": "uuid", "actor": "string", "action": "string", "target": "string", "created_at": "iso8601" }]
  }
  ```
- **Status codes:** `200`, `401`

### `PUT /workspace`
- **Used by:** `SettingsView` (`/settings`)
- **Query params:** None
- **Request body:** `{"name": "string"}`
- **Response (`200`):** `{"id": "uuid", "name": "string"}`
- **Status codes:** `200`, `400`, `401`, `403`

### `POST /memberships`
- **Used by:** `SettingsView` (`/settings`)
- **Query params:** None
- **Request body:** `{"email": "string", "role": "owner | approver"}`
- **Response (`201`):** `{"id": "uuid", "email": "string", "role": "owner | approver"}`
- **Status codes:** `201`, `400`, `401`, `403`

### `PUT /memberships/{member_id}`
- **Used by:** `SettingsView` (`/settings`)
- **Query params:** None
- **Request body:** `{"role": "owner | approver"}`
- **Response (`200`):** `{"id": "uuid", "role": "owner | approver"}`
- **Status codes:** `200`, `400`, `401`, `403`, `404`

### `POST /api-keys`
- **Used by:** `SettingsView` (`/settings`)
- **Query params:** None
- **Request body:** `{"name": "string"}`
- **Response (`201`):** `{"id": "uuid", "name": "string", "prefix": "string", "secret": "string", "created_at": "iso8601"}`
- **Status codes:** `201`, `400`, `401`, `403`

### `DELETE /api-keys/{key_id}`
- **Used by:** `SettingsView` (`/settings`)
- **Query params:** None
- **Request body:** None
- **Response (`204`):** Empty
- **Status codes:** `204`, `401`, `403`, `404`

### `DELETE /account`
- **Used by:** `SettingsView` (`/settings`)
- **Query params:** None
- **Request body:** None
- **Response (`204`):** Empty
- **Status codes:** `204`, `401`
