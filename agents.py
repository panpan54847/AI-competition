import os
import json
import asyncio
from pathlib import Path
from dotenv import load_dotenv
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

# 始终以本文件同目录的 .env 为准（override=True），并显式读取 Key。
# 原因：load_dotenv() 默认「不覆盖」已存在的环境变量。若当前 shell / IDE 里残留了
# GEMINI_API_KEY=dummy-... 之类的占位 Key，真正的 Key 会被静默忽略，
# 导致 Gemini 返回 400 INVALID_ARGUMENT: API key not valid。
BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env", override=True)

GEMINI_API_KEY = (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or "").strip()
_PLACEHOLDERS = ("dummy", "your-", "your_", "sk-", "xxx", "test-key", "changeme")
if not GEMINI_API_KEY or GEMINI_API_KEY.lower().startswith(_PLACEHOLDERS):
    raise RuntimeError(
        "未在 AI-competition/.env 中检测到有效的 GEMINI_API_KEY。\n"
        "请到 https://aistudio.google.com/apikey 创建 Key 后写入 .env，例如：\n"
        "GEMINI_API_KEY='AQ.xxxxxxxx'\n"
        "用于自检：curl \"https://generativelanguage.googleapis.com/v1beta/models?key=你的KEY\""
    )

# AQ. 前缀的 Gemini 授权 Key 走的是标准 Gemini API（generativelanguage.googleapis.com）。
# 切勿启用 Vertex/Express 模式：vertexai=True 会请求 aiplatform.googleapis.com，
# 对这类 Key 会返回 403 PERMISSION_DENIED（API 未启用 / 调用被拦）。
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash").strip() or "gemini-3.8-flash"

client = genai.Client(api_key=GEMINI_API_KEY, vertexai=False)


class GeminiCallError(RuntimeError):
    """Gemini 调用失败的可读异常：message 直接面向前端展示。"""


def friendly_api_error(exc: Exception) -> str:
    """把 Gemini SDK 的原始异常翻译成一句人能看懂、能照着修的提示。
    刻意使用纯 ASCII 英文：避免 Windows GBK 控制台 print() 时抛 UnicodeEncodeError，
    也与前端全英文 UI 保持一致。"""
    if isinstance(exc, GeminiCallError):
        return str(exc)

    text = str(exc)
    low = text.lower()

    if "prepayment credits are depleted" in low or "payment_required" in low:
        return (
            "Gemini credits are depleted (402 RESOURCE_EXHAUSTED / prepayment credits are depleted). "
            "Top up or enable billing at https://ai.studio/projects, or create a new API key in another "
            "AI Studio project and put it in AI-competition/.env, then restart the server."
        )
    if "resource_exhausted" in low or "429" in text:
        return (
            "Gemini rate limit or free quota exhausted (429 RESOURCE_EXHAUSTED). "
            "Retry later, or check quota and billing at https://ai.studio/projects."
        )
    if "api key not valid" in low or "api_key_invalid" in low:
        return "Invalid Gemini API key (400 INVALID_ARGUMENT). Check GEMINI_API_KEY in AI-competition/.env."
    if "not_found" in low:
        return "Model not available (404 NOT_FOUND). Check GEMINI_MODEL in .env (currently '%s')." % GEMINI_MODEL
    if "permission_denied" in low or "403" in text:
        return (
            "Gemini denied the request (403 PERMISSION_DENIED). Make sure the key belongs to a project "
            "with the Gemini API enabled."
        )
    if "deadline" in low or "timeout" in low or "unavailable" in low:
        return "Timed out or Gemini service unavailable. Check your network / proxy and retry."
    return "Gemini call failed: %s" % text[:300]


# ---------------------------------------------------------------------------
# 离线兜底脚本：Gemini 不可用（额度耗尽 / 断网 / 超时）时仍能把整场面试走完，
# 供前端联调和比赛现场演示。返回内容带 degraded=True，前端会明确提示"AI 降级"。
# ---------------------------------------------------------------------------
def fallback_opening(company: str, role: str) -> str:
    return (
        f"Let's get straight to it. I am hiring for the {role} role at {company} and I do not do warm-up questions. "
        "Pick one project from your resume and tell me the exact metric you moved, by how much, "
        "and what you personally did to move it."
    )


_FALLBACK_QUESTIONS = [
    "You said you 'improved efficiency' - give me the baseline number and the number after your change.",
    "Who disagreed with your approach, and how did you get them on board without escalating?",
    "If the same problem came back next quarter with half the budget, what would you cut first, and why?",
    "What would you personally do differently if you had to redo that project next month?",
    "Last question: why should I pick you over a candidate with two more years of experience?",
]

FALLBACK_STAR = (
    "Situation: Outbound parcel sorting was the bottleneck in a 3PL warehouse during peak season. "
    "Task: I was asked to cut processing time without adding headcount. "
    "Action: I re-sequenced batching by destination zone and standardised the handover checklist. "
    "Result: Sorting time dropped 18% and mis-sorts fell 30% within six weeks."
)


def fallback_step(round_no: int) -> dict:
    """生成一轮离线面试官追问 + 教练反馈（结构与真实 Agent 完全一致）。"""
    idx = max(0, min(round_no - 1, len(_FALLBACK_QUESTIONS) - 1))
    return {
        "stage": f"ROUND_{round_no}",
        "stage_progress": min(round_no * 20, 100),
        "interviewer_reply": _FALLBACK_QUESTIONS[idx],
        "coach_feedback": {
            "score": 65,
            "pressure_level": "Medium",
            "critique": "Offline mode: the answer needs one concrete metric and a clearer statement of your personal contribution.",
            "star_rewrite": FALLBACK_STAR,
        },
        "is_finished": round_no >= 5,
        "degraded": True,
    }


# 强制规范【求职教练 Agent】的输出 JSON 结构（全英文约束，符合大赛语言要求）
class CoachFeedbackSchema(BaseModel):
    score: int = Field(description="Score for the candidate's latest answer, an integer between 0 and 100.")
    pressure_level: str = Field(description="Current interview pressure level: strictly one of 'Low', 'Medium', or 'High'.")
    critique: str = Field(description="A sharp, one-sentence critique in English pointing out logical gaps or missing metrics.")
    star_rewrite: str = Field(description="A high-scoring sample rewrite of the candidate's answer in English using the STAR method.")

async def generate_opening(company: str, role: str, resume: str, jd: str) -> str:
    """生成严厉面试官的第一句全英文开场白"""
    prompt = f"""
    You are a strict, no-nonsense hiring manager at {company} interviewing a candidate for {role}.
    Candidate Resume Summary: {resume}
    Job Description: {jd}
    
    Start the interview directly in English with a sharp, challenging opening question based on a specific gap between their resume and the JD. Keep it under 65 words. No pleasantries.
    """
    try:
        response = await client.aio.models.generate_content(
            model=GEMINI_MODEL,
            contents=prompt,
        )
        return response.text
    except Exception as exc:  # 包成可读异常，前端能直接显示原因
        raise GeminiCallError(friendly_api_error(exc)) from exc

async def run_dual_agents_step(session: dict, user_msg: str) -> dict:
    """核心多智能体并发引擎：同时驱动【严厉面试官】与【求职教练】"""
    current_round = session["round"]
    
    # 状态机阶段指令控制
    if current_round <= 2:
        stage_directive = "STAGE 1 (Resume Deep-Dive): Challenge the candidate's past project metrics and ask tough 'how' and 'why' follow-ups."
    elif current_round <= 4:
        stage_directive = f"STAGE 2 (Company Intel Pressure Test): Forcefully weave this real company news/challenge into your next question: {json.dumps(session['intel'], ensure_ascii=False)}"
    else:
        stage_directive = "STAGE 3 (Final Wrap-up): Deliver a blunt, realistic hiring decision summary based on their overall performance."

    # 任务 1：严厉面试官 Agent
    async def call_interviewer() -> str:
        sys_instruct = (
            f"You are a tough interviewer at {session['company_name']} for {session['job_title']}. "
            f"{stage_directive} Keep responses sharp, realistic, under 80 words, and strictly in English."
        )
        history_text = "\n".join([f"{m['role'].upper()}: {m['content']}" for m in session["history"]])
        response = await client.aio.models.generate_content(
            model=GEMINI_MODEL,
            contents=f"Interview Transcript so far:\n{history_text}\n\nProvide your next response in English:",
            config=types.GenerateContentConfig(
                system_instruction=sys_instruct,
                temperature=0.7,
            )
        )
        return response.text

    # 任务 2：求职教练 Agent（原生 JSON Schema 约束 + 强制纯英文输出）
    async def call_coach() -> dict:
        sys_instruct = (
            "You are an elite career coach silently observing a live interview. "
            "Evaluate the candidate's latest answer against the JD and provide actionable, constructive feedback. "
            "CRITICAL: You MUST output all text fields strictly in English."
        )
        prompt = f"Target Role: {session['job_title']} at {session['company_name']}\nJD: {session['jd']}\nCandidate's Latest Answer: {user_msg}"
        response = await client.aio.models.generate_content(
            model=GEMINI_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=sys_instruct,
                response_mime_type="application/json",
                response_schema=CoachFeedbackSchema,
                temperature=0.3,
            )
        )
        return json.loads(response.text)

    # 并发执行双 Agent，响应速度提升一倍
    try:
        interviewer_reply, coach_feedback = await asyncio.gather(
            call_interviewer(),
            call_coach()
        )
    except Exception as exc:
        raise GeminiCallError(friendly_api_error(exc)) from exc

    return {
        "stage": f"ROUND_{current_round}",
        "stage_progress": min(current_round * 20, 100),
        "interviewer_reply": interviewer_reply,
        "coach_feedback": coach_feedback,
        "is_finished": current_round >= 5
    }