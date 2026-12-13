from .models import Group

UNIVERSAL_MODULE_PREFIXES = ("/credit/", "/memos/", "/memo-generator/", "/payroll/")


def get_current_group(request):
    """Retrieve the active business group owned strictly by the logged-in user."""
    user = getattr(request, "user", None)
    if not user or not user.is_authenticated:
        group_id = request.session.get("current_group_id") if hasattr(request, "session") else None
        if group_id:
            g = Group.objects.filter(pk=group_id, active=True).first()
            if g:
                return g
        return Group.objects.filter(active=True).first()

    user_groups = Group.objects.filter(owner=user, active=True).order_by("name", "id")
    group_id = request.session.get("current_group_id") if hasattr(request, "session") else None
    group = user_groups.filter(pk=group_id).first() if group_id else None

    if group is None:
        group = user_groups.first()
        if group:
            if hasattr(request, "session"):
                request.session["current_group_id"] = group.pk
        else:
            # Auto-provision a primary business group for new users if none exists
            group_name = (
                f"{user.first_name}'s Business"
                if user.first_name
                else f"{user.username}'s Business"
            )
            group = Group.objects.create(owner=user, name=group_name, active=True)
            if hasattr(request, "session"):
                request.session["current_group_id"] = group.pk

    return group


def _detect_standalone_module(path):
    if path.startswith("/credit/"):
        return "credit"
    if path.startswith("/memos/") or path.startswith("/memo-generator/"):
        return "memos"
    if path.startswith("/payroll/"):
        return "payroll"
    return None


def get_user_notifications(request):
    """Generate business notifications and security updates for the current session."""
    user = getattr(request, "user", None)
    if not user or not user.is_authenticated:
        return []

    notifications = []
    current_group = get_current_group(request)

    # 1. Active Workspace Notification
    if current_group:
        notifications.append({
            "id": "workspace_active",
            "type": "info",
            "icon": "workspace",
            "title": f"Workspace '{current_group.name}' Active",
            "desc": "Operating in multi-device cloud synchronization mode.",
            "time": "Active Now",
            "unread": True,
        })

    # 2. Daily Sales / Summary Alert
    try:
        from sales.models import DailySalesSummary
        today_summary = DailySalesSummary.objects.filter(group=current_group).order_by("-date").first() if current_group else None
        if today_summary:
            notifications.append({
                "id": "sales_summary",
                "type": "success",
                "icon": "sales",
                "title": f"Latest Sales: ৳ {today_summary.total_sales:,.2f}",
                "desc": f"Net collected ৳ {today_summary.cash_collected:,.2f} recorded on {today_summary.date}.",
                "time": str(today_summary.date),
                "unread": True,
            })
    except Exception:
        pass

    # 3. Godown stock status
    try:
        from godown_stock.models import GodownStockReceipt
        recent_receipt = GodownStockReceipt.objects.filter(group=current_group).order_by("-receipt_date").first() if current_group else None
        if recent_receipt:
            notifications.append({
                "id": "stock_receipt",
                "type": "warning",
                "icon": "stock",
                "title": f"Challan #{recent_receipt.challan_number} Received",
                "desc": f"Stock receipt logged for {recent_receipt.product.name} ({recent_receipt.received_cases} cases).",
                "time": str(recent_receipt.receipt_date),
                "unread": True,
            })
        else:
            notifications.append({
                "id": "stock_status",
                "type": "success",
                "icon": "stock",
                "title": "Godown Inventory Ready",
                "desc": "Stock tracking and challan receipts ready for entry.",
                "time": "System",
                "unread": False,
            })
    except Exception:
        pass

    # 4. User session
    notifications.append({
        "id": "security_login",
        "type": "info",
        "icon": "shield",
        "title": f"Account Logged In: @{user.username}",
        "desc": f"Verified session active for {user.email or user.username}.",
        "time": "Today",
        "unread": False,
    })

    return notifications


def group_context(request):
    """Context processor providing multi-tenant group information strictly for request.user."""
    user = getattr(request, "user", None)
    if user and user.is_authenticated:
        active_groups = Group.objects.filter(owner=user, active=True).order_by("name", "id")
        current_group = get_current_group(request)
    else:
        active_groups = Group.objects.filter(active=True).order_by("name", "id")
        current_group = get_current_group(request)

    path = getattr(request, "path", "") or ""
    standalone_module = _detect_standalone_module(path)
    notifications = get_user_notifications(request)
    unread_notifications_count = sum(1 for n in notifications if n.get("unread"))

    return {
        "current_group": current_group,
        "active_groups": active_groups,
        "current_group_is_empty": bool(current_group and current_group.is_empty),
        "standalone_module": standalone_module,
        "is_universal_module": bool(standalone_module),
        "notifications": notifications,
        "unread_notifications_count": unread_notifications_count,
    }
