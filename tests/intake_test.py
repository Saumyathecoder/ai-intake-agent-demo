"""
intake_test.py - test the request intake workflow and print PASS / FAIL lines.

It sends the same kind of request the AI agent sends to n8n.
Every person and address in it is made up.

Add these two lines to your .env file first (this file is never uploaded to GitHub):

  INTAKE_WEBHOOK_URL=https://YOURNAME.app.n8n.cloud/webhook/intake-request
  INTAKE_WEBHOOK_SECRET=the-same-secret-you-saved-in-n8n

Then run from the project folder:

  python tests/intake_test.py          # 5 main checks: save, repeat, outage and recovery
  python tests/intake_test.py extra    # 7 extra checks: bad data, wrong secret, two at once, ...
  python tests/intake_test.py all      # all 12

Test 3 stops and asks you to rename a tab in the Google Sheet. That makes a REAL error in the
receiving system. The script tells you when to rename it back.
"""
import json
import os
import pathlib
import sys
import threading
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parent.parent
results = []


def setting(name):
    """Reads a value from the .env file (or from the environment)."""
    env_file = ROOT / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8-sig").splitlines():
            key, sep, value = line.partition("=")
            if sep and key.strip() == name and value.strip():
                return value.strip().strip("\"'")
    value = os.environ.get(name, "").strip()
    if not value:
        sys.exit(f"{name} is missing. Add it to the .env file in {ROOT}")
    return value


def send(payload, secret=None):
    """Sends one request. Returns (HTTP code, the JSON reply)."""
    req = urllib.request.Request(
        URL, data=json.dumps(payload).encode("utf-8"), method="POST",
        headers={"Content-Type": "application/json", "User-Agent": "intake-request-test/1.0",
                 "X-Webhook-Secret": SECRET if secret is None else secret})
    try:
        with urllib.request.urlopen(req, timeout=100) as resp:
            code, text = resp.status, resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as err:
        code, text = err.code, err.read().decode("utf-8", errors="replace")
    except (urllib.error.URLError, TimeoutError) as err:
        sys.exit(f"\nCan't reach n8n: {getattr(err, 'reason', err)}\nCheck INTAKE_WEBHOOK_URL in .env.")
    try:
        reply = json.loads(text)
    except ValueError:
        reply = {}
    if not isinstance(reply, dict):
        reply = {}
    print(f"   n8n replied: HTTP {code}  {text[:300]}")
    if code == 404:
        sys.exit("\nn8n doesn't know this address. Is the workflow Published, and is the URL the Production URL\n"
                 "(it contains /webhook/, not /webhook-test/)?")
    return code, reply


def check(name, reply, code, status):
    got_code, body = reply
    ok = got_code == code and (status is None or body.get("status") == status)
    results.append((ok, name))
    wanted = f"HTTP {code}" + (f" {status}" if status else "")
    print(f"   {'PASS' if ok else 'FAIL'}: {name}" + ("" if ok else f"  (expected {wanted})"))
    if got_code == 403 and code != 403:
        sys.exit("\nn8n refused the secret. INTAKE_WEBHOOK_SECRET in .env must be the same as the value in the\n"
                 "n8n credential 'Agentplace webhook secret', and its Name must be X-Webhook-Secret.")
    return ok


def request(**changes):
    """A made-up cleaning request with a new request ID."""
    data = {
        "request_id": str(uuid.uuid4()),
        "name": "Riley Example",
        "email": "riley@example.com",
        "phone": "+1 555 010 0199",
        "service": "Deep clean",
        "preferred_date": "2027-01-12",
        "details": "TEST: 2 bedrooms, 1 bathroom, one cat.",
    }
    data.update(changes)
    return data


def heading(text):
    print(f"\n=== {text}")


def pause(text):
    print(f"\n>> {text}")
    input(">> Then press Enter here... ")


def main_tests():
    first = request()
    heading(f"TEST 1: a new request (ID {first['request_id']})")
    if not check("new request is saved", send(first), 200, "saved"):
        sys.exit("\nTest 1 failed, so I stopped here. In n8n, open the workflow, then Executions, then the newest red run.\n"
                 "The node 'Describe the problem' shows the reason.")

    heading("TEST 2: the same request again (same ID)")
    check("repeat is recognised, nothing is added", send(first), 200, "already_received")

    heading("TEST 3: an error in the receiving system")
    pause("In the Google Sheet, double-click the tab name 'Requests' and rename it to: Requests OFF")
    failed = request(name="Jordan Example", email="jordan@example.com", service="Move-out clean",
                     details="TEST: sent while the sheet was broken.")
    print(f"   Sending request {failed['request_id']}. n8n tries 3 times, so this takes about 10 seconds...")
    check("the error is reported, not hidden", send(failed), 503, "not_saved")
    pause("Rename the tab back to exactly: Requests")
    check("the same request is saved after the fix (nothing lost)", send(failed), 200, "saved")
    check("and it is still saved only once", send(failed), 200, "already_received")

    print("\nNow check by eye:")
    print(f"   Sheet: exactly 1 row with ID {first['request_id']}")
    print(f"   Sheet: exactly 1 row with ID {failed['request_id']}")
    print("   Gmail: 2 'New request' emails and 1 'ALERT' email")


def extra_tests():
    heading("EXTRA A: missing name and contact details")
    check("bad data is refused with a reason", send(request(name="", email="", phone="")), 400, "invalid")

    heading("EXTRA B: wrong secret")
    check("a stranger can't add requests", send(request(), secret="wrong"), 403, None)

    heading("EXTRA C: same ID, different details")
    one = request(service="Standard clean", details="TEST: extra C, first version.")
    check("first version is saved", send(one), 200, "saved")
    check("a different request with the same ID is flagged, not dropped",
          send({**one, "service": "Office clean", "details": "TEST: extra C, other details."}), 409, "id_conflict")

    heading("EXTRA D: no request ID")
    no_id = request(details=f"TEST: extra D, no ID, {datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S}")
    del no_id["request_id"]
    check("saved with an ID made from the details", send(no_id), 200, "saved")
    check("the repeat gets the same ID", send(no_id), 200, "already_received")

    heading("EXTRA E: the same request twice at the same moment")
    twin, replies = request(details="TEST: extra E, sent twice at once."), []
    threads = [threading.Thread(target=lambda: replies.append(send(twin))) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    statuses = sorted(str(body.get("status")) for _, body in replies)
    ok = statuses == ["already_received", "saved"]
    results.append((ok, "only one of the two is saved"))
    print(f"   {'PASS' if ok else 'FAIL'}: only one of the two is saved")
    print(f"   Check by eye: exactly 1 row with ID {twin['request_id']}")


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "main"
    if what not in ("main", "extra", "all"):
        sys.exit(__doc__)
    URL, SECRET = setting("INTAKE_WEBHOOK_URL"), setting("INTAKE_WEBHOOK_SECRET")
    print(f"Started {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC")
    if what in ("main", "all"):
        main_tests()
    if what in ("extra", "all"):
        extra_tests()
    passed = sum(ok for ok, _ in results)
    print(f"\n=== RESULT: {passed} of {len(results)} checks passed")
    for ok, name in results:
        print(f"   {'PASS' if ok else 'FAIL'}: {name}")
    sys.exit(0 if passed == len(results) else 1)
