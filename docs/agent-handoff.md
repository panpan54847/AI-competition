# Backend handoff: prompts and demo data

The English instructions are in [`prompts/career_prompts.py`](../prompts/career_prompts.py). The prompt pack does not make network calls. The handoff preserves A's existing public function signatures, Gemini model selection, concurrent interviewer/coach calls and response keys. It does not replace A's files automatically.

## Activate the prompts

From the repository root, on your backend integration branch containing this pack:

```bash
git apply --check docs/integration/agents-prompts.patch
git apply docs/integration/agents-prompts.patch
python -m unittest discover -s tests -p test_prompt_pack.py -v
```

The [optional patch](integration/agents-prompts.patch) updates only `agents.py`; it was prepared against main `75998c5`. If the context check fails on newer backend work, integrate the three calls below by hand instead of forcing the patch. Keep the `prompts/` directory. Each builder returns `(system_instruction, contents)`: the first goes into `GenerateContentConfig.system_instruction`, the second is the JSON data passed as `contents`.

| Existing call site | Use this builder | What the model gets |
| --- | --- | --- |
| `generate_opening(company, role, resume, jd)` | `opening_request(company, role, resume, jd)` | Resume, JD, employer and role; no claimed news. |
| Interviewer inside `run_dual_agents_step(session, user_msg)` | `interviewer_request(session, user_msg)` | Source resume/JD, conversation through the current answer and the right round instruction. At rounds 3–4, eligible company evidence only. |
| Coach inside the same step | `coach_request(session, user_msg)` | The preceding interviewer question, student’s latest answer, resume and JD. It does not see a future question or award credit for unsaid resume details. |

The opening is separate. Round numbers describe the **reply after each submitted answer**: answers 1–2 trigger metric probes, 3–4 trigger a pressure question, and 5 triggers a debrief with no new question. The coach returns the existing `score`, `pressure_level`, `critique`, and `star_rewrite` fields each turn. The adapter validates the score range and pressure enum. A score describes a practice answer only.

## Activate Quick Demo / prepare the recording

Use [Q01 preset](../examples/quick-demo/preset.json) for Quick Demo. Use [V01 preset](../examples/video-demo/preset.json) for the recording. Inside `init_demo_preset`, replace **all five** legacy preset values; keep the existing session creation and response fields. For Q01:

```python
import json
from pathlib import Path

path = Path(__file__).resolve().parent / "examples" / "quick-demo" / "preset.json"
case = json.loads(path.read_text(encoding="utf-8"))
company_name, job_title = case["company_name"], case["job_title"]
resume_text, jd_text = case["resume_text"], case["jd_text"]
intel = case["intel"]   # [] by design; do not keep the old company's snippets
```

For a recording before the upload route is integrated, use the video preset in a rehearsal build and label the footage **preset-based**. Once B's tools are connected, upload the video pair and verify a V01-specific fact before recording the upload path. A live Gemini call is still required for either preset.

## Company information and privacy

Use the list returned by B’s `fetch_company_intel` directly. An item without source metadata is dropped. A `source_snapshot` needs a source, URL, publication date and excerpt; attribute it as historical. A `retrieved_unverified` or `cached_unverified` item supplies only a headline, source, URL and optional publication date. Neither its recency nor an indexing date proves the underlying claim. If there is no suitable evidence, ask an explicitly hypothetical question using the JD. Never attach a real employer's news to a fictional employer.

The prompts tell the model to avoid private details; that is not an input filter. Keep all demo uploads and typed answers synthetic. Before opening a public endpoint, the backend team still needs a finished-session guard, expiry/deletion, safe failure handling and a verified provider/hosting data policy. Adding prompt text alone does not implement any of those controls.
