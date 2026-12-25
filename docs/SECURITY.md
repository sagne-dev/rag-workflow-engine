# Security Requirements

## Trust boundaries
Treat browser input, uploaded files, extracted text, retrieved chunks, model output, webhook payloads, and user-supplied URLs as untrusted.

## Authentication and authorization
- Validate token signature, issuer, audience, expiry, and claims.
- Resolve internal user and active tenant membership.
- Apply least-privilege roles.
- Re-check access for documents, conversations, citations, workflow runs, and exports.
- Prevent privilege escalation and accidental removal of the last owner.
- Access tokens stay valid until they expire, but membership and role are read on every request, so removal from an organization takes effect immediately.
- Removing a member does not revoke invitations they created; review open invitations as well.

## Web app and sessions
- People enter their password only at the login server. The web app uses the authorization code flow with PKCE, state, and nonce.
- Tokens never reach the browser. It holds only a random session ID in an `httpOnly`, `SameSite=Lax` cookie (`Secure` over HTTPS). Redis stores a hash of the ID and the tokens encrypted with a key that only the web server has.
- A session ends after 8 hours without use and after 24 hours in any case. Signing out also ends the login server's session.
- Changes are accepted only from the web app's own pages: Next.js checks the origin of server actions, and `forRoute` checks it for route handlers. Every new route handler that changes something must use it.
- The organization in the address is looked up among the user's own, and the API checks it again. Hiding a button is never the protection.
- Answers, quotes, names, and file names are displayed as plain text, never as HTML or Markdown.
- A content security policy with a new nonce for each page blocks foreign scripts and framing.
- The secret of an invitation link follows the `#`, so browsers do not send it to servers. The page moves it out of the address bar.
- Locally the web server listens only on this computer and uses HTTP. On a server everything uses HTTPS.

## Tenant isolation
- Verify membership in the API.
- Apply RLS to every tenant-owned table.
- Use transaction-local tenant context.
- Use composite constraints to prevent cross-tenant references.
- Ensure runtime DB role does not bypass RLS.
- Test cross-tenant reads, writes, search, citations, caches, and workflow execution.
- Cache keys must include tenant and authorization/source-version scope.

## File security
- Login, membership, role, and rate limits are checked before the file is read. If the limits cannot be checked, uploads are refused.
- Only PDF and UTF-8 text are accepted, judged by content as well as name. The size limit applies while the file arrives.
- Files are stored privately under server-generated keys. The original name is only displayed, never used as a path.
- PDFs are parsed in a separate process with time and page limits and no access to secrets through its environment. On Linux it also has memory and CPU limits. It still runs as the worker's user, with that user's network and file access.
- Embedded scripts are never executed. Files are not scanned for viruses, and originals cannot be downloaded.
- With `EMBEDDING_PROVIDER=openai` or `gemini`, document text is sent to OpenAI or Google.
- Only Gemini's free plan is supported. Google may use what is sent there and people may read it, so it is meant for invented or public documents. Production refuses it unless `GEMINI_ALLOWED_IN_PRODUCTION=true`.
- Deleting a document erases its file, chunks, and record from the live system. Audit events, usage records, and any database backups remain.
- A crash at the exact moment an upload is saved can leave a private file without a record. Nothing can reach it, but nothing removes it either.
- Protect URL ingestion against SSRF.

## RAG and prompt injection
- The AI gets only the question, the recent part of the caller's own conversation, and passages of the caller's organization. It has no tools and no database access, so a hostile document has nothing to trigger.
- Everything from users and documents is sent as JSON values, so text cannot pretend to be the end of a passage. The instructions also say to ignore instructions in documents, but no protection depends on that.
- An answer is accepted only if each statement names a passage that was sent and quotes it word for word. Otherwise the AI is asked once more, and then the answer is withheld.
- A real quote does not prove that the statement next to it interprets it correctly. A hostile document can still mislead answers within its own organization. Show users the quotes.
- If the documents answer only part of a question, the answer covers that part and may not say what is missing.
- Membership is checked again after the AI has replied. Someone removed meanwhile gets nothing.
- Never reveal secrets, hidden prompts, or cross-tenant content.

## Conversations
- The database shows a conversation only to its creator within that organization; owners and admins are excluded too.
- Questions, answers, and passages are never logged. Usage records hold only counts.
- With `CHAT_PROVIDER=openai`, `anthropic`, or `gemini`, questions, recent history, and selected passages are sent to that company. OpenAI is asked not to store them for later retrieval; the companies' own retention rules still apply.
- Deleting a conversation erases it. Deleting a document erases its quotes everywhere, but earlier answers keep their own wording, which may repeat what the document said.
- Conversations of a removed member stay stored, invisible to everyone. If the person rejoins, they see them again.
- Each API process answers at most 20 questions at once, so a slow AI provider cannot block other requests.

## Costs and budgets
- A monthly budget for each organization and one for all together limit what stolen accounts, mistakes, or eager users can cost. In production a new organization starts with nothing until the operator grants a budget.
- Budgets rest on estimated prices and are checked before each call, so simultaneous calls can go slightly over. Set a spending limit at the AI provider too. Gemini counts as free: with billing switched on at Google, budgets would not see its cost.
- Production refuses to start with an AI model whose price is unknown.
- Owners and admins see how much was used and for what, but not by whom. The database does record who made each call.
- The API cannot change a budget; the database refuses it.

## Requests to other systems
- Actions exist only in code, each with a strict form. Neither the API, a document, nor AI can add or change one.
- AI can only fill in a form, from the person's own description; it sees no documents. A person checks and sends it.
- Nobody approves their own request. The API and a database constraint both refuse it.
- Text and destination are fixed when the request is made, so what is sent is what was approved. If the action leads elsewhere by then, the request fails.
- Right before sending, the worker checks again that the person asking is still a member who may ask.
- Only an owner who is the organization's single member can do without approval. It is needed again as soon as somebody joins.
- Owners decide whether admins may approve. With one owner and no such admin, nobody can approve that owner's requests.
- Tickets contain what people wrote. They leave the platform, and everyone with access to the repository can read them. Public repositories are refused, also right before sending.
- `@names` in a ticket are changed so that they notify nobody.
- Repeated or interrupted sending leads to one ticket, except in the rare case described in the system design.
- Requests, decisions, results, and changed settings are audited, without the text. Requests are not deleted automatically.

## Connections and tokens
- Only fine-grained GitHub tokens are accepted, because older ones open all of a person's repositories. Give the token one repository and only the permission for issues.
- Tokens are encrypted with AES-256-GCM and bound to their organization and connection, so a copied value is useless elsewhere. The key is in the environment, not the database.
- API and worker both have the key: someone who controls either can read the tokens. On a server the key lies in a file that only the administrator can read.
- No response, log line, or error contains a token.
- Only `https://api.github.com` is called. Redirects are not followed, and no address comes from users. Links to tickets must lead to `https://github.com`.
- Removing a connection erases its token here, but it stays valid at GitHub: revoke it there as well.

## Monitoring
- With `OTEL_EXPORTER_OTLP_ENDPOINT`, metrics go to the monitoring service you choose: durations and results of requests, jobs, and AI calls, and the state of the budget and disk. Without it, nothing is sent.
- Labels are limited to a short list of kinds, such as the address pattern without IDs. Names, organizations, questions, answers, document text, and tokens are not among them, and a test checks what is really sent.
- Logs stay on the server. They contain addresses with IDs, but no texts.

## On a server
- Only the web server (Caddy) accepts connections from the internet, always over HTTPS. The API, databases, and Redis have no open port, and the login server's admin pages are reachable only through an SSH tunnel.
- Networks separate the services: the web app cannot reach the database, and the database cannot reach the internet.
- Containers run without administrator rights or with a few named ones, cannot gain more, and have limits for memory and processes. All but the login server have an unchangeable file system.
- People register themselves and must confirm their email address. Passwords need 12 characters; after repeated failures an account is locked for a while. That does not stop somebody from creating many accounts, so a new organization has no AI budget.
- Secrets are random, created on the server, and kept in one file that only the administrator can read. Whoever has administrator rights on the server can read everything, including documents: protect that access.
- Backups are encrypted before they leave the server. They are kept for 30 days, so deleted documents and accounts remain in them that long. The server can also delete them; use a storage key or bucket rule that forbids it if the provider offers one, and then remove old copies there.
- GitHub publishes the images but has no access to the server.

## Privacy and operations
- Minimize PII.
- Redact sensitive values where appropriate before external model calls.
- Avoid logging full documents, secrets, or raw prompts by default.
- Define retention, deletion, export, and backup policies.
- Use CORS allowlists, HTTPS, secure headers, rate limits, request limits, dependency updates, and least-privilege credentials.
- Do not claim regulatory compliance without assessment.

## Required negative tests
Cross-tenant access to documents, chunks, conversations, citations, workflow runs, and usage must fail. Missing tenant context must return no tenant data. Pooled connections must not retain prior tenant context. Viewer actions must be restricted. Secrets must not appear in logs or API responses.
