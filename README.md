# Career Simulator Agent

[Open the live demo on Render](https://career-simulator-agent.onrender.com/) · [Recording case files](examples/video-demo/)

Career Simulator Agent helps university students practise for internships and graduate roles. An interviewer follows up on evidence in a candidate’s resume and the job description (JD). A second agent coaches the answer the candidate just gave. Scores describe practice answers. Use fictional materials and fictional answers throughout the demo.

## Try an interview

- **Custom Materials.** For the recording case, enter **Demo Employer V** and **Product Insights Intern**. Select the [V01 resume](examples/video-demo/resume.pdf) and [job description](examples/video-demo/job-description.pdf), then choose **Start Interview**. One detail worth probing is what evidence would explain the 40% and 45% completion rates observed in different practice windows.
- **Quick Demo.** In the left sidebar, choose **Quick Demo Arena**, then **Load Case & Start Interview**. This button opens a built-in Shopee supply-chain practice case. Its sample company context is illustrative. The separate Q01 files below are a fictional logistics case for the upload flow.
- The Render service may take a moment to wake after inactivity. Select English for the competition demo. The interface also offers Chinese.

## How the interview works

FastAPI reads the two uploaded PDFs with PyMuPDF and looks up public company context. After each answer, the backend is designed to send two requests to Gemini in parallel. The interviewer prepares the next turn. The coach returns a score, pressure level, critique and STAR rewrite (Situation, Task, Action, Result).

| Step | Interviewer’s task in the [English prompt pack](prompts/career_prompts.py) |
| --- | --- |
| Opening | Connect a specific resume claim, or a gap in the available evidence, to a JD requirement. |
| Rounds 1–2 | Probe ownership, metric definitions and what the evidence actually shows. |
| Rounds 3–4 | Test a decision under pressure. Attribute dated company material, qualify unverified headlines, or state that the scenario is hypothetical. |
| Round 5 | Close with an evidenced strength, an unresolved requirement and a practice exercise. |

The news tool checks its cache, tries GDELT and Google News RSS, then looks for a curated snapshot if retrieval yields no usable headlines. In rounds 3–4, the prompt attributes a dated `source_snapshot` to its source. It treats `retrieved_unverified` and `cached_unverified` headlines as conditional leads. With no eligible evidence, it asks an explicitly hypothetical question based on the JD. [Company intelligence tool](tools.py) · [Interviewer and coach prompts](prompts/career_prompts.py)

## Integration and verification

PDF extraction, company lookup, the English prompts and the two-agent response path are wired into the application. The following observations apply to source revision [`3b947db`](https://github.com/panpan54847/AI-competition/commit/3b947db347ff184d9c6872aaf83d81d182bc156e). A five-turn, live-model run on the deployed revision still needs confirmation.

| Area | Status at this revision |
| --- | --- |
| Chat | The chat handler reads a language field missing from its request model. This interrupts the first answer. The route’s error handler also passes a round number to a fallback function that expects a session. |
| Health check | The endpoint imports configuration names missing from `agents.py`. [PR #4](https://github.com/panpan54847/AI-competition/pull/4) proposes a fix. |
| Test evidence | [PR #5](https://github.com/panpan54847/AI-competition/pull/5) reports 30 tool tests and seven prompt tests passing on its QA branch. The [acceptance notes](docs/qa/acceptance.md) cover the fictional inputs and give criteria for a browser rehearsal. |

## Demo materials

| Upload case | Resume | Fictional JD | Case data |
| --- | --- | --- | --- |
| Q01 · Logistics Analytics Intern | [Candidate Q01](examples/quick-demo/resume.pdf) | [Parcel Operations](examples/quick-demo/job-description.pdf) | [Q01 JSON](examples/quick-demo/preset.json) |
| V01 · Product Insights Intern | [Candidate V01](examples/video-demo/resume.pdf) | [Learning Products](examples/video-demo/job-description.pdf) | [V01 JSON](examples/video-demo/preset.json) |

Both file sets contain fictional employers, candidates and vacancies. Their JSON fixtures leave company news empty. The upload route performs its own lookup using the employer entered in the form.

## Privacy and data handling

Use synthetic resumes, JDs and answers. Keep personal, non-public and confidential information (PNC) out of uploads, typed responses and recordings. The application sends relevant prompt content to Google Gemini. The backend holds the transcript and extracted text in process memory, including after round five. Upload middleware may use temporary storage.

Choosing **Save to History** stores a copy of the transcript and coach feedback in that browser’s local storage. The history view has a separate control for deleting saved interviews. **Clear Logs** clears the on-screen log. End-to-end zero retention remains a design goal. Hosting and model-provider retention require separate verification.

## Run locally

1. Create a virtual environment with `python -m venv venv`. Activate it with `.\venv\Scripts\Activate.ps1` in Windows PowerShell or `source venv/bin/activate` on macOS/Linux.
2. Run `python -m pip install -r requirements.txt`. Set `GEMINI_API_KEY` in an untracked `.env` file next to `agents.py` or export it in the environment. A value in that file takes precedence. Set `GEMINI_MODEL` to select a model available to your project.
3. Run `python -m uvicorn main:app --host 127.0.0.1 --port 8000`. Open the [web interface](http://127.0.0.1:8000/) or [interactive API docs](http://127.0.0.1:8000/docs).

| Route | Purpose |
| --- | --- |
| `GET /api/health` | Configuration and in-memory session diagnostics. See the revision note above. |
| `POST /api/demo-preset` | Open the built-in Quick Demo session. |
| `POST /api/init-session` | Upload `resume_file` and `jd_file` with `company_name`, `job_title` and optional `lang`. Use text-based PDFs, up to 10 MiB and 50 pages per file. |
| `POST /api/chat` | Submit `session_id` and `user_message`. The intended response contains the interviewer reply, coach feedback, round progress and a completion flag. See the chat revision note above. |

### Troubleshooting

| Symptom | What to check |
| --- | --- |
| Browser cannot reach the backend | Start Uvicorn and open its HTTP address. Opening `index.html` directly only renders the page. |
| Port 8000 is occupied | Use another port, for example `--port 8080`, and open the matching address. |
| A dependency cannot be imported | Activate the project environment and install `requirements.txt` using the same Python interpreter. |
| Gemini returns a quota or billing error | Check the selected model, available quota and billing in the project that owns the key. |
| A response says “offline scripted content” | The fallback supplied scripted content. Use live-model turns for a recording that demonstrates personalised feedback. |
| The page appears unstyled | Check access to the Tailwind and Font Awesome CDN hosts. |

The project uses Python, FastAPI, Pydantic, Uvicorn, PyMuPDF and the Google Gen AI SDK. ReportLab generated the demo PDFs. OpenAI ChatGPT/Codex assisted with English prompts, documentation, synthetic materials and offline checks.
