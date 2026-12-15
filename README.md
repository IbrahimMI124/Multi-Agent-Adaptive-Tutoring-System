# Multi-Agent Adaptive Tutoring System

A learning goal is only the beginning of a learning journey. This project turns that goal into a structured curriculum, supports objective-by-objective study, and uses assessment feedback to guide review and progression. It combines a modular multi-agent tutoring application with an automated DevOps pipeline for building, deploying and observing the system.

Developed as the **CSE 816 Software Production Engineering final project** at IIIT Bangalore by Ayush Mishra (IMT2023129), Mohammed Ibrahim (IMT2023112), and Kartikeya Dimri (IMT2023126).

The repository includes **Study Studio**, a same-origin learner workspace at `/study`, and an optional LibreChat workbench. Both connect to the learner API and the same saved workflow. The DevOps layer provides the local Docker setup and Kubernetes deployment.

## What the system does

1. **Understand a goal:** the learner describes what they want to study and reviews a proposed direction.
2. **Create a roadmap:** the Planner builds a curriculum of courses, objectives, prerequisites and supporting sources.
3. **Study interactively:** the learner enters an available course, optionally completes a familiarity check, and works with the Tutor on assigned objectives.
4. **Assess and improve:** the Assessment Engine prepares and grades scoped attempts. Feedback can lead to targeted review and a follow-up verification.
5. **Track progress:** the Orchestrator stores learner-specific sessions, assessment evidence and curriculum versions, enabling learners to resume and unlock subsequent work when prerequisites are satisfied.

The application supports deterministic fixtures for repeatable development and tests, alongside configurable model-backed workers. Search-backed planning and tutoring can use discovered sources; formal assessment materials follow a separate review process.

## Application architecture

```text
Learner
   │
   ▼
Study Studio ──────────────────────────────┐
LibreChat study agent ── authenticated action ──┤
                                                ▼
                                         FastAPI learner API
                                                │
                                                ▼
                             SQLite ◄── Learning Orchestrator
                        learner state    /        │         \
                                        ▼         ▼          ▼
                                     Planner    Tutor    Assessment
                                        │         │          │
                                        └── source and model adapters ──┘
```

The **Orchestrator** owns the learner workflow, saved state and progression decisions. The **Planner** proposes a source-linked curriculum; the **Tutor** handles lessons and practice; the **Assessment Engine** provides scoped questions, grading and feedback. Workers communicate through shared contracts, while learner identity and ownership are checked at the API boundary.

These are logical agent responsibilities in a modular Python application. Supporting services such as LibreChat, MongoDB, the gateway and the logging stack run in separate containers; the agents should not be assumed to be independently deployed microservices.

## DevOps architecture

The deployment layer automates the release path:

```text
GitHub push → Jenkins checkout → application and DevOps tests
            → deployment configuration checks → Docker build and image tests
            → Docker Hub (commit-tagged image) → Ansible roles → Kubernetes

Kubernetes application logs → Filebeat → Logstash → Elasticsearch → Kibana
Local Docker Compose logs    → GELF    → Logstash → Elasticsearch → Kibana
```

- **Git and GitHub:** source control, branch-based collaboration and push events.
- **Jenkins:** a pipeline with GitHub push triggering and scheduled SCM polling, automated tests, image creation, registry publication and deployment; email notifications are available when configured. The job must watch the intended branch and use the corresponding SCM refspec.
- **Docker and Docker Compose:** a containerized learner API and a reproducible local stack, with an optional LibreChat UI profile.
- **Docker Hub:** commit-derived image tags that connect a deployment to its source revision. The demo image is available at [`ibrahimmi124/spe-adaptive-tutoring`](https://hub.docker.com/r/ibrahimmi124/spe-adaptive-tutoring).
- **Ansible:** separate roles for prerequisites, namespace, secrets and application deployment.
- **Kubernetes:** learner API deployment, Nginx gateway, health probes and a gateway Horizontal Pod Autoscaler configured for 2–5 replicas.
- **Vault:** optional import of demo learner and worker settings into Kubernetes Secrets.
- **ELK:** central log collection and search with a provisioned Kibana application dashboard.

The gateway supports rolling updates and autoscaling. The learner API currently uses one SQLite-backed replica with a `Recreate` deployment, so replacing it can briefly interrupt requests. Shared persistence and a tested multi-replica API would be needed for application-wide zero-downtime updates.

## Repository structure

The following structure groups the application, its documentation, sample data and the delivery infrastructure.

```text
.
├── README.md                        # Project overview
├── LEARNING_ORCHESTRATOR.md         # Orchestrator specification
├── LEARNING_PLANNER.md              # Planner specification
├── TUTOR.md                         # Tutor specification
├── ASSESSMENT.md                    # Assessment specification
├── agentic-learning-platform/
│   ├── backend/
│   │   ├── app/
│   │   │   ├── agents/              # Planner, Tutor, Assessment and context
│   │   │   ├── api/                 # Learner API and action routes
│   │   │   ├── contracts/           # Shared typed contracts
│   │   │   ├── db/                  # Persistence and repositories
│   │   │   ├── orchestrator/        # Curriculum, study and assessment workflows
│   │   │   ├── services/            # Supporting application services
│   │   │   └── study_workspace/     # Study Studio UI, styles and scripts
│   │   └── requirements*.txt        # Runtime and development dependencies
│   ├── demo-data/                   # Restorable Study Studio sample
│   ├── docs/                        # Architecture, requirements and workflows
│   ├── infra/librechat/             # Local LibreChat workbench and provisioning
│   ├── tests/                       # Application and integration tests
│   └── validation/                  # Assessment review and evaluation material
├── english/                         # English descriptions of project components
├── Jenkinsfile                      # CI/CD pipeline
├── devops/                          # Deployment and operations
│   ├── ansible/                     # Modular deployment roles
│   ├── compose.yaml                 # Local application and ELK stack
│   ├── docker/                      # Application image and settings
│   ├── k8s/                         # Kubernetes bases and overlays
│   ├── scripts/                     # Provisioning and verification helpers
│   └── tests/                       # DevOps test suite
├── script.sh                        # Local demo startup helper
├── k8s-demo.py                      # Kubernetes demonstration
└── kubernetes-demo.md               # Kubernetes demo instructions
```

## Run the local Docker demo

The Docker demo starts the learner API and Study Studio, gateway, LibreChat, MongoDB and the local ELK stack. Docker Engine, Docker Compose v2, Python 3, sufficient disk space and approximately **6 GiB of spare RAM** are recommended. Elasticsearch may require appropriate host settings; see the [deployment guide](devops/README.md).

```bash
git clone https://github.com/IbrahimMI124/Multi-Agent-Adaptive-Tutoring-System.git
cd Multi-Agent-Adaptive-Tutoring-System

# Run this in your shell so the generated configuration paths remain available.
source script.sh
```

The startup helper creates a private temporary directory, generates local learner credentials and LibreChat secrets, then runs Docker Compose. It is intended for a fresh local demonstration. Re-running it generates new credentials; keep the same environment and files for the running stack. Review the script and existing Compose resources before running it on a machine with an existing `spe-devops` project.

| Service | Local URL |
| --- | --- |
| Study Studio | [http://127.0.0.1:18081/study](http://127.0.0.1:18081/study) |
| LibreChat | [http://127.0.0.1:13080](http://127.0.0.1:13080) |
| Learner API documentation | [http://127.0.0.1:18081/docs](http://127.0.0.1:18081/docs) |
| Kibana dashboard | [http://127.0.0.1:15601](http://127.0.0.1:15601) |

To use Study Studio, open `/study` and sign in with the generated learner account, `learner_a`. To display the locally generated demo password in your own terminal, run:

```bash
python3 -c 'import json, os; print(json.load(open(os.environ["LEARNER_ACCOUNTS_FILE"]))["learner_a"])'
```

In Study Studio, preview and publish a goal, choose a course from the roadmap, study with the Tutor and proceed to the chapter assessment. The interface shows the configured Planner, Tutor and Assessment modes, web-retrieval status, source citations and agent handoffs. With default fixtures, start with **“Learn software architecture.”** The [saved mechanistic-interpretability sample](agentic-learning-platform/demo-data/mechanistic-interpretability/README.md) can be restored into a separate database.

### Optional: LibreChat study agent

Register a local LibreChat account. LibreChat and the learner API use **separate accounts**; the generated `learner_a` account is not a LibreChat login. After registering, connect your LibreChat account to the learner API:

```bash
read -r -p 'LibreChat email: ' LIBRECHAT_EMAIL
read -r -s -p 'LibreChat password: ' LIBRECHAT_PASSWORD; printf '\n'
export LIBRECHAT_EMAIL LIBRECHAT_PASSWORD
export LEARNER_USERNAME=learner_a
export LEARNER_PASSWORD="$(python3 -c 'import json, os; print(json.load(open(os.environ["LEARNER_ACCOUNTS_FILE"]))["learner_a"])')"
python3 devops/scripts/provision-study.py
unset LIBRECHAT_EMAIL LIBRECHAT_PASSWORD LEARNER_USERNAME LEARNER_PASSWORD
```

Refresh LibreChat and select **Learning Orchestrator (authenticated study)**. A configured model provider is required for conversational responses; OpenAI API access and billing are separate from a ChatGPT subscription. The standard learner workers use fixtures unless model-backed settings are supplied. For the seeded fixture, try **“Learn software architecture.”** See the [LibreChat workbench guide](agentic-learning-platform/infra/librechat/README.md) and [DevOps deployment guide](devops/README.md) for provider configuration, model-backed workers and reviewed assessment materials.

## Testing and validation

Run the application tests from the repository root on the branch you wish to verify:

```bash
python3 -m venv .venv
.venv/bin/pip install -r agentic-learning-platform/backend/requirements-dev.txt
(cd agentic-learning-platform && PYTHONPATH=backend ../.venv/bin/python -m pytest -q)
```

For the deployment layer, also run:

```bash
.venv/bin/python -m pytest -q devops/tests
LEARNER_ACCOUNTS_FILE=/dev/null docker compose -f devops/compose.yaml config --quiet
kubectl kustomize devops/k8s/base >/dev/null
ansible-playbook -i devops/ansible/inventory.ini devops/ansible/site.yml --syntax-check
```

A local verification of `learner-studio` at commit `08fc727` passed **231 application tests and 19 DevOps tests**. The earlier recorded Jenkins demo at `f3fc66d5df48` ran the application, DevOps and image-based suites, published an image, and deployed it through Ansible. See the [demo handoff](devops/DEMO-HANDOFF.md) for the evidence, exact scope and observed rollout interruption.

## Documentation

- [Architecture and MVP decisions](agentic-learning-platform/docs/ARCHITECTURE.md)
- [Requirements and assessment policy](agentic-learning-platform/docs/REQUIREMENTS.md)
- [Agent contracts](agentic-learning-platform/docs/AGENT-CONTRACTS.md)
- [Learner workflows and API](agentic-learning-platform/docs/WORKFLOWS.md)
- [Study Studio architecture](agentic-learning-platform/docs/ARCHITECTURE.md#learner-workspace)
- [Mechanistic-interpretability sample](agentic-learning-platform/demo-data/mechanistic-interpretability/README.md)
- [Database schema](agentic-learning-platform/docs/DATABASE-SCHEMA.md)
- [Teaching library](agentic-learning-platform/docs/TEACHING-LIBRARY.md)
- [Assessment review guide](agentic-learning-platform/validation/REVIEW_GUIDE.md)
- [DevOps deployment guide](devops/README.md)
- [Kubernetes scaling and rollout demonstration](kubernetes-demo.md)

The included Vault and ELK configurations are intended for an isolated local demonstration. Keep credentials out of the repository and configure appropriate access controls before exposing services beyond a trusted environment.
