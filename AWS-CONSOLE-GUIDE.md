# SBG Buddy — Full AWS Console Build Guide

**Goal:** a working AI chat website with **three modes** (Ask SBG / Learn / Quiz me)
in about 45 minutes, built entirely by clicking in the AWS Management Console.

The whole app is **one S3 bucket, one Lambda function, one Function URL**. The three
modes are three system prompts inside the same function — the page just sends
`"mode": "ask"`, `"learn"` or `"quiz"` with each request.

**You will create:**

| # | Service | Why |
|---|---|---|
| 1 | S3 bucket | Hosts the website files |
| 2 | S3 static website hosting | Serves `index.html` to a browser |
| 3 | S3 bucket policy | Makes the files publicly readable |
| 4 | IAM role | Lets Lambda call Bedrock |
| 5 | Lambda function | Runs the Python code |
| 6 | Lambda Function URL + CORS | Gives the page a public endpoint to call |
| 7 | CloudWatch Logs | Where errors show up (automatic) |

**Golden rule for the whole session: use the same Region everywhere.**
Open the Region selector (top-right) and set it to **US East (N. Virginia) — us-east-1**.
Lambda and Bedrock must live in the same Region.

> **Cost safety first (2 minutes).** Search **Budgets** in the top search bar →
> *Create budget* → **Zero-spend budget** or a fixed **$5** monthly budget → enter
> your email. Do this once per group account before anything else.

---

# Part 1 — The website bucket (S3)

## Step 1.1 Create the bucket

1. In the search bar type **S3** and open it.
2. Click **Create bucket**.
3. **Bucket name:** `sbg-buddy-<groupname>-2026`
   - Must be globally unique, lowercase, no spaces. e.g. `sbg-buddy-team-07-2026`.
4. **AWS Region:** `US East (N. Virginia) us-east-1`.
5. Leave everything else as it is.
6. Click **Create bucket**.

## Step 1.2 Turn off Block Public Access

S3 hides new buckets from the internet by default. We need it public.

1. Open your bucket → **Permissions** tab.
2. Under **Block public access (bucket settings)** click **Edit**.
3. Untick **Block all public access**.
4. Tick the confirmation box that appears.
5. Click **Save changes**.
6. Type `confirm` if asked and save.

## Step 1.3 Enable static website hosting

1. Stay in the bucket → **Properties** tab.
2. Scroll to the bottom → **Static website hosting** → **Edit**.
3. Choose **Enable**.
4. **Hosting type:** *Host a static website*.
5. **Index document:** `index.html`  (exactly, lowercase)
6. **Error document:** leave empty.
7. Click **Save changes**.
8. Scroll back down — copy the **Bucket website endpoint**.
   It looks like `http://sbg-buddy-team-07-2026.s3-website-us-east-1.amazonaws.com`.
   This is the link you'll share with the group.

## Step 1.4 Add the public-read bucket policy

1. **Permissions** tab → **Bucket policy** → **Edit**.
2. Delete anything in the box and paste this, replacing the bucket name **twice**:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "PublicReadForWebsite",
      "Effect": "Allow",
      "Principal": "*",
      "Action": "s3:GetObject",
      "Resource": "arn:aws:s3:::sbg-buddy-team-07-2026/*"
    }
  ]
}
```

3. Click **Save changes**.
4. You'll probably see a red banner: *"Access denied… Block Public Access"*.
   That means step 1.2 wasn't saved properly — go back and redo it.

> Keep `index.html` out of the bucket for now; we upload it in Part 5 after the
> Lambda URL is known. (Uploading early is fine too — but the page can't answer
> until `API_URL` is filled in.)

---

# Part 2 — The Lambda function

## Step 2.1 Create the function

1. Search **Lambda** → **Create function**.
2. Choose **Author from scratch**.
3. **Function name:** `sbg-buddy`
4. **Runtime:** **Python 3.12**
5. **Architecture:** `x86_64`.
6. **Permissions:** leave **Create a new role with basic Lambda permissions**.
7. Click **Create function**.

Wait for the green *"Successfully created"* banner.

## Step 2.2 Paste the code

1. On the function page, scroll to **Code source**.
2. Open `lambda_function.py` from this folder, select **all** of it, and copy.
3. In the console: click inside the code editor, select all (`Ctrl+A` / `Cmd+A`),
   and paste over the default `lambda_function.lambda_handler` code.
4. Click **Deploy** (top right of the editor). Wait for *"Changes deployed"*.

> **Do not** upload a ZIP. One file, pasted, deployed — that's the beginner path.

## Step 2.3 Raise the timeout

The default 3 seconds is too short for a model call.

1. **Configuration** tab → **General configuration** → **Edit**.
2. **Timeout:** `30` seconds (0 min 30 sec).
3. **Memory:** `256` MB is plenty (raise to 512 if you like).
4. **Save**.

## Step 2.4 Let the function call Bedrock

Lambda runs with an IAM role. That role needs permission to invoke a model.

1. **Configuration** tab → **Permissions**.
2. Click the **Role name** link (opens IAM in a new tab).
3. In IAM, click **Add permissions** → **Attach policies directly**.
4. Search for **`AmazonBedrockFullAccess`** and tick it.
5. Click **Add permissions**.

> **Why FullAccess?** It's one tick, it works, and it can't break the session.
> In production, scope it to `bedrock:Converse` and `bedrock:InvokeModel` on only
> the model ARN you use. A tighter policy is included at the end of this guide.

## Step 2.5 Test it before touching the website

1. Back on the Lambda page → **Test** tab.
2. **Create new event**:
   - **Event name:** `hello`
   - Paste this into the JSON box:

```json
{
  "body": "{\"mode\":\"ask\",\"messages\":[{\"role\":\"user\",\"text\":\"What is the SBG?\"}]}"
}
```

3. **Save** → **Test**.
4. Open the **Details** panel of the result.

✅ **Success looks like:**

```
statusCode: 200
body: {"reply": "The AWS Student Builders Group is a student-run community...", "mode": "ask"}
```

**Now test the other two modes** the same way (edit the JSON, Save, Test):

```json
{ "body": "{\"mode\":\"learn\",\"messages\":[{\"role\":\"user\",\"text\":\"Explain Amazon S3 simply\"}]}" }
```

```json
{ "body": "{\"mode\":\"quiz\",\"messages\":[{\"role\":\"user\",\"text\":\"Start the quiz\"}]}" }
```

The `learn` reply should have four labelled parts
(**WHAT IT IS / ANALOGY / EXAMPLE / TRY THIS**).
The `quiz` reply should be exactly one multiple-choice question with options A–D.

> If both extra modes answer like the plain community assistant, you are running an
> older copy of the code — re-paste `lambda_function.py` and click **Deploy** again.

❌ **Common failures and fixes:**

| Error message you see | Fix |
|---|---|
| `AccessDeniedException` / `not authorized to perform: bedrock:Converse` | Step 2.4 — the role policy is missing. Re-attach, wait ~30 seconds |
| `ValidationException: The provided model identifier is invalid` | Model not available in this Region. Check you're in `us-east-1`, and that `MODEL_ID` is exactly `amazon.nova-lite-v1:0` |
| `ResourceNotFoundException` | Same as above — wrong Region or wrong ID |
| `ThrottlingException` | Retry. Everyone is hammering the same model |
| `Task timed out after 3.00 seconds` | Step 2.3 — timeout not saved |
| `SyntaxError` in the logs | The paste was incomplete. Redo step 2.2, copy the whole file |

A run that returns 200 here means **the hard part is done**.

---

# Part 3 — The Function URL (public endpoint)

## Step 3.1 Create it

1. Lambda function → **Configuration** tab → **Function URL** → **Create function URL**.
2. **Auth type:** **`NONE`**
   *(Anyone with the URL can call it. Fine for a workshop — see the hardening notes later.)*
3. **Additional settings → Configure cross-origin resource sharing (CORS):** tick it.
4. Fill in:

| Field | Value |
|---|---|
| Allow origin | `*` |
| Allow headers | `content-type` |
| Expose headers | *(leave empty)* |
| Allow methods | `POST` |
| Max age | `86400` |
| Allow credentials | *(leave unticked)* |

5. **Save**.

## Step 3.2 Copy the URL

1. On the same tab, copy the **Function URL**.
   It looks like `https://k2j3h4g5l6m7n8o9.lambda-url.us-east-1.on.aws/`
2. Paste it somewhere safe (a group chat or notes file). You'll need it in the next step.

## Step 3.3 Test the URL with a "browser curl"

Newer Chrome/Edge/Edge DevTools can do this, but the easiest universal way is:

**Option A — DevTools console (no install):**

1. Open any website → press `F12` → **Console** tab.
2. Paste this one-liner, with your URL swapped in:

```js
fetch("https://YOUR-URL.lambda-url.us-east-1.on.aws/", {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ mode: "learn", messages: [{ role: "user", text: "Explain Amazon S3 simply" }] })
}).then(r => r.json()).then(console.log)
```

3. You should see `{reply: "..."}` printed.

**Option B — command line, if available:**

```bash
curl -X POST "https://YOUR-URL.lambda-url.us-east-1.on.aws/" \
  -H "Content-Type: application/json" \
  -d '{"mode":"quiz","messages":[{"role":"user","text":"Start the quiz"}]}'
```

If you get a reply here, the backend is fully working and any remaining problem
is in the HTML file.

---

# Part 4 — Connect the page

1. Open `index.html` in any text editor (Notepad, VS Code, or even the browser's
   *View Source* → copy to a new file).
2. Near the bottom, find:

```js
const API_URL = "PASTE_YOUR_FUNCTION_URL_HERE";
```

3. Replace it with your URL, keeping the quotes and semicolon:

```js
const API_URL = "https://k2j3h4g5l6m7n8o9.lambda-url.us-east-1.on.aws/";
```

4. Save the file.

> The page detects the placeholder. If you forget this step, the chat shows a
> clear message telling you to do it — it won't silently fail.

---

# Part 5 — Upload and go live

1. S3 → your bucket → **Upload** → **Add files** → choose `index.html`.
2. Expand **Permissions** on the upload page — *nothing to change*, just confirm
   the defaults are **not** setting a restrictive ACL.
3. Click **Upload**. Wait for *"Upload succeeded"*.
4. Go back to **Properties → Static website hosting** and open the
   **Bucket website endpoint**.
5. The page should load with the welcome message.
6. Click a chip, or type *"How do I join the SBG?"* → **Send**.

✅ **You're live.** Share the S3 website URL with the group.

> **Changed index.html later?** Upload it again (S3 → Upload → overwrite → Upload).
> Then hard-refresh the browser (`Ctrl+Shift+R` / `Cmd+Shift+R`) so it isn't
> using the cached copy.

---

# Part 6 — Prove the whole chain, then make it yours

## The 3-minute demo checklist

1. Welcome message appears on load, in **Ask SBG** mode ✅
2. A chip sends its question ✅
3. Typing dots appear, input greys out ✅
4. Answer arrives in a bot bubble ✅
5. A follow-up question remembers context ✅ ("tell me more about that")
6. Tap **Learn** → the chat resets, the chips change, the hint changes ✅
7. Ask *"Explain AWS Lambda simply"* → four labelled parts come back ✅
8. Tap **Quiz me** → *"Start the quiz"* → one question with A–D ✅
9. Answer *"B"* → marked and explained, then "say next" ✅
10. **New chat** clears everything but stays in the current mode ✅

> **Modes reset the conversation on purpose.** A quiz transcript makes no sense
> inside the tutor persona. A small grey line says
> *"Switched to Learn mode — new conversation started"* so nobody is confused.

## The group twist (pick one)

| Twist | Where to change it |
|---|---|
| Different topic | the `SBG_FACTS` block in `lambda_function.py` |
| A whole new persona | add a row to `PROMPTS` + a button + a `MODES` entry (all in the README) |
| Rebrand one existing mode | edit that mode's rules inside `PROMPTS` |
| Different tone | Add a rule: *"Answer in a friendly Nigerian campus voice"* |
| Different assistant name | `SYSTEM_PROMPT` + the `<h1>` and welcome message in `index.html` |
| Different brand colours | `:root` CSS variables at the top of `index.html` |
| Different starter questions | The four `.chip` buttons in `index.html` |
| Different model | `MODEL_ID` constant |

After editing `lambda_function.py` → **Deploy**.
After editing `index.html` → re-upload the file.

---

# Troubleshooting (website stage)

| Symptom | Cause | Fix |
|---|---|---|
| `403 Access Denied` XML page | Bucket policy missing or Block Public Access on | Redo Parts 1.2 and 1.4 |
| `404 NoSuchKey` | File not at bucket root, or wrong index document | Index document must be `index.html`; upload at root, not in a folder |
| S3 gives you an XML "ListBucket" page | Website hosting not enabled | Part 1.3 |
| Page loads, chat says "not connected to its Lambda function" | `API_URL` still the placeholder | Part 4 |
| Red CORS error in DevTools | Function URL CORS not configured, or methods not `POST` | Part 3.1 |
| `(Reason: CORS header 'Access-Control-Allow-Origin' missing)` | Same as above — it is **not** a Python bug | Function URL → Edit CORS |
| `Failed to fetch` with no status | Wrong URL, missing trailing `/`, or the function crashed before returning | Check the URL, then CloudWatch |
| 500 with the friendly error bubble | Real Bedrock error | **CloudWatch → Log groups → `/aws/lambda/sbg-buddy` → latest log stream** |
| Answer is truncated | `maxTokens` too low | Raise `maxTokens` in `inferenceConfig` |
| "Model identifier is invalid" | Region mismatch | Lambda and Bedrock must be in the same Region |
| Learn/Quiz answer like the Ask mode | Old `lambda_function.py` deployed | Re-paste the file → **Deploy** |
| Mode buttons do nothing | Old `index.html` cached | Re-upload `index.html`, then `Ctrl+Shift+R` |
| Mode switch loses the conversation | Expected behaviour (by design) | It starts a clean conversation per persona |

**Always check CloudWatch first.** Lambda → **Monitor** tab → **View CloudWatch logs** →
open the newest stream. The Python code logs the traceback, so the real reason is
always in there.

---

# Hardening notes (mention these, don't do them in the session)

The workshop build is deliberately open. Explain these as "what production looks like":

1. **Function URL `Auth type: NONE`** means anyone with the link costs you money.
   Production: use `AWS_IAM`, or front it with API Gateway + a usage plan / WAF.
2. **Public S3 bucket.** Production: serve through **CloudFront + OAC**, keep the
   bucket private, add **HTTPS** (S3 website endpoints are HTTP-only).
3. **CORS `*`.** Production: set *Allow origin* to your exact site domain.
4. **Bedrock permissions.** Production: replace `AmazonBedrockFullAccess` with this:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": ["bedrock:Converse", "bedrock:InvokeModel"],
      "Resource": [
        "arn:aws:bedrock:us-east-1::foundation-model/amazon.nova-lite-v1:0"
      ]
    }
  ]
}
```

5. **No rate limiting.** One group could spam the endpoint. Production: API Gateway
   throttling, or put a usage budget/alarm on the account.
6. **Prompt size.** Each request resends up to 10 messages — costs grow with chat
   length. That's why `MAX_HISTORY` and `MAX_MESSAGE_CHARS` exist.
7. **No logging of user content.** The code logs sizes and errors, not message text.

---

# One-page group task card (print & hand out)

```
┌───────────────────────────────────────────────┐
│  SBG BUDDY — GROUP BUILD                       │
├───────────────────────────────────────────────┤
│  1. Bucket: sbg-buddy-<group>-2026  [us-east-1]│
│  2. S3 website hosting ON → index.html         │
│  3. Public read bucket policy                  │
│  4. Lambda: sbg-buddy  Python 3.12             │
│  5. Paste lambda_function.py → Deploy          │
│  6. Timeout 30s · Role + AmazonBedrockFullAccess
│  7. Function URL: NONE + CORS (POST, *, content-type)
│  8. Test all 3 modes → 200 + reply + mode      │
│  9. Paste URL into API_URL in index.html       │
│ 10. Upload index.html → open website endpoint  │
├───────────────────────────────────────────────┤
│  CHECK: Ask SBG / Learn / Quiz me all work     │
│  TWIST: add a 4th mode or rewrite SBG_FACTS    │
│  Our twist: _________________________________  │
│  Our website URL: __________________________  │
└───────────────────────────────────────────────┘
```

**Mentor rule of thumb:** if it's dying at step 8, it's Region/model/role.
If it's dying at step 10, it's CORS or the API_URL.
