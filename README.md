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
2. Run `python -m pip install -r requirements.txt`. Put `GEMINI_API_KEY` in an untracked `.env` file next to `agents.py` (recommended) or export it in your environment. `agents.py` loads `.env` with `override=True`, so a stale or placeholder `GEMINI_API_KEY` left in the shell cannot silently replace the real key. The model defaults to `gemini-3.8-flash`; override it with `GEMINI_MODEL`. `AQ.`-prefixed Gemini authorization keys work with the standard Gemini API — do not enable Vertex/Express mode (`vertexai=True` requests `aiplatform.googleapis.com` and returns 403). Confirm the key with `curl "https://generativelanguage.googleapis.com/v1beta/models?key=YOUR_KEY"`: a JSON model list means the key is valid.
3. Run `python main.py`, then open [the web UI](http://127.0.0.1:8000/) or [the local API docs](http://127.0.0.1:8000/docs). The web UI is `index.html`, served by the backend; opening the file directly only renders the static page and cannot reach the API.
   On Windows, `run.ps1` / `run.bat` picks a Python interpreter that actually has the dependencies, warns if port 8000 is taken, starts the server and opens the browser (`NO_BROWSER=1` skips the browser, `PORT=8080` changes the port).
   Check `GET /api/health` first: it reports the model in use, whether a key was loaded and how many sessions are in memory. Quick Demo also needs a working key and available Gemini quota.

| Route | Input and output |
| --- | --- |
| `GET /api/health` | No input. Returns the model in use, whether an API key was loaded, its length and how many sessions are held in memory. Use it to confirm the backend started. |
| `POST /api/demo-preset` | No body. Returns a session ID, an opening question and preset company context. |
| `POST /api/init-session` | Multipart: `company_name`, `job_title`, `resume_file`, `jd_file`. File extraction is pending integration. |
| `POST /api/chat` | JSON: `session_id`, `user_message`. Returns the next interviewer response, coach feedback and round progress. Stop on `is_finished: true`; server-side rejection of extra turns is still pending. |

## When it does not work

| Symptom in the browser | Cause | Fix |
| --- | --- | --- |
| `HTTP 500 - ... Gemini credits are depleted (402 RESOURCE_EXHAUSTED)` | The key is valid, but the project's prepayment credits are used up | Top up or enable billing at <https://ai.studio/projects>, or create a key in another project and update `.env` |
| `Cannot reach the backend at ...` | The server is not running, or the page was opened as a file | Start it with `python main.py` (or `run.ps1`) and open `http://127.0.0.1:8000/` |
| `[Errno 10048] error while attempting to bind on address ('127.0.0.1', 8000)` in the terminal | Another process owns port 8000 | Close it, or start with `PORT=8080` and open `http://127.0.0.1:8080/` |
| `ModuleNotFoundError: No module named 'fastapi'` | The console is using a Python without the dependencies | Activate the `agent` conda env, or use `run.ps1`, which finds a working interpreter |
| Replies arrive but say "offline scripted content in use" | Gemini was unreachable on that call and the backend degraded | Fix the Gemini error quoted in the same message; set `OFFLINE_FALLBACK=0` in `.env` to make such calls fail loudly instead |
| The page is completely unstyled | `cdn.tailwindcss.com` or `cdnjs.cloudflare.com` is blocked | Allow those hosts, or serve local copies of Tailwind and Font Awesome |

The frontend now shows the backend's real error message instead of a bare `HTTP 500`, and every request logs a line to the *Background logs* tab. Offline fallback is on by default so a live demo can still finish when Gemini is unavailable; degraded turns are labelled in the chat and returned with `degraded: true` plus a `degraded_reason`, so nothing is silently faked.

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
