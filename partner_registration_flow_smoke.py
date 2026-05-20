"""Workflow-specific smoke test. Run via:
    python odoo-bin shell -c <conf> -d <db> --no-http --stop-after-init \
        < custom-addons/partner_registration_flow/_workflow_smoke.py
"""

import sys
import logging

logging.disable(logging.WARNING)

errors = []
created_partner_ids = []
created_user_id = None


def check(name, ok, extra=""):
    status = "PASS" if ok else "FAIL"
    print(f"  [{status}] {name}{(' — ' + extra) if extra else ''}")
    if not ok:
        errors.append(name)


print("=== Workflow smoke for partner_registration_flow ===")

# 1. Module installed
mod = env["ir.module.module"].search([
    ("name", "=", "partner_registration_flow"),
])
check("1. module installed", mod.state == "installed", mod.state)

# 2. approval_state field on res.partner
approval_state_field = env["res.partner"]._fields.get("approval_state")
check(
    "2. res.partner.approval_state exists, 3 selections",
    approval_state_field is not None
    and set(dict(approval_state_field.selection).keys()) == {"pending", "approved", "rejected"},
)

# 3. Wizard model exists and is transient
wiz_model = env.get("partner.rejection.wizard")
check(
    "3. partner.rejection.wizard is TransientModel",
    wiz_model is not None and wiz_model._transient,
)

# 4. Approver group exists
group = env.ref("partner_registration_flow.group_contact_approver", raise_if_not_found=False)
check("4. group_contact_approver exists", group is not None)

# Build a dedicated approver user for the 4-eyes workflow. admin/uid=1 has
# blanket privileges and confounds m2m membership tests.
approver_user = env["res.users"].create({
    "name": "Smoke Approver",
    "login": "_smoke_approver",
    "group_ids": [(4, group.id), (4, env.ref("base.group_user").id)],
})
created_user_id = approver_user.id
group.invalidate_recordset(["user_ids"])
check(
    "4b. approver user created and group membership reflected",
    approver_user in group.user_ids,
    f"group.user_ids={group.user_ids.mapped('login')}",
)

# 5. Create partner with customer_rank=1 → state=pending + activity for approver
p1 = env["res.partner"].create({
    "name": "_smoke Pending Customer",
    "customer_rank": 1,
})
created_partner_ids.append(p1.id)
acts_for_approver = env["mail.activity"].search([
    ("res_model", "=", "res.partner"),
    ("res_id", "=", p1.id),
    ("user_id", "=", approver_user.id),
])
check(
    "5. new customer partner: state=pending + approver got activity",
    p1.approval_state == "pending" and len(acts_for_approver) == 1,
    f"state={p1.approval_state}, approver_acts={len(acts_for_approver)}",
)

# 6. Sale order against pending partner must raise
from odoo.exceptions import ValidationError

so_blocked = False
try:
    env["sale.order"].create({"partner_id": p1.id})
except ValidationError as e:
    so_blocked = "cannot be used on a sale order" in str(e)
check("6. sale.order blocked for pending partner", so_blocked)

# 7. Approve (as approver_user, not as admin) → state=approved,
#    approver's own TODO is closed, AND creator gets a "your contact was
#    approved" notification activity.
p1.with_user(approver_user).action_approve()
approver_acts_after = env["mail.activity"].search([
    ("res_model", "=", "res.partner"),
    ("res_id", "=", p1.id),
    ("user_id", "=", approver_user.id),
])
creator_acts_after = env["mail.activity"].search([
    ("res_model", "=", "res.partner"),
    ("res_id", "=", p1.id),
    ("user_id", "=", p1.create_uid.id),
])
msgs = p1.message_ids.filtered(lambda m: "approved" in (m.body or "").lower())
check(
    "7. action_approve flips state, closes approver TODO, notifies creator, posts chatter",
    p1.approval_state == "approved"
    and p1.approver_id == approver_user
    and len(approver_acts_after) == 0
    and len(creator_acts_after) == 1
    and len(msgs) >= 1,
    f"state={p1.approval_state}, approver_acts={len(approver_acts_after)}, creator_acts={len(creator_acts_after)}, msgs={len(msgs)}",
)

# 7b. Approved partner now usable on sale order
sale_ok = False
test_so = None
try:
    test_so = env["sale.order"].create({"partner_id": p1.id})
    sale_ok = bool(test_so.id)
except Exception as e:
    sale_ok = False
check("7b. approved partner accepted by sale.order", sale_ok)

# 8. Create partner with NO flags → must raise
no_flag_blocked = False
try:
    env["res.partner"].create({"name": "_smoke No Flags Partner"})
except ValidationError as e:
    no_flag_blocked = "Customer, Vendor, or Employee" in str(e)
check("8. create with no Customer/Vendor/Employee flag blocked", no_flag_blocked)

# 9. Child partner (parent_id) → state=approved, no activity, no flag required
parent = env["res.partner"].create({
    "name": "_smoke Parent Company",
    "customer_rank": 1,
})
created_partner_ids.append(parent.id)
parent.with_user(approver_user).action_approve()
child = env["res.partner"].create({
    "name": "_smoke Child Address",
    "parent_id": parent.id,
    "type": "delivery",
})
created_partner_ids.append(child.id)
child_acts = env["mail.activity"].search([
    ("res_model", "=", "res.partner"),
    ("res_id", "=", child.id),
])
check(
    "9. child partner auto-approved, no flag check, no activity",
    child.approval_state == "approved" and len(child_acts) == 0,
    f"state={child.approval_state}, activities={len(child_acts)}",
)

# 10. is_employee_intent → hr.employee NOT created at create, only at approval
p_emp = env["res.partner"].create({
    "name": "_smoke Employee Partner",
    "is_employee_intent": True,
})
created_partner_ids.append(p_emp.id)
emp_before = env["hr.employee"].sudo().search([("work_contact_id", "=", p_emp.id)])
p_emp.with_user(approver_user).action_approve()
emp_after = env["hr.employee"].sudo().search([("work_contact_id", "=", p_emp.id)])
check(
    "10. is_employee_intent: hr.employee absent at create, created at approval",
    len(emp_before) == 0 and len(emp_after) == 1 and emp_after.name == p_emp.name,
    f"before={len(emp_before)}, after={len(emp_after)}",
)

# 11. Rejection wizard flow
p_reject = env["res.partner"].create({
    "name": "_smoke Reject Me",
    "customer_rank": 1,
})
created_partner_ids.append(p_reject.id)
wiz = env["partner.rejection.wizard"].with_user(approver_user).create({
    "partner_id": p_reject.id,
    "reason": "Smoke test rejection",
})
wiz.action_confirm_reject()
reject_blocked = False
try:
    env["sale.order"].create({"partner_id": p_reject.id})
except ValidationError:
    reject_blocked = True
check(
    "11. wizard rejects, partner blocked, reason captured",
    p_reject.approval_state == "rejected"
    and p_reject.rejection_reason == "Smoke test rejection"
    and reject_blocked,
    f"state={p_reject.approval_state}, reason={p_reject.rejection_reason!r}",
)

# Cleanup — bypass ORM constraints, this is test data.
env.cr.execute(
    "DELETE FROM sale_order_line WHERE order_id IN ("
    "  SELECT id FROM sale_order WHERE partner_id = ANY(%s)"
    ")",
    (created_partner_ids,),
)
env.cr.execute(
    "DELETE FROM sale_order WHERE partner_id = ANY(%s)", (created_partner_ids,),
)
env.cr.execute(
    "DELETE FROM hr_employee WHERE work_contact_id = ANY(%s)", (created_partner_ids,),
)
env.cr.execute(
    "DELETE FROM mail_activity WHERE res_model='res.partner' AND res_id = ANY(%s)",
    (created_partner_ids,),
)
env.cr.execute("DELETE FROM res_partner WHERE id = ANY(%s)", (created_partner_ids,))
if created_user_id:
    env.cr.execute("DELETE FROM res_users WHERE id = %s", (created_user_id,))
    env.cr.execute("DELETE FROM res_partner WHERE id = (SELECT partner_id FROM res_users WHERE id=%s LIMIT 1)", (created_user_id,))
env.cr.commit()

print()
if errors:
    print(f"=== SMOKE FAILED: {len(errors)} check(s) — {errors} ===")
    sys.exit(1)
else:
    print("=== ALL 11 CHECKS PASS ===")
