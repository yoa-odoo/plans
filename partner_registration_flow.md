# Partner Registration Flow — Build Plan

**Author:** Claude (plan-development skill)
**For:** Yousef Alsheikh — Team Leader, Odoo Middle East
**Module:** `partner_registration_flow`
**Target:** Odoo 19.0 (Community + Enterprise installed locally)
**Status:** Awaiting approval before scaffolding

---

## 1. Architecture & Environment

**Detection result:** **Local** architecture, non-canonical layout.

The skill's default Local layout expects `instances/<name>/odoo.conf`. Your setup is simpler: a single global `odoo.conf` at the repo root with a flat `custom-addons/` folder. Both are valid Local — yours is the more common "single dev machine" shape. **Pre-Flight A (instance + DB scaffold) is skipped** because the instance already exists.

| Item | Value |
|------|-------|
| Repo root | `C:\odoo-dev\` |
| Odoo source | `C:\odoo-dev\odoo\` (version 19.0.0 final, confirmed in `odoo/odoo/release.py`) |
| Enterprise source | `C:\odoo-dev\enterprise\` |
| Python venv | `C:\odoo-dev\odoo19-venv\Scripts\python.exe` |
| Odoo config file | `C:\odoo-dev\odoo.conf` |
| Custom-addons dir | `C:\odoo-dev\custom-addons\` (currently empty) |
| Module path (this build) | `C:\odoo-dev\custom-addons\partner_registration_flow\` |
| Validation database | `test_db` (existing — has `base` + `mail` installed and 41 partners) |
| Postgres | local, port 5432, user `odoo` / password `odoo` |
| psql binary | `C:\Program Files\PostgreSQL\16\bin\psql.exe` |

---

## 2. Plain-English Recap of What We're Building

A controlled gate for creating new contacts (`res.partner` — Odoo's single table for companies, individuals, addresses, vendors, customers, and employee personal info). Today anyone with contact-creation rights can create a partner and immediately use it on a Sale Order or Vendor Bill. After this module is installed, every new contact lands in a `pending` state, sits there until a member of the new **Contact Approver** group clicks Approve or Reject, and only after approval can it be used downstream.

This is a **4-eyes control** — the person who creates the contact cannot also approve it (the buttons are only visible to the Contact Approver group, which the creator typically isn't in). The audit trail goes into the chatter (Odoo's record-level history log, with full who/when/what).

---

## 3. Glossary (Odoo terms used below)

| Term | Plain English |
|------|---------------|
| **res.partner** | The contact table. Stores companies, people, addresses, vendors, customers — all in one model. |
| **_inherit** | Add fields/methods to an existing model without replacing it. The original model and ours merge at load time. |
| **xpath inheritance** | XML technique for surgically adding/changing one element in an existing view, without copy-pasting the whole view. |
| **chatter** | The message + log thread visible at the bottom of any form view. Backed by `mail.thread`. |
| **activity** | A "To Do" item assigned to a user, with a due date and type, attached to any record. Backed by `mail.activity.mixin`. |
| **ir.model.access.csv** | Row-level permission file — who can read/write/create/unlink which model. |
| **record rule** | Row-level filter applied at the ORM level — restricts WHICH records a user sees, vs ACL which is yes/no on the whole model. |
| **wizard** | A `models.TransientModel` (auto-deleted after a few hours) used to collect input in a popup before performing an action. |
| **manifest** | The `__manifest__.py` file — module metadata + dependency list + asset bundle. |
| **post_init_hook** | A Python function the module declares in its manifest and Odoo runs once, right after the first install. |
| **migration script** | A Python file under `migrations/<version>/post-migrate.py`. Runs on `-u` (upgrade) at a specific schema version. We don't strictly need one — see §10. |
| **customer_rank / supplier_rank** | Integer fields on `res.partner` (added by the `account` module). `> 0` means "treat this partner as a customer / vendor in transactional flows". This is the native Odoo way of flagging Customer vs Vendor — there's no separate boolean. |
| **work_contact_id** | Many2one on `hr.employee` pointing back to `res.partner`. The single native link between an employee record and their partner record. The reverse One2many on partner is called `employee_ids`. |

---

## 4. Decisions Locked In (Answered During Interview)

| # | Question | Your answer | What it means |
|---|----------|-------------|---------------|
| 1 | Validation DB | `test_db` | I'll install `hr`, `sale`, `purchase`, `account` as dependencies on top of the existing `base` + `mail` during Stage 2. The 41 existing partners will exercise the auto-approve migration rule. |
| 2 | Blocking strategy | Hard-depend on `sale`, `purchase`, `account` (+ `hr`) | The manifest will list these as `depends`. We inherit `sale.order`, `purchase.order`, `account.move` and raise a clear `ValidationError` if a non-approved partner is used. Cleanest UX — user gets an exact error message. |
| 3 | Child contacts (`parent_id` set) | Exempt | Addresses and contact persons under an already-approved company auto-approve and skip the flags-required rule. Keeps approval volume sane. |
| 4 | Employee flag | Auto-create draft `hr.employee` on save | If "Employee" is ticked at create time, the module creates a draft `hr.employee` linked via `work_contact_id`. The approval-time check (`len(partner.employee_ids) > 0`) then naturally passes. HR finishes filling in the employee record later. |

### Assumptions I'm making (override at approval if wrong)

1. **Rejected is final.** Once a contact is rejected, it stays rejected. No "resubmit" button. To revive it, an administrator can flip the state from the chatter context menu or via developer mode. Rationale: rejected contacts shouldn't quietly re-enter the pipeline.
2. **Pending records are read-only for everyone** — creator AND approver. The approver approves or rejects what was submitted, no edits in flight. Rationale: keeps the audit trail honest ("I approved X" means X exactly as the creator submitted).
3. **No record-level multi-company restriction added by this module.** `res.partner` is intentionally cross-company in standard Odoo. We don't change that. The new `state` field is also shared across companies. If a multi-company customer wants per-company approval, that's a future enhancement.
4. **No portal exposure.** Customer / vendor portal users do not see the approval state, the Approve/Reject buttons, or the rejection reason. This is internal back-office only.

---

## 5. Dependencies

The manifest's `depends` list. Each dep is justified — no "just in case" entries.

| Module | Why this addon needs it |
|--------|-------------------------|
| `base` | Defines `res.partner`, `res.groups`, `res.users`. Always. |
| `mail` | We use `mail.thread` for chatter logging and `mail.activity.mixin` for the approval Activity. Already installed on `test_db`. |
| `contacts` | The Contacts application UI (menus, kanban, form view we'll inherit). Will be auto-installed by the account/sale chain anyway, but listing it explicitly documents intent. |
| `account` | Provides `customer_rank` and `supplier_rank` fields on `res.partner`. Provides `account.move` (which we inherit to block non-approved partners on invoices/bills). |
| `sale` | Provides `sale.order` (which we inherit to block non-approved partners on quotes/orders). |
| `purchase` | Provides `purchase.order` (which we inherit to block non-approved partners on POs). |
| `hr` | Provides `hr.employee.work_contact_id` and `res.partner.employee_ids`. We auto-create `hr.employee` records when "Employee" is ticked. |

**Verified before Stage 2:** I will run a `psql` check against `test_db` to confirm `base` + `mail` are installed, then pass the remaining 5 modules in a single `-i` call so a missing one surfaces as a clear "module not found" error.

---

## 6. Required Configuration (feature groups / settings)

After analyzing the workflow, **no feature groups need to be force-enabled** by this module. Justification:

- We do **not** use lots/serials → `stock.group_production_lot` not needed.
- We do **not** use multi-company gating → `base.group_multi_company` not needed.
- We do **not** use analytic accounts → `analytic.group_analytic_accounting` not needed.
- Activities and chatter work out of the box on `res.partner`.

The only new group is **`group_contact_approver`**, which this module defines itself. It is **not** auto-enabled for any user — manually assigned via Settings → Users.

---

## 7. File Tree (what I'll create)

```
custom-addons/partner_registration_flow/
├── __init__.py                                  # imports models/ and wizards/
├── __manifest__.py                              # module metadata + depends + data
│
├── security/
│   ├── partner_approver_group.xml               # defines group_contact_approver
│   └── ir.model.access.csv                      # ACL for the wizard model
│
├── data/
│   └── mail_activity_type.xml                   # "Contact Approval" activity type (optional, see §8.3)
│
├── models/
│   ├── __init__.py
│   ├── res_partner.py                           # state field, validation, approve/reject methods
│   ├── sale_order.py                            # block non-approved partners
│   ├── purchase_order.py                        # block non-approved partners
│   └── account_move.py                          # block non-approved partners on invoices/bills
│
├── wizards/
│   ├── __init__.py
│   └── partner_rejection_wizard.py              # captures mandatory rejection reason
│
├── views/
│   ├── res_partner_views.xml                    # xpath: add state, buttons, hide-when rules
│   └── partner_rejection_wizard_views.xml       # the rejection popup form
│
├── hooks.py                                     # post_init_hook: auto-approve existing partners
│
└── doc/
    ├── user_manual.md                           # written after Stage 3 passes
    └── testing_manual.md                        # written after Stage 3 passes
```

**Total: 14 files**, around 500 lines of code, no migration scripts (see §10).

---

## 8. How Each Piece Works (Plain English)

### 8.1 The new field on `res.partner`

A single `state` field (Selection: pending / approved / rejected) is added to the contact. New companies/individuals default to `pending`. Child contacts (with `parent_id` set) default to `approved` and are exempt from the rest of the flow. We also store `rejection_reason` (text), `approver_id` (Many2one to `res.users`), and `decision_date` (Datetime) for audit.

### 8.2 The flags-required rule on save

When a new contact (with no `parent_id`) is created, we check that at least one of these is true:
- `customer_rank > 0` (Customer ticked)
- `supplier_rank > 0` (Vendor ticked)
- `is_employee_intent = True` (the new boolean we add to mean "this person is or will be an employee")

If none are true, we raise `ValidationError("You must mark this contact as at least one of: Customer, Vendor, Employee.")` — the save is aborted, the form stays open.

If `is_employee_intent` was ticked, immediately after save (in the same `create` override) we create a draft `hr.employee(name=partner.name, work_contact_id=partner.id)`. From that moment, `partner.employee_ids` is non-empty.

> **Why a new `is_employee_intent` boolean and not just check `employee_ids`?**
> Because at create time `employee_ids` is always empty (the partner doesn't exist yet). We need a user-settable flag in the form. Once saved, the employee record exists, but the intent flag remains as a visible indicator on the partner form.

### 8.3 The approval Activity

Right after save (still in the `create` override, for `state == 'pending'` records only), the module:
1. Loops over every user in `group_contact_approver`.
2. For each, creates an `mail.activity` on the partner record:
   - `activity_type_id` = "To Do" (Odoo's standard `mail.mail_activity_data_todo`) — no need for a custom type.
   - `summary` = `"Approve new contact: {partner.name}"`
   - `user_id` = the approver
   - `date_deadline` = today
3. Clicking the activity in the user's home menu opens the partner form (standard activity behaviour).

> **Decision:** I'm using Odoo's built-in "To Do" activity type. A custom "Contact Approval" type adds visual differentiation but isn't required. Tradeoff: built-in keeps the module smaller and lets the activity appear in users' standard "My Activities" widgets. Pivot to a custom type later if Odoo MEA wants its own icon/colour.

### 8.4 The Approve / Reject buttons

Added to the partner form via XML xpath inheritance, just above the chatter:

```
[ Approve ]    [ Reject ]
```

Both buttons are wrapped in a `<group>` with `invisible="state != 'pending'"` AND `groups="partner_registration_flow.group_contact_approver"` — so they show only to approvers, only when the contact is in `pending` state. This is the cleanest Odoo 19 way to control visibility (Odoo 18+ replaced the older `attrs={"invisible": ...}` syntax).

**Approve** calls `action_approve()` which:
- Asserts caller is in `group_contact_approver` (defence in depth — never trust UI alone).
- Sets `state = 'approved'`, `approver_id = self.env.user`, `decision_date = fields.Datetime.now()`.
- Marks the user's own approval activity as done (closes it from their activity list).
- Cancels remaining approvers' activities on this partner (it's been handled).
- Posts to the chatter: `"Approved by Yousef Alsheikh on 2026-05-16 14:32"`.
- Creates a small follow-up Activity on the creator (`mail.mail_activity_data_todo`) saying "Your contact 'ACME Ltd' was approved" — that's how they find out, since they may not be online when it happens.

**Reject** opens the rejection wizard (see §8.5), which on confirm calls the wizard's `action_confirm_reject()` doing the symmetric flow.

### 8.5 The rejection wizard

A `TransientModel` (`partner.rejection.wizard`) with a single mandatory `reason` text field. The Reject button on the partner form opens it as a popup. When the approver clicks Confirm, the wizard:
1. Writes the partner: `state = 'rejected'`, `rejection_reason = reason`, `approver_id`, `decision_date`.
2. Closes activities.
3. Posts the rejection (with reason) to chatter.
4. Creates an Activity on the creator: "Your contact 'X' was rejected: <reason>".

> **Why a wizard and not just a text dialog?**
> Because Odoo's confirm dialog can't enforce mandatory text input — you'd have to either accept blank reasons or wire up a server-side check that throws an error after the click (bad UX). A wizard's `required=True` field is enforced by the framework before any server method runs.

### 8.6 Blocking pending/rejected partners from transactions

Three small `_inherit` files override `create` and `write` (and the `_check_partner_state` method we add) on `sale.order`, `purchase.order`, and `account.move`. Pseudocode shared across all three:

```python
def _check_partner_state(self):
    for rec in self:
        if rec.partner_id and rec.partner_id.state != 'approved':
            raise ValidationError(_(
                "Contact %s is %s and cannot be used in transactions yet.",
                rec.partner_id.display_name, rec.partner_id.state,
            ))
```

Called from `create` (vals already applied via `super`) and `write` (only when `partner_id` is in vals). This catches both "new SO with pending partner" and "swap existing SO to a pending partner".

**Edge case I'm explicitly NOT handling:** an already-approved sale order whose partner is later set back to rejected via a manual data fix. That's an admin operation outside normal flow; we don't try to retroactively cancel the order. Surfacing this would require a watcher on `res.partner.write` and order/invoice state introspection — out of scope and likely the wrong product call anyway.

### 8.7 The Contact Approver security group

Defined in `security/partner_approver_group.xml`. A pure `res.groups` record. Implies no other group. Independent of accounting groups (per your requirement). Assigned manually via Settings → Users → Permissions tab.

### 8.8 Auto-approve existing contacts (the migration rule)

Handled in `hooks.py` as a `post_init_hook`. Runs ONCE — only on the very first install of this module:

```python
def post_init_hook(env):
    env['res.partner'].search([('state', '=', False)]).write({'state': 'approved'})
```

`('state', '=', False)` matches every existing partner because they had no `state` value when the column was added. After this hook, all 41 partners in `test_db` are flipped to `approved`. New partners created from this point forward use the field's default (`pending`).

> **Why a post_init_hook and not a migration script?**
> Migration scripts under `migrations/<version>/` only run when the user upgrades (`-u`) from a previous version of THIS module. Since this is the module's first install, there's no previous version. A `post_init_hook` runs exactly once after the install, which is exactly what we want. A migration script would actually NEVER run in this scenario.

---

## 9. Security Model

| Subject | Permission |
|---------|------------|
| Regular Odoo user (no special group) | Can create a contact (default Odoo behaviour). On save, contact goes to `pending`. Can read their own pending contacts (no change from standard). Cannot see Approve/Reject buttons. |
| Member of `group_contact_approver` | Sees Approve and Reject buttons when state is `pending`. Can fire those actions. Otherwise identical permissions to a regular user. |
| Internal User group (`base.group_user`) | Unchanged. We do NOT modify standard contact ACLs. |
| `partner.rejection.wizard` | New `ir.model.access.csv` row granting read/write/create/unlink to `base.group_user` (standard for transient wizards). |

**Server-side guard:** `action_approve()` and `action_confirm_reject()` both call `self.env.user.has_group('partner_registration_flow.group_contact_approver')` and raise `AccessError` if false. UI visibility alone is never trusted.

---

## 10. Migration / Upgrade Notes

- **First install:** `post_init_hook` flips existing partners to `approved`. New partners default to `pending`.
- **Upgrade of this module to a future v2.x:** put a script under `migrations/19.0.2.0.0/post-migrate.py` only if a future schema change needs data adjustment. For v1.0.0 there's nothing to migrate.
- **Uninstall:** Odoo drops the `state`, `is_employee_intent`, `rejection_reason`, `approver_id`, `decision_date` columns. The auto-created `hr.employee` records remain (we don't cascade-delete; deleting employees on uninstall would be destructive and surprising). Documented in the user manual.

---

## 11. Three-Stage Validation Plan

### Stage 1 — Static lint

Run the skill's `_lint_addon.py` against `custom-addons/partner_registration_flow/`. Confirms:
- `__manifest__.py` parses.
- Every file listed in `data:` exists.
- ACL CSV has the required columns.
- XML files are well-formed.
- No `print(...)` statements.

**Pass criterion:** exit code 0.

### Stage 2 — Install / Upgrade

```powershell
C:\odoo-dev\odoo19-venv\Scripts\python.exe `
  C:\odoo-dev\odoo\odoo-bin `
  -c C:\odoo-dev\odoo.conf `
  -d test_db `
  --no-http --stop-after-init `
  -i partner_registration_flow
```

(Pre-step: verify the 5 new deps install cleanly by including them in `-i` if not already installed — but `-i partner_registration_flow` alone will pull deps automatically.)

**Pass criterion:** process exits 0, no `ERROR` or `Traceback` lines in the log, `partner_registration_flow` is in `installed` state, and all 41 existing partners now have `state = 'approved'`.

### Stage 3 — Operational smoke

Runs in `odoo-bin shell` against `test_db`. Checks:
1. Module is installed.
2. `res.partner.state` field exists, has 3 selections.
3. `partner.rejection.wizard` model exists and is transient.
4. `group_contact_approver` exists.
5. Create a test partner with `customer_rank=1` → state becomes `pending`, activities are created for each approver.
6. Try to create a `sale.order` referencing the pending partner → `ValidationError` is raised with our exact message.
7. Call `action_approve()` as an approver → state becomes `approved`, activity closes, chatter has 1 new message.
8. Create another partner with no flags → `ValidationError("must mark as at least one of...")`.
9. Create a child partner (`parent_id` set) → state directly `approved`, no activity, no flag required.
10. Auto-created `hr.employee` smoke: create partner with `is_employee_intent=True` → one `hr.employee` record appears with `work_contact_id` pointing at it.
11. Delete the test partners + employee records at the end (cleanup).

**Pass criterion:** all 11 checks pass.

If any stage fails, I fix the cause, re-run **all three** stages from the top (per skill discipline — no skipping Stage 1 just because the failure was in Stage 3).

---

## 12. Documentation Plan

Generated only after Stage 3 passes:

- **`doc/user_manual.md`** — for end users and approvers. Sections: What changed for me · Creating a contact · What "pending" means · How approvers approve/reject · Where to see audit trail · Known limitations.
- **`doc/testing_manual.md`** — for whoever validates this in a sandbox. Sections: Install command (copy-paste-ready) · Upgrade command · Manual smoke checklist (mirrors Stage 3 in human steps with screenshots-text) · Uninstall command.
- **`__manifest__.py` description** — one paragraph that appears in Apps → Browse Apps.

---

## 13. Known Tradeoffs & Things to Watch

| Concern | Decision | Why |
|---------|----------|-----|
| Hard dep on `sale` + `purchase` + `account` | Accepted | You picked this in the interview. Tradeoff: this module won't install on a fresh DB that doesn't want sale/purchase. That's OK — for an internal MEA control workflow, those modules are always present. |
| Read-only for approver | Accepted | Matches "form becomes read-only after submit". Approvers approve what was submitted exactly. If you later want approvers to be able to fix typos before approving, we add a "Submit Edit" flow in v1.1. |
| Auto-create hr.employee on tick | Accepted | The only design that respects "Employee flag must be backed by hr.employee link" AND lets you tick at create time. Risk: HR users may be surprised by draft employee records they didn't manually create. Mitigated by documentation. |
| Rejected = final | Assumption | Listed as Assumption #1 above. Override at approval if you want a Resubmit button. |
| No portal exposure | Assumption | Listed as Assumption #4. If portal customers should see the gate, that's another v1.1 feature. |
| Block already-confirmed orders if partner gets retro-rejected | NOT handled | Out of scope per §8.6. |

---

## 14. What Happens After You Say "proceed"

1. I create the 14 files above under `C:\odoo-dev\custom-addons\partner_registration_flow\`.
2. For each non-trivial file, I show you what's in it and one sentence of plain English about what it does.
3. I run Stage 1 (lint), then Stage 2 (install on `test_db`), then Stage 3 (operational smoke).
4. If anything fails, I fix it and re-run all three.
5. I write `doc/user_manual.md` and `doc/testing_manual.md`.
6. I send you a final report: what works, what to test manually in the UI, known gaps, and the commands to install / upgrade / uninstall.

**No code will be written until you reply "proceed" (or correct anything above).**
