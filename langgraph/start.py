import os
import signal
import subprocess
import sys
import time
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent

SMEE_URL = "https://smee.io/Hcq3r4zTbvfNx5q"
WEBHOOK_TARGET = "http://localhost:8000/webhook"

processes = []


def start_process(name, command):
    print(f"Uruchamiam: {name}")

    process = subprocess.Popen(
        command,
        cwd=PROJECT_DIR,
    )

    processes.append((name, process))
    return process


def stop_processes():
    print("\nZatrzymuję aplikację...")

    for name, process in reversed(processes):
        if process.poll() is None:
            print(f"Zatrzymuję: {name}")
            process.terminate()

    for name, process in reversed(processes):
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()

    print("Wszystkie procesy zatrzymane.")


def main():
    try:
        # 1. Smee - przekazywanie webhooków z GitHuba
        start_process(
            "Smee",
            [
                "npx",
                "--no-install",
                "smee",
                "-u", SMEE_URL,
                "-t", WEBHOOK_TARGET,
            ],
        )

        # 2. FastAPI - odbieranie webhooków
        start_process(
            "FastAPI",
            [
                sys.executable,
                "-m",
                "uvicorn",
                "webhook_server:app",
                "--host", "127.0.0.1",
                "--port", "8000",
            ],
        )

        # Dajemy FastAPI chwilę na uruchomienie
        time.sleep(2)

        # 3. Streamlit - interfejs aplikacji
        start_process(
            "Streamlit",
            [
                sys.executable,
                "-m",
                "streamlit",
                "run",
                "app.py",
            ],
        )

        print("\nAplikacja uruchomiona!")
        print("Streamlit: http://localhost:8501")
        print("Webhook:   http://localhost:8000/webhook")
        print("\nNaciśnij Ctrl+C, aby zakończyć.\n")

        # Czekamy, dopóki któryś proces nie zakończy działania
        while True:
            for name, process in processes:
                if process.poll() is not None:
                    raise RuntimeError(
                        f"Proces {name} zakończył działanie "
                        f"(kod: {process.returncode})."
                    )

            time.sleep(1)

    except KeyboardInterrupt:
        print("\nOtrzymano sygnał zamknięcia.")

    finally:
        stop_processes()


if __name__ == "__main__":
    main()
