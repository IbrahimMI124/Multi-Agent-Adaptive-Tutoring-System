# Primitive agent workbench

This is a disposable setup for developing the project agents. The application design remains in `docs/ARCHITECTURE.md`, `docs/AGENT-CONTRACTS.md`, and `docs/REQUIREMENTS.md`. The placeholder backend in `backend/app/main.py` deliberately supplies fixed content and a simple keyword rubric; replace it with the team's implementation.

## Start

You need Linux with a systemd user session, Docker Compose v2, Python 3, uv, and the Codex CLI signed in to your own ChatGPT account. Each developer gets their own local demo account and database.

From `agentic-learning-platform`:

```bash
bash infra/librechat/bootstrap.sh
python infra/librechat/provision_agents.py
```

Open <http://localhost:3080>. The one local demo account is saved in `.local/workbench-login.json` (mode 0600). Its password and Docker data are outside version control. The prototype API is at <http://localhost:8000/docs>. The setup uses pinned LibreChat `v0.8.9` and a local bridge to the logged-in Codex CLI. The four editable agent definitions are in `agents.json`.

The demo Orchestrator has one LibreChat Action exposing the full preview, publication, study, assessment, review, and verification path from the prototype API. The other agents have only their starter instructions. The `teach_turn` Action currently records a canned Tutor reply. Implementing the real Tutor context and result handoff starts behind that route. A local Agents API key for smoke tests is saved in `.local/workbench-agent-key.json`; keep that file private.

The Codex bridge runs as a local user service and starts again when you sign in to Linux. LibreChat reaches it through a Unix socket proxy on its Docker network. It turns chat completion requests into isolated, read-only `codex exec` turns using this machine's ChatGPT login. It supports text and one tool call per turn, and is intentionally serial. The `gpt-6.2-sol` model is the one verified with this login; `gpt-6.2-luna` was rejected by Codex for this account. `CODEX_BRIDGE_KEY` is generated in the ignored `.local/librechat/.env` file. Keep this local single-user setup private.

`OPENAI_API_KEY=user_provided` and `ANTHROPIC_API_KEY=user_provided` also expose ordinary provider choices to teammates with API keys. A Claude Pro subscription works with Claude Code, but it is not a LibreChat API credential; there is no Claude Pro login adapter here.

## Authenticated study

A separate learner API runs at <http://127.0.0.1:8001/docs>. After bootstrap
and the original demo provisioning, create the two private study agents:

```bash
python infra/librechat/provision_study.py
```

Open the private chat URL printed for each learner by `provision_study.py`.
The URLs are also saved in `.local/study-agents.json` and work for learners
whose LibreChat role hides the Agent Marketplace. Sign in with the account
that owns the URL. Rerun provisioning after upgrading the learner API so
existing agents pick up the Action routes that preserve error details.

Learner A uses the LibreChat sign-in in `.local/workbench-login.json`. Learner B
uses the separate sign-in in `.local/study-learner-b-login.json`. In either
account, open **Learning Orchestrator (authenticated study)**. Provisioning binds
each private agent's Action to a separate seeded learner session. If the tool
reports HTTP 401, rerun the script to refresh the eight-hour credentials. In
the same chat, ask the agent to resume by course name. It can look up the
active version and reopen the course using its saved session. Keep these agents
private. The two seed passwords, sign-in files, and runtime data stay local.

To check the flow, ask the agent to preview a software architecture goal, publish
the route, open Interface Contracts with **start as planned**, and start tutoring.
Ask it to resume the session and compare the exercise ID and prompt. If a route
was already published, start with **Read my active curriculum**. The original
demo's data and agent are separate from this authenticated workflow.

For a first-time course entry, you can ask for the optional familiarity check
instead of starting as planned. With the deterministic Planner, answer the
first question with **preconditions**, **abstraction**, **both**, or **neither**.
An unclear reply can produce one focused question. You can stop the check and
continue as planned at either prompt. Existing sessions resume the activity
already saved. Familiarity can skip instruction without clearing a course.
The authenticated demo supports normal completion assessments, targeted checks,
and verification after review. Confirm you finished the current saved
assignment, start the assessment, and submit an answer or an explicit blank
for each item. Use the reported review assignment if an objective remains.
After verification, read the roadmap to confirm the unlock.

If preparation or grading is interrupted, ask to retry the saved attempt.
The service reuses the original worker inputs. Before submitting, ask to
abandon if you want to return to the current assignment. To report an
assessment problem, identify the question and give the reason. The agent
returns a reference for maintainer review.

To exercise a strategy change, ask for a worked example while studying,
then ask to continue. The second turn uses the saved worked-example strategy.
Resuming the study session returns the selected strategy and current exercise.

In a course with more than one assigned objective, answer a hinted exercise
and try the fresh unaided exercise that follows. Ask to move on, then reopen
the course to check that it resumes at the following objective. For a
pending exercise, explicitly set it aside if you want to advance before
answering. After the last objective, confirm the finished assignment through
the usual finish-study step before assessment.

To test replanning, ask the agent to preview a revised goal, then confirm
you want to publish the replacement. Read the active curriculum again and
ask to see the previous version's roadmap. An unsubmitted assessment from
that version should show as superseded. Submitted work can still finish in
its original version. The Planner fixture keeps the seeded course layout
when it proposes a replacement.

You can also sign in directly via `POST /auth/session` with the matching
username and password from `.local/learner-accounts.json`. The API uses a
revocable, expiring cookie. The API also accepts the session token in a bearer header for server clients
such as the LibreChat Action runner. The local binding
uses per-agent credentials so it needs no shared identity service.

## Try the model-backed workers

Use the authenticated study agent to preview a software architecture goal and
publish or replan it. The standard setup uses fixtures. To opt into the
Planner backed by the local Codex bridge, run the usual bootstrap on this branch,
then run these commands from the project directory:

```bash
(
  cd .local/librechat
  PLANNER_BASE_URL=http://bridge-proxy:8766/v1 \
    PLANNER_MODEL=gpt-6.2-sol \
    PLANNER_REASONING_EFFORT=low \
    PLANNER_API_KEY="$(sed -n 's/^CODEX_BRIDGE_KEY=//p' .env)" \
    TEACHING_SEARCH_URL=http://search-host:8080/search \
    docker compose up -d --no-deps --force-recreate learner-api
)
python infra/librechat/provision_study.py
```

A Chat Completions-compatible service can supply the URL, model, and key for
each worker. In the same Compose invocation, set `TUTOR_BASE_URL`,
`TUTOR_MODEL`, and `TUTOR_API_KEY` to enable grounded teaching. Set
`ASSESSMENT_BASE_URL`, `ASSESSMENT_MODEL`, and `ASSESSMENT_API_KEY`
to enable grounded assessment. Workers with no URL use their seed fixtures.
Each worker's `*_TIMEOUT_SECONDS` defaults to 150 seconds. The Planner
and Tutor also accept `*_REASONING_EFFORT` on compatible endpoints.

Set `TEACHING_SEARCH_URL` to the JSON search endpoint of a trusted SearXNG
instance reachable from the learner container. The model-backed Planner
searches for the selected goal and direction when publishing. It prioritizes
university and textbook sources and fills gaps with relevant educational sites
or documentation. [SearXNG search API](https://docs.searxng.org/dev/search_api.html)

The Tutor can start with the Planner's approved topic catalogue summaries
when the published objective cites matching source records. For broader
coverage or preferred excerpts, set `TUTOR_MATERIALS` to an optional file.
The service reads configured files at startup.

Assessment uses `.local/worker-materials/materials.json` for permitted excerpts
matched to exact objective statements and published source records. Assessment also requires a file-bound
review record by default. Place it in the same directory and set
`ASSESSMENT_MATERIALS_REVIEW=/run/worker-materials/review.json`.
See the [review guide](../../validation/REVIEW_GUIDE.md).
The container paths can be set separately with `TUTOR_MATERIALS` and
`ASSESSMENT_MATERIALS` if the workers use separate files.

## Check the documented workflow

```bash
PYTHONPATH=backend uv run --no-project --with-requirements backend/requirements-dev.txt pytest -q
```

The tests cover the first two-course integration slice: blocked prerequisite, familiarity skip without clearance, Tutor turn, completion failure, targeted review, scoped verification, unlock, targeted check without unlock, saved attempt resume, and request replay. Use `docker compose ps` in `.local/librechat` to inspect runtime health.

`tests/test_integrated_workbench.py` also runs all three grounded workers
through the configured learner API with synthetic material and scripted
model responses. It checks the persisted workflow across a restart.

New assessments draw from a small set of tasks per objective and skip prompts already presented for that objective. When the set runs out, the workbench reports that a fresh task is needed.

## Stop

```bash
cd .local/librechat
docker compose down
systemctl --user disable --now adaptive-tutoring-codex-bridge.service
```

The local volumes preserve the demo account, agents, and prototype state. Use `docker compose down -v` only when intentionally resetting this disposable workbench.

## Replacement points

The team should replace the fixed curriculum, keyword answers, open demo access, and single-record SQLite state in `backend/app/main.py`. The demo deliberately leaves source retrieval, private rubrics, real worker contracts, account ownership, replanning, and comprehensive assessment policy for the application implementation. Its checks demonstrate the basic transition path, not conformance to every acceptance case.

For implementation without Docker or a model account, see [component development](../../docs/COMPONENT-DEVELOPMENT.md).
