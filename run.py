"""Start the app for the study (SPEC §3.1, §6.2.5). From the repo root:

    .venv\\Scripts\\python.exe run.py                 (Windows)       .venv/bin/python run.py   (Linux/macOS)
    options: --host 0.0.0.0 (default: every network card, so participants can connect) --port 8000

1. The OpenAI API key for the version 1 chatbot: LLM_API_KEY from the environment if it is set, otherwise
   it is asked here (hidden input). It stays in this process's memory only: never written to disk, never
   logged, never sent to the browser, never exported. Not asked when LLM_PROVIDER=fake.
2. Then the web server starts. The experimenter page works on this laptop only: http://localhost:8000/admin.
"""

import argparse
import getpass

import uvicorn

from backend import config, llm, network  # importing llm removes LLM_API_KEY from the environment
from backend.main import FRONTEND_DIST, app


def main() -> None:
    parser = argparse.ArgumentParser(description="Start the experiment app (participants connect over the local network).")
    parser.add_argument("--host", default="0.0.0.0", help="network address to listen on (default: all, 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8000, help="port (default: 8000)")
    args = parser.parse_args()

    if config.LLM_PROVIDER == "fake":
        print("LLM_PROVIDER=fake: the version 1 chatbot gives canned replies (no OpenAI calls). Not for real sessions.")
    elif not llm.has_api_key():
        key = getpass.getpass("OpenAI API key (hidden): ")
        llm.set_api_key(key)
        if not llm.has_api_key():
            print("No key given: the version 1 chatbot will not work. The admin page's LLM status box will say so.")

    if not (FRONTEND_DIST / "index.html").exists():
        print("WARNING: the frontend is not built. Run `make build` (or `cd frontend; npm run build`) first.")
    print(f"Experimenter page (this laptop only): http://localhost:{args.port}/admin")
    print(f"Participants: http://{network.lan_ip()}:{args.port}/s/<token> (the admin page shows each full URL)")
    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
