import os
import json
import asyncio
from pathlib import Path
from typing import Literal
from dotenv import load_dotenv
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from prompts.career_prompts import coach_request, interviewer_request, opening_request

# 强制从当前目录加载 .env，避免系统旧环境变量覆盖
BASE_DIR = Path(__file__).resolve().parent
load_dotenv(dotenv_path=BASE_DIR / ".env", override=True)

MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
GEMINI_MODEL = MODEL
GEMINI_API_KEY = (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or "").strip()
OFFLINE_FALLBACK = os.getenv("OFFLINE_FALLBACK", "1") != "0"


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


async def generate_opening(company: str, role: str, resume: str, jd: str, lang: str = "en") -> str:
    """生成严厉面试官的开场白（支持 en / zh 双语）"""
    try:
        client = get_client()
        sys_instruct, prompt = opening_request(company, role, resume, jd)
        if lang == "zh":
            sys_instruct += (
                "\n\nCRITICAL OVERRIDE: Conduct this entire interview in natural, professional Simplified Chinese (简体中文). "
                "Ignore any previous 'English-language' instruction and write your response strictly in Chinese."
            )
        response = await client.aio.models.generate_content(
            model=MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=sys_instruct,
                temperature=0.7,
            ),
        )
        return response.text.strip()
    except Exception as exc:
        if not OFFLINE_FALLBACK:
            raise
        return fallback_opening(company, role, friendly_api_error(exc))

async def run_dual_agents_step(session: dict, user_msg: str, lang: str = "en") -> dict:
    """并发运行【严厉面试官】与【求职教练】双 Agent（支持 en / zh 双语）"""
    current_round = session["round"]
    zh_override = (
        "\n\nCRITICAL OVERRIDE: Output all text fields strictly in natural, professional Simplified Chinese (简体中文). "
        "Keep JSON keys in English (score, pressure_level, critique, star_rewrite), and keep pressure_level strictly as 'Low', 'Medium', or 'High'."
        if lang == "zh" else ""
    )

    async def call_interviewer() -> str:
        client = get_client()
        sys_instruct, prompt = interviewer_request(session, user_msg)
        response = await client.aio.models.generate_content(
            model=MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=sys_instruct + zh_override,
                temperature=0.7,
            ),
        )
        return response.text.strip()

    async def call_coach() -> dict:
        client = get_client()
        sys_instruct, prompt = coach_request(session, user_msg)
        response = await client.aio.models.generate_content(
            model=MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=sys_instruct + zh_override,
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
        return fallback_step(session, user_msg, friendly_api_error(exc))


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