# SBG Buddy ☁️

A small AI chat web app for the **AWS Student Builders Group** build session:
a static page on **Amazon S3**, talking to a **Lambda function URL**, which calls
**Amazon Bedrock** through the **Converse API**.

One page, **three modes**, one Lambda function.

| Mode | Button | What it does | Lambda prompt |
|---|---|---|---|
| **Community** | *Ask SBG* | Answers what the SBG is, how to join, upcoming events, how to start with AWS | `PROMPTS["ask"]` |
| **Tutor** | *Learn* | Explains any AWS service as: what it is, an analogy, an example, something to try | `PROMPTS["learn"]` |
| **Quiz** | *Quiz me* | Asks one Cloud Practitioner question, marks the answer, explains why | `PROMPTS["quiz"]` |

```
Browser (S3 static website)
      │  POST { mode: "ask"|"learn"|"quiz", messages: [{role, text}, …] }
      ▼
Lambda Function URL  →  picks PROMPTS[mode]  →  Amazon Bedrock (Converse, Nova Lite)
      │  { reply: "…", mode: "…" }
      ▼
Chat bubbles on the page
```

---

## What's in this folder

| File | What it is |
|---|---|
| `index.html` | The whole website in one file — inline CSS, inline JS, mobile friendly, mode switcher included |
| `lambda_function.py` | Python 3.12 Lambda with the three system prompts |
| `README.md` | This guide + "make it your own" |
| `AWS-CONSOLE-GUIDE.md` | The long, click-by-click console walkthrough for beginners |
| `previews/` | Screenshots of each mode, desktop and mobile |

---

## Before you start

You need:

1. An **AWS account** (one per group, not per person).
2. A **Region where Bedrock is available** with **Amazon Nova Lite**.
   The safe choice is **US East (N. Virginia) — `us-east-1`**.
   Always use the *same Region* for Lambda and Bedrock.
3. About **20–30 minutes** of setup.

> **Bedrock model access (2025):** serverless foundation models are now enabled
> automatically in all commercial Regions. But **Anthropic models still need a
> one-time usage form** the first time you open them. This project uses
> **Amazon Nova Lite**, which needs no form. If you'd rather use Claude, open
> Bedrock → *Model catalog* → pick the Anthropic model once and submit the form.

> **Cost:** Lambda's free tier covers 1M requests/month. Bedrock bills per token;
> Nova Lite is very cheap, and `maxTokens: 400` keeps answers short. Still,
> set an **AWS Budgets** alert (e.g. $5) before the session.

---

## Deploy in 10 steps (summary)

Full detail with troubleshooting: **`AWS-CONSOLE-GUIDE.md`**.

1. **S3 bucket** → Create bucket, e.g. `sbg-buddy-<yourname>-2026`, Region `us-east-1`.
2. **Static website hosting** → Bucket → *Properties* → *Static website hosting* → **Enable** → Index document `index.html`.
3. **Make it public** → *Permissions* → *Block public access* → **Off** → add a bucket policy allowing `s3:GetObject` on `arn:aws:s3:::YOUR-BUCKET/*`.
4. **Lambda** → Create function → *Author from scratch* → **Python 3.12**.
5. **Paste the code** → replace the default function with `lambda_function.py` → **Deploy**.
6. **Give the role Bedrock access** → Configuration → Permissions → open the role → *Add permissions* → attach **`AmazonBedrockFullAccess`**.
7. **Raise the timeout** → Configuration → General configuration → **30 seconds**.
8. **Function URL** → Configuration → Function URL → **Auth: NONE** → tick **Configure CORS**:
   - Allow origin `*`, Allow headers `content-type`, Allow methods `POST`
   → save → copy the URL.
9. **Connect the page** → in `index.html`, replace `PASTE_YOUR_FUNCTION_URL_HERE` with your URL.
10. **Upload & test** → upload `index.html` → open the **S3 website endpoint** → try all three modes.

### Test the Lambda on its own first

Lambda console → **Test** → new event, one per mode:

```json
{ "body": "{\"mode\":\"ask\",\"messages\":[{\"role\":\"user\",\"text\":\"What is the SBG?\"}]}" }
```

```json
{ "body": "{\"mode\":\"learn\",\"messages\":[{\"role\":\"user\",\"text\":\"Explain Amazon S3 simply\"}]}" }
```

```json
{ "body": "{\"mode\":\"quiz\",\"messages\":[{\"role\":\"user\",\"text\":\"Start the quiz\"}]}" }
```

All three should return `statusCode: 200`, a `reply`, and the matching `mode`.
If `ask` works but `learn` gives a boring one-paragraph answer, the old Lambda code
is still deployed — press **Deploy** again.

---

## The three modes, in detail

### How the page and Lambda agree

The browser sends:

```json
{
  "mode": "quiz",
  "messages": [
    { "role": "user", "text": "Start the quiz" },
    { "role": "assistant", "text": "Q1. Which AWS service stores files...\nA) EC2\nB) S3..." },
    { "role": "user", "text": "B" }
  ]
}
```

Lambda replies:

```json
{ "reply": "CORRECT. B is Amazon S3...", "mode": "quiz" }
```

The `mode` string is the **only** thing that changes the assistant's personality.
Same bucket, same function, same URL.

### What each mode's prompt teaches the model

| Mode | Prompt rules (short version) |
|---|---|
| `ask` | Answer **only** from the SBG fact sheet · say "I don't know, please ask a mentor" when unsure · under 100 words |
| `learn` | Always answer in four labelled parts: **WHAT IT IS / ANALOGY / EXAMPLE / TRY THIS** · under 150 words · never make a beginner feel slow |
| `quiz` | **One** question at a time, four options · mark the answer, explain why, then "say 'next'" · under 120 words |

### Switching modes resets the conversation

That's deliberate. A half-finished quiz transcript makes no sense inside the tutor
persona, so `setMode()` clears the chat and starts a fresh greeting. The user sees a
small grey system note: *"Switched to Learn mode — new conversation started"*.

**New chat** clears the conversation but **keeps** the current mode.

### Guardrails already in the code

- Unknown or missing `mode` → falls back to `"ask"` (never crashes).
- Mode buttons are disabled while a request is in flight.
- Each message trimmed to 1000 chars, history capped at the last 10.
- The Lambda merges consecutive same-role messages, so a retry after a failed
  request is still valid Converse input.

---

## Make it your own

### 1. Change what a mode says — `lambda_function.py`

Everything lives in one table:

```python
PROMPTS = {
    "ask":   f"""You are SBG Buddy... {SBG_FACTS} ...""",
    "learn": """You are SBG Buddy in LEARN mode...""",
    "quiz":  f"""You are SBG Buddy in QUIZ mode... {SBG_FACTS} ...""",
}
```

The SBG facts are stored **once** in `SBG_FACTS` and reused by `ask` and `quiz`,
so updating the venue or event details is a one-line edit.

Change the facts, the answer length, the tone — e.g. add a rule like
*"Answer in a friendly Nigerian campus voice"* — then press **Deploy**.

### 2. Add a fourth mode — three small edits

**a) `lambda_function.py`** — add a row to `PROMPTS`:

```python
"farm": """You are Kwara Farm Buddy... Answer only from these facts... under 100 words.""",
```

**b) `index.html`** — add a button in the mode bar:

```html
<button class="mode" type="button" data-mode="farm" role="tab" aria-selected="false">Farming</button>
```

**c) `index.html`** — add the matching entry to the `MODES` table:

```js
farm: {
  label: "Farming",
  hint: "Ask about crops, livestock and seasons in Kwara.",
  placeholder: "Ask about farming…",
  greeting: "Farming mode\nAsk me about crops, livestock or seasonal advice.",
  chips: ["Best time to plant maize?", "What is crop rotation?", "How do I start poultry?", "Advice for dry season"]
}
```

That's it — the chips, greeting, hint and placeholder all follow automatically.

### 3. Change the title, tagline and colours — `index.html`

| What | Where |
|---|---|
| Page title / browser tab | `<title>` |
| Header text | `<h1>SBG <span class="accent">Buddy</span></h1>` and `.tagline` |
| Colours | the `:root` CSS variables at the top of `<style>` |
| Mode names and greetings | the `MODES` table in the script |
| Suggested questions per mode | `chips: [...]` inside each `MODES` entry |
| How many past messages are sent | `MAX_HISTORY = 10` |
| Request timeout | `REQUEST_TIMEOUT_MS` |

The palette is already set to the SBG flyer colours: charcoal navy background,
AWS orange accent, deep purple and bright violet.

### 4. Change the API URL — `index.html`

Exactly one place:

```js
const API_URL = "https://xxxxxxxxxxxxx.lambda-url.us-east-1.on.aws/";
```

---

## Quick troubleshooting

| What you see | What it usually means |
|---|---|
| `AccessDenied` when opening the website | Bucket policy missing, or Block Public Access still on |
| `404 NoSuchKey` | The file isn't named exactly `index.html` at the bucket root |
| Page loads, chat says "not connected to its Lambda function" | `API_URL` still the placeholder |
| CORS error in DevTools | Function URL CORS not configured — **not** a Python bug |
| All three modes answer like the community assistant | Old code deployed. Re-paste `lambda_function.py` → **Deploy** |
| Mode buttons don't switch | You're using an older `index.html`; re-upload this file and hard-refresh |
| `AccessDeniedException` in CloudWatch | Lambda role lacks `bedrock:Converse` |
| `model identifier is invalid` | Model not in that Region, or typo — use `amazon.nova-lite-v1:0` in `us-east-1` |
| Generic "couldn't reach my brain" | CloudWatch → Log groups → `/aws/lambda/<function>` |

---

## How the pieces fit (for the teaching moment)

- **S3 static website hosting** — S3 serves files; there is no server running.
- **Lambda Function URL** — a public HTTPS endpoint attached straight to a function.
- **Auth type NONE** — anyone with the URL can call it. Fine for a workshop.
- **CORS** — the browser refuses to call a different domain unless the Function URL
  allows it. That's why CORS is set on the Function URL and **not** in Python
  (duplicate headers break requests).
- **Lambda is stateless** — it forgets everything between requests. The page keeps
  the last 10 messages and resends them each time.
- **One model, many products** — the three modes are the *same model* with three
  different system prompts. This is the biggest idea in the session: most "AI
  assistants" are a prompt, a context, and an interface.

---

## Optional next steps for fast groups

- Make the group's pick a **fourth mode** (see "Add a fourth mode" above).
- Put the model ID in a **Lambda environment variable** instead of a constant.
- Let `quiz` remember the score across questions and show a tally.
- Add a **Download chat** button that saves the conversation as a `.txt`.
- Add **AWS Budgets** + a **CloudWatch alarm** on Lambda errors.
- Serve with **CloudFront + HTTPS** instead of the raw S3 endpoint.

Built for the Ilorin AWS Build Session · Amazon S3 + Lambda + Bedrock
