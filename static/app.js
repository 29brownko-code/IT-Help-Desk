const STATUS_OPTIONS = ["Open", "In Progress", "Waiting", "Resolved"];
const STATUS_CLASSES = {
  "Open": "status-open",
  "In Progress": "status-in-progress",
  "Waiting": "status-waiting",
  "Resolved": "status-resolved"
};
const list = document.querySelector("#ticket-list");
const searchInput = document.querySelector("#search");
const statusFilter = document.querySelector("#status-filter");
const form = document.querySelector("#request-form");
const formMessage = document.querySelector("#form-message");
const submitButton = document.querySelector("#submit-button");
const itView = document.querySelector("#it-view");
const teacherView = document.querySelector("#teacher-view");
const itSideButton = document.querySelector("#it-side-button");
const teacherSideButton = document.querySelector("#teacher-side-button");
const newRequestLink = document.querySelector(".new-request-link");
let activeSide = "it";
let searchTimer;

function setActiveSide(side) {
  activeSide = side;
  const isTeacher = side === "teacher";
  itView.hidden = isTeacher;
  teacherView.hidden = !isTeacher;
  itSideButton.setAttribute("aria-pressed", String(!isTeacher));
  teacherSideButton.setAttribute("aria-pressed", String(isTeacher));
  newRequestLink.hidden = isTeacher;
  document.querySelector("#page-eyebrow").textContent =
    isTeacher ? "TEACHER SUPPORT" : "TECHNOLOGY SUPPORT";
  document.querySelector("#page-title").textContent =
    isTeacher ? "Submit an IT request" : "IT Help Desk";
  document.querySelector("#page-description").textContent = isTeacher
    ? "Tell our technology team about an issue with a device or school system."
    : "Manage technology support requests for our school.";
  document.querySelector("#view-announcement").textContent =
    `Showing ${isTeacher ? "teacher request form" : "IT team dashboard"}.`;
  if (!isTeacher) refresh();
}

async function api(url, options = {}) {
  const response = await fetch(url, {
    ...options,
    headers: { "Content-Type": "application/json", ...options.headers }
  });
  let result;
  try {
    result = await response.json();
  } catch {
    throw new Error("The server returned an unreadable response. Please try again.");
  }
  if (!response.ok) throw new Error(result.error || "Something went wrong. Please try again.");
  return result;
}

function makeElement(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
}

function showListState(message, isError = false) {
  list.replaceChildren(makeElement("div", `state-message${isError ? " state-error" : ""}`, message));
  list.setAttribute("aria-busy", "false");
}

function formatDate(value) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "" : new Intl.DateTimeFormat(undefined, {
    month: "short", day: "numeric", year: "numeric"
  }).format(date);
}

function createTicketCard(ticket) {
  const card = makeElement("article", "ticket-card");
  const top = makeElement("div", "ticket-top");
  const heading = makeElement("div");
  const titleRow = makeElement("div", "ticket-title-row");
  titleRow.append(makeElement("span", "ticket-id", `HD-${String(ticket.id).padStart(4, "0")}`));
  titleRow.append(makeElement("span", `badge ${STATUS_CLASSES[ticket.status]}`, ticket.status));
  heading.append(titleRow, makeElement("h3", "", `${ticket.category}: ${ticket.device}`));
  top.append(heading, makeElement("time", "ticket-date", formatDate(ticket.created_at)));
  card.append(top, makeElement("p", "ticket-description", ticket.description));

  const meta = makeElement("div", "ticket-meta");
  meta.append(makeElement("span", "", ticket.teacher_name));
  meta.append(makeElement("span", "", ticket.location));
  const priorityClass = `priority priority-${ticket.priority.toLowerCase()}`;
  meta.append(makeElement("span", priorityClass, `${ticket.priority} priority`));
  if (ticket.assignee) meta.append(makeElement("span", "", `Assigned to ${ticket.assignee}`));
  card.append(meta);

  const actions = makeElement("div", "ticket-actions");
  const statusLabel = makeElement("label", "", "Status");
  const statusSelect = document.createElement("select");
  statusSelect.setAttribute("aria-label", `Status for ticket HD-${ticket.id}`);
  STATUS_OPTIONS.forEach((value) => {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = value;
    option.selected = value === ticket.status;
    statusSelect.append(option);
  });
  statusLabel.append(statusSelect);
  const assigneeLabel = makeElement("label", "", "Assignee");
  const assignee = document.createElement("input");
  assignee.type = "text";
  assignee.maxLength = 100;
  assignee.value = ticket.assignee;
  assignee.placeholder = "Technician name";
  assignee.setAttribute("aria-label", `Assignee for ticket HD-${ticket.id}`);
  assigneeLabel.append(assignee);
  const saveButton = makeElement("button", "", "Save update");
  saveButton.type = "button";
  saveButton.addEventListener("click", async () => {
    saveButton.disabled = true;
    try {
      await api(`/api/tickets/${ticket.id}`, {
        method: "PATCH",
        body: JSON.stringify({ status: statusSelect.value, assignee: assignee.value })
      });
      await refresh();
    } catch (error) {
      saveButton.disabled = false;
      showListState(error.message, true);
    }
  });
  const noteToggle = makeElement("button", "note-toggle", "Add repair note");
  noteToggle.type = "button";
  noteToggle.setAttribute("aria-expanded", "false");
  const noteBox = makeElement("div", "note-box");
  noteBox.hidden = true;
  const noteInput = document.createElement("input");
  noteInput.type = "text";
  noteInput.maxLength = 2000;
  noteInput.placeholder = "Describe work completed or next steps";
  noteInput.setAttribute("aria-label", `Repair note for ticket HD-${ticket.id}`);
  const noteButton = makeElement("button", "", "Add note");
  noteButton.type = "button";
  noteButton.addEventListener("click", async () => {
    if (!noteInput.value.trim()) {
      noteInput.focus();
      return;
    }
    noteButton.disabled = true;
    try {
      await api(`/api/tickets/${ticket.id}`, {
        method: "PATCH",
        body: JSON.stringify({ repair_note: noteInput.value })
      });
      await refresh();
    } catch (error) {
      noteButton.disabled = false;
      showListState(error.message, true);
    }
  });
  noteToggle.addEventListener("click", () => {
    noteBox.hidden = !noteBox.hidden;
    noteToggle.setAttribute("aria-expanded", String(!noteBox.hidden));
    if (!noteBox.hidden) noteInput.focus();
  });
  noteBox.append(noteInput, noteButton);
  actions.append(statusLabel, assigneeLabel, saveButton, noteToggle, noteBox);
  card.append(actions);
  if (ticket.repair_notes) card.append(makeElement("p", "note-list", `Repair notes: ${ticket.repair_notes}`));
  return card;
}

async function loadStats() {
  const { counts, total } = await api("/api/stats");
  document.querySelector("#count-total").textContent = total;
  document.querySelector("#count-open").textContent = counts.Open;
  document.querySelector("#count-progress").textContent = counts["In Progress"];
  document.querySelector("#count-waiting").textContent = counts.Waiting;
  document.querySelector("#count-resolved").textContent = counts.Resolved;
}

async function loadTickets() {
  list.setAttribute("aria-busy", "true");
  const parameters = new URLSearchParams();
  if (statusFilter.value) parameters.set("status", statusFilter.value);
  if (searchInput.value.trim()) parameters.set("q", searchInput.value.trim());
  const query = parameters.toString();
  const { tickets } = await api(`/api/tickets${query ? `?${query}` : ""}`);
  document.querySelector("#queue-count").textContent =
    `${tickets.length} ${tickets.length === 1 ? "request" : "requests"}`;
  if (!tickets.length) {
    showListState(searchInput.value || statusFilter.value
      ? "No requests match your search. Try another term or status."
      : "No requests yet. Submit a request and it will appear here.");
    return;
  }
  list.replaceChildren(...tickets.map(createTicketCard));
  list.setAttribute("aria-busy", "false");
}

async function refresh() {
  try {
    await Promise.all([loadStats(), loadTickets()]);
  } catch (error) {
    showListState(error.message, true);
    document.querySelector("#queue-count").textContent = "";
  }
}

function showFormMessage(message, success) {
  formMessage.textContent = message;
  formMessage.className = `form-message ${success ? "message-success" : "message-error"}`;
  formMessage.hidden = false;
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!form.reportValidity()) return;
  submitButton.disabled = true;
  submitButton.textContent = "Submitting…";
  formMessage.hidden = true;
  const values = Object.fromEntries(new FormData(form).entries());
  try {
    const { ticket, message } = await api("/api/tickets", {
      method: "POST",
      body: JSON.stringify(values)
    });
    form.reset();
    showFormMessage(`${message} Your ticket number is HD-${String(ticket.id).padStart(4, "0")}.`, true);
    statusFilter.value = "";
    searchInput.value = "";
    if (activeSide === "it") await refresh();
  } catch (error) {
    showFormMessage(error.message, false);
  } finally {
    submitButton.disabled = false;
    submitButton.textContent = "Submit request";
  }
});

itSideButton.addEventListener("click", () => setActiveSide("it"));
teacherSideButton.addEventListener("click", () => setActiveSide("teacher"));
newRequestLink.addEventListener("click", (event) => {
  event.preventDefault();
  setActiveSide("teacher");
  document.querySelector("#teacher_name").focus();
});

statusFilter.addEventListener("change", () => {
  loadTickets().catch((error) => showListState(error.message, true));
});
searchInput.addEventListener("input", () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => {
    loadTickets().catch((error) => showListState(error.message, true));
  }, 180);
});

refresh();
