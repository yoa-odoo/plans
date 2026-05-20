# Plan — yoa_2nd_dev / van_product_request

> Working plan file (harness placeholder). Will be moved to
> `c:\odoo-dev\plans\yoa_2nd_dev-van-product-request.md` after ExitPlanMode.

## Context

Build a new Odoo 19 addon — **Van Product Request** — that codifies the
van-sales / warehouse-approval workflow described in requirement cards
**I0105 (approval-driven product requests)**, **I0106 (van load-capacity cap)**,
and **I0107 (POS-side stock-location report)**. All three sit in the
`stock` + `approvals` + `point_of_sale` domains and share the same warehouse
classification (`is_van`), so they ship as **one addon**: `van_product_request`.

A brand-new local instance `yoa_2nd_dev` will host validation (the existing
`dev` instance is left untouched). The skill's full **Pre-Flight A** runs
because the instance does not yet exist.

## Architecture (Q0)

- Detected: **`local`** — `instances/dev/odoo.conf` matches the canonical layout.

## Fixed-Question answers

| # | Answer |
|---|--------|
| Q1 | Instance = **`yoa_2nd_dev`** (new; user supplied "YOA 2nd dev", normalized to lowercase + underscores) |
| Q2 | Odoo **19** |
| Q3 | **New addon**: `ttf_approvals_stock` |
| Q4 | Business need = brief I0105 + I0106 + I0107 (see "Brief" below) |
| Q5 | Solution brief = design section below |
| Q6 | Validation DB = **`19_yoa_2nd_dev`** (canonical) |

## Locked design decisions (from clarification round)

| Decision | Choice |
|----------|--------|
| Scope packaging | **One addon** covering I0105+I0106+I0107 |
| Van marker | **On `stock.warehouse`** (`is_van` Boolean) + Many2one user→warehouse link |
| Van capacity sales-price source | **Snapshot `list_price` at transfer-move create time** (`price_unit_snapshot` on `stock.move`) |
| Approval source | **Studio configuration stays.** Addon ships a dynamic-approver resolver that picks users from a field-path (e.g. `request_warehouse_id.store_keeper_id`) instead of static `approver_ids` |
| Sales-agent supervisor | Read via **`res.users.sale_team_id.user_id`** (sales-team lead). No new supervisor field |
| Store keeper of warehouse | New Many2one **`store_keeper_id`** on `stock.warehouse` |
| POS report visibility | Group **`point_of_sale.group_pos_user`** + record rule on `stock.location` |
| Module folder name | **`van_product_request`** (matches existing no-prefix convention of `partner_registration_flow`) |
| Display name | **"Van Product Request"** |

## Brief — verbatim from I0105 (Yousef's re-paste in latest answer)

> 1. Store keeper (in case of a WH) **or** Sales Agent (in case of a Van) creates an approval request to request products.
> 2. Store keeper / sales agent fills request details.
> 3. On submit, **two activities** scheduled: (a) sales agent's supervisor, (b) store keeper of the requested-from WH.
> 4. Each may **Reject** (notify requester; reject reason in log notes) or **Accept** (internal transfer with all products is created).
> 5. **Van request:** one-step transfer + studio approvals notify store keeper → accountant → sales agent.
> 6. **WH↔WH:** transfer to the requester WH's transit location (standard push rule creates the second leg) + studio approvals on both legs (sender keeper → sender accountant; receiver keeper → receiver accountant).
> 7. Store keeper checks products + quantities, then approves.
> 8. Accountant notified, then approves.

### My reading of I0106 + I0107 (less verbatim; correct me at ExitPlanMode if wrong)

- **I0106** — Van's load cap = `sum(qty × price_unit_snapshot)` of moves into the van's location must stay ≤ `van_max_load_amount` on the warehouse. The brief flagged that manual `list_price` edits can break this if we read live price; the snapshot decision resolves that.
- **I0107** — POS users see a stock-location report restricted to their assigned warehouse's locations (plus the locations of warehouses they're store-keeper of, interpreting "and their managers"). Implemented as: enable menu item + ACL row on `stock.location` for `group_pos_user` + record rule.

## Pre-Flight A (instance + DB scaffold)

User-confirmation gate before any writes (per skill A.6):

| Item | Planned value |
|------|---------------|
| Folder | `C:\odoo-dev\instances\yoa_2nd_dev\` |
| Conf | `C:\odoo-dev\instances\yoa_2nd_dev\odoo.conf` |
| Custom addons | `C:\odoo-dev\instances\yoa_2nd_dev\custom_addons\` (plus `.gitkeep`) |
| Data dir | `C:\odoo-dev\instances\yoa_2nd_dev\odoo-data\` |
| HTTP port | `8079` (probed at scaffold time — first free after sibling `dev`'s 8069 in the conventional +10 step) |
| `gevent_port` | `8083` |
| `dbfilter` | `^19_yoa_2nd_dev(_.*)?$` |
| Addons path | `C:/odoo-dev/enterprise,C:/odoo-dev/odoo/addons,C:/odoo-dev/instances/yoa_2nd_dev/custom_addons` (mirrors `dev`) |
| `admin_passwd` | plaintext `admin` (mirrors `dev` convention — dev-machine only) |
| `db_user` / `db_password` | `odoo` / `odoo` (mirrors `dev`) |
| `http_interface` | `127.0.0.1` (mirrors `dev`) |
| `proxy_mode` | `False` (no nginx scaffold on Windows host) |
| DB to create | `19_yoa_2nd_dev` (init with `-i base --without-demo=all`) |
| IDE patch | `.vscode/launch.json` if detected, name `"Odoo yoa_2nd_dev"`; otherwise skipped |
| Privilege probe | `psql -U odoo -tAc "SELECT rolcreatedb FROM pg_roles WHERE rolname='odoo';"` expected `t` |

## Pre-Flight B — module dependencies (verified installed before Stage 2)

| Module | Why this addon needs it |
|--------|-------------------------|
| `base` | Always |
| `stock` | `stock.warehouse`, `stock.location`, `stock.picking`, `stock.move`, push rules, transit locations |
| `sale_management` | `crm.team` for supervisor resolution; salesperson context on users |
| `approvals` | `approval.request`, `approval.category`, `approver_ids` extension |
| `mail` | Activities scheduled at request submission |
| `point_of_sale` | `group_pos_user` for I0107 record rule + POS menu hook |

## Pre-Flight B — required configuration (feature groups verified active before Stage 2)

| Group / setting | Why |
|-----------------|-----|
| `stock.group_stock_multi_warehouses` | I0105 needs multiple warehouses (van + main) |
| `stock.group_adv_location` | Transit locations + push rules for WH↔WH flow |
| `stock.group_stock_multi_locations` | Per-WH location trees for I0107 record rule |
| `point_of_sale.group_pos_user` | Target group for I0107 visibility |

The `post_init_hook` enables the four stock groups for `base.group_user`
(via `implied_ids`). Stage 3 smoke verifies each group is active after install.

## Design

### Models

1. **`stock.warehouse` (inherit)** — adds:
   - `is_van` Boolean — flags this warehouse as a van.
   - `store_keeper_id` Many2one(`res.users`) — counterparty approver target.
   - `van_max_load_amount` Monetary — visible only when `is_van=True`.
   - `van_current_load_amount` Monetary computed (non-stored) — `sum(qty × move.price_unit_snapshot)` of moves *into* the van's stock location, current-state == `done` or `assigned`.

2. **`res.users` (inherit)** — adds:
   - `assigned_warehouse_id` Many2one(`stock.warehouse`) — drives I0107 record rule + default "requested from" on new approval requests.

3. **`stock.move` (inherit)** — adds:
   - `price_unit_snapshot` Monetary — frozen `product.list_price` at create-time; written once in `create()` override; never recomputed.

4. **`stock.picking` (inherit)** — adds:
   - `van_load_total` Monetary computed — `sum(move.price_unit_snapshot × qty)` for moves whose destination is the van's location.
   - `_check_van_capacity` Python constraint at `_action_done()` — raises `ValidationError` if `van_load_total > warehouse.van_max_load_amount`.

5. **`approval.request` (inherit)** — adds:
   - `request_warehouse_id` Many2one(`stock.warehouse`) — counterparty WH (where the products come from).
   - `request_kind` Selection `[('request','Request'),('return','Return')]`.
   - `created_picking_ids` One2many(`stock.picking`) — pickings the addon created from this request.
   - Override `action_approve()` → call private `_create_transfer_for_request()`:
     - If requester WH is van: single-step internal transfer between requester WH location and counterparty WH location (direction depends on `request_kind`).
     - If WH↔WH: transfer to *requester WH's transit location*; rely on standard push rule for the second leg.
   - Override `action_confirm()` (or whatever submit-action exists in Odoo 19's `approvals`) → call `_resolve_dynamic_approvers()` which overwrites `approver_ids` based on the resolver below.

6. **No new models.** The dynamic-approver resolver lives in
   `models/approval_resolver.py` as a stateless helper (module-level
   function) — no `_name`. Configuration paths are constants for v1; can be
   promoted to a config model later if Yousef wants UI-driven config.

### Dynamic-approver resolver

Resolves each level's approver from a dotted field-path against the
`approval.request`:

| Level | Path expression | Falls back to |
|-------|-----------------|---------------|
| 1     | `request.user_id.sale_team_id.user_id` | error if user has no sales team |
| 2     | `request.request_warehouse_id.store_keeper_id` | error if WH has no store keeper |
| 3 (van) | `request.request_warehouse_id.company_id.chart_template … account_user_id` — TBD; defaults to a config singleton `approval.accountant_user_id` for now | warn-and-skip until configured |

The resolver writes `approver_ids = [(5, 0, 0), (0, 0, {'user_id': uid, 'sequence': n})]`
in submit order. The two parallel activities at request submission (item #3
in I0105) are created separately via `request.activity_schedule(...)` on the
same submit action.

### Views

| File | Adds |
|------|------|
| `views/stock_warehouse_views.xml` | `is_van`, `store_keeper_id`, `van_max_load_amount` (visible only when `is_van=True`), `van_current_load_amount` (readonly) on the warehouse form |
| `views/res_users_views.xml` | `assigned_warehouse_id` on the Users form (Preferences tab) |
| `views/stock_picking_views.xml` | `van_load_total` info field on the internal-transfer form |
| `views/approval_request_views.xml` | `request_warehouse_id`, `request_kind` on the form; line-level: product/quantity/location required-and-readonly, reference optional, amount + period hidden (per I0105 wording) |
| `views/point_of_sale_menus.xml` | Menu hook: surface existing `stock.location_action` (or equivalent) under the POS main menu, gated to `group_pos_user` |

### Security

| File | Purpose |
|------|---------|
| `security/ir.model.access.csv` | Read-only access for `group_pos_user` on `stock.location` (additive to existing inventory ACLs) |
| `security/ir_rule.xml` | Record rule on `stock.location` for `group_pos_user`: `('warehouse_id', '=', user.assigned_warehouse_id.id)` OR `('warehouse_id.store_keeper_id', '=', user.id)` |

### Hooks

`hooks.py`:
- `post_init_hook(env)` — enables `stock.group_stock_multi_warehouses`,
  `stock.group_adv_location`, `stock.group_stock_multi_locations` on
  `base.group_user` via `implied_ids = [(4, group.id)]`.

### Tests

`tests/test_van_product_request.py` (TransactionCase):

1. `test_van_approval_creates_internal_transfer` — submit + approve van
   request, assert one internal transfer with correct source/dest + lines.
2. `test_wh_to_wh_approval_uses_transit_location` — same for WH↔WH; assert
   destination is requester WH's transit location.
3. `test_van_capacity_constraint_blocks_overload` — confirm a transfer that
   would exceed `van_max_load_amount` raises `ValidationError`.
4. `test_price_snapshot_is_frozen_on_create` — change `product.list_price`
   after create, verify `move.price_unit_snapshot` unchanged.
5. `test_dynamic_approver_resolution` — submit request, assert
   `approver_ids` equal the resolved users from `sale_team_id.user_id` and
   `request_warehouse_id.store_keeper_id`.
6. `test_pos_user_sees_only_assigned_warehouse_locations` — switch user
   context, search `stock.location`, assert filter applied.

## File tree (to be scaffolded)

```
instances/yoa_2nd_dev/custom_addons/van_product_request/
├── __init__.py
├── __manifest__.py
├── hooks.py
├── models/
│   ├── __init__.py
│   ├── stock_warehouse.py
│   ├── stock_move.py
│   ├── stock_picking.py
│   ├── res_users.py
│   ├── approval_request.py
│   └── approval_resolver.py
├── security/
│   ├── ir.model.access.csv
│   └── ir_rule.xml
├── views/
│   ├── stock_warehouse_views.xml
│   ├── res_users_views.xml
│   ├── stock_picking_views.xml
│   ├── approval_request_views.xml
│   └── point_of_sale_menus.xml
├── doc/
│   ├── user_manual.md
│   └── testing_manual.md
└── tests/
    ├── __init__.py
    └── test_van_product_request.py
```

## Implementation steps (in execution order, after ExitPlanMode approval)

1. **Pre-Flight A** — present the A.6 user-confirmation block; on `y`, run
   `_create_instance.py --write` to create folder + conf + DB +
   `.vscode/launch.json` patch (if VS Code is detected).
2. **Pre-Flight B.1** — list-and-verify deps installed in `19_yoa_2nd_dev`
   (run `psql` probe). Install any missing.
3. **Pre-Flight B.2** — verify feature groups; will be enabled by addon's
   `post_init_hook`, but check baseline.
4. **Scaffold addon** — write the files in the tree above, following the
   designs in this plan.
5. **Stage 1 — Static lint** — `_lint_addon.py` against
   `instances/yoa_2nd_dev/custom_addons/van_product_request/`.
6. **Stage 2 — Install** — `_install_module.py` install
   `van_product_request` into `19_yoa_2nd_dev`. Resolve any flagged log lines.
7. **Stage 3 — Operational smoke** — `_smoke_module.py` + addon's own tests
   via `--test-tags=/van_product_request`.
8. **Documentation** — write `doc/user_manual.md` (workflow, screenshots
   placeholders, field reference, edge cases) and `doc/testing_manual.md`
   (install/upgrade/test/uninstall commands + manual smoke checklist
   mirroring Stage 3).
9. **Production-readiness checklist** — walk the skill's checklist; flag any
   gap.
10. **Plan-file move** — move this plan from the harness path to
    `c:\odoo-dev\plans\yoa_2nd_dev-van-product-request.md`.

## Verification (end-to-end, after Stage 3)

Manual smoke (mirror of `_smoke_module.py` from a user perspective):

1. Start Odoo with the new conf: `odoo-bin -c instances/yoa_2nd_dev/odoo.conf -d 19_yoa_2nd_dev`.
2. Browse to `http://127.0.0.1:8079/`; log in as `admin`/`admin`.
3. Confirm Inventory → Warehouses now shows `Is Van`, `Store Keeper`, `Van Max Load Amount`.
4. Configure a "Van A" warehouse: `is_van=True`, store keeper = some user, capacity = 10,000.
5. Create a sales agent user, assign them to "Van A".
6. From Approvals, submit a "Van Product Request" → confirm two activities scheduled (sales-team lead + counterparty store keeper).
7. Approve all levels → confirm an internal transfer was created with the right source/destination.
8. Attempt to validate a transfer into Van A whose total exceeds 10,000 → confirm `ValidationError`.
9. Log in as a `group_pos_user`-only account → confirm POS → Locations menu visible AND filtered to that user's assigned warehouse only.

## Open assumptions (Yousef to correct at ExitPlanMode if any are wrong)

- **Module folder name `van_product_request`** (no `yoa_` prefix — matches existing `partner_registration_flow` convention). If you want `yoa_van_product_request`, redirect at approval.
- **Admin password plaintext `admin`** mirrors `dev` instance. If you want a hashed password per skill A.2 for `yoa_2nd_dev`, redirect at approval.
- **HTTP port `8079`** — first free above sibling `dev`'s 8069. Will re-probe at scaffold time; if 8079 is taken, the script finds the next free.
- **I0107 "and their managers"** interpreted as: a user who is `store_keeper_id` of warehouse X also sees X's locations, in addition to their own `assigned_warehouse_id`'s locations. Other readings possible (e.g. HR-style `parent_id` of a POS user) — clarify if wrong.
- **Accountant approver (van flow item 5.2)** has no obvious source field in Odoo 19's data model. For v1 I'll **skip the accountant step** and add a TODO in the user manual; the addon won't break if the Studio config still schedules it. Promote to a real resolver once we know where the accountant user lives (config singleton? per-warehouse field?).
- **No new menus for "Van Product Request"** beyond reusing the standard `approval.request` menu — users create van requests from the Approvals app by picking the right approval type. If you want a dedicated menu, say so.

## Production-readiness checklist (to walk after Stage 3)

- [ ] Plan file at `<repo_root>/plans/yoa_2nd_dev-van-product-request.md` (placeholder deleted)
- [ ] Dependencies verified installed in `19_yoa_2nd_dev` before Stage 2
- [ ] Required configuration groups active before Stage 2 (via `post_init_hook`)
- [ ] Stage 1 lint exits 0
- [ ] Stage 2 install exits 0; no flagged log lines
- [ ] Stage 3 smoke exits 0
- [ ] `--test-tags=/van_product_request` exits 0
- [ ] User manual + testing manual under `doc/`
- [ ] No orphan references (menu, view, action, ACL)
- [ ] Multi-tenant: not applicable (single-company dev DB), no record rules beyond the I0107 one
- [ ] No cron jobs in this addon
- [ ] No public routes in this addon
- [ ] Manifest `version` = `19.0.1.0.0`
- [ ] `troubleshooting.md` updated with any new failure mode hit during install
