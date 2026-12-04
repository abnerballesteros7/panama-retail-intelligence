# PRI Floating Assistant — implementation plan (2026-12-04)

## Product outcome

Add a persistent, Siri-like PRI Intelligence entry point across the authenticated PRI workspace. The assistant must remain part of the existing PRI AI Core; it is not a second chatbot and must never create an alternate authorization path.

## Current application constraints

- The authenticated application is a Streamlit 1.67.0 application. Tenant pages are routed by `dashboard.py` into `src.workspace.show_workspace`; Super Admin is routed into `src.super_admin.show_super_admin`.
- The existing conversational execution path is `src.pri_ai_core.orchestrator.run_cognitive_turn`. It authenticates the principal, constructs verified context, exposes allowlisted tools, and revalidates authorization when tools execute.
- The current full-page chat is in `src/pri_ai.py`. Its provider configuration, quota guard, and data-processing-tier gate must be reused rather than duplicated.
- A browser iframe rendered through `components.html` cannot safely be assumed to overlay or manipulate the Streamlit parent page. The first implementation should use supported Streamlit UI primitives and CSS scoped to a clearly identified launcher; a custom component can be evaluated for richer browser voice integration.
- Browser speech recognition is not universally available. Speech-to-text must be progressive enhancement with a visible text fallback. Speech synthesis must be user initiated and stoppable.

## Delivery sequence

### A. Floating launcher and text conversation

1. Add a single floating launcher visible on authenticated application routes, including Super Admin and tenant workspace routes.
2. Open a compact assistant panel without forcing navigation away from the current module.
3. Reuse the existing authenticated Supabase client and `run_cognitive_turn`; do not make direct provider calls from the UI.
4. Scope in-session conversation history to the authenticated user. Never use a client-supplied user, organization, branch, or role as authorization evidence.
5. Keep the current module as optional descriptive context only. Every data tool must still re-authenticate and authorize its exact scope.
6. Respect the existing provider data-processing gate and quota protections. If PRI AI is paused or unconfigured, show a clear unavailable state rather than silently bypassing the gate.

### B. Voice interaction

1. Add speech recognition only through a supported browser integration with capability detection.
2. Present clear states: idle, listening, processing, speaking, unavailable, and error.
3. Provide stop/cancel controls for listening and speech synthesis.
4. Keep text entry fully functional when speech APIs are missing or denied.
5. Do not record or persist raw audio by default. Request microphone access only after an explicit user action.

### C. Reproducibility and traceability

For each assistant turn, capture a minimized trace contract containing:
- trace schema version and request ID;
- authenticated principal identifier and authorized scope identifiers;
- normalized user request and bounded conversation context fingerprints;
- provider/model identifier and relevant generation settings;
- prompt/contract version;
- ordered tool names, sanitized argument fingerprints, and evidence/result fingerprints;
- response fingerprint, timing, and completion status.

Avoid storing secrets, raw credentials, or unnecessary customer data in trace metadata. Any persistent trace storage must be tenant-isolated, RLS-protected, retention-governed, and separately reviewed before database migration.

Reproducibility means being able to reconstruct the authorized inputs, evidence, tool path, model/provider version, and evaluation outcome. It does **not** promise bit-for-bit identical natural-language output from a stochastic hosted LLM. Deterministic analytical computations should have independent repeatability tests.

## Security invariants

- Existing Supabase Auth identity and PostgreSQL RLS remain authoritative.
- No service-role client, arbitrary SQL, arbitrary Python execution, autonomous writes, or cross-tenant memory.
- All assistant tools remain allowlisted, read-only, permission-filtered, and reauthorized at execution.
- Do not send organization data to an external model unless the existing verified data-processing gate permits it.
- Do not add database migrations or production configuration changes as part of the UI foundation.

## Acceptance criteria

- Launcher appears on all authenticated routes and not on login/unauthenticated pages.
- Opening and closing the panel does not change the selected module or branch.
- A submitted text prompt is executed only through `run_cognitive_turn`.
- User identity and scope changes reset the in-session conversation.
- Unauthorized and expired sessions fail closed.
- Provider pause/unavailability is visible; no fallback bypasses the data-processing gate.
- Voice controls are capability-detected, cancellable, and never required for text use.
- Trace fingerprints are stable for identical normalized inputs; analytical evidence is repeatable; hosted LLM wording is explicitly treated as potentially variable.
- Automated tests cover state isolation, trace fingerprints, unavailable voice fallback, and orchestration integration.

## Implementation boundary for the first PR

The first PR should deliver the smallest safe vertical slice: floating launcher, text interaction through the existing core, user-scoped session history, and tests. Voice and persistent trace storage follow as separate increments after browser integration and privacy review. This avoids shipping an attractive but disconnected orb that cannot securely answer real PRI questions.
