const searchForm = document.querySelector("#search-form");
const query = document.querySelector("#query");
const results = document.querySelector("#results");
const resultCount = document.querySelector("#result-count");
const searchStatus = document.querySelector("#search-status");
const resultTemplate = document.querySelector("#result-template");
const uploadForm = document.querySelector("#upload-form");
const fileInput = document.querySelector("#pdf-files");
const uploadStatus = document.querySelector("#upload-status");
const documentsStatus = document.querySelector("#documents-status");
const documentList = document.querySelector("#document-list");
const documentTemplate = document.querySelector("#document-template");
const csrf = { "X-CSRFToken": uploadForm.elements.csrfmiddlewaretoken.value };
const percent = new Intl.NumberFormat("uz-UZ", { minimumFractionDigits: 1, maximumFractionDigits: 1 });

let documents = [];
let documentsRequest = 0;
let pollTimer;
let activeQuery = "";
let searchController;

async function api(url, options = {}) {
  const response = await fetch(url, options);
  if (response.status === 204) return;
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    throw new Error(data?.file?.[0] || data?.q?.[0] || data?.detail || "So‘rovni bajarib bo‘lmadi.");
  }
  return data;
}

function setMessage(element, message, error = false) {
  element.textContent = message;
  element.hidden = !message;
  element.classList.toggle("error", error);
}

function renderResults(matches) {
  const nodes = matches.map((hit) => {
    const row = resultTemplate.content.firstElementChild.cloneNode(true);
    row.querySelector(".file-name").textContent = hit.file_name;
    row.querySelector(".page-number").textContent = hit.page_number + "-sahifa";
    row.querySelector(".excerpt").textContent = hit.text;
    row.querySelector(".score").textContent = percent.format(hit.similarity) + "%";
    const link = row.querySelector(".pdf-link");
    link.href = hit.pdf_url;
    link.setAttribute("aria-label", hit.file_name + ", " + hit.page_number + "-sahifani ochish");
    return row;
  });
  results.replaceChildren(...nodes);
  results.hidden = nodes.length === 0;
  resultCount.textContent = nodes.length ? nodes.length + " ta natija" : "";
}

function noMatchesMessage() {
  if (documents.some(({ status }) => status === "ready")) return "Natija topilmadi.";
  if (documents.some(({ status }) => ["queued", "indexing"].includes(status))) {
    return "Hujjatlar tayyor bo‘lgach, natijalar shu yerda chiqadi.";
  }
  return "Qidiruvni boshlash uchun PDF yuklang.";
}

async function search(value) {
  searchController?.abort();
  activeQuery = value.trim();
  renderResults([]);
  if (!activeQuery) {
    setMessage(searchStatus, "Qidiruv uchun matn kiriting.", true);
    query.focus();
    return;
  }

  const controller = new AbortController();
  searchController = controller;
  setMessage(searchStatus, "Qidirilmoqda…");
  try {
    const parameters = new URLSearchParams({ q: activeQuery });
    const { results: matches } = await api(searchForm.action + "?" + parameters, {
      signal: controller.signal,
    });
    if (controller.signal.aborted) return;
    renderResults(matches);
    setMessage(searchStatus, matches.length ? "" : noMatchesMessage());
  } catch (error) {
    if (controller.signal.aborted) return;
    const message = error instanceof TypeError ? "Serverga ulanib bo‘lmadi." : error.message;
    setMessage(searchStatus, message, true);
  }
}

function renderDocuments() {
  const rows = documents.map((doc) => {
    const row = documentTemplate.content.firstElementChild.cloneNode(true);
    const link = row.querySelector(".document-link");
    link.textContent = doc.name;
    link.href = "/documents/" + doc.id + "/pdf/";
    const badge = row.querySelector(".badge");
    badge.dataset.status = doc.status;
    badge.textContent = doc.status_label;
    if (doc.page_count) {
      const pageCount = doc.searchable_pages === doc.page_count
        ? doc.page_count + " sahifa"
        : doc.searchable_pages + "/" + doc.page_count + " sahifa qidiriladi";
      row.querySelector(".document-pages").textContent = pageCount;
    }
    setMessage(row.querySelector(".document-error"), doc.error, true);
    const button = row.querySelector(".delete-button");
    button.setAttribute("aria-label", doc.name + " faylini o‘chirish");
    button.addEventListener("click", () => removeDocument(doc, button));
    return row;
  });
  documentList.replaceChildren(...rows);
  documentList.hidden = rows.length === 0;
}

function readyIds(items) {
  return items.filter(({ status }) => status === "ready").map(({ id }) => id).join(",");
}

async function refreshDocuments() {
  clearTimeout(pollTimer);
  const request = ++documentsRequest;
  try {
    const next = await api(uploadForm.action);
    if (request !== documentsRequest) return;
    const readyChanged = readyIds(documents) !== readyIds(next);
    if (JSON.stringify(documents) !== JSON.stringify(next)) {
      documents = next;
      renderDocuments();
    }
    setMessage(documentsStatus, next.length ? "" : "Hali PDF yuklanmagan.");
    if (activeQuery && readyChanged) void search(activeQuery);
    if (next.some(({ status }) => ["queued", "indexing"].includes(status))) {
      pollTimer = setTimeout(refreshDocuments, 1600);
    }
  } catch {
    if (request !== documentsRequest) return;
    setMessage(documentsStatus, "Hujjatlar ro‘yxatini olib bo‘lmadi. Qayta urinilmoqda…", true);
    pollTimer = setTimeout(refreshDocuments, 4000);
  }
}

async function removeDocument(doc, button) {
  if (!window.confirm("“" + doc.name + "” fayli o‘chirilsinmi?")) return;
  button.disabled = true;
  try {
    await api(uploadForm.action + doc.id + "/", { method: "DELETE", headers: csrf });
    setMessage(uploadStatus, "Hujjat o‘chirildi.");
    await refreshDocuments();
  } catch (error) {
    setMessage(uploadStatus, error.message, true);
  } finally {
    button.disabled = false;
  }
}

async function uploadFiles(files) {
  fileInput.disabled = true;
  const errors = [];
  try {
    for (const file of files) {
      setMessage(uploadStatus, file.name + " yuklanmoqda…");
      const formData = new FormData();
      formData.set("file", file);
      try {
        await api(uploadForm.action, { method: "POST", headers: csrf, body: formData });
        await refreshDocuments();
      } catch (error) {
        errors.push(file.name + " — " + error.message);
      }
    }
    setMessage(uploadStatus, errors.join("\n"), errors.length > 0);
  } finally {
    fileInput.disabled = false;
    fileInput.value = "";
  }
}

searchForm.addEventListener("submit", (event) => {
  event.preventDefault();
  void search(query.value);
});
uploadForm.addEventListener("submit", (event) => event.preventDefault());
fileInput.addEventListener("change", () => void uploadFiles(Array.from(fileInput.files)));
void refreshDocuments();
