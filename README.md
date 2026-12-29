# AI Intake Agent & Reliable Request Pipeline (demo)

An AI agent that takes a request, sends it once, and never says "received" until the save has been checked.
Built on [Agentplace](https://agentplace.io) and [n8n](https://n8n.io), with Google Sheets and Gmail.

**[Case study](https://saumyathecoder.github.io/intake-agent/)** · **[Video, 2 to 3 minutes](https://youtu.be/ITYyuj_2JVQ)** · **[More of my work](https://saumyathecoder.github.io/)**

> **Bluebird Home Cleaning is a fictional company**, and every customer in the tests is made up.
> The live demo is paused because the agent ran on a trial. The video shows the full flow.

## The problem

A form or a chat agent can say "Thanks, we got it" when nothing was saved. The spreadsheet was offline, the connection
dropped, or someone pressed the button twice. The customer waits for a reply that never comes, or the business handles the
same job twice.

## How it works

1. **Collect and confirm.** The agent asks for the details, shows a summary and waits for the visitor to press Confirm.
2. **Send with an ID.** It creates a request ID and sends the request to an n8n webhook that is protected by a secret header.
3. **Check.** n8n checks the data and looks up the request ID in the Google Sheet.
4. **New ID: save and read back.** It adds a row, reads the sheet again to see that the row is really there, replies
   `received: true` and sends an email.
5. **Known ID: do nothing twice.** It adds no row, sends no second email and replies "already received".
6. **Sheet error: retry, then alert.** It tries 3 times and looks up the ID before each try. Then it replies with an error and
   emails the full request to the owner. The agent tells the visitor the request is not confirmed, and keeps the ID for a retry.

```mermaid
flowchart LR
    V([Visitor]) --> A[AI agent<br/>on Agentplace]
    A -- "request + ID + secret header" --> C{n8n: is the<br/>data valid?}
    C -- no --> E400[Reply 400<br/>what to fix]
    C -- yes --> L[Look up the ID<br/>in Google Sheets]
    L -- "new ID" --> W[Add the row] --> L
    L -- "row is there" --> OK[Reply: received] --> G[Gmail: new request]
    L -- "known ID" --> D[Reply: already received]
    L -- "sheet error" --> R{Tried 3 times?}
    R -- "no, wait" --> L
    R -- yes --> F[Reply 503: not saved<br/>and email an alert]
```

| Reply | Meaning |
|---|---|
| 200 `saved` | New request, and the row was read back |
| 200 `already_received` | Same ID again: nothing added, no second email |
| 400 `invalid` | A field is missing or wrong |
| 409 `id_conflict` | Same ID with different details: not dropped, the owner gets an email |
| 503 `not_saved` | The sheet failed 3 times: the owner gets an email, and the agent can safely try again |

| When the save is checked | When the sheet is down |
|---|---|
| ![The agent says the request was received and shows the request ID](images/received.webp) | ![The agent says the request is not confirmed yet and offers Try again](images/not-confirmed.webp) |

## What's in this repo

| File | What it is |
|---|---|
| [`n8n/request-intake.json`](n8n/request-intake.json) | The main workflow: check, look up, save, read back, retry, alert |
| [`n8n/setup-create-sheet.json`](n8n/setup-create-sheet.json) | Run once to create the Google Sheet with the right tabs |
| [`agent/instructions.md`](agent/instructions.md) | The instructions the AI agent was built from |
| [`tests/intake_test.py`](tests/intake_test.py) | 12 checks against the live webhook. Python only, nothing to install |

Accounts, sheet IDs, email addresses and secrets are not in these files. You add your own in the steps below.

## Set it up

You need n8n (Cloud, or your own), a Google account, and an agent that can send an HTTPS request.

1. **Import** both files from the `n8n` folder into n8n.
2. **Create the credentials** and choose them in the nodes that ask for one:
   - Header Auth, named `Agentplace webhook secret`. Header name `X-Webhook-Secret`, value: a long random secret you make up.
   - Google Sheets and Gmail.
3. **Create the sheet.** Run the setup workflow once and copy the `sheetId` from its last node.
4. **Add two n8n Variables:** `AGENTPLACE_SHEET_ID` (the ID you just copied) and `OWNER_EMAIL` (where notifications go).
   Self-hosted n8n can read the same two names from its environment instead, if `N8N_BLOCK_ENV_ACCESS_IN_NODE=false` is set.
5. **Publish** the main workflow and copy the webhook's Production URL.
6. **Build the agent** with [`agent/instructions.md`](agent/instructions.md), and give it the URL and the secret.

## Test it

```bash
cp .env.example .env          # then fill in your webhook URL and secret
python tests/intake_test.py all
```

The script stops twice and asks you to rename a tab in the sheet. That causes a real storage error, and then the recovery.

I ran all 12 checks against the live webhook on December 25, 2026, and all of them passed:

- success, repeat, a storage outage, recovery, and no duplicate after the recovery
- missing name and contact details: refused, with a reason
- wrong secret: refused
- same ID with different details: flagged, not dropped
- no request ID: the workflow makes one from the details, and a repeat gets the same one
- the same request twice at the same moment: only one row stays

On December 28 I repeated success, repeat, outage and recovery in the published agent, and also switched n8n off and on again.
The results are in the [case study](https://saumyathecoder.github.io/intake-agent/).

## Limits, and what production would need

This is a demo. The main limits:

- **No queue between the agent and n8n.** If n8n is unreachable and the visitor leaves, the request is lost. In production, the
  agent should store each request first.
- **Google Sheets can't enforce unique IDs.** The workflow removes an extra row if two identical requests arrive together. In
  production, use a database with a unique key.
- **Starting over or switching device creates a new ID**, so that repeat isn't caught.
- **About 30 new requests a minute** is the ceiling, and it slows down as the sheet grows.
- **The secret proves the call came from the agent**, not that the visitor is genuine. There is no spam or rate limit.
- **Personal data sits in three places:** the sheet, the emails and n8n's history. Real customers would need a retention rule.

All 14 are in the [case study](https://saumyathecoder.github.io/intake-agent/).

## Contact

Built by Saumya Joshi: [portfolio](https://saumyathecoder.github.io/) · [LinkedIn](https://www.linkedin.com/in/saumya-joshi-83778b28b/) · saumyajoshi.work8@gmail.com
