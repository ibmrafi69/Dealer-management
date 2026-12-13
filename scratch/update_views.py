"""Script to update views across apps for login_required and multi-tenant isolation."""
import re

# 1. Update dealers/views.py
with open("dealers/views.py", "r", encoding="utf-8") as f:
    content = f.read()

# Add login_required import if missing
if "from django.contrib.auth.decorators import login_required" not in content:
    content = content.replace(
        "from django.contrib.auth import logout\n",
        "from django.contrib.auth import logout\nfrom django.contrib.auth.decorators import login_required\n"
    )

# Add _verify_ownership helper after _internal_support_id
if "def _verify_ownership(" not in content:
    target = 'def _internal_support_id(prefix="SUPPORT"):\n    return f"{prefix}-{uuid.uuid4().hex}"\n'
    replacement = target + """

def _verify_ownership(request, obj):
    \"\"\"Enforce strict multi-tenant ownership check to prevent IDOR / URL tampering.\"\"\"
    user = getattr(request, "user", None)
    if not user or not user.is_authenticated or user.is_superuser:
        return
    obj_group = getattr(obj, "group", None)
    if obj_group and obj_group.owner_id and obj_group.owner_id != user.id:
        raise Http404("Requested resource does not belong to your business account.")
"""
    content = content.replace(target, replacement)

# Decorate dealer views with @login_required
dealer_view_names = [
    "group_select", "open_group", "switch_group", "create_group", "delete_group",
    "dealer_list", "dealer_create", "dealer_edit", "dealer_detail", "dealer_payment",
    "dealer_credit", "credit_memo_document", "dealer_statement", "dealer_payment_delete",
    "credit_chatbot", "credit_due_report_pdf", "dealer_delete", "legacy_credit_memo_list",
    "legacy_credit_memo_create", "memo_list", "transient_memo_pdf", "memo_create",
    "memo_detail", "memo_delete", "memo_pdf", "memo_edit", "memo_post", "memo_print",
    "reset_group_credit"
]

for name in dealer_view_names:
    pattern = rf"(def {name}\(request[^)]*\):)"
    if f"@login_required\ndef {name}" not in content and f"@login_required\n@require_POST\ndef {name}" not in content:
        # Check if preceded by @require_POST
        if f"@require_POST\ndef {name}" in content:
            content = content.replace(f"@require_POST\ndef {name}", f"@login_required\n@require_POST\ndef {name}")
        else:
            content = re.sub(pattern, rf"@login_required\n\1", content, count=1)

with open("dealers/views.py", "w", encoding="utf-8") as f:
    f.write(content)

print("Updated dealers/views.py")
