import { prose } from "./prose.js";

const byId = (id) => document.getElementById(id);
const stages = ["Planner", "Orchestrator", "Tutor", "Assessment"];
const state = { signedIn: false, mode: "Planner", status: {}, roadmap: null, session: null, attempt: null,
  goal: "", clarifications: [], preview: null, question: null, earlier: [], attemptDraft: {}, appliedTurn: null };
let waiting = false;
let retry = null;

function view(tag, attrs = {}, ...children) {
  const element = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (key.startsWith("on")) element.addEventListener(key.slice(2), value);
    else if (value !== undefined && value !== null) element.setAttribute(key, value);
  }
  element.append(...children.flat().filter((child) => child !== undefined && child !== null && child !== false));
  return element;
}
const p = (text, cls) => view("p", { class: cls }, text);
const panel = (...children) => view("section", { class: "panel" }, ...children);
const group = (...children) => view("div", { class: "button-group" }, ...children);
const note = (text) => p(text, "small");
const label = (text) => p(text, "label");
const nice = (text) => text?.replaceAll("_", " ") ?? "";
const assessmentName = (purpose) => ({
  course_completion: "Chapter assessment",
  post_remediation_verification: "Verification after review",
  targeted_check: "Targeted check",
})[purpose] ?? nice(purpose);
const assessmentStatus = (attempt) => ({
  passed: "Passed", not_passed: "Review needed", inconclusive: "Inconclusive",
  preparing: "Preparing", grading: "Grading", open: "Open", graded: "Graded",
  abandoned: "Abandoned", superseded: "Superseded",
})[attempt.outcome ?? attempt.status] ?? nice(attempt.status);
const courseInfo = () => state.roadmap?.courses.find(({ course }) => course.id === state.session?.course_id);
const objectiveName = (id) => courseInfo()?.course.objectives.find((obj) => obj.id === id)?.statement ?? id;
const tutorPath = () => "/sessions/" + encodeURIComponent(state.session.session_id);
const attemptPath = () => "/attempts/" + encodeURIComponent(state.attempt.attempt_id);

function button(text, action, cls = "secondary") {
  return view("button", { type: "button", class: cls, onclick: action }, text);
}
function field(labelText, id, options = {}) {
  const { tag = "textarea", value = "", ...attrs } = options;
  const input = view(tag, { id, name: id, ...attrs });
  input.value = value;
  return view("div", { class: "form-field" }, view("label", { for: id }, labelText), input);
}
function submit(text) {
  return view("button", { type: "submit", class: "primary" }, text);
}
function form(handler, ...children) {
  return view("form", { class: "panel", onsubmit: (event) => {
    event.preventDefault();
    handler(new FormData(event.currentTarget));
  } }, ...children);
}
function hero(role, title, description) {
  return view("header", { class: "hero" }, p(role, "role-label"), view("h1", {}, title), description && p(description));
}
function list(values, ordered = false) {
  return view(ordered ? "ol" : "ul", {}, values.map((value) => view("li", {}, value)));
}

class RequestError extends Error {
  constructor(message, status, issue) {
    super(message);
    this.status = status;
    this.issue = issue;
  }
}
async function request(path, method = "GET", body) {
  const response = await fetch(path, { method, credentials: "same-origin",
    ...(body === undefined ? {} : { headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }) });
  if (response.status === 204) return null;
  const data = await response.json();
  if (!response.ok) throw new RequestError(data.issue?.reason ??
    (typeof data.detail === "string" ? data.detail : "The service rejected this request."), response.status, data.issue);
  return data;
}
async function mutate(path, body = {}) {
  const signature = path + JSON.stringify(body);
  const previous = retry?.signature === signature ? retry.id : null;
  const id = previous ?? Array.from(crypto.getRandomValues(new Uint32Array(4)), (word) => word.toString(16).padStart(8, "0")).join("");
  try {
    const result = await request(path, "POST", { ...body, request_id: id });
    retry = null;
    return result;
  } catch (error) {
    retry = !(error instanceof RequestError) || error.issue?.retryable ? { signature, id } : null;
    throw error;
  }
}
function notice(message, error = false, area = byId("notice")) {
  area.hidden = !message;
  area.dataset.error = error;
  area.textContent = message ?? "";
}
async function perform(message, operation, status) {
  if (waiting) return;
  waiting = true;
  notice(null);
  notice(message, false, status);
  const controls = [...document.querySelectorAll("button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled)")];
  controls.forEach((element) => { element.disabled = true; });
  try {
    const result = await operation();
    render();
    notice(typeof result === "string" ? result : null);
    if (state.mode === "Tutor" && state.appliedTurn) {
      document.getElementById("turn-" + state.appliedTurn)?.scrollIntoView({ block: "start" });
      state.appliedTurn = null;
    }
  } catch (error) {
    if (error.status === 401 && state.signedIn) {
      clearAccount();
      render();
    }
    notice(error instanceof TypeError ? "Could not reach the study service. Try again." : error.message,
      true, error.status === 401 ? undefined : status);
  } finally {
    waiting = false;
    controls.forEach((element) => { element.disabled = false; });
  }
}

function clearAccount() {
  Object.assign(state, { signedIn: false, mode: "Planner", status: {}, roadmap: null, session: null, attempt: null,
    goal: "", clarifications: [], preview: null, question: null, earlier: [], attemptDraft: {}, appliedTurn: null });
  retry = null;
}
async function loadAccount() {
  state.status = await request("/study/status");
  await loadRoadmap();
  state.signedIn = true;
  state.mode = state.roadmap ? "Orchestrator" : "Planner";
}
async function loadRoadmap() {
  try {
    state.roadmap = await request("/curricula/active");
  } catch (error) {
    if (error.status !== 404) throw error;
    state.roadmap = null;
  }
}
function selectMode(mode) {
  state.mode = mode;
  notice(null);
  render();
  byId("app").focus({ preventScroll: true });
}
function signInView() {
  return view("div", { class: "signin" },
    hero("Adaptive tutoring", "A study plan that grows with you.", "Plan a curriculum, work through lessons with your Tutor, and verify what you can do independently."),
    form((data) => perform("Signing in…", async () => {
      await request("/auth/session", "POST", { username: data.get("username"), password: data.get("password") });
      await loadAccount();
    }), view("h2", {}, "Sign in to study"), field("Learner username", "username", { tag: "input", autocomplete: "username", required: "" }),
    field("Password", "password", { tag: "input", type: "password", autocomplete: "current-password", required: "" }), submit("Sign in")));
}
function rail() {
  const menu = view("nav", { class: "stages", "aria-label": "Study stages" }, stages.map((name) => {
    const entry = button(name, () => selectMode(name), "stage");
    entry.prepend(view("span", { class: "letter", "aria-hidden": "true" }, name[0]));
    if (state.mode === name) entry.setAttribute("aria-current", "step");
    return entry;
  }));
  const side = view("aside", { class: "rail" }, label("Workspace"), view("h2", {}, "Learning path"), menu);
  if (state.roadmap) {
    const entries = state.roadmap.courses;
    const done = entries.filter((entry) => entry.complete).length;
    side.append(view("hr"), label("Curriculum " + state.roadmap.curriculum.version),
      view("progress", { class: "course-progress", value: done, max: entries.length, "aria-label": "Courses completed" }),
      note(`${done} of ${entries.length} courses complete`),
      view("nav", { class: "rail-courses", "aria-label": "Curriculum courses" }, entries.map((entry) => {
        const item = button(entry.course.title, () => {
          state.mode = "Orchestrator";
          render();
          byId("course-" + entry.course.id)?.scrollIntoView({ block: "start" });
        }, "text-button");
        if (state.session?.course_id === entry.course.id) item.setAttribute("aria-current", "true");
        return item;
      })));
  }
  return side;
}
function sourceList(sources, sourceUse = {}) {
  const unique = [...new Map(sources.map((source) => [source.source_id, source])).values()];
  return view("ul", { class: "source-list" }, unique.map((source) => {
    let url;
    try {
      const candidate = new URL(source.url);
      if (["http:", "https:"].includes(candidate.protocol) && !candidate.username && !candidate.password) url = candidate.href;
    } catch { /* Keep a readable citation when the source has no usable link. */ }
    return view("li", {}, url ? view("a", { href: url, target: "_blank", rel: "noopener noreferrer" }, source.title)
      : view("strong", {}, source.title),
    view("span", {}, [source.institution, sourceUse[source.source_id] ?? source.locator].filter(Boolean).join(" · ")));
  }));
}
function inspector() {
  const side = view("aside", { class: "inspector", "aria-label": "Sources and agent activity" });
  const plan = state.roadmap?.curriculum.proposal;
  const turn = state.session?.recent_turns.at(-1);
  const showLesson = ["Tutor", "Assessment"].includes(state.mode);
  const sources = showLesson ? turn?.source_references ?? [] :
    plan?.courses.flatMap((course) => [...course.sources, ...course.objectives.flatMap((obj) => obj.sources)]) ?? [];
  side.append(view("section", {}, label(showLesson ? "Latest lesson" : "Published roadmap"),
    view("h2", {}, "Sources"),
    sources.length ? sourceList(sources, showLesson ? turn.source_use : {}) :
      note(showLesson ? "Sources appear when the Tutor cites them in a lesson." : "The Planner’s citations appear after you publish a curriculum.")));
  const events = [];
  if (plan) events.push(["Planner", `Published curriculum version ${state.roadmap.curriculum.version} with ${plan.courses.length} courses.`]);
  if (state.session?.objective_id) events.push(["Orchestrator", "Assigned “" + objectiveName(state.session.objective_id) + "” to the Tutor."]);
  if (turn?.handoff) {
    const count = turn.handoff.observation_count;
    events.push(["Tutor → Orchestrator", `Returned a lesson and ${count} learner ${count === 1 ? "observation" : "observations"}. The service saved them in this course session.`]);
  }
  if (turn?.handoff?.next_strategy_id) events.push(["Orchestrator", strategyChange(turn.handoff)]);
  if (state.attempt) events.push(["Assessment", `${assessmentName(state.attempt.scope.purpose)} · ${assessmentStatus(state.attempt)}`]);
  side.append(view("section", {}, view("h2", {}, "Agent activity"),
    events.length ? view("ol", { class: "activity" }, events.map(([role, detail]) => view("li", {}, view("strong", {}, role), detail))) :
      note("Activity appears as your agents complete work.")));
  if (Object.keys(state.status).length) side.append(view("section", {}, label("Current setup"),
    view("div", { class: "status-key" }, Object.entries(state.status).map(([role, mode]) =>
      view("span", {}, `${role === "web" ? "Web retrieval" : role[0].toUpperCase() + role.slice(1)} · ${mode === "fixture" ? "demo worker" : mode === "model" ? "model-backed" : mode}`)))));
  return side;
}

function plannerView() {
  const preview = state.preview?.preview;
  const screens = [hero("Planner", "Plan your learning.", "Describe what you want to learn, what you already know, and what you want to be able to do.")];
  const currentGoal = state.roadmap?.curriculum.proposal.goal;
  if (currentGoal) screens.push(panel(view("h2", {}, "Your current curriculum"), p(currentGoal),
    group(button("Open roadmap", () => selectMode("Orchestrator")))));
  screens.push(form((data) => perform("Planner is interpreting your goal…", async () => {
    const goal = data.get("goal").trim();
    if (goal !== state.goal) state.clarifications = [];
    const answer = data.get("clarification")?.trim();
    const clarifications = answer ? [...state.clarifications, answer] : state.clarifications;
    const result = await mutate("/goal-previews", { goal, clarifications });
    Object.assign(state, { goal, clarifications, preview: result.preview ? result : null, question: result.question });
  }), field("Learning goal", "goal", { class: "goal", value: state.goal || currentGoal || "",
    placeholder: "I know introductory calculus. I want to build up to solving and interpreting quantum mechanics problems.", required: "", maxlength: 4000 }),
  state.question ? field(state.question, "clarification", { required: "", maxlength: 4000 }) :
    preview ? field("What should the Planner adjust?", "clarification", {
      maxlength: 4000, placeholder: "Add a time budget, change the depth, or ask for more work on a topic.",
    }) : null,
  group(submit(state.question ? "Send clarification" : preview ? "Preview revised direction" : "Preview learning direction")),
  note("For model-backed planning, the service uses your study topic and milestones as public search terms when you publish.")));
  if (preview) {
    const publishStatus = view("p", { class: "notice", role: "status", "aria-live": "polite", hidden: "" });
    const choices = view("select", { id: "direction", name: "direction" },
      [preview.interpreted_direction, ...preview.alternatives].map((direction) => view("option", { value: direction }, direction)));
    screens.push(form((data) => perform("Planner is gathering sources and building the curriculum. This can take several minutes…", async () => {
      const version = state.roadmap?.curriculum.version;
      state.roadmap = version
        ? await mutate(`/curricula/${version}/replan`, { reason: data.get("reason").trim(), updated_preview_id: state.preview.preview_id })
        : await mutate("/curricula", { preview_id: state.preview.preview_id, selected_direction: data.get("direction") });
      Object.assign(state, { preview: null, session: null, attempt: null, earlier: [], mode: "Orchestrator" });
      return "Planner published the curriculum. Choose an available course with the Orchestrator.";
    }, publishStatus), view("h2", {}, "Proposed direction"), p(preview.interpreted_direction), list(preview.milestones, true),
    state.roadmap ? field("Why are you revising the curriculum?", "reason", { required: "", maxlength: 4000 })
      : view("div", { class: "form-field" }, view("label", { for: "direction" }, "Direction to publish"), choices),
    publishStatus, group(submit(state.roadmap ? "Research and publish revision" : "Research and publish curriculum"))));
  }
  return screens;
}

async function restoreSession(session) {
  const changed = session.session_id !== state.session?.session_id;
  state.session = session;
  if (changed) {
    state.earlier = [];
    state.attemptDraft = {};
  }
  const id = session.active_attempt_id ?? session.assessment_attempt_ids[0];
  state.attempt = id ? await request("/attempts/" + encodeURIComponent(id)) : null;
}
function enterCourse(entry, planned) {
  return perform("Orchestrator is opening the study session…", async () => {
    const version = state.roadmap.curriculum.version;
    const id = encodeURIComponent(entry.course.id);
    const session = entry.session_id ? await request("/sessions/" + encodeURIComponent(entry.session_id))
      : await mutate(`/curricula/${version}/courses/${id}/sessions`, { start_as_planned: planned });
    await restoreSession(session);
    await loadRoadmap();
    if (session.active_attempt_id || session.course_complete) state.mode = "Assessment";
    else state.mode = session.familiarity_question ? "Orchestrator" : "Tutor";
  });
}
function roadmapView() {
  const plan = state.roadmap?.curriculum.proposal;
  const screens = [hero("Orchestrator", "Your learning roadmap.", plan?.direction ??
    "Choose a published course and see how the Orchestrator hands your study objective to the Tutor.")];
  if (!plan) return [...screens, panel(view("h2", {}, "Start with your goal"),
    group(button("Open Planner", () => selectMode("Planner"), "primary")))];
  if (state.session?.familiarity_question) {
    const question = state.session.familiarity_question;
    const respond = (body) => perform("Orchestrator is saving your starting point…", async () => {
      state.session = await mutate(tutorPath() + "/familiarity", body);
      if (!state.session.familiarity_question) state.mode = "Tutor";
    });
    screens.push(form((data) => respond({ question_id: question.id, answer: data.get("familiarity").trim() }),
      view("h2", {}, "Check prior knowledge"), p(question.prompt), field("Your answer", "familiarity", { required: "", maxlength: 4000 }),
      group(submit("Save answer"), button("Continue as planned", () => respond({ continue_as_planned: true })))));
  }
  screens.push(panel(view("h2", {}, "Milestones"), list(plan.milestones.map((milestone) => milestone.description), true)));
  const courseName = (id) => plan.courses.find((course) => course.id === id)?.title ?? id;
  for (const entry of state.roadmap.courses) {
    const { course } = entry;
    const prerequisites = plan.prerequisites.filter((edge) => edge.downstream_course_id === course.id);
    const card = panel(view("div", { class: "panel-title" },
      view("h2", {}, course.title),
      view("span", { class: "course-status" + (entry.available ? "" : " locked") },
        entry.complete ? "Complete" : entry.available ? "Available" : "Locked")),
    p(course.purpose),
    entry.blocked_by.length ? note("Complete " + entry.blocked_by.map(courseName).join(", ") + " to unlock.") : null,
    view("details", { class: "detail-box" }, view("summary", {}, "Syllabus and prerequisites"),
      view("h3", {}, "Topics"), list(course.topics.filter((topic) => topic.priority !== "out_of_scope").map((topic) => topic.title), true),
      view("h3", {}, "Objectives"), list(course.objectives.map((obj) => obj.statement), true),
      prerequisites.length ? list(prerequisites.map((edge) => `${courseName(edge.upstream_course_id)} · ${edge.reason}`)) : null,
      course.sources.length ? sourceList(course.sources) : null),
    entry.session_id || entry.available ? group(
      button(entry.complete ? "View results" : entry.session_id ? "Resume course" : "Start course", () => enterCourse(entry, true), "primary"),
      !entry.session_id && button("Check what I know first", () => enterCourse(entry, false))) : null);
    card.id = "course-" + course.id;
    screens.push(card);
  }
  return screens;
}

function strategyChange(trace) {
  const reason = trace.strategy_change_signal === "learner_request" ? "at your request"
    : "after repeated difficulty across the conversation";
  return `Switched to ${nice(trace.next_strategy_id)} for the next turn ${reason}.`;
}
function lesson(turn) {
  const card = view("article", { class: "panel lesson", id: "turn-" + turn.turn_id },
    p("Tutor", "role-label"), prose(turn.reply));
  const trace = turn.handoff;
  if (trace || turn.source_references?.length) {
    card.append(view("details", { class: "detail-box" }, view("summary", {}, "Sources and handoff"),
      trace ? p(`Orchestrator → Tutor · ${objectiveName(turn.objective_id)} · ${nice(trace.strategy_id)}, version ${trace.strategy_version} · assignment ${trace.assignment_revision} · assigned sources ${trace.supplied_source_count} · prior evidence records ${trace.prior_evidence_count}`) : null,
      trace ? p(`Tutor → Orchestrator · ${trace.observation_count} observations${trace.evidence_types.length ? " (" + trace.evidence_types.map(nice).join(", ") + ")" : ""} · suggested ${nice(trace.advisory_action)}`) : null,
      trace?.next_strategy_id ? p(strategyChange(trace)) : null,
      turn.source_references?.length ? sourceList(turn.source_references, turn.source_use) : null));
  }
  return [turn.learner_input && view("div", { class: "learner-turn" }, label("You"), turn.learner_input), card];
}
function teach(body) {
  return perform("Tutor is preparing a response for your current objective…", async () => {
    const earlier = [...state.earlier, ...state.session.recent_turns];
    const turn = await mutate(tutorPath() + "/turns", body);
    state.session = await request(tutorPath());
    const recentIds = new Set(state.session.recent_turns.map((entry) => entry.turn_id));
    state.earlier = earlier.filter((entry) => !recentIds.has(entry.turn_id));
    state.appliedTurn = turn.turn_id;
  });
}
function advanceObjective() {
  const session = state.session;
  if (session.pending_exercise && !window.confirm("Set this practice exercise aside and move to the next objective?")) return;
  perform("Orchestrator is updating your assignment…", async () => {
    state.session = await mutate(tutorPath() + "/advance-objective", {
      objective_id: session.objective_id, assignment_revision: session.assignment_revision,
      ...(session.pending_exercise ? { set_aside_exercise_id: session.pending_exercise.id } : {}),
    });
  });
}
function startAssessment(purpose, ids = []) {
  perform("Assessment is preparing the questions and checking their source support…", async () => {
    const attempt = await mutate(tutorPath() + "/assessments", { purpose, objective_ids: ids });
    state.session = await request(tutorPath());
    state.attempt = attempt;
    state.mode = "Assessment";
  });
}
function assessedStudy() {
  const session = state.session;
  const next = session.next_action;
  if (next === "resume_assessment") return button("Resume assessment", () => selectMode("Assessment"), "primary");
  if (next === "start_completion_assessment") return button("Open chapter assessment", () => startAssessment("course_completion"), "primary");
  if (next === "start_verification") return button("Open verification", () => startAssessment("post_remediation_verification"), "primary");
  if (next === "finish_study") return button("Finish chapter study", () => perform("Orchestrator is closing this study assignment…", async () => {
    state.session = await mutate(tutorPath() + "/finish-study", { assignment_revision: session.assignment_revision });
    state.mode = "Assessment";
  }), "primary");
  return null;
}
function tutorView() {
  const session = state.session;
  const screens = [hero("Tutor", courseInfo()?.course.title ?? "Your study session.",
    session ? "Stay with the lesson as long as you need. Ask follow-up questions or work through another example." : "Open a course to begin a lesson.")];
  if (!session) return [...screens, panel(group(button("Choose a course", () => selectMode("Orchestrator"), "primary")))];
  if (session.familiarity_question) return [...screens, panel(p(session.familiarity_question.prompt),
    group(button("Return to prior knowledge check", () => selectMode("Orchestrator"), "primary")))];
  if (session.objective_id) screens.push(view("section", { class: "panel study-objective" },
    label("Assigned by Orchestrator"), view("h2", {}, objectiveName(session.objective_id)),
    note("Teaching strategy · " + nice(session.strategy_id)),
    session.review_guidance.length ? view("details", { class: "detail-box" }, view("summary", {}, "Review guidance"),
      list(session.review_guidance.map((entry) => `${entry.objective_ids.map(objectiveName).join(" · ")} — ${entry.reason}`))) : null));
  const turns = [...state.earlier, ...session.recent_turns];
  if (turns.length < session.transcript_count) screens.push(group(button("Load earlier lesson turns", () => perform("Loading your transcript…", async () => {
    const page = await request(tutorPath() + "/transcript?before=" + encodeURIComponent(turns[0].turn_id));
    state.earlier = [...page.turns, ...state.earlier];
  }))));
  screens.push(...turns.flatMap(lesson));
  const handoff = assessedStudy();
  if (handoff) return [...screens, panel(label("Orchestrator → Assessment"), view("h2", {}, "Next step"), group(handoff))];
  if (session.course_complete) return [...screens, panel(view("h2", {}, "Course complete"), group(
    button("See the results", () => selectMode("Assessment"), "primary"), button("Return to the roadmap", () => selectMode("Orchestrator"))))];
  if (!session.objective_id) return screens;
  const exercise = session.pending_exercise;
  if (exercise) screens.push(view("section", { class: "panel exercise" }, label("Tutor · optional practice"), view("h2", {}, "Try it yourself"), prose(exercise.prompt),
    note("This is an ungraded check. You can keep discussing the lesson."),
    form((data) => teach({ kind: "exercise_answer", text: data.get("practice").trim(), exercise_id: exercise.id }),
      field("Your practice response", "practice", { required: "" }), group(submit("Send practice response")))));
  const current = turns.findLast((entry) => entry.objective_id === session.objective_id && (
    entry.handoff ? entry.handoff.assignment_revision === session.assignment_revision : !session.review_guidance.length
  ));
  screens.push(form((data) => teach({ kind: "message", text: data.get("message").trim(),
    different_approach: data.get("approach") === "on" }), view("h2", {}, current ? "Keep studying" : "Begin this objective"),
  field("Ask the Tutor", "message", { placeholder: "Explain the intuition, show an example, or help me with a step.", required: "" }),
  view("label", { class: "option" }, view("input", { type: "checkbox", name: "approach" }), " Ask for a different teaching approach"),
  group(!current && button("Start full lesson", () => teach({ kind: "start" }), "primary"), submit("Send to Tutor"),
    current && !exercise && button("Ask for a quick ungraded check", () =>
      teach({ kind: "message", text: "Could you ask me one quick ungraded question on this objective?" })))));
  if (current) screens.push(panel(label("Orchestrator"),
    session.advance_suggestion ? p(session.advance_suggestion.reason) : note("You can continue the lesson or move on when you are ready."),
    group(button(exercise ? "Set aside practice and move on" : "Move to next objective", advanceObjective))));

  return screens;
}

function refreshAttempt(action, body, message) {
  return perform(message, async () => {
    const result = await mutate(attemptPath() + action, body);
    if (action === "/abandon") {
      state.session = result.study;
      state.attempt = result.attempt;
      state.mode = "Tutor";
    } else {
      state.attempt = result;
      state.session = await request(tutorPath());
    }
    await loadRoadmap();
  });
}
function assessmentView() {
  const attempt = state.attempt;
  const screens = [hero("Assessment", courseInfo()?.course.title ?? "Check your understanding.",
    "Work independently. The Assessment engine saves objective-level feedback, and the Orchestrator uses the result to assign review or unlock your next course.")];
  if (!state.session) return [...screens, panel(group(button("Choose a course", () => selectMode("Orchestrator"), "primary")))];
  const next = state.session.next_action;
  if (["start_completion_assessment", "start_verification", "finish_study"].includes(next)) {
    screens.push(panel(view("h2", {}, next === "start_verification" ? "Ready for verification" : "Finish and verify"),
      group(assessedStudy())));
  }
  if (!attempt) {
    if (!screens[1]) screens.push(panel(view("h2", {}, "Continue studying"),
      group(button("Return to Tutor", () => selectMode("Tutor"), "primary"))));
    return screens;
  }
  const versionAttemptIds = state.session.assessment_attempt_ids;
  if (versionAttemptIds.length > 1) {
    const history = view("select", { id: "attempt-history", "aria-label": "Saved assessment attempt", onchange: (event) => {
      const id = event.target.value;
      perform("Opening saved assessment…", async () => { state.attempt = await request("/attempts/" + encodeURIComponent(id)); });
    } }, [...versionAttemptIds].reverse().map((id, index) => view("option", { value: id }, `Attempt ${index + 1}`)));
    history.value = attempt.attempt_id;
    screens.push(panel(label("Assessment history"), history));
  }
  const thisAttemptIsActive = state.session.active_attempt_id === attempt.attempt_id;
  const abandon = () => {
    if (window.confirm("Abandon this assessment and return to study?")) refreshAttempt("/abandon", {}, "Returning to study…");
  };
  const title = view("div", { class: "panel-title" }, view("h2", {}, assessmentName(attempt.scope.purpose)),
    view("span", { class: "course-status" }, assessmentStatus(attempt)));
  const objectives = view("details", { class: "detail-box" }, view("summary", {}, "Objectives assessed"),
    list(attempt.scope.objective_ids.map(objectiveName)));
  if (attempt.status === "open" && thisAttemptIsActive && attempt.presentation) {
    screens.push(form((data) => {
      const answers = attempt.presentation.items.map((item, index) => ({
        item_id: item.id, text: data.get("answer-" + index).trim(), working: data.get("working-" + index)?.trim() ?? "",
      }));
      const blanks = answers.filter((answer) => !answer.text && !answer.working).length;
      if (window.confirm(blanks ? `Submit with ${blanks} blank ${blanks === 1 ? "answer" : "answers"}?` : "Submit these answers for grading?")) {
        refreshAttempt("/submission", { answers }, "Assessment is grading your saved submission…");
      }
    }, title, prose(attempt.presentation.instructions), objectives, attempt.presentation.items.map((item, index) => {
      const draftField = (key, caption) => {
        const draft = state.attemptDraft[attempt.attempt_id] ??= {};
        const value = draft[key] ?? "";
        return field(caption, key, { value, oninput: (event) => { draft[key] = event.target.value; } });
      };
      return view("section", { class: "assessment-item" }, view("h3", {}, `Question ${index + 1}`), prose(item.prompt),
        item.instructions ? note(item.instructions) : null,
        item.success_expectations?.length ? list(item.success_expectations) : null,
        draftField("answer-" + index, "Your answer"),
        item.reasoning_required ? draftField("working-" + index, "Explain your reasoning") : null);
    }), group(submit("Submit for grading"), button("Abandon assessment", abandon, "text-button"))));
  } else {
    screens.push(panel(title, objectives, attempt.issue && p(attempt.issue.reason), attempt.feedback && prose(attempt.feedback),
      attempt.objective_evidence.length ? view("section", {}, view("h3", {}, "Objective evidence"),
        list(attempt.objective_evidence.map((entry) => `${objectiveName(entry.objective_id)} · ${nice(entry.status)}. ${entry.basis}${entry.coverage_note ? " " + entry.coverage_note : ""}`))) : null,
      group(attempt.next_action === "retry_assessment" && button("Retry saved attempt", () =>
        refreshAttempt("/retry", {}, "Assessment is retrying from the saved inputs…"), "primary"),
      thisAttemptIsActive && attempt.next_action === "resume_assessment" && button("Refresh status", () =>
        perform("Checking saved assessment status…", async () => { state.attempt = await request(attemptPath()); })),
      thisAttemptIsActive && attempt.status === "preparing" && button("Abandon assessment", abandon, "text-button"),
      !state.session.course_complete && versionAttemptIds[0] === attempt.attempt_id && attempt.review_objective_ids.length > 0 &&
        button("Start assigned review", () => selectMode("Tutor"), "primary"),
      button(attempt.course_complete ? "See unlocked courses" : "Return to roadmap", () => selectMode("Orchestrator"),
        attempt.course_complete ? "primary" : "secondary"))));
  }
  return screens;
}

function render() {
  const app = byId("app");
  const account = byId("account");
  account.replaceChildren();
  if (!state.signedIn) {
    app.replaceChildren(signInView());
    return;
  }
  account.append(button("Sign out", () => perform("Signing out…", async () => {
    await request("/auth/session", "DELETE");
    clearAccount();
  }), "text-button"));
  const routes = { Planner: plannerView, Orchestrator: roadmapView, Tutor: tutorView, Assessment: assessmentView };
  app.replaceChildren(view("div", { class: "layout" }, rail(), view("div", { class: "content" }, routes[state.mode]()), inspector()));
}

loadAccount().then(render).catch((error) => {
  render();
  if (error.status !== 401) notice("Could not load the study service. " + error.message, true);
});
