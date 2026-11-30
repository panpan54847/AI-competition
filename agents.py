import os
import json
import asyncio
from pathlib import Path
from typing import Literal
from dotenv import load_dotenv
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

# 强制从当前目录加载 .env，避免系统旧环境变量覆盖
BASE_DIR = Path(__file__).resolve().parent
load_dotenv(dotenv_path=BASE_DIR / ".env", override=True)

MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
OFFLINE_FALLBACK = os.getenv("OFFLINE_FALLBACK", "1") != "0"

# 尝试导入成员 D 精修的英文 Prompt 包
try:
    from prompts.career_prompts import coach_request, interviewer_request, opening_request
    HAS_CUSTOM_PROMPTS = True
except ImportError:
    HAS_CUSTOM_PROMPTS = False


def get_client() -> genai.Client:
    """初始化标准 Gemini API 客户端（不启用 Vertex AI 模式）"""
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is missing in .env file.")
    return genai.Client(api_key=api_key)


class CoachFeedbackSchema(BaseModel):
    score: int = Field(ge=0, le=100, description="Practice score for the answer just given (0-100).")
    pressure_level: Literal["Low", "Medium", "High"] = Field(description="Demand level of the question just answered.")
    critique: str = Field(description="An English, evidence-based critique and one concrete improvement.")
    star_rewrite: str = Field(description="A grounded STAR rewrite in English using only facts from the resume and answer.")


def _format_intel_context(intel: list[dict]) -> str:
    """将 tools.py 返回的新闻/财报快照格式化为带来源属性的安全文本"""
    if not intel:
        return "No verified company news provided. Use a clearly labeled hypothetical business scenario relevant to the role."
    lines = []
    for idx, item in enumerate(intel[:3], 1):
        status = item.get("status", "unknown")
        pub = item.get("published_at") or item.get("snapshot_as_of") or "undated"
        source = item.get("source") or item.get("provider") or "public source"
        title = item.get("title", "")
        snippet = item.get("snippet", "")
        lines.append(f"[{idx}] ({status} | {source} | {pub}) {title}: {snippet}")
    return "\n".join(lines)


async def generate_opening(company: str, role: str, resume: str, jd: str) -> str:
    """生成严厉面试官的全英文开场白"""
    try:
        client = get_client()
        if HAS_CUSTOM_PROMPTS:
            sys_instruct, prompt = opening_request(
                company_name=company,
                job_title=role,
                resume_text=resume,
                jd_text=jd,
            )
            config = types.GenerateContentConfig(system_instruction=sys_instruct, temperature=0.7)
        else:
            prompt = (
                f"You are a strict hiring manager at {company} interviewing for {role}.\n"
                f"Candidate Resume: {resume}\nJob Description: {jd}\n"
                "Ask one sharp, evidence-focused opening question in English connecting a resume claim or gap to a JD requirement. Under 65 words, no pleasantries."
            )
            config = types.GenerateContentConfig(temperature=0.7)

        response = await client.aio.models.generate_content(
            model=MODEL,
            contents=prompt,
            config=config,
        )
        return response.text.strip()
    except Exception as exc:
        if not OFFLINE_FALLBACK:
            raise
        return (
            f"[Offline fallback active: {exc}] Let's start directly with your background for the {role} role at {company}. "
            "Walk me through one specific project on your resume—what exact baseline metric did you improve, and how did you verify the result?"
        )


async def run_dual_agents_step(session: dict, user_msg: str) -> dict:
    """并发运行【严厉面试官】与【求职教练】双 Agent"""
    current_round = session["round"]
    intel_context = _format_intel_context(session.get("intel", []))

    if current_round <= 2:
        stage_directive = (
            "STAGE 1 (Rounds 1-2 - Resume Deep-Dive): Probe ownership, exact metric definitions, "
            "and what the candidate's evidence actually proves. Ask sharp 'how' and 'why' follow-ups."
        )
    elif current_round <= 4:
        stage_directive = (
            "STAGE 2 (Rounds 3-4 - Pressure Test): Test a decision under pressure using the company context below. "
            "Attribute dated company snapshots accurately, qualify unverified headlines, or state clearly if a scenario is hypothetical:\n"
            f"{intel_context}"
        )
    else:
        stage_directive = (
            "STAGE 3 (Round 5 - Final Closing): Close the interview in English with one evidenced strength, "
            "one unresolved JD requirement, and one concrete practice exercise."
        )

    async def call_interviewer() -> str:
        client = get_client()
        history_text = "\n".join([f"{m['role'].upper()}: {m['content']}" for m in session["history"]])
        if HAS_CUSTOM_PROMPTS:
            sys_instruct, prompt = interviewer_request(
                company_name=session["company_name"],
                job_title=session["job_title"],
                resume_text=session["resume"],
                jd_text=session["jd"],
                intel_list=session.get("intel", []),
                round_num=current_round,
                history=session["history"],
            )
        else:
            sys_instruct = (
                f"You are a realistic, strict interviewer at {session['company_name']} for {session['job_title']}. "
                f"{stage_directive} Keep your response under 85 words and strictly in English."
            )
            prompt = f"Transcript so far:\n{history_text}\n\nProvide your next interviewer response in English:"

        response = await client.aio.models.generate_content(
            model=MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=sys_instruct,
                temperature=0.7,
            ),
        )
        return response.text.strip()

    async def call_coach() -> dict:
        client = get_client()
        if HAS_CUSTOM_PROMPTS:
            sys_instruct, prompt = coach_request(
                company_name=session["company_name"],
                job_title=session["job_title"],
                resume_text=session["resume"],
                jd_text=session["jd"],
                user_message=user_msg,
                round_num=current_round,
            )
        else:
            sys_instruct = (
                "You are an objective career coach evaluating a student's practice interview answer. "
                "Ground your STAR rewrite strictly in facts from the resume and the student's answer—never invent fake metrics. "
                "CRITICAL: Output all text strictly in English."
            )
            prompt = (
                f"Role: {session['job_title']} at {session['company_name']}\n"
                f"JD: {session['jd']}\nResume: {session['resume']}\n"
                f"Candidate Answer: {user_msg}"
            )

        response = await client.aio.models.generate_content(
            model=MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=sys_instruct,
                response_mime_type="application/json",
                response_schema=CoachFeedbackSchema,
                temperature=0.3,
            ),
        )
        return json.loads(response.text)

    try:
        interviewer_reply, coach_feedback = await asyncio.gather(
            call_interviewer(),
            call_coach(),
        )
        return {
            "stage": f"ROUND_{current_round}",
            "stage_progress": min(current_round * 20, 100),
            "interviewer_reply": interviewer_reply,
            "coach_feedback": coach_feedback,
            "is_finished": current_round >= 5,
            "degraded": False,
        }
    except Exception as exc:
        if not OFFLINE_FALLBACK:
            raise
        return {
            "stage": f"ROUND_{current_round}",
            "stage_progress": min(current_round * 20, 100),
            "interviewer_reply": f"[Offline scripted content in use] Understood. Moving forward—what trade-offs did you balance in that decision, and how would you handle tighter constraints at {session['company_name']}?",
            "coach_feedback": {
                "score": 65,
                "pressure_level": "Medium",
                "critique": "State the baseline condition before your action and quantify the exact outcome.",
                "star_rewrite": f"Situation: Faced an operational bottleneck. Task: Improve efficiency for {session['job_title']}. Action: Applied structured analysis based on my documented experience. Result: Delivered measurable workflow improvements.",
            },
            "is_finished": current_round >= 5,
            "degraded": True,
            "degraded_reason": str(exc),
        }
 # --- 兼容前端合并版 main.py 的导出函数 ---
def fallback_opening(company: str, role: str, reason: str = "") -> str:
    prefix = f"[Offline fallback active: {reason}] " if reason else ""
    return (
        f"{prefix}Let's start directly with your background for the {role} role at {company}. "
        "Walk me through one specific project on your resume—what exact baseline metric did you improve, and how did you verify the result?"
    )

def fallback_step(session: dict, user_msg: str = "", reason: str = "") -> dict:
    current_round = session.get("round", 1)
    company = session.get("company_name", "the company")
    role = session.get("job_title", "this role")
    return {
        "stage": f"ROUND_{current_round}",
        "stage_progress": min(current_round * 20, 100),
        "interviewer_reply": f"[Offline scripted content in use] Understood. Moving forward—what trade-offs did you balance in that decision, and how would you handle tighter constraints at {company}?",
        "coach_feedback": {
            "score": 65,
            "pressure_level": "Medium",
            "critique": "State the baseline condition before your action and quantify the exact outcome.",
            "star_rewrite": f"Situation: Faced an operational bottleneck. Task: Improve efficiency for {role}. Action: Applied structured analysis based on my documented experience. Result: Delivered measurable workflow improvements.",
        },
        "is_finished": current_round >= 5,
        "degraded": True,
        "degraded_reason": reason,
    }

def friendly_api_error(exc: Exception) -> str:
    return str(exc) 