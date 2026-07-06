# Live Web Search & Research Engine

An advanced, agentic AI Chat Platform with real-time web searching, structured source verification, fact-checking, and deep research capabilities. Powered by a Next.js frontend and a FastAPI backend with background job queues, SQLite/PostgreSQL storage, and Redis caching.

---

## 🚀 Key Features

- **Agentic Orchestration**: Uses specialized agents (Router, Search, Source Verification, Fact-Checker, and Response Agents) working in coordination.
- **Real-Time Web Search**: Dynamically fetches and ranks web search results using BeautifulSoup and custom crawlers.
- **Source Verification & Scoring**: Automatically scores credibility, relevance, and bias of source links.
- **Deep Fact-Checking**: Corroborates statements against search results before delivering responses.
- **WebSocket Streaming**: Stream messages and agent progress updates in real-time.
- **API Analytics & Rate Limiting**: Internal request rate limiter (50 requests/min) and asynchronous logging of API durations/calls.
- **Caching Layer**: Redis integration to cache heavy LLM queries and web crawler responses.

---

## 🛠️ Tech Stack

### Backend
- **Framework**: [FastAPI](https://fastapi.tiangolo.com/)
- **Database**: SQLite/PostgreSQL using [SQLAlchemy](https://www.sqlalchemy.org/) (Async engine) & [Alembic](https://alembic.otierney.net/)
- **Caching & Rate Limiting**: [Redis](https://redis.io/)
- **Agent/LLM Integration**: OpenAI API
- **Web Scraping**: [BeautifulSoup4](https://www.crummy.com/software/BeautifulSoup/) & HTTPX

### Frontend
- **Framework**: [Next.js](https://nextjs.org/) (React 19 / App Router)
- **Styling**: Vanilla CSS (Premium, dark-themed responsive design)
- **Language**: TypeScript

---

## 📂 Project Structure

```text
├── backend/                   # FastAPI Backend Application
│   ├── app/
│   │   ├── api/               # API Router / Endpoint definitions
│   │   ├── core/              # Global Configurations & Settings
│   │   ├── database/          # Connection setups & DB Sessions
│   │   ├── models/            # SQLAlchemy Database Models
│   │   ├── schemas/           # Pydantic validation schemas
│   │   └── services/          # Agent logic, Scraping, WebSocket, Caching
│   ├── migrations/            # Alembic DB Migrations
│   ├── requirements.txt       # Python Dependencies
│   └── alembic.ini            # Alembic Configuration
│
├── frontend/                  # Next.js Frontend Web Client
│   ├── src/
│   │   ├── app/               # Next.js App Router Page components
│   │   ├── components/        # Chat UI components (bubbles, sidebar, inputs)
│   │   └── services/          # API/WebSocket connection utility
│   ├── package.json           # Frontend Dependencies
│   └── tsconfig.json          # TypeScript Config
│
└── .gitignore                 # Workspace-wide Git ignore configurations
```

---

## ⚙️ Configuration & Setup

### 1. Prerequisites
- **Python**: Version `3.10` or higher
- **Node.js**: Version `18.x` or higher
- **Redis**: Installed and running (locally or on a remote URL)

### 2. Environment Setup

#### Backend Environment (`backend/.env`)
Create a file named `.env` in the `backend/` directory, following `backend/.env.example`:
```env
OPENAI_API_KEY=your-openai-api-key-here
DATABASE_URL=sqlite+aiosqlite:///./chatbot.db
REDIS_URL=redis://127.0.0.1:6379
```

#### Frontend Environment (`frontend/.env.local`)
Create a file named `.env.local` in the `frontend/` directory if you need to point to a custom backend URL (defaults to `http://localhost:8000`):
```env
NEXT_PUBLIC_API_URL=http://localhost:8000
```

---

## 🏃 Running the Application

### Running the Backend

1. Navigate to the `backend/` directory:
   ```bash
   cd backend
   ```
2. Create and activate a virtual environment:
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   ```
3. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
4. Run the development server:
   ```bash
   uvicorn app.main:app --reload --port 8000
   ```
5. View API Documentation at:
   - Swagger UI: [http://localhost:8000/docs](http://localhost:8000/docs)
   - ReDoc: [http://localhost:8000/redoc](http://localhost:8000/redoc)

---

### Running the Frontend

1. Navigate to the `frontend/` directory:
   ```bash
   cd frontend
   ```
2. Install npm packages:
   ```bash
   npm install
   ```
3. Start the Next.js development server:
   ```bash
   npm run dev
   ```
4. Access the web interface at [http://localhost:3000](http://localhost:3000).

---

## 🧪 Verification & Development

- Run alembic database upgrades (if migrations exist):
  ```bash
  alembic upgrade head
  ```
- Export raw agent search logs via endpoint:
  ```http
  GET http://localhost:8000/export/json/{result_id}
  ```
