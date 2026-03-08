"""
app.py — Flask Web Application for the AI Team Platform.
"""
from __future__ import annotations
import json, logging, os
from datetime import datetime, timezone
from typing import Any
from dotenv import load_dotenv
from flask import Flask, Response, jsonify, render_template, request, stream_with_context
from models import db, MainAgent, SubAgent, Problem, AgentRun, Solution
from core.tot_agent import AVAILABLE_MODELS, AGENT_ROLES, SUB_AGENT_SPECIALIZATIONS
from orchestrator import TeamOrchestrator

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(name)s | %(message)s")
logger = logging.getLogger("tot_team_app")

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "tot-team-dev-2024")
os.makedirs(app.instance_path, exist_ok=True)
app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{os.path.join(app.instance_path, 'tot_team.db')}"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
db.init_app(app)

def _seed_default_team():
    main = MainAgent(name="Apex Team", description="A balanced AI team for general problem solving.",
                     role="Strategic Advisor", avatar="🧠", model="openai/gpt-4o-mini",
                     strategy="beam", color="#00f5d4")
    db.session.add(main); db.session.flush()
    for cfg in [
        dict(name="Analyst",    specialization="Data Analysis",    avatar="📊", system_prompt="You analyse data and patterns rigorously."),
        dict(name="Strategist", specialization="Strategic Advisor", avatar="♟",  system_prompt="You devise strategic plans and evaluate trade-offs."),
        dict(name="Critic",     specialization="Risk Assessment",   avatar="🔍", system_prompt="You identify risks, flaws, and counter-arguments."),
    ]:
        db.session.add(SubAgent(main_agent_id=main.id, model="openai/gpt-4o-mini", **cfg))
    db.session.commit()
    logger.info("Seeded default team.")

with app.app_context():
    db.create_all()
    if MainAgent.query.count() == 0:
        _seed_default_team()

def _sse(data: dict[str, Any]) -> str:
    return f"data: {json.dumps(data)}\n\n"

# ── Pages ────────────────────────────────────────────────────────────────────
@app.route("/")
def index():
    agents   = MainAgent.query.order_by(MainAgent.created_at.desc()).all()
    problems = Problem.query.order_by(Problem.created_at.desc()).limit(30).all()
    return render_template("index.html", agents=agents,
                           problems=[p.to_dict() for p in problems],
                           models=AVAILABLE_MODELS, roles=AGENT_ROLES,
                           specializations=SUB_AGENT_SPECIALIZATIONS)

@app.route("/agents")
def agents_page():
    agents = MainAgent.query.order_by(MainAgent.created_at.desc()).all()
    return render_template("agents.html", agents=[a.to_dict() for a in agents],
                           models=AVAILABLE_MODELS, roles=AGENT_ROLES,
                           specializations=SUB_AGENT_SPECIALIZATIONS)

@app.route("/problems/<int:problem_id>")
def problem_detail(problem_id: int):
    p = Problem.query.get_or_404(problem_id)
    return render_template("problem.html", problem=p.to_dict(include_runs=True), models=AVAILABLE_MODELS)

# ── API ──────────────────────────────────────────────────────────────────────
@app.route("/api/health")
def api_health():
    key = os.getenv("OPENROUTER_API_KEY", "")
    return jsonify({"status": "ok", "api_key_set": bool(key),
                    "key_prefix": key[:12]+"..." if key else "not set",
                    "db_agents": MainAgent.query.count(), "db_problems": Problem.query.count()})

@app.route("/api/models")
def api_models():
    return jsonify({"models": AVAILABLE_MODELS})

@app.route("/api/agents", methods=["GET"])
def api_list_agents():
    return jsonify({"agents": [a.to_dict() for a in MainAgent.query.order_by(MainAgent.created_at.desc()).all()]})

@app.route("/api/agents", methods=["POST"])
def api_create_agent():
    data = request.get_json(force=True, silent=True) or {}
    if not data.get("name"): return jsonify({"error": "name is required"}), 400
    a = MainAgent(name=data["name"].strip(), description=data.get("description",""),
                  role=data.get("role","General Assistant"), avatar=data.get("avatar","🤖"),
                  model=data.get("model","openai/gpt-4o-mini"), strategy=data.get("strategy","beam"),
                  color=data.get("color","#00f5d4"))
    db.session.add(a); db.session.commit()
    return jsonify({"agent": a.to_dict()}), 201

@app.route("/api/agents/<int:aid>", methods=["PUT"])
def api_update_agent(aid: int):
    a = MainAgent.query.get_or_404(aid)
    data = request.get_json(force=True, silent=True) or {}
    for f in ("name","description","role","avatar","model","strategy","color"):
        if f in data: setattr(a, f, data[f])
    db.session.commit()
    return jsonify({"agent": a.to_dict()})

@app.route("/api/agents/<int:aid>", methods=["DELETE"])
def api_delete_agent(aid: int):
    a = MainAgent.query.get_or_404(aid)
    db.session.delete(a); db.session.commit()
    return jsonify({"deleted": aid})

@app.route("/api/agents/<int:aid>/sub", methods=["POST"])
def api_add_sub_agent(aid: int):
    MainAgent.query.get_or_404(aid)
    data = request.get_json(force=True, silent=True) or {}
    if not data.get("name"): return jsonify({"error": "name is required"}), 400
    s = SubAgent(main_agent_id=aid, name=data["name"].strip(),
                 specialization=data.get("specialization","General"),
                 avatar=data.get("avatar","🔬"), model=data.get("model","openai/gpt-4o-mini"),
                 system_prompt=data.get("system_prompt",""), strategy=data.get("strategy","beam"),
                 num_candidates=int(data.get("num_candidates",3)), max_depth=int(data.get("max_depth",3)),
                 beam_width=int(data.get("beam_width",2)),
                 solution_threshold=float(data.get("solution_threshold",0.80)),
                 pruning_threshold=float(data.get("pruning_threshold",0.25)),
                 max_nodes=int(data.get("max_nodes",25)))
    db.session.add(s); db.session.commit()
    return jsonify({"sub_agent": s.to_dict()}), 201

@app.route("/api/sub-agents/<int:sid>", methods=["DELETE"])
def api_delete_sub_agent(sid: int):
    s = SubAgent.query.get_or_404(sid)
    db.session.delete(s); db.session.commit()
    return jsonify({"deleted": sid})

@app.route("/api/sub-agents/<int:sid>", methods=["PUT"])
def api_update_sub_agent(sid: int):
    s = SubAgent.query.get_or_404(sid)
    data = request.get_json(force=True, silent=True) or {}
    for f in ("name","specialization","avatar","model","system_prompt","strategy",
              "num_candidates","max_depth","beam_width","solution_threshold","pruning_threshold","max_nodes"):
        if f in data: setattr(s, f, data[f])
    db.session.commit()
    return jsonify({"sub_agent": s.to_dict()})

@app.route("/api/problems", methods=["GET"])
def api_list_problems():
    aid = request.args.get("agent_id", type=int)
    q = Problem.query.order_by(Problem.created_at.desc())
    if aid: q = q.filter_by(main_agent_id=aid)
    return jsonify({"problems": [p.to_dict() for p in q.limit(50).all()]})

@app.route("/api/problems", methods=["POST"])
def api_submit_problem():
    data = request.get_json(force=True, silent=True) or {}
    desc    = data.get("description","").strip()
    agent_id = data.get("main_agent_id")
    if not desc:     return jsonify({"error": "description is required"}), 400
    if not agent_id: return jsonify({"error": "main_agent_id is required"}), 400
    MainAgent.query.get_or_404(agent_id)
    p = Problem(main_agent_id=agent_id, title=data.get("title","").strip() or desc[:80],
                description=desc, status="pending")
    db.session.add(p); db.session.commit()
    return jsonify({"problem": p.to_dict()}), 201

@app.route("/api/problems/<int:pid>", methods=["GET"])
def api_get_problem(pid: int):
    return jsonify({"problem": Problem.query.get_or_404(pid).to_dict(include_runs=True)})

@app.route("/api/problems/<int:pid>", methods=["DELETE"])
def api_delete_problem(pid: int):
    p = Problem.query.get_or_404(pid)
    db.session.delete(p); db.session.commit()
    return jsonify({"deleted": pid})

# ── SSE Solve Stream ─────────────────────────────────────────────────────────
@app.route("/api/problems/<int:pid>/stream")
def api_solve_stream(pid: int):
    problem    = Problem.query.get_or_404(pid)
    main_agent = problem.main_agent

    if problem.status == "solved":
        def cached():
            sol = problem.solution
            if sol:
                yield _sse({"type":"cached_solution","content":sol.content,
                            "summary":sol.summary,"confidence":sol.confidence})
            yield _sse({"type":"orchestrator_done","problem_id":pid,"total_api_calls":0,"agents_ran":0})
        return Response(stream_with_context(cached()), mimetype="text/event-stream",
                        headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})

    if not main_agent.sub_agents:
        def no_subs():
            yield _sse({"type":"error","message":f"Agent '{main_agent.name}' has no sub-agents."})
        return Response(stream_with_context(no_subs()), mimetype="text/event-stream")

    def event_generator():
        with app.app_context():
            p2 = Problem.query.get(pid)
            if p2: p2.status = "running"; db.session.commit()

        orch = TeamOrchestrator(
            main_agent_name   = main_agent.name,
            main_agent_role   = main_agent.role,
            main_model        = main_agent.model,
            sub_agent_configs = [s.to_dict() for s in main_agent.sub_agents],
        )
        run_data: dict[int, dict] = {}
        final_event = None
        total_calls = 0

        try:
            for ev in orch.solve_stream(pid, problem.description):
                clean = {k: v for k, v in ev.items() if not k.startswith("_")}
                yield _sse(clean)
                if ev["type"] == "run_saved":
                    run_data[ev["agent_id"]] = ev
                if ev["type"] == "final_answer":
                    final_event = ev
                    total_calls = ev.get("total_api_calls", 0)
        except Exception as exc:
            logger.error("solve_stream error: %s", exc, exc_info=True)
            yield _sse({"type":"error","message":str(exc)})
            with app.app_context():
                p3 = Problem.query.get(pid)
                if p3: p3.status = "failed"; db.session.commit()
            return

        with app.app_context():
            p4 = Problem.query.get(pid)
            if not p4: return
            for sub in main_agent.sub_agents:
                rd = run_data.get(sub.id, {})
                db.session.add(AgentRun(
                    problem_id=pid, sub_agent_id=sub.id,
                    subtask=rd.get("subtask",""), status="done",
                    reasoning_path=rd.get("path",[]), final_score=rd.get("final_score",0.0),
                    conclusion=rd.get("conclusion",""), nodes_explored=rd.get("nodes_explored",0),
                    api_calls=rd.get("api_calls",0),
                    started_at=datetime.now(timezone.utc), finished_at=datetime.now(timezone.utc)))
            if final_event:
                db.session.add(Solution(
                    problem_id=pid, content=final_event.get("content",""),
                    summary=final_event.get("summary",""), confidence=final_event.get("confidence",0.0),
                    total_api_calls=total_calls))
            p4.status = "solved"; p4.solved_at = datetime.now(timezone.utc)
            db.session.commit()

    return Response(stream_with_context(event_generator()), mimetype="text/event-stream",
                    headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no","Connection":"keep-alive"})

if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    logger.info("ToT Team App → http://localhost:%d", port)
    app.run(host="0.0.0.0", port=port, debug=os.getenv("FLASK_ENV","development")=="development", threaded=True)
