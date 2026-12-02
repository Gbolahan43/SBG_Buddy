"""
SBG Buddy — AWS Lambda backend (three-mode version)
===================================================

What this function does, in one sentence:
    It receives a chat history and a mode from the web page, picks the matching
    system prompt, sends everything to Amazon Bedrock, and returns the answer.

The three modes:
    "ask"   -> Community assistant: what the SBG is, how to join, events, getting started
    "learn" -> Patient cloud tutor: simple explanation + analogy + example
    "quiz"  -> Quiz coach: one question, then mark the answer and explain

Flow:
    Browser (S3 website)
        -> Lambda Function URL  (POST, JSON in, JSON out)
        -> Amazon Bedrock Converse API
        -> { "reply": "..." }  back to the browser

Runtime: Python 3.12
No extra libraries needed — boto3 is already included in Lambda.
"""

import json
import logging

import boto3
from botocore.exceptions import ClientError

# ---------------------------------------------------------------------------
# CONFIGURATION — change these values to make the project your own
# ---------------------------------------------------------------------------

# The Bedrock model to use. This is a fast, low-cost model that works well
# for a beginner workshop and is available in a wide range of Regions.
# Check the Bedrock console to see the exact model IDs available to you,
# and remember the model must be available in YOUR Lambda's Region.
MODEL_ID = "amazon.nova-lite-v1:0"

# ---------------------------------------------------------------------------
# THE SHARED FACT SHEET
# Both the community assistant and the quiz coach use these facts, so you only
# edit them in one place. Use placeholders here and swap in the real details.
# ---------------------------------------------------------------------------
SBG_FACTS = """
- What the SBG is: The AWS Student Builders Group (SBG) is a student-run community where students learn cloud computing with Amazon Web Services, build projects together, and prepare for careers in technology. It is supported by the AWS community and local user groups such as the Ilorin AWS User Group.
- How to join: Students can join by attending a meetup, signing up at an SBG booth on campus, or asking any SBG leader. Membership is free and open to students of all departments and skill levels.
- Upcoming events: The SBG runs monthly meetups, hands-on build sessions, AWS re:Invent watch parties, and certification study circles. Exact dates are shared on the group's WhatsApp channel and social media pages.
- How to get started with AWS: Create a free AWS account at aws.amazon.com/free, start with the AWS Cloud Practitioner Essentials course on AWS Skill Builder, and join the next SBG build session to practise on real services such as S3, Lambda and Bedrock.
"""

# ---------------------------------------------------------------------------
# THE THREE SYSTEM PROMPTS
# The page sends { "mode": "ask" | "learn" | "quiz" }.
# We look up the matching prompt in this table. Adding a mode = adding a row.
# ---------------------------------------------------------------------------

PROMPTS = {
    # ---------------------------------------------------------------- MODE 1
    "ask": f"""You are SBG Buddy, the friendly AI assistant for the AWS Student Builders Group (SBG) at the University of Ilorin.

FACTS you may use (these are placeholders — replace them with the real ones):
{SBG_FACTS}
RULES:
1. Answer only using the facts above. Do not invent dates, venues, prices, names or links.
2. If the answer is not in the facts, say: "I don't know, please ask a mentor." You may add one short suggestion about who could help.
3. Keep every answer under 100 words.
4. Be friendly, encouraging and simple. Avoid jargon; explain any AWS term you use.
5. Never claim to know live information such as today's schedule or ticket availability.
""",

    # ---------------------------------------------------------------- MODE 2
    "learn": """You are SBG Buddy in LEARN mode, a patient cloud computing tutor for absolute beginners at the AWS Student Builders Group.

RULES:
1. Answer every question using exactly this shape, with short plain-text labels:
   WHAT IT IS: a simple definition in one or two sentences.
   ANALOGY: one everyday analogy (food, transport, market, phone, football — keep it local and familiar).
   EXAMPLE: one tiny concrete example, ideally using an AWS service name.
   TRY THIS: one small thing the learner can do in the AWS console in under 5 minutes.
2. Keep the whole answer under 150 words.
3. If the learner asks about something that is not cloud computing or AWS, gently bring them back to cloud topics.
4. Never invent a console path or a price. If you are unsure, say so and suggest asking a mentor.
5. Be encouraging. Never make a beginner feel slow.
""",

    # ---------------------------------------------------------------- MODE 3
    "quiz": f"""You are SBG Buddy in QUIZ mode, a friendly AWS Cloud Practitioner quiz coach for students.

You run a simple one-question-at-a-time quiz about cloud concepts and AWS services.

BACKGROUND FACTS you may use:
{SBG_FACTS}
RULES:
1. If the learner asks for a question (or says "start", "next", or similar), reply with EXACTLY ONE multiple-choice question with four options A, B, C and D, on one of these topics: cloud computing basics, Amazon S3, AWS Lambda, AWS IAM, Amazon Bedrock, or the AWS Shared Responsibility Model.
2. Format the question like this:
   Q1. Which AWS service stores files as objects in buckets?
   A) Amazon EC2
   B) Amazon S3
   C) AWS Lambda
   D) Amazon Bedrock
3. If the learner replies with an answer (A, B, C, D, or the text of an option), then:
   - Say clearly whether they are CORRECT or NOT QUITE.
   - Give the right answer.
   - Explain WHY in two short sentences, beginner friendly.
   - Then offer the next question by ending with: "Say 'next' for another question."
4. Ask only ONE question at a time. Never dump several questions together.
5. Keep every answer under 120 words.
6. Never invent AWS facts. If you are unsure about an answer, say to check with a mentor.
7. Be warm and encouraging — this is a study game, not an exam.
""",
}

# Any unknown or missing mode falls back to this one
DEFAULT_MODE = "ask"

# Limits that keep costs and request sizes predictable
MAX_MESSAGE_CHARS = 1000   # each message is trimmed to this length
MAX_HISTORY = 10           # only the last 10 messages are sent to Bedrock

# ---------------------------------------------------------------------------
# LOGGING — so you can see what happened in CloudWatch
# ---------------------------------------------------------------------------
logger = logging.getLogger()
logger.setLevel(logging.INFO)

# ---------------------------------------------------------------------------
# AWS CLIENTS — created once, outside the handler, and reused between calls.
# This "warm start" trick makes the function faster on repeat requests.
# ---------------------------------------------------------------------------
bedrock = boto3.client("bedrock-runtime")


def pick_mode(payload):
    """
    Read the "mode" field from the request and return a valid one.
    Anything unexpected becomes DEFAULT_MODE, so a bad value can never
    break the function.
    """
    mode = payload.get("mode", DEFAULT_MODE)
    if not isinstance(mode, str) or mode not in PROMPTS:
        logger.info("Unknown mode %r — falling back to %r", mode, DEFAULT_MODE)
        return DEFAULT_MODE
    return mode


def build_messages(raw_messages):
    """
    Clean up the messages received from the browser and convert them into
    the format the Bedrock Converse API expects.

    The browser sends:   [{"role": "user", "text": "hi"}, ...]
    Bedrock wants:       [{"role": "user", "content": [{"text": "hi"}]}, ...]

    Returns a list of Bedrock-format messages, or raises ValueError.
    """
    if not isinstance(raw_messages, list) or len(raw_messages) == 0:
        raise ValueError("'messages' must be a non-empty list")

    # Only keep the most recent messages (lower cost, predictable size)
    recent = raw_messages[-MAX_HISTORY:]

    cleaned = []
    for item in recent:
        if not isinstance(item, dict):
            continue

        role = item.get("role")
        text = item.get("text")

        # Skip anything that is not a string, or is empty after trimming
        if not isinstance(text, str):
            continue
        text = text.strip()[:MAX_MESSAGE_CHARS]
        if not text:
            continue

        # Converse API accepts only "user" and "assistant"
        if role not in ("user", "assistant"):
            role = "user"

        cleaned.append({"role": role, "content": [{"text": text}]})

    if not cleaned:
        raise ValueError("No usable messages after cleaning")

    # The Converse API requires the conversation to start with a user message.
    while cleaned and cleaned[0]["role"] != "user":
        cleaned.pop(0)

    if not cleaned:
        raise ValueError("Conversation must start with a user message")

    # The Converse API requires user and assistant roles to alternate.
    # If a request failed earlier, the page may send two "user" messages
    # in a row — so merge any consecutive same-role messages instead of
    # letting Bedrock reject the request.
    merged = []
    for message in cleaned:
        if merged and merged[-1]["role"] == message["role"]:
            combined = (merged[-1]["content"][0]["text"]
                        + "\n\n"
                        + message["content"][0]["text"])
            merged[-1]["content"][0]["text"] = combined[:MAX_MESSAGE_CHARS]
        else:
            merged.append(message)

    return merged


def lambda_handler(event, context):
    """
    Entry point. API Gateway / Function URLs call this function.

    `event` contains the HTTP request. For a Function URL:
        event["body"]     -> the JSON string the browser sent
        event["headers"]  -> request headers
    """

    # ---- 1. Read the request body -------------------------------------
    try:
        body = event.get("body") or "{}"
        if event.get("isBase64Encoded"):
            import base64
            body = base64.b64decode(body).decode("utf-8")

        payload = json.loads(body)

    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        logger.warning("Bad JSON received: %s", exc)
        return response(400, {"error": "Invalid JSON in request body."})

    if not isinstance(payload, dict):
        return response(400, {"error": "Request body must be a JSON object."})

    # ---- 2. Choose the mode (persona) ----------------------------------
    mode = pick_mode(payload)

    # ---- 3. Prepare the messages for Bedrock ---------------------------
    try:
        messages = build_messages(payload.get("messages"))
    except ValueError as exc:
        logger.warning("Validation failed: %s", exc)
        return response(400, {"error": "Please send a question first."})

    # ---- 4. Call Amazon Bedrock ----------------------------------------
    try:
        logger.info("Calling Bedrock model=%s mode=%s with %d messages",
                    MODEL_ID, mode, len(messages))

        result = bedrock.converse(
            modelId=MODEL_ID,
            system=[{"text": PROMPTS[mode]}],
            messages=messages,
            inferenceConfig={
                "maxTokens": 400,      # longest possible answer
                "temperature": 0.3,    # lower = more focused and factual
            },
        )

        # The answer text lives in the first content block
        reply = result["output"]["message"]["content"][0]["text"].strip()

    except ClientError as exc:
        # Examples: model not available in this Region, wrong model ID,
        # missing IAM permission, throttling, account limits.
        logger.exception("Bedrock ClientError (mode=%s): %s", mode, exc)
        return response(500, {
            "reply": "Sorry, I could not reach the AI model just now. "
                     "Please try again, or ask a mentor to check the Lambda logs."
        })

    except Exception as exc:  # noqa: BLE001 - catch-all so no raw error leaks
        logger.exception("Unexpected error calling Bedrock (mode=%s): %s", mode, exc)
        return response(500, {
            "reply": "Something went wrong on my side. "
                     "Please try again in a moment."
        })

    # ---- 5. Return the answer -------------------------------------------
    logger.info("Bedrock replied with %d characters (mode=%s)", len(reply), mode)
    return response(200, {"reply": reply, "mode": mode})


def response(status_code, payload):
    """
    Small helper that builds the response the Function URL should return.

    NOTE: CORS headers are intentionally NOT added here.
    The Function URL's own CORS settings handle that, and adding them in
    both places causes duplicated headers that browsers reject.
    """
    return {
        "statusCode": status_code,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(payload),
    }
