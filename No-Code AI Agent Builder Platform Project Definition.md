# No-Code AI Agent Builder Platform: Project Definition

Product specification and plan. Prepared for Hussnain, November 2026. Working name: **Handoff** (final name decided in Section 14).

## 1. One-line definition

A platform where a non-technical team describes a job in plain language, and the platform builds an AI agent that does the work using their connected tools, pauses for a human to approve risky steps, and keeps a complete record of everything it did.

## 2. The problem

- Most business work is repetitive and made of steps: read an email, check a document, update a sheet, message a person, wait for approval.
- Plain automation tools are rigid and break when inputs vary. Plain chatbots are flexible but cannot be trusted to act alone.
- Teams want agents that can handle messy input, but they do not want an AI sending offers, payments or rejections without a person agreeing first.
- Building a reliable agent today needs a developer: orchestration, retries, credentials, approvals, logs. Non-technical teams cannot do it.

## 3. The idea in one picture

```
Trigger (email arrives, schedule, webhook, button)
   -> Agent reads the input and plans
   -> Uses tools (Gmail, Sheets, HTTP, database)
   -> Reaches a risky step -> PAUSES for human approval
   -> Human approves, edits or rejects
   -> Agent continues and finishes
   -> Every step, cost and decision is logged
```

The core promise: **the agent does the work, the human keeps control.**

## 4. What this product is and is not

| It is | It is not |
| --- | --- |
| A builder for approval-first AI workflows | A general chatbot |
| Built for operations teams (HR, finance ops, support, procurement) | A coding tool (that is the later project) |
| Cheap to run, with bring-your-own model key | A research lab for new AI models |
| Auditable: every action has a record | A black box that acts without a trace |

## 5. Users and use cases

**Primary users:** operations people in small and mid-size teams who are not developers. **Secondary users:** developers and agencies who build agents for clients.

**Example agents (also used as starter templates):**

1. **Hiring screener:** reads CV emails, scores against a job description, asks HR to approve, sends the next-stage email. (This is the existing Hiring Loop product, which becomes the first template and proves the platform.)
2. **Invoice checker:** reads invoice emails, extracts fields, flags mismatches, asks finance to approve, logs to a sheet.
3. **Support triage:** reads tickets, classifies, drafts replies, escalates hard cases to a human.
4. **Lead qualifier:** scores new leads, drafts outreach, asks a salesperson to approve.
5. **Vendor follow-up:** chases late replies and summarizes status for a manager.

## 6. Core features (the full product)

### 6.1 Agent builder

- Describe the job in plain language; the platform proposes a workflow the user can edit.
- Step-based editor first (a clear list of steps), visual canvas later.
- Step types: Trigger, AI task, Tool action, Condition, Human approval, Wait, End.
- Test run with sample data before publishing. Draft and published versions, with rollback.

### 6.2 Triggers

Manual button, schedule, webhook, new email in a connected inbox, new row in a sheet.

### 6.3 Connectors (tools)

Gmail, Google Calendar, Google Sheets, generic HTTP/webhook, database query (read-only by default), and an email-send action. WhatsApp and Slack later. A connector is a typed tool with a clear schema, so the agent can only do what the tool allows.

### 6.4 Human approval (the signature feature)

- Approval policy per step: always ask, ask above a threshold, or never ask.
- Approval inbox: one place showing what the agent wants to do, why, and the exact content (for example the email it will send).
- Approve, edit then approve, or reject with a reason. Timeouts and reminders. Escalation to a second approver.
- Rule: any step that sends something outside the company or spends money defaults to approval.

### 6.5 Runs and observability

Every run has a timeline of steps with inputs, outputs, tool calls, model used, tokens, cost, latency and errors. Retry a failed step. Replay a run. Search across runs.

### 6.6 Guardrails

Spend caps per agent and per workspace, rate limits, tool allowlists, maximum steps per run, and a global pause switch.

### 6.7 Model routing

Per-step model choice with an ordered fallback chain. Bring your own key. Free models for testing, paid models for production. If every model fails, the run pauses with a Retry button instead of crashing.

### 6.8 Templates

Ready agents for the use cases above. A user can copy a template and edit it.

### 6.9 Workspaces and roles

Multi-user workspaces with roles: Owner, Builder, Approver, Viewer. Every record belongs to a workspace.

## 7. MVP scope (build this first)

The MVP must prove one thing: a non-developer can build an approval-first agent and trust it. Keep it small.

| In the MVP | Later |
| --- | --- |
| Auth, workspaces, roles (Owner and Approver only) | Full role set, SSO |
| Step-based builder | Visual canvas |
| 3 connectors: Gmail, Google Sheets, HTTP/webhook, plus email send | Calendar, WhatsApp, Slack, database |
| Triggers: manual, schedule, webhook, new email | Sheet triggers, event bus |
| Human approval step and approval inbox | Escalation, delegation |
| Run history with logs and cost | Replay, analytics |
| Model routing with fallback and BYO key | Cost optimizer |
| 3 templates (hiring, invoice, support) | Template marketplace |
| Spend cap and pause switch | Advanced policies |

Billing, marketplace, mobile app and team analytics are out of scope for the MVP.

## 8. Architecture

```
Next.js app (builder, approval inbox, run viewer)
        |
FastAPI API  --  auth, workspaces, workflows, runs, approvals
        |
Worker (background queue) -- runs the agent runtime
        |
Agent runtime: LangGraph graph compiled from a workflow definition,
   Postgres checkpointer so a paused run survives restarts
        |
Tools layer: typed connectors, secrets vault, HTTP client with allowlist
        |
Model router: OpenRouter and other providers, fallback chain, usage ledger
        |
Supabase Postgres + Storage
```

**Key design choices**

- **Workflow definition is data.** A workflow is stored as JSON (steps, settings, policies), validated with a schema, and compiled into a LangGraph graph at run time. This is what lets non-developers edit agents and lets us version them.
- **Pause and resume is built in.** An approval step interrupts the graph and saves state. When the human decides, the run resumes from that exact point, even days later.
- **Workers, not web requests.** Runs execute in a background worker. The web app only starts runs and shows status.
- **Idempotency.** The same email or trigger event never starts the same run twice, and a retried step never repeats a side effect (for example sending the same email twice).
- **Tools are the only way to act.** The model never gets raw access to anything; it can call only the tools enabled for that agent, with validated inputs.

## 9. Data model (main tables)

| Table | Purpose |
| --- | --- |
| workspaces, users, memberships | Tenants, people and their roles |
| agents, agent\_versions | A workflow and its draft and published versions |
| connections | Encrypted credentials per workspace and connector |
| triggers | Schedules, webhooks, inbox watchers |
| runs, run\_steps | One row per run and per step, with inputs, outputs, cost |
| approvals | Pending and decided approvals with content and decision |
| templates | Starter agents |
| usage\_ledger | Tokens and cost per run, model and workspace |
| audit\_log | Who or what did what, when |
| api\_keys | Workspace API access |

Every table carries workspace\_id and is covered by tenant-isolation tests.

## 10. Security and safety

This is the hardest part of the product, and it is what makes it trustworthy.

- **Prompt injection:** content from emails, documents and web pages is untrusted data, never instructions. The agent can only act through allowed tools, and risky actions need approval, so a malicious email cannot make it send data out on its own.
- **Least privilege:** request only the OAuth scopes a connector needs. Read-only database access by default.
- **Secrets:** credentials encrypted at rest, never shown after saving, never written to logs or prompts.
- **Tenant isolation:** every query filtered by workspace, with automated tests that try to read another workspace.
- **Spend and abuse controls:** per-workspace caps, rate limits, step limits, and a global kill switch.
- **Privacy:** redact sensitive fields in logs, configurable retention, and a delete-my-data path.
- **Audit:** an append-only log of every action and approval.
- **Google review:** Gmail read access is a restricted scope. Testing mode works for a limited set of test users; public launch needs Google verification, which takes time. Plan for it early.

## 11. Technology

| Layer | Choice |
| --- | --- |
| Frontend | Next.js, TypeScript, Tailwind, TanStack Query, a flow library for the later canvas |
| API | FastAPI, SQLModel, Alembic |
| Agent runtime | LangChain and LangGraph with a Postgres checkpointer |
| Queue and worker | A queue with retries (ARQ or similar) |
| Database and files | Supabase Postgres and Storage |
| Models | OpenRouter and provider keys, with fallback |
| Testing | pytest, Playwright, mocked external APIs in tests only |
| Deploy | Vercel for the frontend, a container host for API and worker |

Pick hosting you can afford, and keep the queue simple at first.

## 12. Build plan

Times are rough estimates for part-time work with an AI coding agent. Each phase ends with proof and your approval before the next.

| Phase | Work | Rough time |
| --- | --- | --- |
| 0 | Research and final spec, name, repo and AGENTS.md rules | 1 week |
| 1 | Foundation: auth, workspaces, roles, database, CI | 1 to 2 weeks |
| 2 | Runtime: workflow JSON schema, LangGraph compiler, runs and steps, logs | 2 to 3 weeks |
| 3 | Connectors and triggers: Gmail, Sheets, HTTP, email send, schedule, webhook | 2 to 3 weeks |
| 4 | Approvals: pause and resume, approval inbox, policies | 1 to 2 weeks |
| 5 | Builder UI: plain-language to workflow, step editor, test runs | 2 to 3 weeks |
| 6 | Templates, model routing UI, guardrails, usage page | 1 to 2 weeks |
| 7 | Security hardening, tenant tests, docs, deployment | 1 to 2 weeks |
| 8 | Private beta with real users and fixes | 2 to 4 weeks |

A realistic total is several months. Treat the dates as a guide, not a promise.

## 13. Risks and how to handle them

| Risk | Response |
| --- | --- |
| Scope grows without limit | Fixed MVP table in Section 7; new ideas go to a backlog |
| Crowded market (many automation and agent tools exist) | Win on approval-first design, audit trail, ready templates and low cost, not on feature count |
| Free models are slow or rate-limited | Fallback chains, BYO key, pause and retry instead of failing |
| Agent does something harmful | Approval defaults, tool allowlists, spend caps, kill switch |
| Prompt injection | Untrusted-data rule, validated tool inputs, approvals for side effects |
| Google verification delay | Start in testing mode, apply early, keep other connectors ready |
| Cost of AI calls | Usage ledger, caps, cheap models for simple steps |
| One person cannot build it all | Phase gates, finish the MVP only, reuse Hiring Loop code as the first template |

## 14. Naming

**What a good name needs:** short, easy to say in any language, not tied to a country, hints at agents or approval or teamwork, and does not clash with Hiring Loop (so avoid the word Loop).

| Name | Why it fits |
| --- | --- |
| **Handoff** | The agent works, then hands the decision to a human. Matches the core promise. |
| **Greenlight** | The human gives the green light. Strong, but a very common word, so expect clashes. |
| **Agentry** | Agent plus workshop. Clear and memorable. |
| **Crewly** | A crew of agents. Friendly for non-technical users. |
| **Pilotry** | Autopilot with a pilot still in control. |
| **Workhand** | An extra pair of hands for the team. |

**Recommendation:** Handoff or Greenlight. Both express human control, which is the difference from other agent tools.

**Checks before choosing (not done yet):**

1. Search the name with words like AI agent and automation; look for existing products.
2. Check domains (.com, .ai, .app) and social handles.
3. Search trademark databases (WIPO Global Brand Database and the Pakistan IPO).
4. Check that the npm and PyPI package names are free.
5. Say the name aloud to someone in another country and see if they spell it correctly.

## 15. How this connects to the next project

The AI Software Engineer (coder agent) comes after this platform. It reuses the same runtime, approval system, tool layer and audit log, and adds a sandbox for running code, repository tools and a test loop. Building the platform first means the coder agent is a new agent type on a platform that already exists, not a separate system.

## 16. Success measures

| Stage | Target |
| --- | --- |
| MVP complete | A new user builds and publishes a working approval-first agent in under 30 minutes |
| Reliability | Over 99% of runs finish or pause cleanly; zero duplicate side effects in tests |
| Safety | Isolation and injection test suites pass on every release |
| Beta | A handful of real teams run an agent weekly and keep using it |

## 17. Decisions still open

1. Final product name (Section 14).
2. Own auth or Supabase Auth.
3. Queue choice and where the worker runs.
4. Whether the first public template is hiring (reuses Hiring Loop) or invoices.
5. Pricing model for later: free tier, usage-based, or per workspace.

## 18. Next actions

1. Pick the final name after the checks.
2. Create the repo with an AGENTS.md rules file that locks scope and the one-step-at-a-time workflow.
3. Start Phase 0 and Phase 1 prompts.
4. Decide which Hiring Loop parts move into the platform as the first template.
