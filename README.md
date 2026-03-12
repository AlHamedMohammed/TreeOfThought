# SystemTOT - AI Team Platform with Tree of Thoughts

A sophisticated AI team coordination system that leverages the **Tree of Thoughts (ToT)** architecture to solve complex problems through multi-agent collaboration and intelligent task decomposition.

## 🎯 Overview

SystemTOT enables teams of specialized AI agents to work together on complex problem-solving tasks. Each team consists of:

- **MainAgent (Coordinator)**: A strategic orchestrator that decomposes problems and synthesizes findings
- **SubAgents (Specialists)**: Domain-expert agents with specialized skills (Data Analysis, Risk Assessment, Strategy, etc.)

The system implements the **Tree of Thoughts** search strategy, allowing agents to explore multiple solution paths, evaluate them intelligently, and backtrack when necessary.

## ✨ Key Features

### 🤖 Multi-Agent Architecture
- **MainAgent**: Acts as a team lead, decomposing problems into targeted sub-tasks
- **SubAgents**: Specialized workers with customizable:
  - Expertise domains (Data Analysis, Risk Assessment, Strategy, etc.)
  - LLM model selection (GPT-4o, Claude 3.5 Sonnet, Gemini, LLaMA, etc.)
  - Individual system prompts and personas
  - ToT search configurations

### 🧠 Tree of Thoughts Engine
- **Multiple Search Strategies**: BFS, DFS, and Beam Search
- **Intelligent Scoring**: Evaluates and ranks thought nodes dynamically
- **State Exploration**: Explores solution spaces methodically
- **Streaming Execution**: Real-time event streaming for interactive UX

### 🔄 Problem-Solving Workflow
1. **Decomposition**: MainAgent breaks problems into specialized subtasks
2. **Parallel Execution**: Each SubAgent runs ToT on their subtask independently
3. **Synthesis**: Results are combined into a comprehensive, actionable answer
4. **Persistence**: Full execution history and solutions stored in database

### 🌐 Web Interface
- Interactive dashboard for managing AI agents
- Problem submission and tracking
- Real-time solution streaming
- Detailed run history and analytics

## 🛠️ Tech Stack

- **Backend**: Flask (Python web framework)
- **Database**: SQLite with SQLAlchemy ORM
- **AI/LLM**: LangChain + OpenRouter API
- **Supported Models**:
  - OpenAI (GPT-4o, GPT-4o Mini)
  - Anthropic (Claude 3.5 Sonnet, Claude 3 Haiku)
  - Google (Gemini Flash 1.5)
  - Open Source (LLaMA 3.1 70B, Mixtral 8×7B)
- **Frontend**: HTML5, CSS3, JavaScript (Vanilla JS + jQuery)

## 📦 Installation

### Prerequisites
- Python 3.8+
- pip or conda
- OpenRouter API key (for LLM access)

### Setup

1. **Clone and enter project directory**
   ```bash
   git clone https://github.com/AlHamedMohammed/TreeOfThought.git
   cd TreeOfThought
   ```

2. **Create and activate virtual environment**
   ```bash
   python -m venv env
   # On Windows:
   env\Scripts\activate
   # On macOS/Linux:
   source env/bin/activate
   ```

3. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

4. **Set up environment variables**
   ```bash
   cp .env.example .env  # or create manually
   ```
   
   Add to `.env`:
   ```
   OPENROUTER_API_KEY=your_api_key_here
   FLASK_SECRET_KEY=your_secret_key
   ```

5. **Run the application**
   ```bash
   python app.py
   ```
   
   Access at: `http://localhost:5000`

## 🚀 Usage

### Creating an AI Team

1. Navigate to `/agents`
2. Click "Create New Team"
3. Configure:
   - Team name and description
   - Role (e.g., "Strategic Advisor")
   - LLM model
   - Search strategy (BFS, DFS, Beam)
   - Custom avatar and color

4. Add SubAgents with specialized skills

### Submitting Problems

1. Go to the home page
2. Select a team
3. Enter your problem statement
4. Click "Solve"
5. Watch the Team of Thoughts in action with real-time streaming

### API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/health` | GET | System health check |
| `/api/models` | GET | Available LLM models |
| `/api/agents` | GET | List all teams |
| `/api/agents` | POST | Create new team |
| `/api/agents/<id>` | PUT | Update team |
| `/api/problems` | POST | Submit problem |
| `/api/problems/<id>/solve` | POST | Start solving |

## 📁 Project Structure

```
SystemTOT/
├── app.py                  # Flask application & routes
├── models.py               # SQLAlchemy database models
├── orchestrator.py         # MainAgent orchestration logic
├── core/
│   └── tot_agent.py        # Tree of Thoughts engine & SubAgent runner
├── templates/              # HTML templates
│   ├── index.html
│   ├── agents.html
│   ├── problem.html
│   └── ...
├── static/
│   ├── css/
│   └── js/
├── instance/
│   └── tot_team.db         # SQLite database
└── requirements.txt        # Python dependencies
```

## 🗂️ Database Schema

### MainAgent
- Coordinator AI with strategic role
- Owns multiple SubAgents
- Manages incoming Problems

### SubAgent
- Specialist worker under MainAgent
- Configurable specialization and system prompt
- Individual LLM selection

### Problem
- User-submitted task
- Assigned to MainAgent
- Tracks status (pending, solving, completed)

### AgentRun
- Execution record of one SubAgent on a subtask
- Contains thought tree exploration
- Tracks performance metrics

### Solution
- Final synthesized answer
- Links back to Problem and AgentRuns
- Includes confidence score

## 🔧 Configuration

### Model Selection
Edit `core/tot_agent.py` to add/modify available models:
```python
AVAILABLE_MODELS = [
    {"id": "openai/gpt-4o-mini", "name": "GPT-4o Mini", "badge": "Fast · Cheap"},
    # Add more models here
]
```

### Agent Roles
Customize available roles in `AGENT_ROLES` list

### Sub-Agent Specializations
Modify `SUB_AGENT_SPECIALIZATIONS` for domain-specific roles

## 📊 Examples

### Example: Market Analysis Problem

**MainAgent**: Market Research Advisor
- **Analyst**: Analyzes market data and trends
- **Strategist**: Develops competitive strategies
- **Critic**: Identifies market risks and challenges

**Problem**: "What's the best market entry strategy for our new SaaS product?"

**Process**:
1. MainAgent decomposes into 3 tasks (one per SubAgent)
2. Each runs ToT exploration on their task
3. Analyst finds market opportunity gaps
4. Strategist proposes go-to-market approaches
5. Critic flags regulatory and competitive risks
6. MainAgent synthesizes into actionable recommendation

## 🤝 Contributing

Contributions are welcome! Areas for enhancement:
- Additional search strategies for ToT
- More LLM provider integrations
- Enhanced UI/UX improvements
- Performance optimization
- Comprehensive logging and analytics

## 📄 License

This project is part of the Afflatus education initiative.

## 📧 Support

For issues, questions, or feature requests, please open an issue in the repository.

---

**Built with** ❤️ **using advanced AI orchestration and collaborative problem-solving**
