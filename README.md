# LifeOS — Personal Lifestyle Tracker

Local-first personal lifestyle app tracking **Investments (+ FIFO Tax Engine)**, **Fitness (BMR/TDEE + Food/Workout Logs)**, **To-Do Lists + Calendar**, and a **Weird Section (Schema-Flexible Trackers)**, unified with **5-Second Quick Capture**, **Rolling 30-Day Consistency %**, **Weekly Reviews**, **Cross-Module Correlations**, **Bot Webhook**, and **AES-256-GCM Encrypted Backups**.

## Run Backend (FastAPI + SQLite)
```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

## Run Frontend (Vite + React + TypeScript)
```powershell
cd frontend
npm run dev
```
Open `http://localhost:5173`.

## Run Tests & Build
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v

cd ..\frontend
npm run build
```
