import uuid
from pathlib import Path
from fastapi import FastAPI, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel
from agents import generate_opening, run_dual_agents_step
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

class ChatRequest(BaseModel):
    session_id: str
    user_message: str

@app.get("/", include_in_schema=False)
async def index_page():
    """直接返回前端页面：启动后端后打开 http://127.0.0.1:8000/ 即可，避免 file:// 直接打开导致的跨域/相对路径问题"""
    return FileResponse(BASE_DIR / "index.html")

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

    opening_msg = await generate_opening(company_name, job_title, resume_text, jd_text)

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
        "company_intel": intel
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

    opening_msg = await generate_opening(company_name, job_title, resume_text, jd_text)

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
        "company_intel": intel
    }

@app.post("/api/chat")
async def chat_step(req: ChatRequest):
    session = SESSIONS.get(req.session_id)
    if not session:
        return {"error": "Session expired or invalid"}

    session["history"].append({"role": "user", "content": req.user_message})
    result = await run_dual_agents_step(session, req.user_message)
    session["history"].append({"role": "interviewer", "content": result["interviewer_reply"]})
    session["round"] += 1
    return result

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=8000)