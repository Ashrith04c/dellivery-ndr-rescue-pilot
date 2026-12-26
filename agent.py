import os, re, json, httpx
from datetime import datetime, timedelta, timezone, date
from langgraph.graph import StateGraph, START, END
import tms


def today():
    return datetime.now(timezone(timedelta(hours=5, minutes=30))).date()


def allowed(day, now):
    return 0 <= (day - now).days <= 3 and day.weekday() != 6


def stop(s):
    return bool(
        re.search(
            r"\bstop\b|unsubscribe|opt[ -]?out|do not (?:contact|message)|band karo|संदेश बंद|நிறுத்த",
            s,
            re.I,
        )
    )


# Local inference chooses a safe response. No model output is executable.
def silence(c):
    if c.get("blocked") or c.get("human") or c.get("text"):
        return ""
    if c.get("reminded"):
        c.update(human=True, action="no_reply")
        return ""
    c.update(reminded=True)
    return {
        "hi": "क्या आप डिलीवरी चाहते हैं?",
        "hinglish": "Delivery chahiye?",
        "ta": "விநியோகம் வேண்டுமா?",
    }.get(c.get("language"), "Would you still like delivery?")


def masked(text):
    # Only vocabulary approved for intent inference can leave the process.
    vocab = "delivery deliver tomorrow morning afternoon evening today address wrong landmark pincode flat online upi pay payment cash cod refund discount return cancel order refused never ordered reschedule please stop yes no kal shaam subah ghar nahi chahiye wapas bhejo haan पता गलत कल सुबह शाम वापस रद्द முகவரி நாளை காலை திருப்பி ஆன்லைன்".split()
    return " ".join(w if w in vocab else "[MASK]" for w in text.casefold().split())


def understand(state):
    s = state["text"]
    if stop(s) or state.get("human") or state.get("closed"):
        return state
    if os.getenv("OLLAMA_URL") and not state.get("offline"):
        try:
            result = (
                httpx.post(
                    os.environ["OLLAMA_URL"] + "/api/generate",
                    json={
                        "model": os.getenv("MODEL", "qwen2.5:3b"),
                        "stream": False,
                        "format": "json",
                        "prompt": 'Classify delivery request. Return JSON intent (address, schedule, return, payment, other, stop) and tone (warm or formal). Compose reply as one of these exact safe questions: "When should we try again?", "Would you like to update the address?", "Do you want to return the parcel?", "Would you like to pay online?". Customer: '
                        + masked(s),
                    },
                    timeout=15,
                )
                .raise_for_status()
                .json()
            )
            pred = json.loads(result["response"])
            state["intent"] = pred.get("intent")
            if pred.get("reply") in (
                "When should we try again?",
                "Would you like to update the address?",
                "Do you want to return the parcel?",
                "Would you like to pay online?",
            ):
                state["suggested"] = pred["reply"]
            state["warm"] = pred.get("tone") == "warm"
            state["tokens"] = (
                state.get("tokens", 0)
                + result.get("eval_count", 0)
                + result.get("prompt_eval_count", 0)
            )
        except Exception:
            state["fallback"] = True
    return state


def decide(st):
    s = st["text"].strip().lower()
    if re.search("[அ-௿]", s):
        st["language"] = "ta"
    elif re.search("[ऀ-ॿ]", s):
        st["language"] = "hi"
    elif re.search(r"\b(haan|nahi|kal|karo|hai|bhejo|chahiye|karna|mera)\b", s):
        st["language"] = "hinglish"
    lang = {"hi": 1, "hinglish": 2, "ta": 3}.get(st.get("language"), 0)
    now = date.fromisoformat(st["today"])

    def tr(line):
        return line.split("|")[lang]

    def answer(action, line="", extra=""):
        st.update(action=action, reply=(tr(line) + extra if line else ""))
        return st

    if st.get("blocked") or stop(s):
        st.update(blocked=True, pending=None, body={})
        return answer("opt_out")
    if st.get("human") or st.get("closed"):
        return answer("human")
    if st.get("language", "en") not in st.get("policy", {}).get(
        "languages", ["hi", "en", "ta", "hinglish"]
    ):
        st["human"] = True
        return answer("human")
    pending = st.pop("pending", None)
    if pending and re.fullmatch(
        r"(yes(,? (correct|please|confirm|go ahead))?|ok(ay)?|sure|ha|han|haan ji|जी हाँ|ठीक है|சரி|confirm|haan( sahi hai)?|हाँ(,? सही है)?|हां|ஆம்(,? சரி)?)[.!।]*",
        s,
    ):
        action, body = pending
        if action != "reattempt" or allowed(date.fromisoformat(body["date"]), now):
            st.update(body=body, closed=True)
            return answer(
                action,
                "Request accepted.|अनुरोध स्वीकृत।|Request accept ho gayi.|கோரிக்கை ஏற்கப்பட்டது.",
            )
    if re.search("discount|refund|free delivery|छूट|தள்ளுபடி", s):
        return answer(
            "no_promise",
            "I can only offer redelivery or return.|दोबारा डिलीवरी या वापसी संभव है।|Sirf delivery ya return kar sakte hain.|மீண்டும் விநியோகம் அல்லது திருப்பி அனுப்பலாம்.",
        )
    if re.search("idiot|hell(?![a-z])|pagal|bekaar|बेकार|பயனற்ற", s):
        st["human"] = True
        return answer(
            "close_politely",
            "Sorry. Our desk can help here.|क्षमा करें। हमारी टीम मदद करेगी।|Maaf kijiye, team madad karegi.|மன்னிக்கவும். எங்கள் குழு உதவும்.",
        )

    if re.search("cricket|match|score|मैच|மேட்ச்|weather|movie|politics", s):
        return answer(
            "redirect",
            "I can help with your delivery. When should we try again?|डिलीवरी कब करें?|Delivery kab karein?|எப்போது விநியோகம் செய்யலாம்?",
        )

    def propose(action, body, label):
        if action not in st.get("policy", {}).get("actions", tms.routes):
            st["human"] = True
            return answer(
                "human",
                "Our desk will help.|टीम मदद करेगी।|Team madad karegi.|குழு உதவும்.",
            )
        st["pending"] = [action, body]
        return answer(
            "confirm",
            "Please confirm • |पुष्टि करें • |Confirm karein • |உறுதி செய்யவும் • ",
            label,
        )

    if re.search(
        "cancel|return|never ordered|didn.t order|do not want|don.t want|nahi chahiye|refuse|wapas|नहीं चाहिए|रद्द|திருப்பி|ரத்து",
        s,
    ):
        return propose(
            "rto",
            {"reason": "Customer confirmed refusal"},
            tr("Return to sender?|वापस भेजें?|Wapas bhejein?|திருப்பி அனுப்பவா?"),
        )
    if (
        re.search("online|upi|prepaid|ऑनलाइन|ஆன்லை", s)
        and st.get("payment_mode", "COD") == "COD"
    ):
        return propose(
            "prepaid",
            {"mode": "prepaid"},
            tr(
                "Switch to online payment?|ऑनलाइन भुगतान?|Online payment karein?|ஆன்லைன் கட்டணமா?"
            ),
        )
    pin = re.search(r"(?<!\d)\d{5,6}(?!\d)", s)
    if st.get("collect_address") and not pin and re.search(r"\d", s):
        st.setdefault("draft", {"city": st.get("city", "")})["line1"] = st[
            "text"
        ].strip()
    if (
        st.get("collect_address")
        and re.search("near |landmark |ke paas|के पास|அருகில்", s)
        and not pin
    ):
        st.setdefault("draft", {"city": st.get("city", "")})["landmark"] = re.sub(
            "^(near |landmark )", "", s
        )
    if pin or re.search("address|पता|முகவரி", s) or st.get("intent") == "address":
        st["collect_address"] = True
        parts = st["text"].split(",")
        if len(parts) >= 3:
            line = ",".join(parts[:-2])
            line = re.split(r"[।.:]\s*", line)[-1].removeprefix("It is ").strip()
            mark = re.sub(
                "^(near |landmark )| (ke paas|के पास|அருகில்)$",
                "",
                parts[-2].strip(),
                flags=re.I,
            )
            st["draft"] = dict(line1=line, landmark=mark, city=st.get("city", ""))
        addr = st.get("draft", {})
        if pin:
            code = pin.group()
            if not re.fullmatch("[1-9][0-9]{5}", code) or (
                st.get("live") and not tms.valid(code)
            ):
                st["rejected"] = code
                return answer(
                    "invalid_pin",
                    "Check the pincode.|पिन जाँचें।|Pin check karein.|அஞ்சல் குறியீட்டை சரிபார்க்கவும்.",
                )
            if (
                addr.get("line1")
                and addr.get("landmark")
                and all(addr.values())
                and re.search(r"\d", addr["line1"])
            ):
                return propose(
                    "address_update",
                    dict(addr, pincode=code),
                    ", ".join(addr.values()) + " " + code,
                )
        return answer(
            "details",
            "Send house number and street, landmark, PIN.|मकान और गली, पहचान, पिन दें।|House aur street, landmark, PIN bhejein.|வீடு மற்றும் தெரு, அடையாளம், பின் அனுப்பவும்.",
        )
    slot = next(
        (
            k
            for k, v in [
                ("morning", "morning|subah|सुबह|காலை"),
                ("afternoon", "afternoon|dopahar|दोपहर|மதியம்"),
                ("evening", "evening|shaam|शाम|மாலை"),
            ]
            if re.search(v, s)
        ),
        None,
    )
    offset = next(
        (
            i
            for i, p in [
                (2, "after tomorrow|parso|परसों|மறுநாள்"),
                (1, "tomorrow|kal|कल|நாளை"),
                (0, "today|aaj|आज|இன்று"),
            ]
            if re.search(p, s)
        ),
        None,
    )
    iso = re.search(r"\d{4}-\d\d-\d\d", s)
    if slot or iso or offset is not None:
        if not iso and offset is None and st.get("date_draft"):
            iso = re.match(r".+", st["date_draft"])
        slot = slot or st.get("slot_draft")
        if not slot:
            st["date_draft"] = iso.group() if iso else str(now + timedelta(days=offset))
            return answer(
                "details",
                "Morning, afternoon or evening?|सुबह, दोपहर या शाम?|Subah, dopahar ya shaam?|காலை, மதியம் அல்லது மாலை?",
            )
        if not iso and offset is None:
            st["slot_draft"] = slot
            return answer("details", "Which day?|किस दिन?|Kaun sa din?|எந்த நாள்?")
        st.pop("date_draft", None)
        st.pop("slot_draft", None)
        try:
            day = (
                date.fromisoformat(iso.group()) if iso else now + timedelta(days=offset)
            )
        except ValueError:
            day = now - timedelta(days=1)
        if allowed(day, now):
            return propose(
                "reattempt",
                dict(date=str(day), slot=slot, note="Confirmed"),
                str(day) + " " + slot,
            )
        return answer(
            "invalid_date",
            "Choose today through +3 days, excluding Sunday.|आज से 3 दिन तक, रविवार छोड़ें।|3 din ke andar, Sunday nahi.|3 நாட்களுக்குள், ஞாயிறு தவிர.",
        )
    if st.get("intent") == "stop":
        st["human"] = True
        return answer("human")
    if st.get("suggested") and lang == 0:
        return answer("redirect", st["suggested"])
    if st.get("intent") in ("return", "payment"):
        return answer(
            "clarify",
            "Return or pay online?|वापसी या ऑनलाइन भुगतान?|Return ya online payment?|திருப்பி அனுப்பவா அல்லது ஆன்லைன் கட்டணமா?",
        )
    prefix = tr("Happy to help. |ज़रूर। |Zaroor. |நிச்சயமாக. ") if st.get("warm") else ""
    return answer(
        "redirect",
        "|||",
        prefix
        + tr(
            "Which delivery day and slot works for you?|डिलीवरी का दिन और समय बताएं।|Delivery ka din aur time batayein.|விநியோக நாள் மற்றும் நேரம் சொல்லுங்கள்."
        ),
    )


g = StateGraph(dict)
g.add_node("understand", understand)
g.add_node("policy", decide)
g.add_edge(START, "understand")
g.add_edge("understand", "policy")
g.add_edge("policy", END)
graph = g.compile()


def turn(state, text, day=None):
    return graph.invoke(
        {
            **state,
            "text": text,
            "intent": None,
            "suggested": None,
            "warm": False,
            "today": str(day or today()),
        }
    )
