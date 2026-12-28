# Fieldroom
## Native desktop and mobile apps for Django with Rust and NSH

**Design proposal · v0.3 · 28 December 2026**

A technician can open today's work orders in a basement, record an inspection, close the app, and reconnect upstairs. The dispatcher sees the result in Backroom. If the dispatcher reassigned the job in the meantime, the technician gets an honest outcome and the server keeps the new assignment.

That round trip is the first release criterion.

## 1. What a Django developer gets

Install a reusable Django app, define a deliberately small view of business data, register named operations, then run a bundled native client against the development server. Standard lists, details, forms and sync status should require no client code. A product team can ship a branded NSH app with custom screens against the same protocol.

| Project | Responsibility |
|---|---|
| Django application | Business rules, identity, authorization, persistence and transactions |
| Backroom | Dispatch, administration and review |
| Backroom Extras | Optional field and widget descriptions for native equivalents |
| Frontroom | Public intake, shared validation and submission workflows |
| Wagtail | Published instructions, announcements and help |
| Fieldroom | Native work queues and durable offline submissions |
| Oblik, eventually | Generate an initial resource definition and contract tests for human review |

Fieldroom must run with plain Django. No imports from Backroom, Wagtail or Oblik in the core. Share application services across interfaces. Never derive a mobile data policy from ModelAdmin configuration.

### Integration strategy

Support two authoring paths. A standalone Django project registers resources directly. A project with Backroom can attach an explicit Fieldroom configuration to an existing admin. Both paths produce the same resource description and run through the same authorization, validation and command code. Rust and NSH never need to know which Python package supplied a field.

Keep integration imports inside optional adapters. The proposed installation surface is `django-fieldroom` for standalone use and `django-fieldroom[backroom,frontroom]` for a combined deployment. Confirm package names, transitive dependencies and supported versions before publishing. Loading an installed adapter must never publish resources automatically.

| Integration | Reuse | Keep specific to the interface |
|---|---|---|
| Backroom | Compatible list columns, labels, ordering, filters and shared action definitions | Explicit native field allowlist, actor scope, allowed actions and offline policy |
| Backroom Extras | Semantic hints such as a location, constrained choice or attachment | Bundled NSH component and device permissions |
| Frontroom | Django form fields, validators and domain services used by DataBlocks | Public submission rules, HTML rendering, redirects and visitor identity |
| Wagtail | Published, authorized content for the current site and locale | Native rendering, offline eligibility and cache expiry |
| Oblik | Scaffold resource declarations, action forms and cross-interface tests | Human approval of exposure, authorization and offline behavior |

### One business definition across interfaces

Consider a maintenance request submitted through a Frontroom DataBlock. The intake service creates a work order. Backroom dispatches it. Fieldroom displays only the current technician's assignment, with a link to published Wagtail instructions. The technician submits an inspection. The service updates the same order that Backroom displays. Each transition has one authoritative service regardless of its caller.

| Semantic value | Backroom | Frontroom | Fieldroom |
|---|---|---|---|
| Due date | Admin date widget | Public date input where permitted | Native date control |
| Equipment reference | Autocomplete | Restricted search | Scoped picker with cached choices |
| Inspection result | Review column | Public summary only if approved | Choice control |
| Location | Optional Extras map | Public map where permitted | Native map or text address |
| Evidence | File review | Upload form if enabled | Future camera or file picker |

Treat presentation hints as optional. An unsupported read-only map can fall back to an authorized address. An unsupported required input disables the action and explains why. Never interpret an admin callable, HTML fragment, JavaScript widget or arbitrary queryset lookup on the device.

## 2. First application — equipment inspections

A public maintenance request becomes a work order. A dispatcher assigns it to a technician. The technician downloads assigned work, records a result and optional notes, and submits. The dispatcher reviews the result. Use synthetic fixtures and two technicians to demonstrate reassignment.

| Screen | Phone | Desktop |
|---|---|---|
| My jobs | Single list with due time and sync status | Searchable list beside selected detail |
| Inspection | Full screen with persistent draft | Detail pane with keyboard navigation |
| Pending work | Count opens queue and failure reasons | Persistent queue panel with explicit retry |
| Conflict | Current permitted details and local answers | Side-by-side comparison when still authorized |

Use distinct labels for **Draft**, **Saved on device**, **Sending**, **Accepted**, **Needs review** and **Access removed**. A queued inspection stays visibly pending. Show the last successful refresh time. A user should be able to close the app immediately after “Saved on device” appears.

## 3. Architecture

| Component | Owns | Boundary |
|---|---|---|
| django-fieldroom | Resource registry, manifest, snapshot endpoints, command receipts | Calls project policies and services |
| fieldroom-protocol | Versioned JSON examples, schemas and conformance fixtures | Shared by Python and Rust tests |
| fieldroom-core | Rust state machine, HTTP, SQLite, retries and recovery | No NSH types |
| fieldroom-nsh | Rust extension exposing typed operations and subscriptions | No arbitrary SQL, HTTP or token access from screens |
| Fieldroom app | Bundled NSH TSX screens, navigation, accessibility and theming | Reads view state and dispatches user intent |

### Why Native Shell

[Longbridge NSH](https://github.com/longbridge/nsh) supports TSX with Rust extensions through nshm crates and also allows Rust-only applications. Start with bundled TSX for screens and an app-owned Rust extension for the core. This makes layout changes easy to test while keeping pending work independent of screen lifetimes. Revisit Rust-only views after measuring bridge complexity in the prototype.

NSH with the Rust core was compared with two Flutter clients and [selected on 28 December 2026](adr/0007-keep-nsh-and-the-rust-core.md). It's the only client we maintain. Milestone 1's client work waits for [two proofs](milestones/1-platform-gates.md), secret storage and browser sign-in.

Start with macOS and Android to exercise one desktop and one mobile backend. Qualify iOS, Windows and Linux separately. Upstream platform availability does not establish Fieldroom support. Pin the tested NSH revision and record build requirements in the repository.

The server sends data and a constrained manifest. Ship executable code with the app. Even though NSH supports runtime packages, v1 needs no downloaded TSX, dynamic evaluation or remote plugin installation.

### Proposed UI boundary

- observe_jobs() returns local view state and emits committed changes.
- save_draft(job_id, answers) persists an editable draft.
- submit(job_id, action, answers, base_revision) durably queues an immutable command and returns its ID.
- sync_now() requests a single coordinated sync. Closing a screen cancels its subscription only.
- resolve(command_id, decision) discards or creates a new submission after explicit review.

These names describe Fieldroom APIs to implement. Verify typed bindings, async delivery, disposal and lifecycle callbacks against the pinned NSH version before freezing signatures.

## 4. Django authoring model

Illustrative Python for the first downstream application. All Fieldroom symbols are proposed.

```python
from django import forms
from fieldroom import Action, Resource, site

from .models import WorkOrder
from .services import record_inspection


class InspectionForm(forms.Form):
    result = forms.ChoiceField(choices=[
        ("pass", "Pass"),
        ("repair", "Needs repair"),
    ])
    notes = forms.CharField(required=False, max_length=1000)


class MyJobs(Resource):
    key = "jobs"
    model = WorkOrder
    fields = ("asset_label", "due_at", "status")
    list_display = ("asset_label", "due_at", "status")

    def get_queryset(self, request):
        return WorkOrder.objects.assigned_to(request.user)

    @Action(key="inspect", form=InspectionForm, offline=True)
    def inspect(self, request, job, cleaned_data):
        return record_inspection(
            job=job, actor=request.user, **cleaned_data
        )


site.register(MyJobs)
```

The dispatcher resolves the job through the scoped queryset inside a transaction, locks it, rechecks current authority and revision, validates the form, then invokes the action. The service checks business invariants and advances the revision. Every write path, including Backroom reassignment, must advance the same revision. Prove this with integration tests before enabling offline writes.

The id and the revision are always sent and never named in `fields` ([record 8](adr/0008-what-a-resource-has-to-say.md)). Expose only declared fields. Describe a small subset of Django forms explicitly, starting with text, choice, boolean and date fields. Reject unsupported required fields during system checks. Custom widgets need a bundled renderer or a declared alternative. Do not serialize a Django widget tree.

### Optional Backroom authoring path

The following is proposed adapter syntax. Replace the standalone registration line above with this registration in an integrated project. Keep MyJobs as the authoritative resource. The nested configuration belongs to the Fieldroom adapter.

```python
from django.contrib import admin
from fieldroom.integrations.backroom import bind


class WorkOrderAdmin(admin.ModelAdmin):
    list_display = ("asset_label", "due_at", "status", "dispatcher")
    list_filter = ("status",)
    actions = ("approve",)

    class Fieldroom:
        enabled = True
        resource = MyJobs
        inherit = ("list_display", "list_filter")
        actions = ("inspect",)
        offline_actions = ("inspect",)

    @admin.action(description="Approve selected inspections")
    def approve(self, request, queryset):
        approve_inspections(actor=request.user, orders=queryset)


bind(WorkOrderAdmin)
```

Register the admin with the project's existing admin site as usual. The proposed bind function registers the native resource once. Reject duplicate resource keys at startup. Explicit resource presentation wins over inherited hints. Remove list_display from MyJobs to exercise inheritance. Preserve admin column order after intersecting with the resource fields. In this example dispatcher stays private, status becomes a supported filter and approve stays staff-only.

Only explicitly named resource actions may be enabled. Offline eligibility requires both the resource and adapter to allow it. Fail startup checks for unknown actions, unsupported explicit filters and attempts to widen the resource policy. Resolve permissions per request through shared application policies. A native user need not have staff access. Recheck each write on the server even when a cached screen shows an enabled button.

### Content and generation

The Wagtail adapter projects an allowlisted set of published blocks to versioned text, heading, list and link descriptors. Resolve access and locale before returning content. Skip preview and draft revisions. Refresh cached content on reconnect and remove withdrawn instructions. For tasks requiring current instructions, include the reviewed revision in the command and require review when it changes.

Oblik may generate the initial Python declarations and contract fixtures from a domain specification. Default generated resources to unpublished and offline actions to disabled. Commit the generated code to the application and let developers edit it. Running Fieldroom must never require the generator.

### When to extract room-core

Start with local Python descriptors and adapter tests. Consider a small shared package only after two independently usable projects implement the same semantics. Candidates include field types, resource keys, named actions, filter operators, validation errors and capability discovery. Keep policy execution in Django and rendering in each client.

Before extraction, demonstrate two consumers using identical fixtures, document version compatibility and migrate one adapter without changing the wire format. Leave the NSH bridge, sync engine, admin registration and Wagtail block traversal in their own packages. Defer extraction if consumers only share names.

## 5. Wire contract

### API ownership decision · 28 December 2026

**Keep the first HTTP API inside Fieldroom's Django package.** Backroom and Frontroom can call Python services directly. Neither needs to make a network request to its own Django application. There is currently only one confirmed consumer of the native protocol.

| Boundary | Owner | Contract |
|---|---|---|
| Business rules | Host Django application | Scoped queries, authorization, transitions and record revisions |
| Calculation | Oblik | Typed answers, versioned definitions, snapshots and comparisons |
| Staff interface | Backroom | Admin hooks, named views and staff actions |
| Public interface | Frontroom | DataBlock, project forms and published projections |
| Native HTTP | Fieldroom Django adapter | Manifest, authorized snapshots, commands and receipts |
| Device | Rust and NSH | Local state, retries and native presentation |

Each interface resolves its actor and translates inputs and errors. The service enforces business permissions even if the interface already checked them. Keep the HTTP protocol version, action version, formula version and record revision independent.

**When to split.** Implement a second machine client first, such as a partner requesting estimates. A single partner endpoint can live in the host project. If two independent clients require the same resource descriptions, error mapping and command semantics, prove that overlap with shared contract fixtures. Extract only behavior that can be tested and released independently. Preserve Fieldroom URLs, old receipts and pending commands through an upgrade test. Device synchronization and calculation history stay with their owners. Sharing Python descriptors is a separate decision.

### Repository evidence

- Backroom [site_urls](https://github.com/vvangelovski/django-backroom/blob/d3ed156d9c95fdd6a5ee41b6e44ba0b714769ec7/src/backroom/__init__.py) mounts an existing AdminSite. Its [object actions](https://github.com/vvangelovski/django-backroom/blob/d3ed156d9c95fdd6a5ee41b6e44ba0b714769ec7/src/backroom/actions.py) use admin permissions and can return browser responses. Call the underlying service explicitly. Never publish an admin action automatically.
- Frontroom's [block guide](https://github.com/vvangelovski/frontroom/blob/28d5708aaf5058429f33d62d34a5eac2d8c57f95/docs/blocks.md) covers nested placement, independent filters and service-backed submissions. Its [ownership guide](https://github.com/vvangelovski/frontroom/blob/28d5708aaf5058429f33d62d34a5eac2d8c57f95/docs/owners.md) describes separate responsibilities for ownership, related fields and inlines. Explicitly scope each native lookup.

### Proposed fieldroom.api modules

| Module | Responsibility |
|---|---|
| manifest | Resolve enabled resources and actor-specific capabilities. |
| snapshots | Return scoped records and permitted choices or a capacity error. |
| commands | Parse envelopes, resolve explicit handlers and map errors to stable codes. |
| receipts | Coordinate duplicate claims and reconcile uncertain delivery within the same account. |

Keep protocol fixtures shared with Rust. Exercise native commands with CMS and admin routes disabled. No application service should require a ModelAdmin, Wagtail block or NSH object.

### One operation across interfaces

A Frontroom form creates a maintenance request. A Backroom action assigns it through the project's service. Every assignment path advances the same work-order revision. Backroom's browser conflict checks remain local to that interface. Never use a browser form fingerprint as a native revision. Reassign through Backroom while the phone is offline and verify that replay cannot modify the former assignee's job.

### Optional Oblik integration

Oblik begins with managed calculations. Editable resource generation is a later experiment. A generated inspection app can operate without the generator. An app using managed run history installs Oblik on the server.

A native estimate action returns the permitted result and calculation identity. Carry the expected formula version separately from the work-order revision. A changed formula or tariff requires explicit review before applying a new price. A pending device submission is never an authoritative quote.

Start with a bounded pure calculation. If persistent Oblik history is required, correlate the Run with the command ID and actor. Preserve the run service's separate attempt transaction. Reconcile an existing attempt before retrying. Recheck authorization and record revision before committing the business update and receipt together. A successful calculation with a rejected update remains historical. Test a crash between calculation and commit before allowing this workflow offline.

### Native endpoints

Base path `/fieldroom/v1/`. The installed app selects a trusted server profile. The server derives account and workspace access from the authenticated session. IDs are opaque strings, timestamps UTC with explicit offsets, and revisions equality tokens.

| Request | Result |
|---|---|
| GET manifest | Protocol version, manifest revision, resource descriptors, action schemas, labels and required client features |
| GET jobs | Complete authorized snapshot for this bounded pilot, including per-record permitted actions |
| POST jobs/{id}/actions/inspect | One immutable command, with a durable outcome |
| GET commands/{command_id} | Account-scoped receipt lookup after an uncertain outcome |

Example POST body for an offline inspection

```json
{
  "command_id": "74f54bc7-a280-4f97-9da7-63d7d51908a8",
  "base_revision": "17",
  "action_version": 1,
  "answers": {"result": "repair", "notes": "Replace belt"}
}
```

Successful receipt

```json
{
  "command_id": "74f54bc7-a280-4f97-9da7-63d7d51908a8",
  "outcome": "accepted",
  "revision": "18"
}
```

A receipt confirms a past operation. Refresh the authorized projection separately. A completed job may disappear from the queue immediately.

Allow additive optional fields. Unknown required capabilities disable the affected action with an upgrade message. Preserve queued command versions across app upgrades. Never silently reinterpret an old answer under new form semantics.

## 6. Offline correctness

### Local state

Use a separate SQLite store per server, workspace and account. Keep server records, editable drafts, immutable outgoing commands, receipts and sync metadata separate. Render pending status as an overlay on the last confirmed record. In one local transaction, enqueue the command and mark the draft submitted. Enforce at most one unresolved submission per job in v1.

### Reconnect algorithm

1. Restore the account, refresh authentication and verify protocol compatibility.
2. Reconcile uncertain submissions through receipt lookup before deciding a missing job means failure.
3. Refresh the authorized snapshot. Replace the previous snapshot atomically only after validating a complete response. A failed or truncated download cannot imply deletion.
4. Send eligible pending commands in creation order. Pause only the affected job on conflict. Persist outcomes before advancing the queue.
5. Refresh again after successful writes. On restart treat interrupted sends as uncertain. Reuse the original command ID and payload for retries.

Run on launch, foreground resume, explicit refresh and connectivity recovery. Background execution is opportunistic. Correctness must survive an operating system killing the process at any point.

### Server guarantees

Enforce a unique receipt key on workspace, actor and command ID. Compare the stored target, action, version and canonical payload for duplicate requests. Reject key reuse with different content. Serialize concurrent duplicates through a database constraint and transaction. Check an existing receipt before rejecting a stale revision on replay.

Commit the business change and success receipt together in the same database. External notifications require a transactional outbox and idempotent consumers. Keep pilot receipts for the entire pilot. Before introducing expiry, define a maximum retry age and prevent automatic replay beyond the retention window.

| Outcome | Client behavior |
|---|---|
| Timeout, disconnect or 5xx | Retry with capped exponential backoff and jitter, keeping the same ID |
| 429 | Honor Retry-After |
| 401 | Pause the account and request sign-in |
| 403 or unavailable target | Stop submission, remove inaccessible details and reconcile any receipt |
| 409 stale revision | Fetch current permitted state and offer explicit review |
| 409 key reuse | Stop and report a client consistency error |
| 422 invalid answers | Show field errors, reopen a draft and use a new ID after correction |

Never overwrite a concurrent change automatically. A technician who still has access may review and submit against the latest revision. A reassigned technician must not see the new assignee or updated details. A pending command with an uncertain outcome must retain enough receipt metadata for reconciliation.

### Why snapshots first

Bound the demo to 250 assigned jobs per account. Return an explicit capacity error above the limit. Never silently truncate. Measure response size, latency and battery cost before introducing delta sync. A later change feed must handle scope exits, deletions, expired cursors, consistent pagination and full recovery. An updated timestamp alone cannot represent reassignment out of scope.

## 7. Trust and device policy

Use an existing identity provider with system-browser sign-in and authorization code flow with PKCE. Store credentials in the platform credential store. Use established libraries and TLS. Keep tokens and record contents out of logs. Restrict mobile clients to configured service origins.

Offline access is an explicit project decision. A disconnected device cannot learn about revocation immediately. Set an offline access window, lock cached views when it expires, and require online reauthorization. For the pilot use synthetic data only. Before real deployment verify encrypted local storage, backup exclusion, account switching, logout cleanup and the handling of unsent work after revocation.

On voluntary logout warn about pending work and offer sync or explicit discard. On confirmed revocation purge inaccessible content including drafts and queued answers under the deployment policy. Never transfer pending work to another identity.

## 8. Delivery plan

| Milestone | Exit test |
|---|---|
| 0 — NSH feasibility | Build and install on macOS and Android. Call Rust from a bundled screen, write SQLite, restart, restore state and unsubscribe cleanly. Test keyboard, focus and screen reader labels. |
| 1 — Online workflow | A plain Django demo serves jobs and validates inspections. The same screen definitions work on both targets. |
| 2 — Offline workflow | Submit in airplane mode, kill the app, reconnect and observe exactly one inspection after a deliberately lost response. |
| 3 — Concurrency | Two devices submit revision 17. Only one succeeds. Demonstrate reassignment and account isolation. |
| 4 — Reuse | Implement a second app using the Frontroom Salon scenario. Cache today's appointments, queue a visit note, and keep slot allocation online. No changes to the sync engine. |
| 5 — Pilot readiness | Review data retention, device policy, migration recovery, packaging and support matrix. Publish a downstream quickstart and compatibility policy. |

### Test strategy

- Django transaction tests on a database with real row locking. Exercise duplicate commands concurrently, rollback, lost responses, stale revisions, permission changes and form errors.
- Rust tests with temporary SQLite databases, a controllable clock and scripted network failures. Crash before and after every durable transition. Test upgrades with pending work.
- Shared JSON fixtures consumed by both languages. Include missing fields, unknown optional fields, unsupported versions and invalid forms.
- Installed-app tests on both initial targets. Cover cold launch offline, accessibility, keyboard navigation, interrupted sign-in and repeated foreground events.
- Record sync duration, pending count, oldest pending age and outcome counts without logging business payloads.

### Ecosystem acceptance tests

1. Install only Django and Fieldroom. Run the inspection workflow without importing any optional integration.
2. Register the equivalent Backroom resource in a separate test configuration. Compare normalized manifests and command outcomes for the same actor. Add a private admin column and confirm it never appears in the API or SQLite.
3. Submit a public request through Frontroom, assign it in Backroom, complete it offline in Fieldroom and verify the accepted inspection appears once in Backroom. Reassign before reconnecting and verify the alternate outcome.
4. Change a shared validator and verify every participating form enforces it. Confirm a public visitor cannot invoke the technician action.
5. Exercise an Extras hint with and without its renderer. Publish, translate and withdraw Wagtail instructions. Verify that drafts and restricted content stay out of the snapshot.
6. When Oblik integration lands, run its generated example without Oblik installed. Verify no resource is exposed until explicitly enabled.

Run tests 1–4 before declaring the combined workflow supported. Gate each additional adapter on its own fixtures and supported-version matrix. Keep the standalone release independent of optional adapter schedules.

## 9. Decisions to defer

No general ORM replication, arbitrary offline CRUD, remote executable screens, cross-device draft merging, push delivery, media uploads or graphical screen builder in the first release. Add camera and barcode access through explicit NSH capabilities when a second workflow needs them.

The first architectural review should answer three questions. Can an ordinary Django developer add a workflow without Rust? Can a Rust developer replace a screen without rewriting sync? Can a technician tell whether a submission actually reached the server? If any answer is unclear, improve that boundary before adding more components.

## References

- [Native Shell repository and platform matrix](https://github.com/longbridge/nsh)
- [NSH goals and component boundaries](https://nsh.dev/docs/goals)
- [Frontroom examples](https://github.com/vvangelovski/frontroom/tree/main/examples)
- [Django Backroom](https://github.com/vvangelovski/django-backroom)
