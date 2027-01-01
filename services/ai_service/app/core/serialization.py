import json
from decimal import Decimal


def _json_default(value):
    if isinstance(value, Decimal):
        return str(value)
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def serialize_event(payload):
    return json.dumps(payload, default=_json_default)
