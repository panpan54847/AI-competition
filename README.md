# Career Simulator Agent

An English interview rehearsal for university students preparing for internships and graduate roles. A student practises explaining their own work against a job description (JD). An interviewer asks the next question; a separate coach reviews the answer the student just gave. The practice score is not an employer assessment or a prediction of getting hired.

In the [parcel analytics case](examples/quick-demo/resume.pdf), late scans fall from 48 of 400 parcels to 30 of 500. A useful follow-up is: *“The two shifts handled different volumes. What would you check before crediting the sorting change?”* This is an illustrative question about fictional records, not a recorded model response.

## How the interview works

The FastAPI backend opens a session and tracks its round and transcript. For each answer, it sends two separate requests to Google Gemini in parallel. The interviewer continues the conversation; the coach returns a structured score, pressure level, critique and STAR rewrite (Situation, Task, Action, Result).

| Step | Interviewer’s task in the [English prompt pack](prompts/career_prompts.py) |
| --- | --- |
| Opening | Connect a specific resume claim, or a gap in the available evidence, to a JD requirement. |
| Rounds 1–2 | Probe ownership, metric definitions and what the evidence actually shows. |
| Rounds 3–4 | Test a decision under pressure. Attribute dated company material, qualify unverified headlines, or state that the scenario is hypothetical. |
| Round 5 | Close with an evidenced strength, an unresolved requirement and a practice exercise. |

**Implementation status:** The backend contains opening, chat and preset routes. The current upload route accepts two PDFs but uses built-in text, and the current preset includes unsourced sample company context. Do not present those items as company news. PDF extraction and news retrieval are proposed separately in [PR #1](https://github.com/panpan54847/AI-competition/pull/1). The new prompts and fixtures below are ready for integration; adding these files alone does not change the running API. A standalone job-match report and final training plan are not implemented here.

## Try the backend locally

1. Create a virtual environment with `python -m venv venv`. Activate it with `.\venv\Scripts\Activate.ps1` in Windows PowerShell, or `source venv/bin/activate` on macOS/Linux.
2. Run `python -m pip install -r requirements.txt`. Set `GEMINI_API_KEY` in your local environment or an untracked `.env` file. The API needs access to the model configured in `agents.py`, including for Quick Demo.
3. Run `python main.py` (equivalent to `python -m uvicorn main:app --host 127.0.0.1 --port 8000`), then open [the web UI](http://127.0.0.1:8000/) or [the local API docs](http://127.0.0.1:8000/docs). The web UI is `index.html`, served by the backend; opening the file directly only renders the static page and cannot reach the API.

| Route | Input and output |
| --- | --- |
| `POST /api/demo-preset` | No body. Returns a session ID, an opening question and preset company context. |
| `POST /api/init-session` | Multipart: `company_name`, `job_title`, `resume_file`, `jd_file`. File extraction is pending integration. |
| `POST /api/chat` | JSON: `session_id`, `user_message`. Returns the next interviewer response, coach feedback and round progress. Stop on `is_finished: true`; server-side rejection of extra turns is still pending. |

## Demo materials

| Use | Resume | Fictional JD | Text for backend integration |
| --- | --- | --- | --- |
| Quick Demo · Logistics Analytics Intern | [Candidate Q01](examples/quick-demo/resume.pdf) | [Parcel Operations](examples/quick-demo/job-description.pdf) | [Preset JSON](examples/quick-demo/preset.json) |
| Recording · Product Insights Intern | [Candidate V01](examples/video-demo/resume.pdf) | [Learning Products](examples/video-demo/job-description.pdf) | [Preset JSON](examples/video-demo/preset.json) |

Both employers, candidates and vacancies are fictional. Both presets intentionally have empty company news. See the [backend handoff](docs/agent-handoff.md) to activate them and the [acceptance notes](docs/qa/acceptance.md) for a rehearsal and test evidence.

## Privacy: zero private-data retention is a design goal

Use synthetic material only, including typed answers. Do not enter real resumes, contact details, student IDs, employer records or confidential examples. The project does not intentionally write applicant sessions to a database or a transcript file. It **does** keep session content and answers in process memory; finishing an interview does not currently delete it or trigger expiry. Prompt content is sent to Google Gemini. File-upload middleware may use temporary storage.

This is not a guarantee of zero retention by the end-to-end service, its hosting platform or the model provider. Before real-user use, the team must implement session expiry and deletion, control and minimise inputs before model calls, and verify upload, logging and provider retention settings. The public PDFs in this repository are intentionally retained synthetic fixtures.

**Tools:** The current backend uses Python, FastAPI, Pydantic, Uvicorn and the Google Gen AI SDK. PyMuPDF and GDELT/Google News RSS belong to the proposed tools integration. ReportLab generated the demo PDFs. OpenAI ChatGPT/Codex assisted with the English prompts, documentation, synthetic material and offline checks. No live-model performance or hiring accuracy is claimed.
