# GNU make. Windows without make: see README.md for the same commands typed by hand.

ifeq ($(OS),Windows_NT)
  PYTHON ?= python
  PY := .venv/Scripts/python.exe
else
  PYTHON ?= python3
  PY := .venv/bin/python
endif

.PHONY: install test e2e screenshots validate session dev dev-backend dev-frontend build serve analysis

install:            ## create .venv, install backend and frontend dependencies
	$(PYTHON) -m venv .venv
	$(PY) -m pip install -r requirements.txt
	cd frontend && npm install

test:               ## all tests (the browser test runs only if frontend/dist exists) + frontend type check
	$(PY) -m pytest
	cd frontend && npm run typecheck

e2e:                ## rebuild the frontend, then run only the end-to-end browser test
	cd frontend && npm run build
	$(PY) -m pytest -m e2e

screenshots:        ## rebuild the frontend, then save every participant screen at 1366x768 and 1920x1080 in docs/screenshots/
	cd frontend && npm run build
	$(PY) scripts/take_screenshots.py

validate:           ## check content/problems.json
	$(PY) scripts/validate_content.py

session:            ## create the next participant session and print its URL
	$(PY) scripts/create_session.py

dev:                ## backend on :8000 + frontend on :5173 (open http://localhost:5173/admin); LLM_PROVIDER=fake is handy
	$(MAKE) -j2 dev-backend dev-frontend

dev-backend:
	$(PY) -m uvicorn backend.main:app --reload --port 8000

dev-frontend:
	cd frontend && npm run dev

build:              ## build the frontend into frontend/dist (served by `make serve`)
	cd frontend && npm install && npm run build

serve:              ## study laptop: asks for the OpenAI key, then serves everything on port 8000 (local network)
	$(PY) run.py

analysis:           ## statistics on analysis/data/{blocks,participants}.csv -> analysis/output/
	$(PY) -m pip install -r analysis/requirements.txt
	$(PY) analysis/analyze.py
