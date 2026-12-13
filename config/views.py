"""Application views and lifecycle management for Dealer Management."""

import time
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt

_LAST_HEARTBEAT = time.monotonic()
_HEARTBEAT_INITIALIZED = False


def record_heartbeat() -> None:
    global _LAST_HEARTBEAT, _HEARTBEAT_INITIALIZED
    _LAST_HEARTBEAT = time.monotonic()
    _HEARTBEAT_INITIALIZED = True


def get_last_heartbeat() -> float:
    return _LAST_HEARTBEAT


def has_heartbeat_started() -> bool:
    return _HEARTBEAT_INITIALIZED


@csrf_exempt
def desktop_heartbeat(request):
    record_heartbeat()
    return JsonResponse({"status": "ok", "timestamp": time.time()})
