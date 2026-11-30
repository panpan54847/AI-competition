import os
import uuid
from pathlib import Path
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel
from agents import (
    fallback_opening,
    fallback_step,
    friendly_api_error,
    generate_opening,
    run_dual_agents_step,
)
# 等成员 B 写好 tools.py 后，取消下面这行的注释：
# from tools import extract_pdf_from_memory, fetch_company_intel

BASE_DIR = Path(__file__).resolve().parent

app = FastAPI(title="Career Simulator Gemini Multi-Agent API")

# 允许纯 HTML 跨域调用
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# 内存级会话字典（不落盘、不存数据库，严格遵守零 PNC 隐私数据留存规定）
SESSIONS = {}

# Gemini 不可用（额度耗尽 / 断网 / 超时）时是否降级到离线脚本继续演示。
# 默认开启；想让它直接报错就把 .env 里改成 OFFLINE_FALLBACK=0
OFFLINE_FALLBACK = os.getenv("OFFLINE_FALLBACK", "1").strip().lower() not in ("0", "false", "no", "off")


@app.exception_handler(Exception)
async def unhandled_exception_handler(request, exc):
    """兜底：未捕获异常也返回 JSON，而不是光秃秃的 500 "Internal Server Error"。
    这样前端 readError() 就能把真实原因（例：Gemini 402 额度耗尽）展示给用户。"""
    return JSONResponse(
        status_code=500,
        content={"detail": f"{type(exc).__name__}: {str(exc)[:800]}"},
    )


async def _opening_or_fallback(company: str, role: str, resume_text: str, jd_text: str):
    """生成开场白；Gemini 失败时按 OFFLINE_FALLBACK 决定降级还是抛 503。"""
    try:
        return await generate_opening(company, role, resume_text, jd_text), None
    except Exception as exc:
        reason = friendly_api_error(exc)
        if not OFFLINE_FALLBACK:
            raise HTTPException(status_code=503, detail=reason)
        print(f"[WARN] Gemini unavailable, falling back to offline script: {reason}")
        return fallback_opening(company, role), reason

class ChatRequest(BaseModel):
    session_id: str
    user_message: str

@app.get("/", include_in_schema=False)
async def index_page():
    """直接返回前端页面：启动后端后打开 http://127.0.0.1:8000/ 即可，避免 file:// 直接打开导致的跨域/相对路径问题"""
    return FileResponse(BASE_DIR / "index.html")

@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    """避免浏览器控制台出现 favicon 404；没有图标文件时直接回 204。"""
    icon = BASE_DIR / "favicon.ico"
    if icon.exists():
        return FileResponse(icon)
    return Response(status_code=204)

@app.get("/api/health")
async def health_check():
    """诊断接口：确认后端已启动、Key 是否读到、当前使用的模型。
    浏览器打开 http://127.0.0.1:8000/api/health 即可自查。"""
    import agents
    api_key = (
        getattr(agents, "GEMINI_API_KEY", None)
        or os.getenv("GEMINI_API_KEY")
        or os.getenv("GOOGLE_API_KEY")
        or ""
    ).strip()
    model = (
        getattr(agents, "GEMINI_MODEL", None)
        or getattr(agents, "MODEL", None)
        or os.getenv("GEMINI_MODEL")
        or "gemini-3.8-flash"
    )
    return {
        "status": "ok",
        "model": model,
        "api_key_configured": bool(api_key),
        "api_key_preview": (api_key[:4] + "..." + api_key[-4:]) if len(api_key) > 12 else "",
        "api_key_length": len(api_key),
        "sessions_in_memory": len(SESSIONS),
        "docs": "/docs",
    }

@app.post("/api/init-session")
async def init_session(
    company_name: str = Form(...),
    job_title: str = Form(...),
    resume_file: UploadFile = File(...),
    jd_file: UploadFile = File(...)
):
    session_id = str(uuid.uuid4())
    
    # 【联调预留位】等成员 B 完成 tools.py 后替换为以下真实调用：
    # resume_bytes = await resume_file.read()
    # jd_bytes = await jd_file.read()
    # resume_text = extract_pdf_from_memory(resume_bytes)
    # jd_text = extract_pdf_from_memory(jd_bytes)
    # intel_data = fetch_company_intel(company_name, job_title)
    # intel = intel_data["intel"]

    # 当前内置模拟数据
    resume_text = "Final-year undergraduate student with cross-border e-commerce internship and Python/SQL data analysis project experience."
    jd_text = f"Looking for {job_title} at {company_name} with strong analytical, cross-functional communication, and supply chain optimization skills."
    intel = [
        {"title": "SEA Regional Supply Chain Optimization", "snippet": f"{company_name} is restructuring Southeast Asia fulfillment hubs to cut last-mile delivery costs in 2026."}
    ]

    opening_msg, degraded = await _opening_or_fallback(company_name, job_title, resume_text, jd_text)

    SESSIONS[session_id] = {
        "company_name": company_name,
        "job_title": job_title,
        "resume": resume_text,
        "jd": jd_text,
        "intel": intel,
        "round": 1,
        "history": [{"role": "interviewer", "content": opening_msg}]
    }
    return {
        "session_id": session_id,
        "interviewer_reply": opening_msg,
        "company_intel": intel,
        "degraded": bool(degraded),
        "degraded_reason": degraded or "",
    }

@app.post("/api/demo-preset")
async def init_demo_preset():
    """一键加载脱敏虚拟案例接口（专为前端 Quick Demo 按钮及决赛现场防网络波动设计）"""
    session_id = str(uuid.uuid4())
    company_name = "Shopee"
    job_title = "Regional Operations & Supply Chain Analyst"
    
    # 完全虚构的脱敏候选人背景（规避 PNC 隐私风险）
    resume_text = (
        "Candidate: Alex Tan (Fictional Profile). Final-year Bachelor student. "
        "Experience: Operations Intern at a local cross-border logistics startup (optimized parcel sorting workflow); "
        "Capstone Project: Built a demand forecasting dashboard using Python and Excel."
    )
    jd_text = (
        "Role: Regional Operations & Supply Chain Analyst at Shopee. "
        "Requirements: Ability to analyze fulfillment bottlenecks, reduce logistics costs without hurting SLA, "
        "and adapt to fast-changing Southeast Asian e-commerce market dynamics."
    )
    intel = [
        {
            "title": "SEA Fulfillment & Cost Efficiency Push 2026",
            "snippet": "Shopee is intensifying investments in automated sorting centers across Malaysia and Thailand to lower cost-per-order while maintaining next-day delivery SLAs."
        },
        {
            "title": "Cross-Border Seller Margin Pressure",
            "snippet": "Rising regional freight rates and stricter customs compliance require operations teams to dynamically rebalance local vs. cross-border inventory."
        }
    ]

    opening_msg, degraded = await _opening_or_fallback(company_name, job_title, resume_text, jd_text)

    SESSIONS[session_id] = {
        "company_name": company_name,
        "job_title": job_title,
        "resume": resume_text,
        "jd": jd_text,
        "intel": intel,
        "round": 1,
        "history": [{"role": "interviewer", "content": opening_msg}]
    }
    return {
        "session_id": session_id,
        "company_name": company_name,
        "job_title": job_title,
        "interviewer_reply": opening_msg,
        "company_intel": intel,
        "degraded": bool(degraded),
        "degraded_reason": degraded or "",
    }

@app.post("/api/chat")
async def chat_step(req: ChatRequest):
    session = SESSIONS.get(req.session_id)
    if not session:
        return {"error": "Session expired or invalid"}

    session["history"].append({"role": "user", "content": req.user_message})
    try:
        result = await run_dual_agents_step(session, req.user_message)
    except Exception as exc:
        reason = friendly_api_error(exc)
        if not OFFLINE_FALLBACK:
            raise HTTPException(status_code=503, detail=reason)
        print(f"[WARN] Gemini unavailable, falling back to offline script: {reason}")
        result = fallback_step(session["round"])
        result["degraded_reason"] = reason
    session["history"].append({"role": "interviewer", "content": result["interviewer_reply"]})
    session["round"] += 1
    return result

if __name__ == "__main__":
    import os
    import uvicorn
    import agents

    api_key = (
        getattr(agents, "GEMINI_API_KEY", None)
        or os.getenv("GEMINI_API_KEY")
        or os.getenv("GOOGLE_API_KEY")
        or ""
    ).strip()
    model = (
        getattr(agents, "GEMINI_MODEL", None)
        or getattr(agents, "MODEL", None)
        or os.getenv("GEMINI_MODEL")
        or "gemini-3.8-flash"
    )

    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "8000"))

    # 纯 ASCII 输出：避免 Windows 控制台 GBK 编码下中文路径/中文提示乱码
    print("=" * 64)
    print("  Career Simulator - Gemini Dual-Agent Interview Simulator")
    print(f"  Open in browser : http://{host}:{port}/")
    print(f"  Health check    : http://{host}:{port}/api/health")
    print(f"  Interactive docs: http://{host}:{port}/docs")
    print(f"  Model           : {model}")
    print(f"  API key         : {api_key[:4]}...{api_key[-4:]} (len={len(api_key)})" if len(api_key) > 8 else f"  API key         : {'configured' if api_key else 'not configured'}")
    print("=" * 64)
    print("  Keep this window open. Press Ctrl+C to stop the server.")

    # 直接传 app 对象（而不是 "main:app" 字符串），这样在任何工作目录下启动都不会导入失败
    uvicorn.run(app, host=host, port=port)