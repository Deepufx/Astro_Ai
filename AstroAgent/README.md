# AstroAgent
Futuristic 3D space research website: React + Vite + Three.js frontend, FastAPI backend,
NASA APOD and Near Earth Object APIs, optional Gemini AI and Tavily web search.

## Local run
Backend:
```bash
cd backend
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Add GEMINI_API_KEY. Add TAVILY_API_KEY for web-search context.
uvicorn app.main:app --reload --port 8000
```
Frontend in a second terminal:
```bash
cd frontend
npm install
npm run dev
```
Open http://localhost:5173. Backend docs: http://localhost:8000/docs

## API
GET /api/health, GET /api/apod, GET /api/asteroids, POST /api/research

## Deploy
Deploy backend as a Render Web Service (root backend; build `pip install -r requirements.txt`;
start `uvicorn app.main:app --host 0.0.0.0 --port $PORT`).
Set NASA_API_KEY, GEMINI_API_KEY, optional TAVILY_API_KEY, and FRONTEND_ORIGINS to the
deployed frontend origin.
Deploy frontend to Vercel or Netlify (root frontend; build `npm run build`; output `dist`).
Set VITE_API_URL to the deployed backend URL and redeploy.

NASA DEMO_KEY has shared rate limits; obtain a personal key at https://api.nasa.gov/.
The solar-system scene is illustrative, not a scale-accurate ephemeris. AI outputs require
scientific verification. Never expose API keys in frontend code or commit .env.
