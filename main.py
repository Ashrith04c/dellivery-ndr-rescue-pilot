import os, time, json, threading, uuid, hashlib, secrets
from contextlib import asynccontextmanager
from pathlib import Path
import redis, httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from sqlalchemy import create_engine, Column, String, JSON, select
from sqlalchemy.orm import DeclarativeBase, Session
from pydantic import BaseModel, Field
import agent, tms
from channels import opening

eval_keys = {}


def key_for(c):
    if c.get("eval") and c["id"] not in eval_keys:
        raise HTTPException(503, "Restart evaluation session")
    return eval_keys.get(c["id"])


def audit(c, text):
    c.setdefault("events", []).append(dict(time=time.time(), text=text))


from evaluate import load

engine = create_engine(
    os.getenv("DATABASE_URL", "sqlite:///rescue.db"), pool_pre_ping=True
)
cache = redis.from_url(os.environ["REDIS_URL"]) if os.getenv("REDIS_URL") else None
lock = threading.RLock()
status = {
    "sync": "Pilot only",
    "model": os.getenv("MODEL", "qwen2.5:3b") if os.getenv("OLLAMA_URL") else "Rules",
}


class Base(DeclarativeBase):
    pass


class Record(Base):
    __tablename__ = "records"
    id = Column(String, primary_key=True)
    data = Column(JSON, nullable=False)


def get(db, key):
    r = db.get(Record, key)
    if not r:
        raise HTTPException(404, "Unknown record")
    return r.data.copy()


def put(db, key, value):
    db.merge(Record(id=key, data=value))


def contact(event):
    return (
        ("stop:pilot:" if event["awb"].startswith("DLVSAMPLE") else "stop:tms:")
        + event.get("_scope", "")
        + hashlib.sha256(
            (event.get("customer", {}).get("phone") or event["awb"]).encode()
        ).hexdigest()
    )


def log(c, role, text):
    if text:
        c["history"].append(dict(role=role, text=text, time=time.time()))


def create(db, event, live=False, language=None, ident=None):
    key = ident or str(uuid.uuid4())
    lang = language or event["customer"].get("preferred_language") or "en"
    policy = json.loads(os.getenv("BRAND_POLICIES") or "{}").get(event["brand"], {})
    if lang not in policy.get("languages", [lang]):
        lang = policy["languages"][0]
    c = dict(
        policy=policy,
        id=key,
        awb=event["awb"],
        event=event,
        live=live,
        language=lang,
        city=event["address"]["city"],
        payment_mode=event["payment_mode"],
        history=[],
        action="waiting",
        updated=time.time(),
    )
    if db.get(Record, contact(event)):
        c.update(blocked=True, action="opt_out")
    else:
        prefix = (
            {
                "en": "Hello! ",
                "hi": "नमस्ते! ",
                "ta": "வணக்கம்! ",
                "hinglish": "Namaste! ",
            }.get(lang, "")
            if policy.get("tone") == "warm"
            else ""
        )
        log(c, "assistant", prefix + opening(event["reason_code"], lang))
    c["channel"] = secrets.token_urlsafe(32)
    c["created"] = time.time()
    audit(c, "NDR received · " + event["reason_code"])
    put(db, "chat:" + key, c)
    return c


def sync():
    status["sync"] = "Syncing"
    try:
        seen = set()
        for page in tms.pages():
            with lock, Session(engine) as db:
                for event in page:
                    key = "live:" + event["awb"]
                    seen.add(key)
                    if not db.get(Record, "chat:" + event["ndr_id"]):
                        create(db, event, True, ident=event["ndr_id"])
                    put(db, key, event)
                db.commit()
        with lock, Session(engine) as db:
            for r in db.scalars(select(Record).where(Record.id.like("live:%"))):
                if r.id not in seen:
                    db.delete(r)
            db.commit()
        status["sync"] = "Updated " + time.strftime("%H:%M")
    except Exception:
        status["sync"] = "Sync failed"


def tick():
    with lock, Session(engine) as db:
        settings = db.get(Record, "settings")
        delay = (settings.data["minutes"] if settings else 30) * 60
        for r in db.scalars(select(Record).where(Record.id.like("chat:%"))):
            c = r.data.copy()
            if c.get("retry"):
                if c["action"] != "opt_out" and db.get(Record, contact(c["event"])):
                    c.update(retry=False, action="suppressed", blocked=True)
                    r.data = c
                    continue
                try:
                    with tms.using(key_for(c)):
                        tms.apply(c["event"], c["action"], c["body"])
                    audit(c, "TMS confirmed · " + c["action"])
                    c["resolved"] = time.time()
                    c["retry"] = False
                    r.data = c
                except Exception:
                    pass
                continue
            if any(c.get(k) for k in ["blocked", "human", "closed", "text"]) or db.get(
                Record, contact(c["event"])
            ):
                continue
            if time.time() - c["updated"] < delay:
                continue
            log(c, "assistant", agent.silence(c))
            c["updated"] = time.time()
            r.data = c
        db.commit()


def worker():
    last = 0
    while True:
        try:
            if tms.KEY and time.time() - last > 300:
                threading.Thread(target=sync, daemon=True).start()
                last = time.time()
            tick()
        except Exception:
            status["worker"] = "Check database"
        time.sleep(30)


@asynccontextmanager
async def lifespan(app):
    Base.metadata.create_all(engine)
    threading.Thread(target=worker, daemon=True).start()
    yield


app = FastAPI(lifespan=lifespan)
pilot = {x["awb"]: x for x in load("ndr_events")}


@app.middleware("http")
async def auth(req: Request, next_call):
    from fastapi.responses import JSONResponse

    key = os.getenv("DESK_TOKEN")
    if (
        req.url.path.startswith("/api/")
        and not req.url.path.startswith(("/api/eval/", "/api/customer/"))
        and key
        and not secrets.compare_digest(
            req.headers.get("Authorization", ""), "Bearer " + key
        )
    ):
        return JSONResponse({"detail": "Sign in required"}, 401)
    return await next_call(req)


@app.get("/api/desk")
def desk():
    with Session(engine) as db:
        chats = [
            r.data for r in db.scalars(select(Record).where(Record.id.like("chat:%")))
        ]
        live = [
            r.data for r in db.scalars(select(Record).where(Record.id.like("live:%")))
        ]
        settings = db.get(Record, "settings")
        return dict(
            **status,
            minutes=settings.data["minutes"] if settings else 30,
            chats=sorted(chats, key=lambda c: -c["updated"]),
            live=live,
            price=os.getenv("INR_PER_1K"),
            report=json.loads(Path("report.json").read_text(encoding="utf8"))[
                "overall"
            ],
        )


@app.get("/api/pilot")
def events():
    return list(pilot.values())


@app.get("/api/shipments/{awb}")
def shipment(awb: str):
    if awb in pilot:
        return pilot[awb]
    with Session(engine) as db:
        get(db, "live:" + awb)
    try:
        return tms.shipment(awb)
    except Exception:
        raise HTTPException(502, "Shipment lookup failed")


class Start(BaseModel):
    awb: str = Field(pattern="^[a-zA-Z0-9_-]+$")
    language: str | None = None


@app.post("/api/sim/conversations")
def start(body: Start):
    with lock, Session(engine) as db:
        if body.awb in pilot:
            c = create(db, pilot[body.awb], language=body.language)
        else:
            e = get(db, "live:" + body.awb)
            c = get(db, "chat:" + e["ndr_id"])
        db.commit()
        return {
            "conversation_id": c["id"],
            "message": None
            if db.get(Record, contact(c["event"])) or c.get("human")
            else c["history"][0]["text"],
        }


class Message(BaseModel):
    message: str = Field(min_length=1, max_length=1500)


@app.post("/api/sim/conversations/{id}/messages")
def message(id: str, body: Message):
    with lock, Session(engine) as db:
        c = get(db, "chat:" + id)
        ck = contact(c["event"])
        if c.get("blocked") or db.get(Record, ck):
            return dict(reply=None, action="opt_out")
        log(c, "customer", body.message)
        if c.get("closed") and not agent.stop(body.message):
            put(db, "chat:" + id, c)
            db.commit()
            return dict(reply=None, action=c["action"])
        try:
            with tms.using(key_for(c)):
                c = agent.turn(c, body.message)
        except httpx.HTTPError:
            raise HTTPException(503, "Validation unavailable")
        c["updated"] = time.time()
        if c.get("blocked"):
            put(db, ck, {"blocked": True})
        if c["live"] and c["action"] in tms.routes:
            c["retry"] = True
            put(db, "chat:" + id, c)
            db.commit()
            try:
                with tms.using(key_for(c)):
                    tms.apply(c["event"], c["action"], c["body"])
                audit(c, "TMS confirmed · " + c["action"])
                c["retry"] = False
            except Exception:
                audit(c, "Write pending · " + c["action"])
                c["reply"] = ""
        if c["action"] in tms.routes and not c.get("retry"):
            c["resolved"] = time.time()
        audit(c, c["action"])
        log(c, "assistant", c["reply"])
        put(db, "chat:" + id, c)
        db.commit()
        if c.get("retry") and c.get("eval"):
            raise HTTPException(503, "Write pending")
        return dict(reply=c["reply"] or None, action=c["action"])


@app.post("/api/desk/{id}")
def operate(id: str, body: Message):
    with lock, Session(engine) as db:
        c = get(db, "chat:" + id)
        if db.get(Record, contact(c["event"])):
            raise HTTPException(409, "Opted out")
        if body.message in ("/take", "/resume"):
            audit(c, body.message)
        if body.message == "/take":
            c.update(human=True, pending=None)
        elif body.message == "/resume":
            c.update(human=False)
        elif c.get("human"):
            log(c, "operator", body.message)
        else:
            raise HTTPException(409, "Take over first")
        c["updated"] = time.time()
        put(db, "chat:" + id, c)
        db.commit()
        return True


@app.post("/api/workflow")
def workflow(minutes: int):
    if not 1 <= minutes <= 1440:
        raise HTTPException(422)
    with Session(engine) as db:
        put(db, "settings", dict(minutes=minutes))
        db.commit()
        if cache:
            cache.publish("workflow", str(minutes))
    return True


class EvaluationStart(BaseModel):
    awb: str = Field(pattern="^[a-zA-Z0-9_-]{1,80}$")
    tms_api_key: str = Field(min_length=1, max_length=512, repr=False)


class Incoming(BaseModel):
    text: str = Field(min_length=1, max_length=1500)


def enabled():
    if os.getenv("ENABLE_EVAL", "").lower() not in ("1", "true"):
        raise HTTPException(404)


@app.post("/api/eval/conversations")
def begin_eval(body: EvaluationStart):
    enabled()
    key = body.tms_api_key
    try:
        with tms.using(key):
            event = tms.by_awb(body.awb)
    except LookupError:
        raise HTTPException(404, "NDR unavailable")
    except Exception:
        raise HTTPException(502, "TMS unavailable")
    scope = hashlib.sha256(key.encode()).hexdigest()
    if key != tms.KEY:
        event["_scope"] = scope
    with lock, Session(engine) as db:
        ref = "session:" + scope + ":" + event["ndr_id"]
        existing = db.get(Record, ref)
        if existing:
            c = get(db, "chat:" + existing.data["id"])
        else:
            c = create(db, event, True)
            c["eval"] = True
            put(db, "chat:" + c["id"], c)
            put(db, ref, {"id": c["id"]})
            db.commit()
        eval_keys[c["id"]] = key
        silent = db.get(Record, contact(event)) or c.get("closed") or c.get("human")
        return {
            "conversation_id": c["id"],
            "messages": [] if silent else [{"text": c["history"][0]["text"]}],
        }


@app.post("/api/eval/conversations/{id}/messages")
def eval_turn(id: str, body: Incoming):
    enabled()
    if id not in eval_keys:
        raise HTTPException(404)
    result = message(id, Message(message=body.text))
    return {"messages": [{"text": result["reply"]}] if result["reply"] else []}


def customer(id, req):
    with Session(engine) as db:
        c = get(db, "chat:" + id)
        if not c.get("channel") or not secrets.compare_digest(
            req.headers.get("X-Chat", ""), c["channel"]
        ):
            raise HTTPException(403)
        return dict(
            history=c["history"],
            blocked=bool(db.get(Record, contact(c["event"]))),
            human=c.get("human", False),
        )


@app.get("/api/customer/{id}")
def thread(id: str, req: Request):
    return customer(id, req)


@app.post("/api/customer/{id}")
def chat_send(id: str, req: Request, body: Incoming):
    customer(id, req)
    message(id, Message(message=body.text))
    return customer(id, req)


if Path("dist").exists():
    app.mount("/", StaticFiles(directory="dist", html=True))
