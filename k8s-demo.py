#!/usr/bin/env python3
"""Interactive checks for the project's Kubernetes deployment and gateway HPA."""

import argparse
import json
import subprocess
import sys
import time
import uuid
from datetime import datetime


def log(message):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {message}", flush=True)


def command(*args, check=True):
    result = subprocess.run(
        ["kubectl", *args], text=True, capture_output=True, timeout=30,
    )
    if check and result.returncode:
        raise RuntimeError(result.stderr.strip() or "kubectl command failed")
    return result


def resource(kind, name):
    return json.loads(command("get", kind, name, "-o", "json").stdout)


def pods(label):
    return json.loads(command("get", "pods", "-l", label, "-o", "json").stdout)["items"]


def ready(pod):
    return (
        pod["metadata"].get("deletionTimestamp") is None
        and any(item["type"] == "Ready" and item["status"] == "True"
                for item in pod.get("status", {}).get("conditions", []))
    )


def deployment_summary(name):
    deployment = resource("deployment", name)
    status = deployment.get("status", {})
    return {
        "desired": deployment["spec"].get("replicas", 1),
        "ready": status.get("readyReplicas", 0),
        "available": status.get("availableReplicas", 0),
        "updated": status.get("updatedReplicas", 0),
        "generation": deployment["metadata"]["generation"],
        "observed": status.get("observedGeneration", 0),
        "image": deployment["spec"]["template"]["spec"]["containers"][0]["image"],
        "strategy": deployment["spec"]["strategy"]["type"],
    }


def hpa_summary():
    hpa = resource("hpa", "gateway")
    status = hpa.get("status", {})
    metrics = status.get("currentMetrics", [])
    cpu = next(
        (metric["resource"]["current"].get("averageUtilization")
         for metric in metrics if metric.get("type") == "Resource"
         and metric["resource"].get("name") == "cpu"),
        None,
    )
    return {
        "current": status.get("currentReplicas", 0),
        "desired": status.get("desiredReplicas", 0),
        "minimum": hpa["spec"].get("minReplicas", 1),
        "maximum": hpa["spec"]["maxReplicas"],
        "cpu": cpu,
        "scale_down_window": hpa["spec"].get("behavior", {}).get("scaleDown", {}).get(
            "stabilizationWindowSeconds", 300
        ),
        "active": any(condition.get("type") == "ScalingActive" and condition.get("status") == "True"
                      for condition in status.get("conditions", [])),
    }


def show_status():
    learner = deployment_summary("learner-api")
    gateway = deployment_summary("gateway")
    scaling = hpa_summary()
    log(f"Learner API: desired={learner['desired']}, ready={learner['ready']}, "
        f"available={learner['available']}, strategy={learner['strategy']}")
    log(f"Learner image: {learner['image']}")
    log(f"Gateway: desired={gateway['desired']}, ready={gateway['ready']}, "
        f"strategy={gateway['strategy']}")
    log(f"Gateway HPA: replicas={scaling['current']}, desired={scaling['desired']}, "
        f"range={scaling['minimum']}-{scaling['maximum']}, "
        f"CPU={scaling['cpu'] if scaling['cpu'] is not None else 'unavailable'}%, "
        f"metrics={'active' if scaling['active'] else 'inactive'}, "
        f"scale-down window={scaling['scale_down_window']}s")
    return learner, gateway, scaling


def replica_demo(timeout):
    learner, _, _ = show_status()
    candidates = [pod for pod in pods("app=learner-api") if ready(pod)]
    if learner["desired"] != 1 or len(candidates) != 1:
        raise RuntimeError("The learner deployment must have one ready pod before this check.")
    original = candidates[0]["metadata"]["name"]
    log(f"Deleting learner pod {original} to demonstrate Kubernetes recovery.")
    log("The single-replica learner API can be unavailable during replacement.")
    command("delete", "pod", original, "--wait=false")
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        current = deployment_summary("learner-api")
        matching = [pod for pod in pods("app=learner-api") if ready(pod)]
        names = [pod["metadata"]["name"] for pod in matching]
        log(f"Learner desired={current['desired']} ready={current['ready']} ready pods={names}")
        if current["desired"] == 1 and current["ready"] == 1 and len(names) == 1 and names[0] != original:
            log("PASS: Kubernetes replaced the deleted pod and restored one ready replica.")
            return
        time.sleep(5)
    raise RuntimeError("Timed out waiting for a new ready learner pod.")


def rollout_demo(timeout, expected_tag):
    before = deployment_summary("learner-api")
    log(f"Starting image: {before['image']}, generation: {before['generation']}")
    log("Start a Jenkins build or push a change through your configured webhook now.")
    log("This watch observes Kubernetes changes; Jenkins and GitHub show the actual build trigger and result.")
    deadline = time.monotonic() + timeout
    changed = False
    while time.monotonic() < deadline:
        current = deployment_summary("learner-api")
        changed = changed or current["generation"] > before["generation"] or current["image"] != before["image"]
        log(f"Image={current['image']} generation={current['generation']} "
            f"updated={current['updated']} ready={current['ready']} available={current['available']}")
        tag_matches = not expected_tag or current["image"].rsplit(":", 1)[-1] == expected_tag
        if changed and tag_matches and current["observed"] >= current["generation"] and (
            current["updated"] == current["desired"] == current["available"]
        ):
            log("PASS: A changed learner deployment rolled out successfully.")
            log("Confirm the checked-out commit and Push/Deploy stages in the Jenkins build console.")
            return
        time.sleep(10)
    raise RuntimeError("Timed out waiting for a changed, ready deployment. Check Jenkins and the expected image tag.")


def load_demo(timeout, cooldown, workers):
    _, _, initial = show_status()
    if not initial["active"] or initial["cpu"] is None:
        raise RuntimeError("The HPA has no active CPU metrics. Check Metrics Server before running this demo.")
    if initial["current"] >= initial["maximum"]:
        raise RuntimeError("The gateway is already at the HPA maximum.")
    initial_replicas = initial["current"]
    name = "hpa-demo-" + uuid.uuid4().hex[:8]
    load_program = """import concurrent.futures, time, urllib.request
url = 'http://gateway/health'
end = time.monotonic() + 1800
def worker():
    ok = 0
    while time.monotonic() < end:
        try:
            with urllib.request.urlopen(url, timeout=3) as response:
                response.read()
                ok += 1
        except Exception:
            time.sleep(0.1)
    return ok
with concurrent.futures.ThreadPoolExecutor(max_workers=WORKERS) as pool:
    list(pool.map(lambda _: worker(), range(WORKERS)))
""".replace("WORKERS", str(workers))
    log(f"Starting temporary load pod {name} with {workers} concurrent workers.")
    command("run", name, "--image=python:3.12-slim", "--restart=Never",
            "--labels=app=hpa-demo", "--", "python", "-u", "-c", load_program)
    scaled_up = False
    try:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            state = hpa_summary()
            pod = resource("pod", name)
            phase = pod["status"].get("phase", "Unknown")
            log(f"Load pod={phase}; gateway CPU={state['cpu']}%; "
                f"replicas={state['current']}, desired={state['desired']}")
            if phase in ("Failed", "Succeeded"):
                raise RuntimeError(f"Load pod ended unexpectedly ({phase}).")
            if state["current"] > initial_replicas:
                scaled_up = True
                log(f"PASS: Gateway scaled up from {initial_replicas} to {state['current']} replicas.")
                break
            time.sleep(15)
    finally:
        log("Stopping the temporary load pod.")
        result = command("delete", "pod", name, "--wait=false", "--ignore-not-found=true", check=False)
        if result.returncode:
            log(f"Could not delete load pod {name}: {result.stderr.strip()}")
    if not scaled_up:
        raise RuntimeError("No scale-up was observed before the timeout. Check pod status and HPA metrics.")
    log(f"Watching for scale-down after load ends. Stabilization window: {initial['scale_down_window']}s; "
        "metrics and pod termination can add time.")
    deadline = time.monotonic() + cooldown
    while time.monotonic() < deadline:
        state = hpa_summary()
        log(f"Gateway CPU={state['cpu']}%; replicas={state['current']}, desired={state['desired']}, "
            f"minimum={state['minimum']}")
        if state["current"] <= initial_replicas and state["desired"] <= initial_replicas:
            log(f"PASS: Gateway scaled back to {state['current']} replicas after load stopped.")
            return
        time.sleep(15)
    raise RuntimeError("Scale-down was not observed before the timeout. Inspect the HPA and remaining load.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("check", choices=("status", "replica", "rollout", "hpa"))
    parser.add_argument("--context", help="kubectl context; defaults to the current context")
    parser.add_argument("--namespace", default="spe-devops")
    parser.add_argument("--timeout", type=int, default=600, help="seconds to wait for recovery, rollout, or scale-up")
    parser.add_argument("--cooldown", type=int, default=900, help="seconds to wait for scale-down")
    parser.add_argument("--workers", type=int, default=32, help="concurrent HTTP load workers")
    parser.add_argument("--expected-tag", help="image tag expected from the Jenkins build during rollout")
    args = parser.parse_args()
    if min(args.timeout, args.cooldown, args.workers) < 1 or args.workers > 128:
        parser.error("Timeouts must be positive and workers must be between 1 and 128.")
    prefix = ["--namespace", args.namespace]
    if args.context:
        prefix = ["--context", args.context, *prefix]
    global command
    original_command = command

    def scoped_command(*values, **kwargs):
        return original_command(*prefix, *values, **kwargs)

    command = scoped_command
    log(f"Namespace: {args.namespace}; context: {args.context or 'current kubectl context'}")
    try:
        if args.check == "status":
            show_status()
        elif args.check == "replica":
            replica_demo(args.timeout)
        elif args.check == "rollout":
            rollout_demo(args.timeout, args.expected_tag)
        else:
            load_demo(args.timeout, args.cooldown, args.workers)
    except (RuntimeError, OSError, subprocess.TimeoutExpired, json.JSONDecodeError, KeyboardInterrupt) as error:
        log(f"CHECK INCOMPLETE: {error or 'interrupted'}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
