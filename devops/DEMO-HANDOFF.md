# DevOps submission handoff

Verified on 14 December 2026 in India Standard Time. The submission demo runs in its own Minikube profile and namespace. The project uses GitHub, Jenkins, Docker Hub, Ansible, Kubernetes, Vault, and ELK for the release path.

## Start here

| Branch | Purpose |
| --- | --- |
| [`devops-integration`](https://github.com/IbrahimMI124/Multi-Agent-Adaptive-Tutoring-System/tree/devops-integration) | Team baseline for the demo at `7ee00da`. |
| [`codex/devops-submission`](https://github.com/IbrahimMI124/Multi-Agent-Adaptive-Tutoring-System/tree/codex/devops-submission) | Branch watched by Jenkins. The successful demo updated it to `f3fc66d5df48`. |
| `codex/devops-handoff` | Teammate checkout that carries the tested release and this guide. |

```bash
git fetch origin
git switch --track origin/codex/devops-handoff
```

## What we demonstrated

| Check | Evidence |
| --- | --- |
| GitHub triggers Jenkins | The signed GitHub delivery `cfb25fb6-f7cc-11f1-9893-7a1fb122adc5` received HTTP 200. Jenkins build **#5** recorded a GitHub Push cause, checked out `f3fc66d5df48`, and finished **SUCCESS**. |
| Jenkins tests and image | Build #5 passed **225 application tests**, **15 DevOps tests**, and **225 tests against the built image**. The application suite reported one Starlette dependency deprecation warning. |
| Registry and deployment | Jenkins pushed `ibrahimmi124/spe-adaptive-tutoring:f3fc66d5df48`. Docker Hub and the Ready Kubernetes learner pod reported `sha256:396b3ea6fd8eda17a74188f5c387e0f5d2b22b2edcedf10550fab29789c11095`. The Ansible deployment succeeded, including import with the demo Vault read token. |
| Browser refresh | The same Swagger UI tab showed `0.1.1` before the push-triggered rollout and `0.1.3` after a browser reload. |
| Kubernetes logging | Gateway and learner API messages carrying the same request marker reached Elasticsearch through namespace-filtered Filebeat and Logstash. Kibana Discover showed the marked records, and the **SPE application logs** dashboard rendered a populated histogram. |
| Model workflow | On the Kubernetes deployment, Codex `gpt-6.2-sol` produced a source-linked roadmap, tutored both first-course objectives, prepared and graded an assessment, assigned a targeted review, and passed normalization-only verification. The prerequisite gate then unlocked the infinite square well course, where the Tutor delivered the first lesson. A fresh Planner preview also succeeded on version `0.1.3`. Kubernetes LibreChat called the authenticated roadmap action and showed the same completion and unlock. |
| Availability | The gateway has a rolling update with an HPA range of 2–5 replicas. The learner API uses one SQLite replica with `Recreate`. During the build #5 deployment window the gateway port-forward probe recorded six HTTP 502 responses and two connection errors. Describe this as a successful deployment with an observed interruption. |

Build #2 was the successful baseline at `7ee00da`. Build #3 pushed `f5068cdd6e00`, then failed in the Vault import following a controller restart. The image served `0.1.1` after a manual Ansible recovery with refreshed demo Vault access. Build #4 was stopped after an interrupted image-test process. Build #5 was the complete webhook-triggered rerun and raised the gateway's read timeout for model-backed requests.

## Walk through the submission

These loopback addresses are on the machine running the demo. Teammates can reproduce them with the [deployment guide](README.md), [Jenkinsfile](../Jenkinsfile), and [Ansible playbook](ansible/site.yml).

| Component | Location |
| --- | --- |
| Jenkins | [Successful build #5 console](http://127.0.0.1:19081/job/tutoring-submission/5/console) |
| Kubernetes | Minikube profile `tutoring-demo`, namespace `spe-devops` |
| Learner API | [Swagger UI](http://127.0.0.1:18081/docs) |
| Kubernetes LibreChat | [LibreChat](http://127.0.0.1:13080) |
| Kibana | [SPE application logs dashboard](http://127.0.0.1:15601/app/dashboards#/view/spe-application-logs) |
| Elasticsearch API | [Local port-forward](http://127.0.0.1:19200) |

1. Open build #5 and match the tested commit, image tag, and successful Ansible rollout. The GitHub trigger and the push and deploy stages are in the same run.
2. Show the browser captures `before-final-refresh.png` and `after-final-refresh.png`. Both are for the gateway's `/docs` endpoint.
3. Open the Kibana dashboard. If its default time window has moved past the test, use the floor timestamp in `automated-elk-matches.json` or send a fresh marker. Show the record pair in Discover.
4. Use the live-model evidence to trace the student flow. Progression and grading checks used a synthetic learner and two fixed MIT lecture-note sources. The assessment worker ran in development mode with `ASSESSMENT_REQUIRE_REVIEWED_MATERIALS=0`. The [assessment review guide](../agentic-learning-platform/validation/REVIEW_GUIDE.md) describes the separate approval required for reviewed materials.
5. Present the SQLite rollout interruption separately from the gateway HPA and rolling-update configuration. Application-wide zero downtime would require a shared persistence and rollout design.

The completion assessment repeated the normalization setup from the practice exercise with different wording. Verification focused on the remaining objective and used a numeric interval with the same linear wavefunction family. This run establishes workflow behavior. Testing the quality and variety of generated assessments needs separate review. The material prepared for review is in `model-materials-for-review.json` locally.

Local screenshots and logs are under `~/.local/share/tutoring-devops-demo/evidence/`. Start with `jenkins-build-5-summary.txt`, `automated-image.json`, the before and after captures, `automated-elk-matches.json`, `kibana-discover.png`, `kibana-dashboard.png`, `automated-rollout-probe.csv`, and `demo-verification-summary.json`.

## Operator notes

The demo uses scoped GitHub webhook forwarding, a read-only Vault policy for the deployment entry, and synthetic Kubernetes accounts. Configure the Jenkins credentials and kubeconfig on the machine where the demo runs. The current Vault server is the isolated development instance. Restore its demonstration entry and scoped token after a restart. Use `SPE_CONTAINER_LOG_RUNTIME=docker` on the Jenkins agent when the Kubernetes nodes use the Docker container log path. Filebeat needs the read-only mount for the Docker symlink target in addition to the standard Kubernetes log directory. ELK is configured for this isolated demo.

The Codex proxy and fixed teaching-source service share the demo node's private Docker network namespace. Kubernetes reaches them through the `codex-bridge` and `teaching-cache` Services. If the demo node is recreated, reconnect those sidecars and update the Service EndpointSlices before running a live-model test.

To match the running image and visible version:

```bash
export KUBECONFIG="$HOME/.local/share/tutoring-devops-demo/kubeconfig"
kubectl -n spe-devops rollout status deployment/learner-api
kubectl -n spe-devops get pods -l app=learner-api \
  -o jsonpath='{range .items[*]}{.spec.containers[0].image}{" "}{.status.containerStatuses[0].imageID}{"\n"}{end}'
curl -fsS http://127.0.0.1:18081/openapi.json | jq .info
```

To track a new request:

```bash
marker="sperelease$(date -u +%s)"
curl -fsS "http://127.0.0.1:18081/health?proof=$marker"
curl -fsSG --data-urlencode "q=message:$marker" \
  'http://127.0.0.1:19200/spe-logs-*/_search' |
  jq '.hits.hits[]._source | {timestamp:."@timestamp", message, file:.log.file.path}'
```

## Repeatable preflight before evaluation

On the demo machine, start the existing port-forwards for the gateway, Elasticsearch and Kibana and select the demo kubeconfig. Run this read-only deployment inspection; it also sends one uniquely marked health request and waits for its gateway and learner API records in Elasticsearch:

```bash
export KUBECONFIG="$HOME/.local/share/tutoring-devops-demo/kubeconfig"
python3 devops/scripts/verify-demo.py \
  --version 0.1.3 \
  --image ibrahimmi124/spe-adaptive-tutoring:f3fc66d5df48 \
  > /tmp/spe-demo-preflight.json
```

The command exits nonzero when a check fails. Review the JSON rather than relying on the exit code alone. It checks the expected deployment image reference and readiness, gateway readiness, active HPA metrics, the Kibana saved dashboard, and both components' marked log records. Use `--gateway`, `--elasticsearch`, `--kibana`, `--namespace`, or `--log-wait` for a different local setup; use `--help` for defaults. Do not place credentials in the URLs or commit the output if it contains sensitive environment details. This does not prove the registry digest, a GitHub webhook, an actual HPA scale event, a rendered dashboard, a model-backed workflow, reviewed assessment material, or an uninterrupted rollout. Verify those separately using the evidence above and the relevant live interfaces.

The supplied Jenkins job watches `codex/devops-submission`. To demonstrate a later handoff-branch change without changing that branch, configure a separate Jenkins job or change the demo job's SCM branch to `codex/devops-handoff`, and authorize any commit and push first. A local check alone does not trigger Jenkins. Retain the existing build #5 evidence when changing demo configuration.
