# DevOps deployment

This directory is a separate deployment layer for the integrated learner API. It does not alter the agent contracts or the existing LibreChat workbench. Open the learner workspace at `http://127.0.0.1:18081/study` with a seeded learner account when running local Compose, or append `/study` to the deployed gateway URL. The workspace reports whether each worker uses a model or demo responses and whether web retrieval is configured. The API documentation is at `/docs`. An optional Compose profile starts LibreChat, but agent provisioning and the local Codex bridge are separate steps. An optional Kubernetes overlay deploys LibreChat and MongoDB. See `agentic-learning-platform/infra/librechat/README.md` for that separate workbench.

## Architecture and limitations

GitHub webhook → Jenkins checkout and tests → Docker Hub image tagged with Git commit → Ansible roles → Kubernetes. The learner API uses persistent SQLite, so it runs as **one replica with Recreate**, not HPA or zero-downtime updates. A stateless nginx gateway uses a rolling deployment and HPA (requires metrics-server). The gateway has a short termination drain period during rolling updates, but requests cannot be served while the learner API is replaced. Achieving whole-application zero downtime or scaling learner APIs requires a concurrency-safe shared database and application changes; these manifests do not claim otherwise.

Compose uses Docker GELF logging → Logstash → Elasticsearch → Kibana. Kubernetes uses Filebeat → Logstash → Elasticsearch → Kibana. The Kubernetes demo uses ephemeral Elasticsearch storage; Filebeat filters application logs to its own namespace. Logs are lost when its Elasticsearch pod is replaced. Security is disabled in this isolated ELK demo; never expose it publicly or use this configuration for production. Kubernetes Secrets are not encrypted by this project; enable cluster encryption at rest and RBAC. Vault is optional for secret delivery; the Compose Vault profile is an in-memory, insecure local demonstration only.

## Local Compose

Requirements: Docker Compose v2, at least 6 GiB spare RAM and adequate free disk space, and appropriate Elasticsearch host settings (`vm.max_map_count` on Linux). Make a private account file outside the repository, for example:

```sh
install -d -m 700 /tmp/spe-demo
umask 077
printf '{"learner_a":"replace-with-a-strong-password"}\n' > /tmp/spe-demo/accounts.json
export LEARNER_ACCOUNTS_FILE=/tmp/spe-demo/accounts.json
# Grant only the container UID access; requires the setfacl utility.
setfacl -m u:10001:r /tmp/spe-demo/accounts.json
docker compose -f devops/compose.yaml up -d --build
```

A bind-mounted secret must be readable by UID 10001. On Linux, grant ACLs to that UID or use an appropriate group; do not make real credentials world readable. The fixture workers are selected when no model URL is configured. The fixture Planner accepts goals in its seeded software architecture scope, such as **Learn software architecture**. For other topics enable the model-backed Planner and web search.

Place worker settings in `devops/workers.env` or set `WORKERS_ENV` to a private env file. Put reviewed Tutor and Assessment materials in a private directory supplied via `MATERIALS_DIR`. See the workbench README and review guide for the required settings. Never commit these secrets.

For model-backed planning set `PLANNER_BASE_URL`, `PLANNER_MODEL`, `PLANNER_API_KEY`, and `TEACHING_SEARCH_URL` in the worker settings. For the bundled search service use `TEACHING_SEARCH_URL=http://teaching-search:8080/search`, set a private `TEACHING_SEARCH_SECRET`, and run `docker compose -f devops/compose.yaml --profile search --profile ui up -d --build` with the existing account and UI environment. The search profile requires no separate search API key and publishes no host port. You can also point `TEACHING_SEARCH_URL` at a trusted SearXNG JSON search endpoint. Search sends topic queries to enabled engines. At publication, university and textbook matches have priority 1, and relevant tutorials and documentation have priority 2. The model-backed Tutor can use citations returned by search. Formal assessment uses reviewed material. [SearXNG search API](https://docs.searxng.org/dev/search_api.html)

Open `http://127.0.0.1:18081/docs` and `http://127.0.0.1:15601`. The Kibana setup service creates the `spe-logs-*` data view and the SPE application logs dashboard when Kibana starts; use Discover and the dashboard to verify records. To provision again manually, run `python3 devops/k8s/base/provision-kibana.py`. For a port-forwarded Kibana set `KIBANA_URL` if needed. The script uses Kibana 8.15 saved-object APIs and overwrites its three named demo objects. Generate requests after Logstash is ready: GELF uses UDP and can drop logs during startup or network failure. Stop only this project with `docker compose -f devops/compose.yaml down`; named volumes remain. Avoid `down -v` if data must be preserved.

## Optional LibreChat UI on Compose

Create a private environment file outside the repository with unique `CREDS_KEY` (64 hexadecimal characters), `CREDS_IV` (32 hexadecimal characters), `JWT_SECRET` and `JWT_REFRESH_SECRET`, and set `ALLOW_REGISTRATION=true` only for a trusted local demonstration. Set `LIBRECHAT_ENV_FILE` to the file, then run `docker compose -f devops/compose.yaml --profile ui up -d --build`. Open `http://127.0.0.1:13080`. MongoDB and LibreChat data are stored in dedicated named volumes. MongoDB authentication is disabled in this local-only example; do not expose its internal network to untrusted users.

Create a LibreChat account and use `python3 devops/scripts/provision-study.py` to bind a private authenticated study agent to an existing learner account. Set `LIBRECHAT_EMAIL`, `LIBRECHAT_PASSWORD`, `LEARNER_USERNAME`, and `LEARNER_PASSWORD` as environment variables for that command; keep them out of shell history and logs. The defaults target the Compose ports above. Set `LIBRECHAT_URL` and `LEARNER_API_URL` for different ports or Kubernetes port-forwards. Select an enabled provider/model with `STUDY_MODEL_PROVIDER` and `STUDY_MODEL` (defaults `openAI` and `gpt-4o-mini`) and configure its API key securely in LibreChat. `LEARNER_ACTION_URL` defaults to the internal Compose/Kubernetes service `http://learner-api:8001`; do not point it at an untrusted server. Rerun the helper to refresh the learner binding after the session expires. LibreChat and learner accounts are distinct; bind only the matching learner's account. The Codex bridge from the existing workbench is not included. Use TLS and appropriate access controls outside an isolated local demo.

For example, in an interactive Bash shell, provide credentials without putting passwords in command history:

```sh
read -r -p 'LibreChat email: ' LIBRECHAT_EMAIL
read -r -s -p 'LibreChat password: ' LIBRECHAT_PASSWORD; printf '\n'
read -r -p 'Learner username: ' LEARNER_USERNAME
read -r -s -p 'Learner password: ' LEARNER_PASSWORD; printf '\n'
export LIBRECHAT_EMAIL LIBRECHAT_PASSWORD LEARNER_USERNAME LEARNER_PASSWORD
python3 devops/scripts/provision-study.py
unset LIBRECHAT_EMAIL LIBRECHAT_PASSWORD LEARNER_USERNAME LEARNER_PASSWORD
```

The UI is configured for one LibreChat process so its local scheduler can run. Do not scale it without configuring a supported shared stream store. The optional RAG/file-processing services are not deployed by this stack; document upload and retrieval require additional setup.

## Kubernetes and Ansible

Provide a cluster, storage provisioner, metrics-server and kubectl context yourself. A combined Kubernetes and ELK demo needs substantial CPU, memory and disk; a 3 GiB test cluster proved insufficient under load on this laptop. Check capacity and Elasticsearch disk watermarks before starting. Review `devops/k8s/base` before deployment. Filebeat reads host container logs for the namespace where it is deployed and stores its registry in a namespace-specific host directory. Upgrading from the earlier shared registry path can cause existing logs to be read again once. The cluster must permit hostPath and Elasticsearch's kernel requirements; Filebeat reads host logs as root. Image pulls require a reachable registry. No namespace or cluster-wide component is created outside the selected namespace by Ansible.

Create the `learner-accounts` secret with a private JSON file under the exact key `learner-accounts.json`. Optionally create `worker-settings` from an environment file and `worker-materials` with material and review files. Use the worker paths `/run/worker-materials/materials.json` and `/run/worker-materials/review.json` as appropriate.

```sh
kubectl create namespace spe-devops
kubectl -n spe-devops create secret generic learner-accounts --from-file=learner-accounts.json=/private/path/accounts.json
ansible-playbook -i devops/ansible/inventory.ini devops/ansible/site.yml -e app_image=YOUR_DOCKERHUB_USER/spe-app:TAG
kubectl -n spe-devops port-forward svc/gateway 18081:80
# separately: kubectl -n spe-devops port-forward svc/kibana 15601:5601
```

Use dedicated cluster access with least privilege. `kubectl rollout status` checks learner and gateway readiness, but does not prove logging, autoscaling, or the real-model workflow. Check pods, HPA metrics and Kibana explicitly. For Docker-backed Kubernetes nodes such as Minikube with the Docker container
runtime, add `-e deployment_container_runtime=docker` to the playbook. The
Docker overlay mounts the container log directory read-only so Filebeat can
follow the node's log symlinks. On other runtimes the default uses only the
Kubernetes log directory.

The base deployment does not install metrics-server, a storage provisioner, Jenkins, or a Vault server into the cluster. The kibana-setup deployment provisions the demo dashboard when Kibana becomes available.

## Optional Kubernetes UI overlay

Create `librechat-settings` from a private environment file containing `CREDS_KEY`, `CREDS_IV`, `JWT_SECRET`, `JWT_REFRESH_SECRET` and any other needed settings, then deploy with `-e deployment_overlay=ui`. The Compose UI section describes how to generate suitable key sizes. Configure a real model provider and provision the study agent with the helper described in the Compose UI section; port-forward both LibreChat and the learner gateway when running the helper from your laptop. The UI and Mongo use separate persistent volumes and single replicas with Recreate; LibreChat sets `SCHEDULES_SINGLE_PROCESS=true` and must not be scaled without replacing that setting with a supported shared stream store; they are not highly available and will be interrupted during updates. The included MongoDB uses no authentication and is suitable only for an isolated demonstration. Open the UI with `kubectl -n spe-devops port-forward svc/librechat 13080:3080`. The Jenkins pipeline exposes `DEPLOY_UI` to select this overlay once the secret exists.

## Vault integration

A Vault KV v2 secret at `secret/data/spe-devops` may contain `learner_accounts_json` (JSON mapping usernames to passwords) and optional `worker_settings_json` (JSON mapping environment names to string values). Set `VAULT_ADDR`, `VAULT_TOKEN` and optionally `VAULT_SECRET_PATH`, then run the playbook. Its secrets role reads Vault over its HTTP API and applies Kubernetes Secrets on standard input with Ansible `no_log`. Use TLS, narrowly scoped tokens and protected Jenkins credentials in real use. Kubernetes Secret env vars are loaded at pod start: after modifying either account or worker settings, explicitly restart the learner deployment. Omitting `worker_settings_json` leaves the existing worker-settings secret unchanged. Materials and review files are separate secrets and are not imported by this helper.

To try only the in-memory Vault demo, set a strong `VAULT_DEMO_TOKEN` in the shell and use `docker compose -f devops/compose.yaml --profile vault-demo up -d vault`. Store the required KV v2 fields with your Vault client and set the environment variables above. This server loses secrets on restart and its root token is for a local demonstration only. Never use it as a production Vault.

## Jenkins / GitHub / Docker Hub

Create a Pipeline job from SCM with script path `Jenkinsfile`, the Git plugin, and the GitHub plugin. Set the branch specifier to the branch you want Jenkins to build, such as `*/devops-tested` or `*/codex/learner-studio`. If the job uses an explicit Git fetch refspec, set it to `+refs/heads/BRANCH:refs/remotes/origin/BRANCH` with the same branch on both sides. A copied job can retain the source job's refspec even after its branch specifier changes. Run the job once after changing its SCM settings so Jenkins loads the Jenkinsfile and records the checkout used for later polls. The `H/5 * * * *` trigger checks Git every five minutes at a job-specific offset and queues a build when the branch changes. Polling uses Jenkins' outbound access to GitHub. Set up the optional GitHub push webhook at `https://YOUR_JENKINS/github-webhook/` for immediate triggers. The agent needs Python, Docker, Ansible, kubectl, network access and permission to build containers and deploy. The runtime base image digest and tested Python dependency versions are pinned in `docker/app.Dockerfile` and `docker/constraints.txt`; review and update them together when application dependencies change. Configure Jenkins credentials:

* `spe-dockerhub-repository`: secret text containing the full Docker Hub image repository, for example `user/spe-app`.
* `spe-dockerhub`: Docker Hub username and access token as username/password.
* `spe-kubeconfig`: secret file with access to the intended cluster and namespace.

Set `SPE_CONTAINER_LOG_RUNTIME=docker` on the Jenkins agent when using the Docker log overlay. Provision the Kubernetes account secret (or make Vault credentials available securely to the Jenkins process) before the first run. Do not deploy untrusted PRs using these credentials. The webhook, Jenkins service, Docker Hub account, cluster and required credentials are external prerequisites and are not created automatically. Verify the first webhook and deployment with a harmless commit after obtaining permission to commit and push.

## Verification

```sh
python3 -m pip install -r agentic-learning-platform/backend/requirements-dev.txt
(cd agentic-learning-platform && PYTHONPATH=backend python3 -m pytest -q)
python3 -m pytest -q devops/tests
LEARNER_ACCOUNTS_FILE=/tmp/spe-demo/accounts.json docker compose -f devops/compose.yaml config --quiet
kubectl kustomize devops/k8s/base >/dev/null
kubectl kustomize devops/k8s/ui >/dev/null
ansible-playbook -i devops/ansible/inventory.ini devops/ansible/site.yml --syntax-check
```
