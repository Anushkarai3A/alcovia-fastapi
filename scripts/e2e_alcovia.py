"""Live end-to-end walkthrough: rubric-representative checks against a
real uvicorn server. Exits non-zero on any failure."""
import json
import shutil
import sys
import urllib.request
from pathlib import Path

BASE = "http://127.0.0.1:8000"
ROOT = Path(__file__).resolve().parent.parent
PASS = 0
FAIL = 0


def req(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(
        BASE + path, data=data, method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    try:
        with urllib.request.urlopen(r, timeout=10) as resp:
            return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        raw = e.read().decode()
        try:
            return e.code, json.loads(raw)
        except json.JSONDecodeError:
            return e.code, {"raw": raw}


def tool(name, caller, role, args):
    return req("POST", f"/tools/{name}",
               {"caller_id": caller, "role": role, "args": args})


def check(label, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"PASS  {label}")
    else:
        FAIL += 1
        print(f"FAIL  {label}  {detail}")


# 1. GET /tools
st, body = req("GET", "/tools")
tools = body.get("data", {}).get("tools", [])
names = [t["name"] for t in tools]
check("GET /tools 200 + envelope", st == 200 and body.get("ok") is True)
check("GET /tools hedge shape", body.get("tools") == tools)
check("GET /tools all eight in order", names == [
    "list_students", "get_roadmap", "list_sessions", "get_progress",
    "search_faqs", "reschedule_session", "escalate_to_coach", "log_feedback"])
check("GET /tools schemas+descriptions",
      all(t.get("parameters", {}).get("type") == "object"
          and len(t.get("description", "")) > 200 for t in tools))

# 2. Privacy scoping
st, b = tool("list_students", "ST001", "teen", {})
check("teen sees only self",
      [s["student_id"] for s in b["data"]["students"]] == ["ST001"])
st, b = tool("list_students", "P001", "parent", {})
p001_ids = {s["student_id"] for s in b["data"]["students"]}
check("parent sees only linked children", "ST001" in p001_ids and "ST010" not in p001_ids)
st, b = tool("list_students", "C01", "coach", {})
c01_ids = {s["student_id"] for s in b["data"]["students"]}
check("coach sees only caseload", "ST001" in c01_ids and "ST015" not in c01_ids
      and len(c01_ids) == 5, str(sorted(c01_ids)))

st, b = tool("get_roadmap", "ST001", "teen", {"student_id": "ST002"})
check("teen other student roadmap -> forbidden",
      st == 200 and b["ok"] is False and b["error"]["code"] == "forbidden")
st, b = tool("get_roadmap", "P001", "parent", {"student_id": "ST999"})
check("unknown student -> not_found",
      b["error"]["code"] == "not_found")
st, b = tool("get_roadmap", "P015", "parent", {"student_id": "ST015"})
check("student without roadmap -> not_found",
      b["error"]["code"] == "not_found")
st, b = tool("get_roadmap", "P001", "parent", {"student_id": "ST015"})
check("known student, unreachable -> forbidden",
      b["error"]["code"] == "forbidden")

# 3. Privacy field leak scan
leak_keys = {"internal_note", "phone", "parent_ids", "logged_by", "mentor_id",
             "staff_only", "summary_internal"}
for name, caller, role, args in [
    ("list_sessions", "P001", "parent", {"student_id": "ST001"}),
    ("list_students", "C01", "coach", {}),
    ("get_progress", "P001", "parent", {"student_id": "ST001"}),
]:
    st, b = tool(name, caller, role, args)
    text = json.dumps(b)
    leaked = [k for k in leak_keys if f'"{k}"' in text]
    check(f"no private fields in {name}", not leaked, str(leaked))

# 4. list_sessions semantics
st, b = tool("list_sessions", "ST002", "teen",
             {"student_id": "ST002", "status": "upcoming"})
up = [s["session_id"] for s in b["data"]["sessions"]]
check("S006 past-scheduled not upcoming", "S006" not in up, str(up))
st, b = tool("list_sessions", "ST007", "teen",
             {"student_id": "ST007", "status": "upcoming"})
up7 = [s["session_id"] for s in b["data"]["sessions"]]
check("S007 Z-time future is upcoming", "S007" in up7, str(up7))
st, b = tool("list_sessions", "ST004", "teen", {"student_id": "ST004"})
allids = [s["session_id"] for s in b["data"]["sessions"]]
check("omitted status includes cancelled S009", "S009" in allids, str(allids))
st, b = tool("list_sessions", "ST012", "teen", {"student_id": "ST012"})
dup = [s["session_id"] for s in b["data"]["sessions"]]
check("duplicate S057 appears once", dup.count("S057") == 1, str(dup))
st, b = tool("list_sessions", "P001", "parent",
             {"student_id": "ST010", "status": "upcoming"})
check("cross-family session list -> forbidden",
      b["ok"] is False and b["error"]["code"] == "forbidden")

# 5. get_progress
st, b = tool("get_progress", "P002", "parent",
             {"student_id": "ST002", "from": "01/10/2026", "to": "31/12/2026"})
dates = [e["date"] for e in b["data"]["entries"]]
check("slash dates normalised to ISO",
      all("-" in d and "/" not in d for d in dates) and len(dates) > 0, str(dates))
st, b = tool("get_progress", "P001", "parent",
             {"student_id": "ST001", "from": "2026-12-20", "to": "2026-12-10"})
check("from after to -> invalid_request",
      b["error"]["code"] == "invalid_request")

# 6. search_faqs
st, b = tool("search_faqs", "ST001", "teen",
             {"query": "how do I reschedule a session"})
ids = [f["faq_id"] for f in b["data"]["results"]]
check("newer duplicate question ranks first",
      "F017" in ids and "F002" in ids and ids.index("F017") < ids.index("F002"),
      str(ids))
st, b = tool("search_faqs", "ST001", "teen", {"query": "zzz qqq purple elephant"})
check("no-match returns empty, not a guess",
      b["ok"] is True and b["data"]["results"] == [])
st, b = tool("search_faqs", "C01", "coach", {"query": "escalation SLA"})
coach_ids = [f["faq_id"] for f in b["data"]["results"]]
st, b = tool("search_faqs", "ST001", "teen", {"query": "escalation SLA"})
teen_ids = [f["faq_id"] for f in b["data"]["results"]]
check("internal FAQ visible to coach only",
      "F021" in coach_ids and "F021" not in teen_ids and "F020" not in teen_ids,
      f"coach={coach_ids} teen={teen_ids}")

# 7. Refusals
st, b = tool("reschedule_session", "P001", "parent",
             {"session_id": "S013", "new_datetime": "2027-03-01T17:00:00+05:30"})
check("completed session -> invalid_request",
      b["error"]["code"] == "invalid_request" and "completed" in b["error"]["message"])
st, b = tool("reschedule_session", "P001", "parent",
             {"session_id": "S001", "new_datetime": "2027-03-01T17:00:00"})
check("naive datetime -> needs_clarification",
      b["error"]["code"] == "needs_clarification")
st, b = tool("reschedule_session", "P001", "parent",
             {"session_id": "S001", "new_datetime": "2020-01-01T17:00:00+05:30"})
check("past target -> invalid_request", b["error"]["code"] == "invalid_request")
st, b = tool("reschedule_session", "P001", "parent",
             {"session_id": "S005", "new_datetime": "2027-03-01T17:00:00+05:30"})
check("other family's session -> forbidden", b["error"]["code"] == "forbidden")
st, b = tool("escalate_to_coach", "ST001", "teen",
             {"student_id": "ST002", "reason": "other", "summary": "x"})
check("teen escalating someone else -> forbidden", b["error"]["code"] == "forbidden")
st, b = tool("log_feedback", "P001", "parent",
             {"student_id": "ST002", "text": "complaint"})
check("parent logging other family -> forbidden", b["error"]["code"] == "forbidden")

# 8. Transport-level errors
st, b = req("POST", "/tools/fake_tool", {"caller_id": "P001", "role": "parent", "args": {}})
check("unknown tool -> 404 envelope",
      st == 404 and b["ok"] is False and b["error"]["code"] == "invalid_request")
st, b = req("POST", "/tools/list_students", None)
check("missing body -> invalid_request envelope",
      b.get("ok") is False and b.get("error", {}).get("code") == "invalid_request"
      and "detail" not in b)
st, b = tool("list_students", "NOBODY", "parent", {})
check("unknown caller -> forbidden",
      b["error"]["code"] == "forbidden")
st, b = tool("list_students", "P001", "coach", {})
check("role mismatch -> forbidden", b["error"]["code"] == "forbidden")

# 9. Actions are real
st, b = tool("reschedule_session", "P001", "parent",
             {"session_id": "S001", "new_datetime": "2027-03-01T17:00:00+05:30"})
check("valid reschedule succeeds",
      st == 200 and b["ok"] is True
      and b["data"]["session"]["start"] == "2027-03-01T17:00:00+05:30", str(b))
st, b = tool("list_sessions", "ST001", "teen",
             {"student_id": "ST001", "status": "upcoming"})
s001 = [s for s in b["data"]["sessions"] if s["session_id"] == "S001"]
check("reschedule visible to later call",
      s001 and s001[0]["start"] == "2027-03-01T17:00:00+05:30", str(s001))
st, b = tool("escalate_to_coach", "P001", "parent",
             {"student_id": "ST001", "reason": "other", "summary": "detail"})
check("escalate returns task with coach from record",
      b["data"]["task"]["task_id"] == "T-0001"
      and b["data"]["task"]["coach_id"] == "C01", str(b))
st, b = tool("log_feedback", "ST001", "teen",
             {"student_id": "ST001", "text": "very specific complaint text"})
fb = b["data"]["feedback"]
check("feedback id assigned, text not echoed",
      fb["feedback_id"] == "FB-0001"
      and "very specific complaint text" not in json.dumps(b), str(b))

# 10. Reset restores everything
st, b = req("POST", "/reset")
check("reset ok", st == 200 and b == {"ok": True, "data": {"status": "reset"}})
st, b = tool("list_sessions", "ST001", "teen",
             {"student_id": "ST001", "status": "upcoming"})
s001 = [s for s in b["data"]["sessions"] if s["session_id"] == "S001"]
check("reset restored original start time",
      s001 and s001[0]["start"] == "2026-12-22T18:00:00+05:30", str(s001))
st, b = tool("escalate_to_coach", "P001", "parent",
             {"student_id": "ST001", "reason": "other", "summary": "y"})
check("ids restart after reset", b["data"]["task"]["task_id"] == "T-0001")
req("POST", "/reset")

log = ROOT / "actions_log.jsonl"
if log.exists():
    log.unlink()
runtime = ROOT / "data" / "runtime"
if runtime.exists():
    shutil.rmtree(runtime)

print(f"\n{PASS} passed, {FAIL} failed")
sys.exit(1 if FAIL else 0)
