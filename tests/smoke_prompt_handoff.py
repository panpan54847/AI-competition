"""Exercise the proposed agents.py adapter in a disposable copy, never against Gemini.

Run from the repo root: python tests/smoke_prompt_handoff.py
Needs git and Pydantic v2. Validates wiring, not SDK compatibility or interview quality.
"""
import asyncio
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import ModuleType, SimpleNamespace
from unittest.mock import patch

from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


async def exercise(module, recorder):
    fields = {"stage","stage_progress","interviewer_reply","coach_feedback","is_finished"}
    feedback_fields = {"score","pressure_level","critique","star_rewrite"}
    for slug in ("quick-demo","video-demo"):
        c = json.loads((ROOT/"examples"/slug/"preset.json").read_text(encoding="utf-8"))
        s = dict(company_name=c["company_name"], job_title=c["job_title"], resume=c["resume_text"],
                 jd=c["jd_text"], intel=c["intel"], round=1, history=[])
        reply = await module.generate_opening(s["company_name"],s["job_title"],s["resume"],s["jd"])
        kind, packet, _ = recorder[-1]
        assert kind=="opening" and packet["resume"]==s["resume"] and packet["jd"]==s["jd"]
        for n in range(1,6):
            s["round"] = n
            answer = f"Synthetic answer to turn {n}."
            s["history"].extend([{"role":"interviewer","content":reply},{"role":"user","content":answer}])
            mark = len(recorder)
            result = await module.run_dual_agents_step(s,answer)
            calls = {k:(p,sysmsg) for k,p,sysmsg in recorder[mark:]}
            assert set(calls)=={"interviewer","coach"} and set(result)==fields
            assert calls["coach"][0]["question_just_answered"]==reply
            assert calls["coach"][0]["latest_answer"]==answer
            assert calls["interviewer"][0]["transcript"][-1]["content"]==answer
            assert calls["interviewer"][0]["company_evidence"]==[]
            assert result["stage"]==f"ROUND_{n}" and result["stage_progress"]==20*n
            assert result["is_finished"]==(n==5) and set(result["coach_feedback"])==feedback_fields
            reply = result["interviewer_reply"]
        print(f"{slug}: opening + 5 turns; correct preceding question, stage and response contract.")
    for bad in ({"score":101},{"pressure_level":"Extreme"}):
        fields = {"score":50,"pressure_level":"Medium","critique":"Fixture","star_rewrite":"Fixture"}
        try:
            module.CoachFeedbackSchema.model_validate({**fields,**bad})
        except ValidationError:
            continue
        raise AssertionError(f"Invalid feedback accepted: {bad}")
    print("Out-of-range score and unsupported pressure label rejected.")


def main():
    recorder = []

    async def generate_content(**kwargs):
        p=json.loads(kwargs["contents"])
        kind="coach" if "latest_answer" in p else "interviewer" if "transcript" in p else "opening"
        config=kwargs["config"]
        recorder.append((kind,p,config.system_instruction))
        if kind=="coach":
            assert config.response_mime_type=="application/json"
            text=json.dumps(dict(score=63,pressure_level="Medium",critique="Fixture only.",star_rewrite="Fixture only."))
        else:
            text=f"Test double: {kind} for {p['role']} / {p.get('round',0)}."
        return SimpleNamespace(text=text)

    google,genai,dotenv=(ModuleType(name) for name in ("google","google.genai","dotenv"))
    genai.Client=lambda: SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(generate_content=generate_content)))
    genai.types=SimpleNamespace(GenerateContentConfig=SimpleNamespace)
    google.genai=genai
    dotenv.load_dotenv=lambda: None
    with tempfile.TemporaryDirectory() as tmp, patch.dict(sys.modules,{"google":google,"google.genai":genai,"dotenv":dotenv}):
        path=Path(tmp)/"agents.py"
        shutil.copyfile(ROOT/"agents.py",path)
        opt=ROOT/"docs/integration/agents-prompts.patch"
        # Works both before and after the exact adapter has been activated.
        if "from prompts.career_prompts import" not in path.read_text(encoding="utf-8"):
            subprocess.run(["git","apply","--check",str(opt)],cwd=tmp,check=True)
            subprocess.run(["git","apply",str(opt)],cwd=tmp,check=True)
        spec=importlib.util.spec_from_file_location("proposed_agents_adapter",path)
        mod=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        asyncio.run(exercise(mod,recorder))


if __name__=="__main__":
    main()
