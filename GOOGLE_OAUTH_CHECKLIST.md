# Google OAuth Verification Checklist

Use this checklist before submitting the OAuth consent screen for Google verification (especially for restricted `gmail.readonly` and `gmail.send` scopes).

## 1. Domain & URLs
- [ ] Verify ownership of your production domain in Google Search Console.
- [ ] Set Authorized Domains in Google Cloud Console -> OAuth consent screen.
- [ ] Public Homepage URL: `https://<your-domain>/`
- [ ] Privacy Policy URL: `https://<your-domain>/privacy` **[Lawyer review]**
- [ ] Terms of Service URL: `https://<your-domain>/terms` **[Lawyer review]**
- [ ] Data & Security URL: `https://<your-domain>/security`

## 2. Scopes Used & Justification

| Scope | Classification | Why the app needs it |
| --- | --- | --- |
| `https://www.googleapis.com/auth/userinfo.email` | Non-sensitive | Identify the connected Google account in the Connections page. |
| `https://www.googleapis.com/auth/gmail.readonly` | Restricted | Watch for incoming emails matching a user-configured trigger (e.g., CV or invoice emails) and read message content for the workflow. |
| `https://www.googleapis.com/auth/gmail.send` | Restricted | Send an email ONLY after a human approver explicitly approves the exact drafted email in the Approval Inbox. |
| `https://www.googleapis.com/auth/spreadsheets` | Sensitive | Read or append rows to a user-selected Google Sheet during a workflow step. |

## 3. Demo Video Script (Unlisted YouTube video)

Record a 2–3 minute screencast showing the full OAuth consent flow and limited use:

1. **App & Domain (0:00–0:20):** Show `https://<your-domain>/` and open the Connections page (`/connections`).
2. **OAuth Consent Screen (0:20–0:50):** Click **Connect** on Gmail, show the Google sign-in screen, highlight the URL bar (showing your `client_id` and requested scopes), and grant consent.
3. **Read & Trigger (0:50–1:25):** Show a workflow triggered by an incoming email, extracting fields without sending anything automatically.
4. **Human Approval & Send (1:25–2:00):** Open `/approvals`, inspect the drafted email, click **Approve**, and show the sent email arriving and the run completing in `/runs`.
5. **Disconnect & Delete (2:00–2:20):** Open `/connections` and click **Disconnect**, then show account/data deletion in `/settings`.

## 4. Items Requiring Legal Review
- **[Lawyer review]** Privacy Policy (`/privacy`) — retention period, GDPR/local data controller wording, and Google API Services User Data Policy Limited Use statement.
- **[Lawyer review]** Terms of Service (`/terms`) — liability limits for human-approved automated actions and acceptable use.
- **[Lawyer review]** Data deletion SLA in `/settings` and `/privacy`.
