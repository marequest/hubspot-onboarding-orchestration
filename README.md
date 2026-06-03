# Client Onboarding Orchestration — HubSpot → Drive → ClickUp → Client Bible

> A three-workflow n8n system that takes one event — a HubSpot deal flipping to **Closed Won** — and fans it out into a complete client onboarding: a custom Google Drive folder tree shaped by which services were sold, a templated ClickUp folder with lists pruned to match the same packages, the signed contract PDF in the right place, a row in the master client registry, and a Client Bible Google Doc that pulls full call history from across HubSpot when the onboarding form is submitted.

![Status](https://img.shields.io/badge/status-reference%20implementation-blue)
![Stack](https://img.shields.io/badge/built%20with-n8n%20%7C%20HubSpot%20%7C%20ClickUp%20%7C%20Drive-green)
![Type](https://img.shields.io/badge/type-event--driven%20orchestration-orange)

---

<img width="1316" height="1009" alt="Screenshot 2026-06-01 at 13 07 16" src="https://github.com/user-attachments/assets/2f9b217b-c8e5-45d9-8bb7-d541466e0d93" />

## 🎯 The Problem

A marketing agency closes a new client in HubSpot. Now somebody has to:

- Create a Google Drive folder for that client
- Inside it, create the *right* folders — Paid Ads only if they bought ads, SEO only if they bought SEO, social only if they bought social
- Download the signed contract PDF from HubSpot and drop it in the Onboarding folder
- Add the client to the agency's master ClickUp "ALL CLIENTS" list with deal value, services, SEO tier
- Create a templated ClickUp folder for the client and prune the lists that don't apply to *this* client's packages
- Notify the team in #onboarding-alerts
- When the client fills out the intake form, build a Client Bible document that includes every sales call (across deal, contact, and company associations) with AI summaries, sorted chronologically, uploaded to the client's Drive folder

Manually this took an hour per client and got skipped or done inconsistently when things were busy. Folders were missing. Contracts ended up in the wrong place. The team didn't know a new client had landed until somebody mentioned it in standup.

## 💡 The Solution

Three n8n workflows that share state and chain into each other on a single trigger:

1. **`Contract: HubSpot Closed Won → Create Drive Folders`** — the entry point. Webhook from HubSpot fires on every deal property change; a guard short-circuits all events except `dealstage = closedwon`. Resolves packages → service categories, builds the conditional folder tree, uploads the contract, creates the ALL CLIENTS row, then hands off to workflow 2.
2. **`Create Templated ClickUp Folder`** — sub-workflow triggered once by workflow 1. Instantiates a ClickUp folder from a template, waits, then *deletes the lists the client didn't buy*. Notifies the team.
3. **`ClickUp Form Submitted` (Client Bible)** — independent flow. When the onboarding form is submitted in ClickUp, this pulls all HubSpot context — deal data plus call history aggregated from three different association paths — and builds a Client Bible Google Doc inside the client's Drive folder.

The whole sequence is event-driven: nobody clicks "run". The HubSpot stage change does everything.

## 🏗️ Architecture

```mermaid
flowchart TB
    classDef trigger fill:#fef3c7,stroke:#d97706,stroke-width:2px,color:#000
    classDef integ   fill:#dcfce7,stroke:#16a34a,stroke-width:2px,color:#000
    classDef decide  fill:#fee2e2,stroke:#dc2626,stroke-width:2px,color:#000
    classDef store   fill:#dbeafe,stroke:#2563eb,stroke-width:2px,color:#000
    classDef human   fill:#fce7f3,stroke:#db2777,stroke-width:2px,color:#000

    subgraph WF1 [WORKFLOW 1 — HubSpot Closed Won → Drive Folders]
        HS([HubSpot webhook<br/>deal.propertyChange]):::trigger --> GUARD{propertyValue<br/>= closedwon?}:::decide
        GUARD -->|no| STOP1[Drop event]:::store
        GUARD -->|yes| DEAL[Get deal + line items<br/>+ contact + contact details]:::integ
        DEAL --> PKG[Resolve packages →<br/>service categories]:::integ
        PKG --> ROOT[Create client root<br/>folder in Drive]:::integ
        ROOT --> STATIC[(workflow static data:<br/>rootFolderId)]:::store
        STATIC --> TREE[Build conditional<br/>folder tree from packages]:::integ
        TREE --> PARENTS[Create parent folders]:::integ
        PARENTS --> CHILDREN[Create sub-folders<br/>under root]:::integ
        DEAL --> QUOTE[Pull contract PDF<br/>from HubSpot Quotes]:::integ
        QUOTE --> UPLOAD[Upload contract to<br/>Onboarding folder]:::integ
        CHILDREN --> ALLCLIENTS[Create ALL CLIENTS<br/>row in ClickUp<br/>with full deal payload]:::integ
        UPLOAD --> ALLCLIENTS
        ALLCLIENTS --> HANDOFF([executeWorkflow<br/>executeOnce: true]):::trigger
    end

    subgraph WF2 [WORKFLOW 2 — Create Templated ClickUp Folder]
        HANDOFF --> TPL[Create folder<br/>from ClickUp template]:::integ
        TPL --> WAIT[Wait for template<br/>instantiation]:::integ
        WAIT --> PKG2[Get packages<br/>from deal again]:::integ
        PKG2 --> PRUNE[Delete unnecessary lists<br/>not bought by client]:::integ
        PRUNE --> NOTIFY[Send to<br/>#onboarding-alerts]:::human
    end

    subgraph WF3 [WORKFLOW 3 — Client Bible: Form Submitted]
        FORM([ClickUp form trigger<br/>Client Bible intake]):::trigger --> TASK[Get full task<br/>+ custom fields]:::integ
        TASK --> HASID{HubSpot Deal ID<br/>filled?}:::decide
        HASID -->|no| SIMPLE[Build simple doc<br/>ClickUp data only]:::integ
        HASID -->|yes| HSGET[Get HubSpot deal<br/>amount, MRR, stage]:::integ

        HSGET --> SRC1[deal → contacts → calls]:::integ
        HSGET --> SRC2[deal → companies → calls]:::integ
        HSGET --> SRC3[deal → calls<br/>direct]:::integ

        SRC1 --> MERGE[Merge + dedupe<br/>call IDs]:::integ
        SRC2 --> MERGE
        SRC3 --> MERGE

        MERGE --> CALLS[Get each call's<br/>title, AI summary, notes,<br/>recording URL]:::integ
        CALLS --> SORT[Sort chronologically<br/>oldest first]:::integ
        SORT --> DOC[Build Client Bible HTML:<br/>client header + deal +<br/>discovery + call history]:::integ
        SIMPLE --> DRIVE
        DOC --> DRIVE[Upload as native<br/>Google Doc to client folder]:::integ
    end
```

## 🧠 Engineering decisions worth highlighting

**Fan-out from a single event.** This is the textbook shape: one business event (deal closes) drives a set of independent side-effects (folders, contract, registry, ClickUp space, notification, eventual doc). Splitting it into three n8n workflows means each side-effect is testable and replayable in isolation — if folder creation fails, the ClickUp work isn't blocked behind it.

**Conditional structure driven by the catalogue, not by the workflow.** The folder tree and the ClickUp list pruning are both data-driven from the `packageServiceMap` — when the agency adds a new service, the mapping changes in one place, not across two workflows. The n8n nodes themselves are agnostic about which packages exist.

**Workflow static data as cross-node memory.** The client root folder ID is stored in n8n's `getWorkflowStaticData('global')` so every subfolder created downstream uses it as parent. This keeps the workflow declarative — nodes don't have to thread the root ID through every connection by hand.

**`executeOnce: true` on the handoff.** Workflow 1 produces multiple items upstream (line items, etc.), but the handoff to workflow 2 must fire exactly once per closed deal. The `executeOnce` flag on the executeWorkflow node is a small detail that takes some n8n experience to know about — and it's the difference between one templated folder and N templated folders per close.

**Three association paths to find every call.** In HubSpot, a sales call can be attached to the deal directly, *or* to a contact on the deal, *or* to a company on the deal. None of these paths catches all calls on its own. Workflow 3 queries all three (`deal → contacts → calls`, `deal → companies → calls`, `deal → calls` direct), merges them, then dedupes by call ID. The same call often appears via multiple paths — dedupe is mandatory, not optional.

**Static fallback when there's no HubSpot link.** If the form's `HubSpot Deal ID` custom field is empty, workflow 3 doesn't fail — it just builds a simpler doc with whatever's in ClickUp. This is the kind of degradation that keeps a pipeline useful when one upstream system is misconfigured.

**Webhook guard before anything else.** HubSpot's `deal.propertyChange` event fires on *every* property change on every deal — most of which aren't stage changes, and most stage changes aren't closed-won. A single `if` node early in workflow 1 drops everything except `propertyValue === "closedwon"`, so the rest of the workflow only runs on real events. Cheap, but it prevents a flood of pointless executions.

## 📊 Results

- ⏱️ Per-client onboarding setup time dropped from ~1 hour to **0 minutes of human work**
- ✅ Zero "we forgot to set up the folders" or "the contract isn't filed" incidents after rollout
- 🎯 Folder structure now matches exactly what each client paid for — no extra empty SEO folders for PPC-only clients, no missing folders for multi-service clients
- 📘 Sales handoff to delivery is one document (Client Bible), automatically generated, always current with the call history at deal close

## 🧰 Built With

- **Orchestration:** n8n — 3 workflows, ~70 nodes total
- **CRM:** HubSpot (deal stage webhook, deal/line-items/quotes/contacts/companies/calls APIs, contract PDF download)
- **Project mgmt:** ClickUp v2 + v3 APIs (folder templates, list management, custom fields, chat channels)
- **Storage:** Google Drive (Shared Drives, native Google Doc upload)
- **Glue:** custom Code nodes for package→service resolution, folder tree building, call dedupe, markdown/HTML building

## 🚀 Running / Importing It

> ⚠️ **This is a sanitized reference implementation.** Agency brand, internal emails, ClickUp resource IDs, HubSpot portal/subscription IDs, Drive IDs, webhook paths, and sample webhook payload IDs have been replaced with placeholders. n8n stores credentials by reference (no secrets inside JSON).

1. Import the three workflows from `workflows/` into your n8n instance — in numbered order.
2. Re-attach credentials for: HubSpot (OAuth2 + private app token), ClickUp OAuth2, Google Drive OAuth2, generic HTTP for ClickUp v3 endpoints.
3. Replace the following placeholders with your own values:
   - `youragency.com`, `Your Agency`, `YOUR_AGENCY` — your branding
   - `YOUR_SHARED_DRIVE_ID` — the Google Shared Drive client folders live in
   - `YOUR_CLICKUP_TEAM_ID` — your ClickUp workspace
   - `YOUR_CLICKUP_SPACE_ID` — the space client folders live in
   - `YOUR_CLICKUP_ALL_CLIENTS_LIST_ID` — your master client registry list
   - `YOUR_CLICKUP_TEMPLATE_ID` — the folder template clients are spun up from
   - `YOUR_CLICKUP_ONBOARDING_CHANNEL_ID` — your team alert channel
   - `YOUR_HUBSPOT_PORTAL_ID`, `YOUR_HUBSPOT_SUBSCRIPTION_ID` — your portal
4. Adapt `packageServiceMap`, the folder tree definition, and the SEO tier mapping (`Scale → Gold`, etc.) inside the Code nodes to your own service catalogue.
5. Point a HubSpot webhook for `deal.propertyChange` at workflow 1's webhook URL.

A helper script that runs the placeholder substitution is included at [`scripts/sanitize_n8n.py`](scripts/sanitize_n8n.py).

## 📝 Notes & Learnings

**Splitting into 3 workflows beat 1 mega-flow.** First version was a single 80-node monster. Debugging was painful and replaying a failed step meant replaying the whole thing. The current shape — Drive setup, ClickUp templating, and Client Bible as three separate flows with explicit handoffs — is what made it maintainable. Each workflow has one job and an obvious owner.

**HubSpot webhooks send arrays.** The webhook delivers events as `body[0]` and can deliver batches in principle. Workflow 1 currently processes only the first event; for the agency's volume this is fine, but a production-hardened version would iterate. The sticky note flags this explicitly so the next person who works on it knows.

**Subfolder nesting is declared but flattened.** The folder tree has parent/child relationships declared in the data structure (`parentRef` / `selfKey`), but the current implementation creates everything one level under the client root. A future revision would build a parent-ID map and create children with the right parent. Honest about it in the in-workflow docs.

**The Client Bible call-merge taught me to never trust a single association path.** First version only used `deal → calls`. We were missing 30%+ of calls because reps logged them against the contact instead. Adding the contact and company paths plus dedupe was a clear lift.

**If I rebuilt this in 2026.** I'd extract `packageServiceMap` and the folder tree into a single config file (JSON or YAML) that both workflows read, so the catalogue is defined exactly once. I'd also probably add a small dashboard that shows pending closed-won deals and their orchestration status — the n8n executions view does the job but isn't visible to the team that cares.

---

*Part of my [portfolio](https://www.markojovicic.rs/) — AI & Automation Engineering. See also: [Lead Outreach System](https://github.com/marequest/lead-outreach-research-system), [CSM Email Ticketing](https://github.com/marequest/csm-email-ticketing), and [other projects](https://github.com/marequest).*
