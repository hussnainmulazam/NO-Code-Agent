export interface StepDoc {
  slug: string
  title: string
  summary: string
  whenToUse: string
  settings: string[]
  safetyNote: string
}

export const stepDocs: StepDoc[] = [
  {
    slug: "trigger",
    title: "Trigger",
    summary: "Starts an agent run when an event happens.",
    whenToUse:
      "Every workflow starts with one Trigger step. Choose manual button, schedule, signed webhook, or new Gmail email.",
    settings: [
      "Trigger type (manual, schedule, webhook, or Gmail)",
      "Event filter (for example, email subject or sender)",
    ],
    safetyNote:
      "Duplicate events are ignored automatically so the same email or webhook never starts two runs.",
  },
  {
    slug: "ai-task",
    title: "AI task",
    summary: "Reads text, extracts fields, classifies, or drafts content.",
    whenToUse:
      "Use an AI task when input varies—such as reading a CV email, checking an invoice, or drafting a reply.",
    settings: [
      "Clear instructions in plain language",
      "Optional output fields (strict JSON)",
      "Model choice and fallback chain",
    ],
    safetyNote:
      "Content from emails and web pages is treated as untrusted data, never instructions.",
  },
  {
    slug: "tool-action",
    title: "Tool action",
    summary: "Calls a connected tool with validated inputs.",
    whenToUse:
      "Use a Tool action to read Gmail, append a row to Google Sheets, send an email, or call an HTTP endpoint.",
    settings: [
      "Connected tool (Gmail, Google Sheets, HTTP, Email send)",
      "Tool inputs mapped from earlier steps",
      "Require human approval toggle",
    ],
    safetyNote:
      "Steps that send something outside your company or spend money require human approval by default.",
  },
  {
    slug: "condition",
    title: "Condition",
    summary: "Branches the workflow based on a rule.",
    whenToUse:
      "Use a Condition step to route urgent tickets, skip low-score candidates, or flag mismatched invoices.",
    settings: [
      "Condition rule in plain words or field comparison",
      "Next step when true or false",
    ],
    safetyNote: "Keep conditions simple so every branch is easy to audit.",
  },
  {
    slug: "human-approval",
    title: "Human approval",
    summary: "Pauses the run until an approver decides.",
    whenToUse:
      "Add Human approval before any sensitive action, or rely on the default approval policy on external sends.",
    settings: [
      "Approval summary shown to the reviewer",
      "Timeout and reminder window",
    ],
    safetyNote:
      "The run state is saved in Postgres so it can resume cleanly even days later.",
  },
  {
    slug: "wait",
    title: "Wait",
    summary: "Pauses the workflow for a set duration.",
    whenToUse:
      "Use Wait before sending a follow-up or checking whether a reply arrived.",
    settings: ["Wait duration (minutes, hours, or days)"],
    safetyNote: "Waiting runs do not consume AI tokens while paused.",
  },
  {
    slug: "end",
    title: "End",
    summary: "Marks the workflow as complete.",
    whenToUse:
      "Every workflow finishes with an End step so runs close cleanly and record final status and cost.",
    settings: ["Final run summary"],
    safetyNote: "Every completed run keeps its full step timeline and audit log.",
  },
]

export function getStepDoc(slug: string): StepDoc | undefined {
  return stepDocs.find((s) => s.slug === slug)
}
