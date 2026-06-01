const state = {
  bootstrap: null,
  currentDictionary: null,
  currentDictionarySlug: null,
  records: [],
  sort: { field: null, direction: "asc" },
  modal: { mode: "create", recordId: null },
};

const elements = {
  profile: document.getElementById("profile"),
  dictionaryList: document.getElementById("dictionary-list"),
  dictionaryTitle: document.getElementById("dictionary-title"),
  dictionaryDescription: document.getElementById("dictionary-description"),
  statusPill: document.getElementById("status-pill"),
  recordsHead: document.getElementById("records-head"),
  recordsBody: document.getElementById("records-body"),
  addButton: document.getElementById("add-button"),
  refreshButton: document.getElementById("refresh-button"),
  modalBackdrop: document.getElementById("modal-backdrop"),
  closeModalButton: document.getElementById("close-modal-button"),
  cancelButton: document.getElementById("cancel-button"),
  recordForm: document.getElementById("record-form"),
  formGrid: document.getElementById("form-grid"),
  formError: document.getElementById("form-error"),
  modalTitle: document.getElementById("modal-title"),
  modalSubtitle: document.getElementById("modal-subtitle"),
  saveButton: document.getElementById("save-button"),
};

document.addEventListener("DOMContentLoaded", () => {
  attachEvents();
  void bootstrap();
});

function attachEvents() {
  elements.addButton.addEventListener("click", () => {
    void openModal("create");
  });

  elements.refreshButton.addEventListener("click", () => {
    void refreshCurrentDictionary();
  });

  elements.closeModalButton.addEventListener("click", closeModal);
  elements.cancelButton.addEventListener("click", closeModal);
  elements.recordForm.addEventListener("submit", handleSubmit);

  elements.modalBackdrop.addEventListener("click", (event) => {
    if (event.target === elements.modalBackdrop) {
      closeModal();
    }
  });
}

async function bootstrap() {
  setStatus("Загружаю список справочников...");
  try {
    state.bootstrap = await requestJson("/api/bootstrap");
    renderProfile(state.bootstrap.profile);
    renderDictionaryList();

    const firstDictionary = state.bootstrap.dictionaries[0];
    if (firstDictionary) {
      await selectDictionary(firstDictionary.slug);
    } else {
      setStatus("Справочники не найдены.");
    }
  } catch (error) {
    setStatus(error.message || "Не удалось загрузить приложение.");
  }
}

function renderProfile(profile) {
  elements.profile.innerHTML = `
    <p class="eyebrow">Исполнитель</p>
    <h2>${escapeHtml(profile.full_name)}</h2>
    <p class="student-meta">Курс: ${escapeHtml(profile.course)}</p>
    <p class="student-meta">Группа: ${escapeHtml(profile.group)}</p>
    <p class="student-meta">Год: ${escapeHtml(profile.year)}</p>
  `;
}

function renderDictionaryList() {
  elements.dictionaryList.innerHTML = "";

  state.bootstrap.dictionaries.forEach((dictionary) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "dictionary-button";
    if (dictionary.slug === state.currentDictionarySlug) {
      button.classList.add("is-active");
    }
    button.innerHTML = `
      <strong>${escapeHtml(dictionary.title)}</strong>
      <span>${escapeHtml(dictionary.description)}</span>
    `;
    button.addEventListener("click", () => {
      void selectDictionary(dictionary.slug);
    });
    elements.dictionaryList.appendChild(button);
  });
}

async function selectDictionary(slug) {
  state.currentDictionarySlug = slug;
  renderDictionaryList();
  setStatus("Загружаю метаданные справочника...");

  state.currentDictionary = (
    await requestJson(`/api/dictionaries/${encodeURIComponent(slug)}`)
  ).dictionary;
  state.sort = {
    field: state.currentDictionary.default_sort_field,
    direction: "asc",
  };

  renderDictionaryHeader();
  await loadRecords();
}

async function refreshCurrentDictionary() {
  if (!state.currentDictionarySlug) {
    return;
  }
  await selectDictionary(state.currentDictionarySlug);
}

function renderDictionaryHeader() {
  const dictionary = state.currentDictionary;
  elements.dictionaryTitle.textContent = dictionary.title;
  elements.dictionaryDescription.textContent = dictionary.description;
}

async function loadRecords() {
  const dictionary = state.currentDictionary;
  if (!dictionary) {
    return;
  }

  setStatus(`Загружаю записи справочника «${dictionary.title}»...`);
  const params = new URLSearchParams({
    sort: state.sort.field,
    direction: state.sort.direction,
  });
  const payload = await requestJson(
    `/api/dictionaries/${encodeURIComponent(dictionary.slug)}/records?${params.toString()}`
  );
  state.records = payload.records;
  state.sort = payload.sort;
  renderTable();
  setStatus(`Справочник «${dictionary.title}»: ${formatRecordCount(state.records.length)}.`);
}

function renderTable() {
  const dictionary = state.currentDictionary;
  const visibleFields = dictionary.fields.filter((field) => field.show_in_list);

  elements.recordsHead.innerHTML = "";
  elements.recordsBody.innerHTML = "";

  const headRow = document.createElement("tr");
  visibleFields.forEach((field) => {
    const th = document.createElement("th");
    const sortButton = document.createElement("button");
    sortButton.type = "button";
    sortButton.className = "sort-button";
    sortButton.innerHTML = `
      <span>${escapeHtml(field.title)}</span>
      <span class="sort-marker">${resolveSortMarker(field.field_key)}</span>
    `;
    sortButton.addEventListener("click", () => {
      void toggleSort(field.field_key);
    });
    th.appendChild(sortButton);
    headRow.appendChild(th);
  });

  const actionsHead = document.createElement("th");
  actionsHead.textContent = "Действия";
  headRow.appendChild(actionsHead);
  elements.recordsHead.appendChild(headRow);

  if (!state.records.length) {
    const row = document.createElement("tr");
    row.className = "empty-row";
    const cell = document.createElement("td");
    cell.colSpan = visibleFields.length + 1;
    cell.innerHTML = `
      <div class="empty-copy">
        <strong>Пока нет записей</strong>
        Добавьте первую запись через кнопку «Добавить запись».
      </div>
    `;
    row.appendChild(cell);
    elements.recordsBody.appendChild(row);
    return;
  }

  state.records.forEach((record) => {
    const row = document.createElement("tr");

    visibleFields.forEach((field) => {
      const cell = document.createElement("td");
      const value = record.display_values[field.field_key];
      cell.textContent = value;
      if (field.input_type === "textarea") {
        cell.classList.add("cell-textarea");
      }
      row.appendChild(cell);
    });

    const actions = document.createElement("td");
    actions.className = "actions-cell";

    actions.appendChild(makeActionButton("Просмотр", () => openModal("view", record.id)));
    actions.appendChild(makeActionButton("Изменить", () => openModal("edit", record.id)));
    actions.appendChild(
      makeActionButton(
        "Удалить",
        () => deleteRecord(record.id),
        { danger: true }
      )
    );

    row.appendChild(actions);
    elements.recordsBody.appendChild(row);
  });
}

function makeActionButton(label, handler, options = {}) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "table-action";
  if (options.danger) {
    button.classList.add("danger");
  }
  button.textContent = label;
  button.addEventListener("click", () => {
    void handler();
  });
  return button;
}

function resolveSortMarker(fieldKey) {
  if (state.sort.field !== fieldKey) {
    return "↕";
  }
  return state.sort.direction === "asc" ? "↑" : "↓";
}

async function toggleSort(fieldKey) {
  if (state.sort.field === fieldKey) {
    state.sort.direction = state.sort.direction === "asc" ? "desc" : "asc";
  } else {
    state.sort.field = fieldKey;
    state.sort.direction = "asc";
  }
  await loadRecords();
}

async function openModal(mode, recordId = null) {
  await ensureFreshDictionaryMetadata();
  state.modal = { mode, recordId };
  clearFormError();
  clearFieldErrors();

  const record = recordId
    ? (await requestJson(
        `/api/dictionaries/${encodeURIComponent(state.currentDictionary.slug)}/records/${recordId}`
      )).record
    : null;

  renderModal(mode, record);
  elements.modalBackdrop.classList.remove("hidden");
}

function closeModal() {
  elements.modalBackdrop.classList.add("hidden");
  elements.recordForm.reset();
  clearFormError();
  clearFieldErrors();
}

function renderModal(mode, record) {
  const dictionary = state.currentDictionary;
  const labels = {
    create: {
      title: `Новая запись: ${dictionary.title}`,
      subtitle: "Заполните поля формы и сохраните запись.",
      saveText: "Создать запись",
    },
    edit: {
      title: `Редактирование: ${dictionary.title}`,
      subtitle: "Измените значения и сохраните обновление.",
      saveText: "Сохранить изменения",
    },
    view: {
      title: `Просмотр: ${dictionary.title}`,
      subtitle: "Форма открыта в режиме чтения.",
      saveText: "Сохранить",
    },
  };

  const config = labels[mode];
  elements.modalTitle.textContent = config.title;
  elements.modalSubtitle.textContent = config.subtitle;
  elements.saveButton.textContent = config.saveText;
  elements.saveButton.classList.toggle("hidden", mode === "view");
  elements.cancelButton.textContent = mode === "view" ? "Закрыть" : "Отмена";

  elements.formGrid.innerHTML = "";

  dictionary.fields.forEach((field) => {
    const wrapper = document.createElement("div");
    wrapper.className = "field";
    if (field.input_type === "textarea") {
      wrapper.classList.add("field-wide");
    }

    const label = document.createElement("label");
    label.className = "field-label";
    label.setAttribute("for", `field-${field.field_key}`);
    label.textContent = field.title;
    wrapper.appendChild(label);

    const control = buildControl(field, record, mode);
    wrapper.appendChild(control);

    if (field.help_text) {
      const hint = document.createElement("p");
      hint.className = "field-help";
      hint.textContent = field.help_text;
      wrapper.appendChild(hint);
    }

    const errorNode = document.createElement("div");
    errorNode.className = "field-error";
    errorNode.dataset.fieldError = field.field_key;
    wrapper.appendChild(errorNode);

    elements.formGrid.appendChild(wrapper);
  });
}

function buildControl(field, record, mode) {
  const fieldId = `field-${field.field_key}`;
  const disabled = mode === "view";
  const currentValue = record ? record.values[field.field_key] : "";

  if (field.input_type === "textarea") {
    const textarea = document.createElement("textarea");
    textarea.id = fieldId;
    textarea.name = field.field_key;
    textarea.className = "field-control";
    textarea.rows = 5;
    textarea.required = field.required;
    textarea.disabled = disabled;
    textarea.value = currentValue ?? "";
    return textarea;
  }

  if (field.input_type === "select") {
    const select = document.createElement("select");
    select.id = fieldId;
    select.name = field.field_key;
    select.className = "field-control";
    select.disabled = disabled;

    const emptyOption = document.createElement("option");
    emptyOption.value = "";
    emptyOption.textContent = field.required ? "Выберите значение" : "Не выбрано";
    select.appendChild(emptyOption);

    field.options.forEach((option) => {
      const optionNode = document.createElement("option");
      optionNode.value = String(option.id);
      optionNode.textContent = option.label;
      if (currentValue !== null && String(currentValue) === String(option.id)) {
        optionNode.selected = true;
      }
      select.appendChild(optionNode);
    });
    return select;
  }

  const input = document.createElement("input");
  input.id = fieldId;
  input.name = field.field_key;
  input.className = "field-control";
  input.required = field.required;
  input.disabled = disabled;

  if (field.data_type === "date") {
    input.type = "date";
  } else if (field.data_type === "integer") {
    input.type = "number";
    input.step = "1";
  } else if (field.data_type === "decimal") {
    input.type = "number";
    input.step = buildStep(field.decimal_places);
  } else {
    input.type = "text";
  }

  input.value = currentValue ?? "";
  return input;
}

function buildStep(decimalPlaces) {
  if (!decimalPlaces || decimalPlaces < 1) {
    return "0.01";
  }
  return `0.${"0".repeat(decimalPlaces - 1)}1`;
}

async function ensureFreshDictionaryMetadata() {
  const payload = await requestJson(
    `/api/dictionaries/${encodeURIComponent(state.currentDictionarySlug)}`
  );
  state.currentDictionary = payload.dictionary;
  renderDictionaryHeader();
  renderDictionaryList();
}

async function handleSubmit(event) {
  event.preventDefault();
  if (state.modal.mode === "view") {
    closeModal();
    return;
  }

  clearFormError();
  clearFieldErrors();

  const payload = Object.fromEntries(new FormData(elements.recordForm).entries());
  const baseUrl = `/api/dictionaries/${encodeURIComponent(state.currentDictionary.slug)}/records`;
  const isEdit = state.modal.mode === "edit";
  const url = isEdit ? `${baseUrl}/${state.modal.recordId}` : baseUrl;
  const method = isEdit ? "PUT" : "POST";

  elements.saveButton.disabled = true;

  try {
    await requestJson(url, {
      method,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    closeModal();
    await refreshCurrentDictionary();
  } catch (error) {
    if (error.errors) {
      showFieldErrors(error.errors);
    }
    showFormError(error.message || "Не удалось сохранить запись.");
  } finally {
    elements.saveButton.disabled = false;
  }
}

async function deleteRecord(recordId) {
  const confirmed = window.confirm(
    "Удалить запись из справочника? Данные будут скрыты из интерфейса, но физически не пропадут из базы."
  );
  if (!confirmed) {
    return;
  }

  await requestJson(
    `/api/dictionaries/${encodeURIComponent(state.currentDictionary.slug)}/records/${recordId}`,
    { method: "DELETE" }
  );
  await refreshCurrentDictionary();
}

function showFormError(message) {
  elements.formError.textContent = message;
  elements.formError.classList.remove("hidden");
}

function clearFormError() {
  elements.formError.textContent = "";
  elements.formError.classList.add("hidden");
}

function showFieldErrors(errors) {
  Object.entries(errors).forEach(([fieldKey, message]) => {
    const node = elements.formGrid.querySelector(`[data-field-error="${fieldKey}"]`);
    if (node) {
      node.textContent = message;
    }
  });
}

function clearFieldErrors() {
  elements.formGrid.querySelectorAll("[data-field-error]").forEach((node) => {
    node.textContent = "";
  });
}

function setStatus(message) {
  elements.statusPill.textContent = message;
}

function formatRecordCount(count) {
  if (count % 10 === 1 && count % 100 !== 11) {
    return `${count} запись`;
  }
  if ([2, 3, 4].includes(count % 10) && ![12, 13, 14].includes(count % 100)) {
    return `${count} записи`;
  }
  return `${count} записей`;
}

async function requestJson(url, options = {}) {
  const response = await fetch(url, options);
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    const error = new Error(payload.message || "Ошибка запроса.");
    error.errors = payload.errors || null;
    throw error;
  }
  return payload;
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}
