import httpx, time, hashlib, json, os
import redis
from contextvars import ContextVar
from contextlib import contextmanager
from threading import Lock

tenant = ContextVar("tenant", default=None)
gate = Lock()
next_call = {}


@contextmanager
def using(key):
    token = tenant.set(key)
    try:
        yield
    finally:
        tenant.reset(token)


def by_awb(awb):
    data = request("/ndr?awb=" + awb)
    for value in data.values():
        for row in value if isinstance(value, list) else [value]:
            if isinstance(row, dict) and row.get("awb") == awb:
                return row
    raise LookupError()


limiter = redis.from_url(os.environ["REDIS_URL"]) if os.getenv("REDIS_URL") else None

BASE = "https://em6eedf3kv.ap-south-1.awsapprunner.com/v1"
KEY = os.getenv("TMS_KEY", "")
routes = {
    "address_update": "address",
    "reattempt": "reattempt",
    "prepaid": "payment-mode",
    "rto": "rto",
    "opt_out": "opt-out",
}


def request(path, body=None, scope=""):
    key = tenant.get() or KEY
    if not key:
        raise RuntimeError("TMS_KEY required")
    headers = {"Authorization": "Bearer " + key}
    if body is not None:
        headers["Idempotency-Key"] = hashlib.sha256(
            (scope + path + json.dumps(body, sort_keys=True)).encode()
        ).hexdigest()
    for i in range(5):
        if not limiter and key != "fake":
            with gate:
                now = time.monotonic()
                wait = max(0, next_call.get(key, 0) - now)
                next_call[key] = now + wait + 2.05
            time.sleep(wait)
        if limiter:
            bucket = "tms:" + hashlib.sha256(key.encode()).hexdigest()
            while not limiter.set(bucket, "1", nx=True, px=2050):
                time.sleep(0.2)
        try:
            r = httpx.request(
                "POST" if body is not None else "GET",
                BASE + path,
                headers=headers,
                json=body,
                timeout=12,
            )
            if r.status_code != 429 and r.status_code < 500 or i == 4:
                r.raise_for_status()
                return r.json() if r.content else {}
            delay = float(r.headers.get("Retry-After", 2**i))
        except httpx.TransportError:
            if i == 4:
                raise
            delay = 2**i
        time.sleep(delay)


def shipment(awb):
    return request("/shipments/" + awb)


def apply(event, action, body):
    return request(
        "/shipments/" + event["awb"] + "/" + routes[action], body, event["ndr_id"]
    )


def valid(pin):
    return request("/pincodes/" + pin).get("serviceable") is True


def pages():
    page = 1
    seen = set()
    while page and page not in seen:
        seen.add(page)
        data = request(f"/ndr?status=open&page={page}&per_page=50")
        yield next(v for v in data.values() if isinstance(v, list))
        page = data["next_page"]
        if page:
            time.sleep(2.2)
