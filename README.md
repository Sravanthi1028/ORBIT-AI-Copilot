# ✨ ORBIT AI Copilot

### Your AI. Your Workflow. One Copilot.

An intelligent multi-agent automation system powered by **Python, Google Gemini, LangGraph, MCP, and A2A communication**.

ORBIT AI Copilot transforms natural-language requests into structured execution workflows using collaborative AI agents, remote task delegation, and intelligent tool integration.

---

## 🚀 Overview

ORBIT is an intelligent AI copilot designed to coordinate multiple agents, automate tasks, and execute user requests through a unified interface.

It follows a **Supervisor–Planner–Executor–Evaluator** architecture to understand requests, generate execution plans, delegate tasks to a remote A2A Executor Agent, and validate execution results.

## ✨ Key Features

- 🤖 **Multi-Agent Architecture** – Specialized agents for coordination, planning, execution, and evaluation.
- 🧠 **AI-Powered Intelligence** – Google Gemini for natural-language understanding and response generation.
- 🔄 **Agent-to-Agent (A2A)** – Remote agent communication and task delegation.
- 🔌 **Model Context Protocol (MCP)** – Tool discovery and execution.
- 📋 **Task Management** – Create, list, and complete tasks using natural language.
- 🧮 **Smart Calculations** – Execute mathematical operations through MCP tools.
- 💾 **Persistent Conversation Memory** – Store and restore conversation history.
- 📊 **Workflow Analytics** – Monitor execution performance and workflow statistics.
- 📝 **Execution Audit** – Track autonomous tool executions and results.
- 🔍 **Agent Monitor** – Observe agent activities, execution plans, and workflow traces.
- 👤 **Human-in-the-Loop** – Approval workflow for sensitive tool executions.
- 📑 **Report Export** – Export execution audit and approval history.

## 🏗️ System Architecture

```text
                 USER REQUEST
                      |
                      ▼
              SUPERVISOR AGENT
                      |
                      ▼
                PLANNER AGENT
                      |
                      ▼
                EXECUTOR AGENT
                      |
                      ▼
               A2A COMMUNICATION
                      |
                      ▼
            REMOTE EXECUTOR AGENT
                      |
                      ▼
                 MCP SERVER
                      |
             ┌────────┼─────────┐
             ▼        ▼         ▼
         Calculate  Create    List /
                    Task     Complete
                      |
                      ▼
               EXECUTION RESULT
                      |
                      ▼
               EVALUATOR AGENT
                      |
                      ▼
               FINAL RESPONSE
```

## 🧠 Multi-Agent Components

| Agent | Responsibility |
|---|---|
| 🎯 Supervisor | Coordinates the overall workflow |
| 📋 Planner | Analyzes requests and creates execution plans |
| ⚙️ Executor | Delegates tasks and processes tool results |
| ✅ Evaluator | Validates execution outcomes |
| 🔄 Remote A2A Executor | Receives delegated tasks and returns execution results |

## 🔌 MCP Tools

ORBIT integrates with five MCP tools:

- `calculate` – Performs mathematical calculations.
- `create_task` – Creates new tasks.
- `list_tasks` – Retrieves existing tasks.
- `complete_task` – Updates task completion status.
- `get_task_analytics` – Retrieves task statistics.

## 🛠️ Technology Stack

| Category | Technologies |
|---|---|
| Language | Python |
| AI Model | Google Gemini |
| Agent Orchestration | LangGraph |
| Agent Communication | A2A |
| Tool Integration | MCP |
| Interface | Streamlit |
| Database | SQLite |
| API Communication | HTTPX |

## 📂 Project Structure

```text
ORBIT-AI-Copilot/
│
├── agents/
├── orchestration/
├── a2a_layer/
├── mcp_client/
├── app.py
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md
```

*Refer to the repository for the complete implementation and additional modules.*

## ⚙️ Installation & Setup

**1. Clone the repository**

```bash
git clone <your-repository-url>
cd ORBIT-AI-Copilot
```

**2. Create a virtual environment**

```bash
python -m venv venv
```

**3. Activate the environment**

Windows PowerShell:

```powershell
.\venv\Scripts\Activate.ps1
```

**4. Install dependencies**

```bash
pip install -r requirements.txt
```

**5. Configure environment variables**

Create a `.env` file using `.env.example` and provide your Gemini API key and other required configuration values.

**6. Run the application**

```bash
python -m streamlit run app.py
```

## 💡 Example Prompts

Try these natural-language requests in ORBIT:

```text
Calculate 100 + 200.
```

```text
Create a task called Prepare project demonstration.
```

```text
Show me all my pending tasks.
```

```text
Complete task 10.
```

## 📊 Monitoring & Observability

ORBIT includes dedicated dashboards for:

- ◈ Agent Monitor
- ⚙️ MCP Tools Dashboard
- 📝 Unified Execution Audit
- 📈 Performance Analytics
- 👤 Approval Queue
- 📑 Report Export Center
- 💾 Persistent Conversation Memory
- 🔄 Persistent Workflow History

## 🔐 Security

- Store API keys in environment variables.
- Never commit `.env` files or private credentials.
- Exclude local databases and virtual environments from public repositories.
- Use `.env.example` to document required configuration variables.

## 🎯 Project Objective

The goal of ORBIT is to demonstrate how multiple AI agents can collaborate, delegate tasks, interact with external tools, maintain workflow context, and automate operations through a unified AI-powered system.

## 🔮 Future Enhancements

- Improved multi-tool execution reliability.
- Idempotent task execution and duplicate prevention.
- Advanced agent collaboration.
- Enhanced failure recovery and observability.
- Expanded MCP tool ecosystem.

## 👩‍💻 Project Information

**Project:** ORBIT AI Copilot  
**Version:** 7.4  
**Category:** Agentic AI | Multi-Agent Automation  
**Architecture:** Supervisor–Planner–Executor–Evaluator

---

### ✨ ORBIT AI Copilot

**Your AI. Your Workflow. One Copilot.**
