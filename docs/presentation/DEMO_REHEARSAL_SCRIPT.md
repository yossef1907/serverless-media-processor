# Demo rehearsal script — Serverless Media Processor (10 minutes)

Draft prepared 2026-12-09; updated 2026-12-09 ~13:15 EET after the
load test and alarm test both passed. Built from the 13-slide deck
`docs/presentation/Architecture_Presentation.pptx` (verified: 13 slides).
Total: exactly 10:00. Practice with a timer — if any block runs long,
cut words, never skip the live demo.

## Who says what

Roles as agreed on the evaluation form (2026-12-09): Yossef —
Backend & Cloud Deployment; Omar — Frontend Development; Ziad —
Testing & Monitoring; Rahma — Media Processing & Conversions.
Yossef takes the intro and the live demo (he knows the system best);
the other three take one block each, matched to their role.

| Block | Slides | Speaker |
|---|---|---|
| Intro + idea | 1–2 | Yossef |
| Architecture | 3–6 | Omar |
| Live demo | 7 (+ live site) | Yossef |
| What it can process + security | 7–8 | Rahma |
| Scale, monitoring, limits, close | 9–10, 13 | Ziad |
| Q&A appendix | 11–12 | Anyone — only if asked |

## Minute by minute

### 0:00–0:45 — Intro (Yossef, slide 1)
Say: "We built the Serverless Media Processor — a website where you
upload a photo or a video and the cloud processes it for you, with no
server to manage. We are Yossef, Omar, Ziad and Rahma, from the
Egyptian Chinese University, and our instructor is Cherry Aly."
Show the live URL on screen: https://drj4egdbpz7ev.cloudfront.net

### 0:45–1:45 — The idea in 30 seconds (Yossef, slide 2)
Say: "The problem: processing media needs power, and a normal server
sits idle most of the time and costs money. Our idea: use serverless —
AWS only runs code when an upload arrives, and scales it up when many
people upload at once."

### 1:45–3:15 — Architecture (Omar, slides 3–4)
Say: "The user opens a React website hosted on CloudFront. They log in
with Cognito, upload a file, and the file goes to S3. Nothing on this
page is a fake demo — it is the real deployed app."
Point at the diagram: CloudFront → Cognito → API Gateway → S3.

### 3:15–4:45 — Backend and data flow (Omar, slides 5–6)
Say: "Three Lambda functions do the work: the API takes the upload,
the processor resizes and converts it, and a queue (SQS) sits between
them so uploads never get lost if many arrive at once. One upload goes:
website → S3 → queue → processor → processed file → Media Library."

### 4:45–6:45 — LIVE DEMO (Yossef, live site — the heart of the demo)
Before the demo, log in with the already-confirmed account
jonasef424@gmail.com. Do NOT register a new account live — the
verification email can be slow or fail in front of everyone.
Say: "Now I will upload a photo live." Upload one small image, watch
the job go to COMPLETED, open it in the Media Library and download it.
Fallback: if the upload stalls on stage, do not wait — open a job that
already completed and show that instead.

### 6:45–7:45 — What it can process + security (Rahma, slides 7–8)
Say: "It handles images, video, audio, documents, archives and more —
317 conversions in total, 205 of them work inside Lambda. Security is
built in: only logged-in users can upload, every file is private to its
owner, and the upload links expire."

### 7:45–8:45 — Scale, monitoring and limits (Ziad, slides 9–10)
Say: "The queue decouples upload from processing, CloudWatch watches
the queue and sends an email if it backs up, and deployment is defined
as code with SAM — but deployment itself is manual from CloudShell."
Say: "We proved both: on 9 December the load test ran 20 uploads with
5 users — 375 requests, zero failures, all 20 jobs completed — and the
queue-backlog alarm fired at 12:52 when a message waited 351 seconds,
over the 300-second limit, and the email path was confirmed working."
Say, honestly: "One honest limit: videos are capped at 60 seconds.
Our Elvator video is 106 seconds, so it fails unless we trim it or
raise the limit. That is a design limit, not a broken pipeline."

### 8:45–9:30 — Ready for questions (Ziad, slides 11–12 — do NOT present)
Do not read the appendix. Keep it open in case the instructor asks:
why serverless, why manual deployment, why Elvator failed, why some
conversions need an engine, security and cost. Each answer is on the
slide with speaker notes in plain words.

### 9:30–10:00 — Close (Ziad, slide 13)
Say: "Thank you — any questions?" Leave the live URL on screen.

## What you CAN now say on stage (proved 2026-12-09)

- **Load test passed:** 20 uploads, 5 users, 5 minutes — 375 requests,
  0 failed, 20/20 jobs COMPLETED (average 219 ms, median 190 ms,
  slowest 588 ms). First run failed only because Pillow was missing on
  the test machine; the re-run after `pip install pillow` passed clean.
- **Alarm test passed:** queue-backlog alarm fired 12:52 EET when the
  oldest queued message waited 351 s (limit 300 s); the SNS
  subscription is confirmed and a direct test email arrived, proving
  the notification path. (The original ALARM email itself was not seen
  — most likely delayed or in spam — so say "the alarm fired and the
  email path was proven", not "the alarm email arrived".)
- The forgotten-password block is gone: the Cognito client now allows
  USER_PASSWORD_AUTH (commit f236b61, 2026-12-09).

## Do NOT say on stage

- Do not say "deployment is automatic" — it is manual; the honest
  line is "infrastructure defined as code with SAM, deployment manual".
- Do not register a new account live.
- Do not re-upload Elvator untrimmed and expect it to pass (106 s vs
  the 60 s cap).
- Do not claim the CloudWatch screenshots exist yet — the queue /
  Lambda graphs for the load-test window (12:32–12:38 EET) still need
  capturing; they are the last visual proof missing.

## Rehearsal checklist

- [x] Names filled in above (roles from the evaluation form); each person practises only their block.
- [ ] Timer on: full run in 10:00, twice.
- [ ] Logged in as jonasef424@gmail.com before starting; test image ready.
- [ ] Fallback ready: one already-completed job open in the Media Library.
- [ ] Demo date on the form reads 12/08/2026 — in the past either way it is read (12 Aug day-first, or 8 Dec month-first, i.e. yesterday), so it is almost certainly a typo: confirm the correct date with the team before rehearsing: ________
- [ ] Team number is 5 (on the evaluation form); signatures still blank on the form.
