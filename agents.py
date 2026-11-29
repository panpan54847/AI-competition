import os
import json
import asyncio
from dotenv import load_dotenv
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

load_dotenv()

# 初始化最新版 Google GenAI 客户端（自动读取 .env 中的 GEMINI_API_KEY）
client = genai.Client()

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
    response = await client.aio.models.generate_content(
        model="gemini-3.8-flash",
        contents=prompt,
    )
    return response.text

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
            model="gemini-3.8-flash",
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
            model="gemini-3.8-flash",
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
    interviewer_reply, coach_feedback = await asyncio.gather(
        call_interviewer(),
        call_coach()
    )

    return {
        "stage": f"ROUND_{current_round}",
        "stage_progress": min(current_round * 20, 100),
        "interviewer_reply": interviewer_reply,
        "coach_feedback": coach_feedback,
        "is_finished": current_round >= 5
    }