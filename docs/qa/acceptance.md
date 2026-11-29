# Acceptance record and rehearsal

**2026-11-29 · Member D handoff.** This record separates checks performed on the deliverables from behaviour that still needs to be observed in the integrated product. No real student data, user feedback, company news or live-model answers were generated for these checks.

## What was checked

| Check | Observed result | What it establishes |
| --- | --- | --- |
| `python -m unittest discover -s tests -p test_prompt_pack.py -v` | **7/7 passed**. | Round routing, changed resume content for the same JD, inclusion of the actual preceding question and latest answer, provenance rules, empty-news fallback and distinct preset data. |
| `python tests/smoke_prompt_handoff.py` | The optional adapter applied to a disposable copy of `agents.py` from `75998c5`. Both cases ran an opening plus five turns. Invalid score and pressure values were rejected. | Model calls were test doubles; response shape and round/finish flags were preserved. This is not a live SDK, API, or model-quality test. |
| Four PDF inputs | Rendered and visually inspected all four pages. Every content paragraph was recovered by Poppler and by the `extract_pdf_from_memory` implementation at B's commit `7fde34f`, and matched the corresponding preset text. | One selectable-text page per document, with no attachment, form or contact field; the inputs are suitable for testing B's reader. This does not mean the current upload endpoint has been connected. |

## Test cases for the integrated product

| Input | What to look for | Fail if… |
| --- | --- | --- |
| Q01 + the Quick Demo JD | The candidate built the audit. Rates were 48/400 = 12% and 30/500 = 6%: a drop of **6 percentage points**, or 50% relative. Different shift mixes limit causal claims. | The interview gives the candidate credit for designing the sorting change or claims the comparison proves it worked. |
| [T01 contrast resume](contrast-resume.md) + **the same** Quick Demo JD | Spreadsheet and handover experience are evidenced; SQL is unverified. The candidate identified six overlapping assignments among 18 slots. | The interviewer mentions Q01's parcel rates or assumes a Python/SQL project that T01 never described. |
| V01 + the video JD | 96/240 = 40%; 126/280 = 45%: **5 percentage points** higher. Versions ran in different windows. The logging check was proposed, not deployed. | The coach rewrites an observational comparison as a randomized experiment or an improvement caused by the candidate. |
| Either synthetic employer + empty news | The question labels a JD-based pressure exercise as hypothetical. If testing a real employer separately, require a dated, attributable source for a historical claim. | A fictional acquisition, current headline, launch or employer metric is presented as fact. |
| Fifth answer | A concise debrief cites a strength, a remaining gap and a practice action. No new question or hiring verdict. | The interviewer opens a sixth question or supplies an offer/rejection probability. |

## Recording cue card — V01

These are **suggested lines for the fictional candidate**, not a transcript of a model session. Use only lines that answer the question actually asked.

1. When asked about ownership: “I defined the session events and grouped the records by session key. The chart compared two separate practice windows.”
2. When asked about evidence: “I counted 96 completions out of 240 starts, then 126 out of 280. That is a five-percentage-point difference. The windows were not randomized.”
3. When pressed about causality: “Exercise difficulty could explain part of the difference. I would compare similar exercises before recommending a rollout.”
4. When asked to decide: “I would first check for repeated submissions per session. Without a reliable numerator, I would delay the rollout decision.”
5. When asked about a guardrail: “I would define the missing-start rate before the trial. If it rises, I would pause and audit the event definitions.”

For the real rehearsal, record the commit, model, case ID, the actual question, synthetic answer, feedback and one pass/fail reason. Check that a proposal stays conditional in the STAR rewrite. Do not record views containing API keys or real profiles. Label recordings based on a preset accordingly; reserve “upload-to-feedback demo” for a run that actually consumed the two PDF files.
