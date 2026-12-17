"""Smoke-test a native Docker image on a local Linux Docker host."""

from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path
import subprocess
import sys
from time import monotonic, sleep


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True).strip()


def get(client, path):
    client.request("GET", path)
    response = client.getresponse()
    body = response.read()
    if response.status != 200:
        raise RuntimeError(f"{path}: HTTP {response.status}")
    return json.loads(body)


def ready(port):
    deadline = monotonic() + 60
    while monotonic() < deadline:
        client = HTTPConnection("127.0.0.1", port, timeout=2)
        try:
            if get(client, "/actuator/health").get("status") == "UP":
                return
        except (OSError, HTTPException, RuntimeError):
            pass
        finally:
            client.close()
        sleep(0.05)
    raise TimeoutError("Health did not reach UP within 60s")


def load(port, deadline):
    client = HTTPConnection("127.0.0.1", port, timeout=5)
    times = []
    try:
        while monotonic() < deadline:
            start = monotonic()
            if get(client, "/api/hello").get("message") != "Hello from __ARTIFACT_ID__":
                raise RuntimeError("Unexpected /api/hello response")
            times.append((monotonic() - start) * 1000)
    finally:
        client.close()
    return times


def measure(container, image):
    started = monotonic()
    docker("start", container)
    port = int(docker("port", container, "__PORT__/tcp").rsplit(":", 1)[1])
    ready(port)
    startup = monotonic() - started
    pid = docker("inspect", "-f", "{{.State.Pid}}", container)

    def rss():
        for line in Path(f"/proc/{pid}/status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                return int(line.split()[1]) / 1024
        raise RuntimeError("No RSS for application process")

    sleep(2)
    idle = rss()
    with ThreadPoolExecutor(max_workers=8) as workers:
        start = monotonic()
        jobs = [workers.submit(load, port, start + 10) for _ in range(8)]
        peak = rss()
        while not all(job.done() for job in jobs):
            sleep(0.05)
            peak = max(peak, rss())
        elapsed = monotonic() - start
        times = sorted(t for job in jobs for t in job.result())

    binary = int(docker("exec", container, "stat", "-c", "%s", "/app/__ARTIFACT_ID__"))
    size = int(docker("image", "inspect", "-f", "{{.Size}}", image))
    return {
        "Idle RSS (MiB)": idle, "Sampled load peak RSS (MiB)": peak,
        "Docker start to healthy (s)": startup, "Binary (MiB)": binary / 2**20,
        "Image (MiB)": size / 2**20, "p95 (ms)": times[(95 * len(times) - 1) // 100],
        "Requests/s": len(times) / elapsed,
    }


def report(metrics):
    baseline = Path.home() / ".cache/sprout/__MEMORY_PROFILE__.json"
    previous = json.loads(baseline.read_text()) if baseline.exists() else {}
    limits = {}
    # @@MICRO:START@@
    limits = {"Idle RSS (MiB)": 80, "Sampled load peak RSS (MiB)": 150,
              "Docker start to healthy (s)": 1, "Image (MiB)": 150}
    # @@MICRO:END@@
    rows = ["### __ARTIFACT_ID__ · __MEMORY_PROFILE__ · 8 clients, 10 s",
            "", "| Metric | Result | Previous | Budget |", "|---|---:|---:|---:|"]
    for name, value in metrics.items():
        old = previous.get(name)
        before = f"{old:.2f}" if old else "—"
        rows.append(f"| {name} | {value:.2f} | {before} | {limits.get(name, '—')} |")
        if old and (value < old * 0.8 if name == "Requests/s" else value > old * 1.2):
            print(f"::warning::{name} regressed by more than 20% ({before} to {value:.2f})")
        if name in limits and value > limits[name]:
            print(f"::warning::{name}: {value:.2f} exceeds {limits[name]}")
    summary = "\n".join(rows)
    print(summary)
    if "GITHUB_STEP_SUMMARY" in os.environ:
        baseline.parent.mkdir(parents=True, exist_ok=True)
        baseline.write_text(json.dumps(metrics))
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as out:
            print(summary, file=out)


def main(image):
    options = ["-p", "127.0.0.1::__PORT__", "-e", "PORT=__PORT__"]
    # @@WITH_DB:START@@
    options += ["--network", os.environ["POSTGRES_NETWORK"],
                "-e", "SPRING_DATASOURCE_URL=jdbc:postgresql://postgres:5432/appdb",
                "-e", "SPRING_DATASOURCE_USERNAME=postgres",
                "-e", "SPRING_DATASOURCE_PASSWORD=ci-only-password"]
    # @@WITH_DB:END@@
    container = docker("create", *options, image)
    try:
        report(measure(container, image))
    except Exception:
        subprocess.run(["docker", "logs", container])
        raise
    finally:
        docker("rm", "-f", container)


if __name__ == "__main__":
    main(sys.argv[1])
