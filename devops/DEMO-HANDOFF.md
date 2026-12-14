# DevOps submission handoff

Checkpoint from 14 December 2026, India Standard Time. The demo uses an isolated Minikube cluster and a Jenkins job that watches the dedicated submission branch.

## Branches

| Branch | Purpose |
| --- | --- |
| [`devops-integration`](https://github.com/IbrahimMI124/Multi-Agent-Adaptive-Tutoring-System/tree/devops-integration) | Team baseline used for the demo, commit `7ee00da`. |
| [`codex/devops-submission`](https://github.com/IbrahimMI124/Multi-Agent-Adaptive-Tutoring-System/tree/codex/devops-submission) | Branch watched by Jenkins. Commit `f5068cd` updates the learner API's browser-visible OpenAPI version to `0.1.1` and adds the optional Docker-node Filebeat overlay. |
| `codex/devops-handoff` | Checkout for teammates. It contains the demo commit and this handoff. |

```bash
git fetch origin
git switch --track origin/codex/devops-handoff
```

## What has been verified

| Check | Evidence at the checkpoint |
| --- | --- |
| Jenkins baseline | Build **#2** completed successfully at `7ee00da`. Jenkins ran **225 application tests**, **13 DevOps tests**, and **225 tests against the built image**. The application suite reported a Starlette dependency deprecation warning. |
| Docker Hub and Ansible | Build #2 pushed `ibrahimmi124/spe-adaptive-tutoring:7ee00daa9bde` with digest `sha256:99c6c097f938cd9a02ddb4d180c9be0ad63f87dc07d5be65333c287e23ebc213`. Its Ansible deploy stage succeeded, including the Vault import task. |
| Actual GitHub trigger | The signed push delivery `e4a0257a-f7b8-11f1-8fe5-f8b676d8796a` received HTTP 200. Jenkins build **#3** recorded a GitHub Push cause and checked out `f5068cdd6e00`. The updated suites passed **225 application tests** and **15 DevOps tests**. See the live job for the final result and image digest. |
| Kubernetes baseline | The learner API, two gateways, LibreChat, MongoDB, and Elasticsearch reached Ready. The baseline browser capture showed version `0.1.0`. Metrics Server returned CPU data for the gateway HPA. |
| Filebeat on Docker nodes | The cluster's Kubernetes log symlinks resolve into `/var/lib/docker/containers`. The Docker overlay mounts that directory read-only, while the Filebeat path filter and registry remain scoped to the namespace. Both overlay variants render and the updated local DevOps suite passed **15 tests**. |
| Model connectivity | The subscribed Codex bridge returned an authenticated model listing. Vault received Planner and Tutor settings for the isolated cluster. The complete model-backed study run on the Jenkins deployment is pending. |

Jenkins is in quiet-down mode. Build #3 had already started at the pause. The waiting Codex study test was stopped, so its results still need to be collected after resuming.

## Where to find the demo

These addresses are loopback ports on the machine running the demo. For a teammate's setup, use the [deployment guide](README.md), [Jenkinsfile](../Jenkinsfile), and [Ansible playbook](ansible/site.yml).

| Component | Location |
| --- | --- |
| Jenkins job | [tutoring-submission](http://127.0.0.1:19081/job/tutoring-submission/) |
| Jenkins push build | [Build #3 console](http://127.0.0.1:19081/job/tutoring-submission/3/console) |
| Kubernetes | Minikube profile `tutoring-demo`, namespace `spe-devops` |
| Learner API through the Kubernetes gateway | [Swagger UI](http://127.0.0.1:18081/docs) |
| Kubernetes LibreChat | [LibreChat](http://127.0.0.1:13080) |
| Kibana | [SPE application logs dashboard](http://127.0.0.1:15601/app/dashboards#/view/spe-application-logs) |
| Elasticsearch API | [Local port-forward](http://127.0.0.1:19200) |

The local evidence is under `~/.local/share/tutoring-devops-demo/evidence/`. It includes the before-refresh browser capture, baseline OpenAPI metadata, and GitHub webhook delivery metadata. The signed webhook relay forwards the submission branch's push events to Jenkins. Account, webhook, registry, Vault, and cluster credentials are stored locally.

## Finish the demonstration

1. **Confirm the push-triggered deployment.** Open build #3 and match the checkout, test totals, Docker Hub tag `f5068cdd6e00`, and Ansible rollout. Use the final console result and check that the running pod is serving the new image. If another build is needed, resume the Jenkins queue before pushing to the watched branch.
2. **Refresh the same browser endpoint.** Open the learner API's Swagger UI and capture `0.1.1` after the rollout. Keep it alongside the `0.1.0` baseline capture. The changed API version and description are the visible demo update.
3. **Trace a request into Kibana.** Ensure Elasticsearch, Logstash, Kibana, and Filebeat are Ready. Make a uniquely marked gateway request, find it in Elasticsearch and Kibana Discover, then capture a populated dashboard over the same time range.
4. **Run the learner flow with Codex on this deployment.** Confirm the actual worker configuration, publish a roadmap, study, submit an assessment, and exercise review, scoped verification, and unlock. The assessment runtime needs material keyed to the exact published objective and source. Use the [assessment review guide](../agentic-learning-platform/validation/REVIEW_GUIDE.md) for an independent review record. Label any synthetic development-mode run separately.
5. **Describe availability accurately.** The gateway is configured for a rolling update and autoscaling. The learner API uses one SQLite replica with `Recreate`. Treat learner API downtime and gateway-only rolling-update evidence as separate measurements. Application-wide zero downtime would require a shared persistence and rollout design.

For step 1, substitute your demo kubeconfig path if you are on another machine.

```bash
export KUBECONFIG="$HOME/.local/share/tutoring-devops-demo/kubeconfig"
kubectl -n spe-devops rollout status deployment/learner-api
kubectl -n spe-devops get pods -l app=learner-api \
  -o jsonpath='{range .items[*]}{.spec.containers[0].image}{" "}{.status.containerStatuses[0].imageID}{"\n"}{end}'
curl -fsS http://127.0.0.1:18081/openapi.json | jq .info
```

For step 3, send a marker after the logging stack is ready.

```bash
marker="sperelease$(date -u +%s)"
curl -fsS "http://127.0.0.1:18081/health?proof=$marker"
curl -fsSG --data-urlencode "q=message:$marker" \
  'http://127.0.0.1:19200/spe-logs-*/_count'
```

Use `SPE_CONTAINER_LOG_RUNTIME=docker` on the Jenkins agent when the Kubernetes nodes use the Docker log path. The default CRI overlay reads the standard Kubernetes log directory. The demo cluster, Vault server, and ELK configuration are intended for a local submission demonstration.
