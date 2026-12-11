#!/usr/bin/env python3
"""
SpendWise launcher: every step from one place. Standard library only.

    python run.py setup     once: venv/ with the backend, ML (CUDA torch if you have an
                            NVIDIA GPU), bot and test tools, plus frontend/venv/
    python run.py train     train the categorizer adapter (GPU, ~15 min) and evaluate it
    python run.py           start: database + dashboard + Telegram bot in Docker, backend
                            with the fine-tuned LLM on this machine.
                            Loads the demo data the first time. Ctrl+C stops everything.
    python run.py test      lint + all tests (dashboard tests also hit the API if it is up)
    python run.py docker    everything in Docker, same as start.bat / start.sh
                            (GPU if available, demo data loaded on the first start)
    python run.py stop      stop the Docker services
"""
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent
WIN = os.name == "nt"
VENV_PY = ROOT / "venv" / ("Scripts/python.exe" if WIN else "bin/python")
FRONT_PY = ROOT / "frontend" / "venv" / ("Scripts/python.exe" if WIN else "bin/python")
# 127.0.0.1, not localhost: on Windows "localhost" tries IPv6 first and every call
# waits ~2 s, because uvicorn listens on IPv4 only
API = "http://127.0.0.1:8000"

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")


def say(msg: str) -> None:
    print(f"\n==> {msg}", flush=True)


def fail(msg: str) -> None:
    print(f"\nERROR: {msg}", file=sys.stderr)
    sys.exit(1)


def run(cmd, cwd=ROOT, env=None, check=True) -> int:
    full_env = {**os.environ, "PYTHONUTF8": "1", "HF_HUB_DISABLE_SYMLINKS_WARNING": "1",
                **(env or {})}
    code = subprocess.run([str(c) for c in cmd], cwd=cwd, env=full_env).returncode
    if check and code != 0:
        fail(f"command failed ({code}): {' '.join(map(str, cmd))}")
    return code


def read_env() -> dict[str, str]:
    env_file = ROOT / ".env"
    if not env_file.exists():
        shutil.copy(ROOT / ".env.example", env_file)
        say("created .env from .env.example (edit it to set a password / BOT_TOKEN)")
    values = {}
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            values[k.strip()] = v.strip().strip('"').strip("'")
    return values


def database_url(env: dict[str, str]) -> str:
    user = env.get("POSTGRES_USER", "spendwise")
    password = quote(env.get("POSTGRES_PASSWORD", "spendwise"), safe="")
    db = env.get("POSTGRES_DB", "spendwise")
    return f"postgresql://{user}:{password}@localhost:{env.get('POSTGRES_PORT', '5432')}/{db}"


def compose(*args, env=None, check=True) -> int:
    return run(["docker", "compose", *args], env=env, check=check)


def need_docker() -> None:
    if shutil.which("docker") is None:
        fail("Docker is not installed: https://www.docker.com/products/docker-desktop/")
    if subprocess.run(["docker", "info"], capture_output=True).returncode != 0:
        fail("Docker is not running. Start Docker Desktop and try again.")


def need_venv() -> None:
    if not VENV_PY.exists():
        fail("venv/ is missing. Run first:  python run.py setup")


def health() -> dict | None:
    try:
        with urllib.request.urlopen(f"{API}/health", timeout=2) as r:
            import json
            return json.loads(r.read())
    except (urllib.error.URLError, OSError, ValueError):
        return None


def make_data() -> None:
    if not (ROOT / "data" / "transactions.csv").exists():
        say("generating the synthetic dataset (data/*.csv)")
        run([sys.executable, "data/generate.py"])


# ---------------------------------------------------------------- commands
def cmd_setup() -> None:
    if sys.version_info < (3, 10):
        fail("Python 3.10+ is needed")
    if not VENV_PY.exists():
        say("creating venv/")
        run([sys.executable, "-m", "venv", "venv"])
    pip = [VENV_PY, "-m", "pip", "install"]
    run([*pip, "--upgrade", "pip"])
    if shutil.which("nvidia-smi"):
        say("NVIDIA GPU found: installing CUDA PyTorch")
        run([*pip, "torch", "--index-url", "https://download.pytorch.org/whl/cu124"])
    elif sys.platform == "darwin":
        run([*pip, "torch"])
    else:
        say("no NVIDIA GPU: installing CPU PyTorch (models will be slower)")
        run([*pip, "torch", "--index-url", "https://download.pytorch.org/whl/cpu"])
    say("installing backend, ML, bot and test packages")
    run([*pip, "-r", "backend/requirements-ml.txt", "-r", "models/categorizer/requirements.txt",
         "-r", "bot/requirements.txt", "ruff"])
    # the dashboard needs a newer Starlette than the backend, so it has its own venv
    if not FRONT_PY.exists():
        say("creating frontend/venv/ (dashboard tests)")
        run([sys.executable, "-m", "venv", "frontend/venv"])
    run([FRONT_PY, "-m", "pip", "install", "-q", "-r", "frontend/requirements.txt", "pytest"])
    say("setup done. Next: python run.py train   (or copy an adapter to models/categorizer/adapter/)")


def cmd_train() -> None:
    need_venv()
    make_data()
    run([VENV_PY, "data/make_labeling_sample.py"])
    run([VENV_PY, "models/categorizer/prepare_data.py"])
    say("training the LoRA adapter (GPU, ~10-20 min; first run downloads ~3 GB)")
    run([VENV_PY, "models/categorizer/train.py", *sys.argv[2:]])
    run([VENV_PY, "models/categorizer/evaluate.py"])
    say("adapter saved to models/categorizer/adapter/")


def seed_if_empty(db_env: dict[str, str]) -> None:
    code = ("from sqlalchemy import func, select\n"
            "from app.core.database import SessionLocal\nfrom app.models import User\n"
            "with SessionLocal() as db:\n"
            "    raise SystemExit(0 if db.scalar(select(func.count(User.id))) else 3)")
    if run([VENV_PY, "-c", code], cwd=ROOT / "backend", env=db_env, check=False) == 3:
        make_data()
        say("loading the demo data (50 users)")
        run([VENV_PY, "-m", "app.seed", "../data"], cwd=ROOT / "backend", env=db_env)


def cmd_start() -> None:
    need_venv()
    need_docker()
    env = read_env()
    if health():
        compose("stop", "backend", check=False)  # the Docker backend (start.bat / `run.py docker`)
        time.sleep(1)
        if health():
            fail("something else already answers on port 8000. Stop it and try again.")

    say("starting the database")
    compose("up", "-d", "--wait", "db")
    db_env = {"DATABASE_URL": database_url(env)}
    say("database migrations")
    run([VENV_PY, "-m", "alembic", "upgrade", "head"], cwd=ROOT / "backend", env=db_env)
    seed_if_empty(db_env)

    services = (["frontend"] + (["bot"] if env.get("BOT_TOKEN") else [])
                + (["ngrok"] if env.get("NGROK_AUTHTOKEN") else []))
    say(f"starting {' and '.join(services)} in Docker")
    compose("up", "-d", "--build", "--no-deps", *services,
            env={"SPENDWISE_API_URL": "http://host.docker.internal:8000"})

    say("starting the backend (the fine-tuned categorizer loads in the background)")
    # 0.0.0.0 so the dashboard and bot containers can reach it
    api = subprocess.Popen(
        [str(VENV_PY), "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"],
        cwd=ROOT / "backend",
        env={**os.environ, **db_env, "PYTHONUTF8": "1", "HF_HUB_DISABLE_SYMLINKS_WARNING": "1"})
    for _ in range(60):
        if (h := health()) or api.poll() is not None:
            break
        time.sleep(1)
    if not h:
        api.terminate()
        fail("the backend did not start (see the log above)")
    print(f"""
  SpendWise is running
  ----------------------------------------------------------------
  Dashboard      http://localhost:8501   (user id 1-50 in the sidebar)
  API / Swagger  http://localhost:8000/docs
  Telegram bot   {'on: send /start to your bot' if 'bot' in services else 'off (set BOT_TOKEN in .env)'}
  Mini App       {'on: /dashboard in the bot' if 'ngrok' in services else 'off (set NGROK_AUTHTOKEN in .env)'}
  Models         categorizer={h['categorizer']}  forecaster={h['forecaster']}
  ----------------------------------------------------------------
  The first start downloads the base model (~3 GB); watch for "categorizer ready"
  below. Ctrl+C stops everything.
""", flush=True)
    try:
        api.wait()
    except KeyboardInterrupt:
        pass
    finally:
        say("stopping")
        api.terminate()
        compose("stop", *services, "db", check=False)


def cmd_test() -> None:
    need_venv()
    say("ruff")
    run([VENV_PY, "-m", "ruff", "check", "."])
    say("backend + bot tests")
    run([VENV_PY, "-m", "pytest", "-q"])
    if FRONT_PY.exists():
        up = health() is not None
        say(f"dashboard tests ({'mock + live API' if up else 'mock only: the API is not running'})")
        run([FRONT_PY, "-m", "pytest", "-q"], cwd=ROOT / "frontend",
            env={"SPENDWISE_API_URL": API} if up else {"SPENDWISE_API_URL": ""})
    if shutil.which("docker"):
        say("docker compose config")
        compose("config", "-q")
    say("all checks passed")


def compose_files() -> list[str]:
    """docker-compose.yml, plus the GPU file when an NVIDIA GPU is available."""
    files = ["-f", "docker-compose.yml"]
    if shutil.which("nvidia-smi") and subprocess.run(["nvidia-smi"], capture_output=True).returncode == 0:
        files += ["-f", "docker-compose.gpu.yml"]
    return files


def cmd_docker() -> None:
    """Same as start.bat / start.sh: everything in Docker (the image loads the demo data)."""
    need_docker()
    read_env()
    files = compose_files()
    say("GPU found: the categorizer runs on it" if len(files) > 2 else "no GPU: the categorizer runs on the CPU")
    compose(*files, "up", "-d", "--build", env={"SPENDWISE_API_URL": "http://backend:8000"})
    for _ in range(120):
        if health():
            break
        time.sleep(2)
    else:
        fail("the API did not answer. Logs: docker compose logs backend")
    print("\n  Dashboard http://localhost:8501   API http://localhost:8000/docs"
          "\n  Stop: python run.py stop  (or stop.bat)")


def cmd_stop() -> None:
    compose("stop", check=False)


COMMANDS = {"start": cmd_start, "setup": cmd_setup, "train": cmd_train, "test": cmd_test,
            "docker": cmd_docker, "stop": cmd_stop}

if __name__ == "__main__":
    os.chdir(ROOT)
    name = sys.argv[1] if len(sys.argv) > 1 else "start"
    if name in ("-h", "--help", "help") or name not in COMMANDS:
        print(__doc__)
        sys.exit(0 if name in ("-h", "--help", "help") else 2)
    COMMANDS[name]()
