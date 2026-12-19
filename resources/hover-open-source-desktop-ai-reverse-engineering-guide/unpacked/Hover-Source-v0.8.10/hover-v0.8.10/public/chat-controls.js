import { codexPresets, icon, option, safe } from "./layout.js";

export function codexModelLabel(prefs) {
  return prefs.codex_preset && prefs.codex_preset !== "standard"
    ? codexPresets[prefs.codex_preset]
    : prefs.codex_model || "Codex CLI default";
}

export function codexModelPicker(dialog, prefs, listModels, apply) {
  if (dialog.open) return;
  const current =
    prefs.codex_preset && prefs.codex_preset !== "standard"
      ? prefs.codex_preset
      : prefs.codex_model
        ? `model:${prefs.codex_model}`
        : "default";
  dialog.innerHTML = `<form method="dialog" class="codex-dialog">
    <h2 id="codex-chat-title">Codex model</h2>
    <label for="codex-chat-choice">Model</label>
    <div class="choice"><select id="codex-chat-choice">
      ${option("default", "Codex CLI default")}
      ${option("astra_fast", codexPresets.astra_fast)}
      ${option("sol_ultrafast", codexPresets.sol_ultrafast)}
      ${prefs.codex_model ? option(`model:${prefs.codex_model}`, prefs.codex_model) : ""}
      ${option("custom", "Enter a model ID…")}
    </select>${icon("caret-down")}</div>
    <label hidden>Model ID<input id="codex-chat-custom" maxlength="180" spellcheck="false" autocomplete="off" value="${safe(prefs.codex_model)}"></label>
    <button type="button" class="soft" id="codex-chat-list">Load CLI models</button>
    <p class="dialog-detail" id="codex-chat-note" role="status"></p>
    <div class="button-row"><button class="soft push" type="button" value="cancel">Cancel</button><button class="primary" type="submit" value="apply">Use model</button></div>
  </form>`;
  const form = dialog.querySelector("form");
  const select = form.querySelector("select");
  const custom = form.querySelector("input");
  const load = form.querySelector("#codex-chat-list");
  const note = form.querySelector("#codex-chat-note");
  const save = form.querySelector('[value="apply"]');
  form.querySelector('[value="cancel"]').onclick = () => dialog.close();
  select.value = current;
  select.onchange = () => {
    const isCustom = select.value === "custom";
    custom.closest("label").hidden = !isCustom;
    custom.required = isCustom;
    if (isCustom) custom.focus();
  };
  load.onclick = async () => {
    load.disabled = true;
    note.textContent = "Looking up CLI models…";
    try {
      const { models } = await listModels();
      if (!form.isConnected) return;
      const present = new Set([...select.options].map((item) => item.value));
      for (const name of models || []) {
        const id = `model:${name}`;
        if (!present.has(id)) {
          select.lastElementChild.insertAdjacentHTML(
            "beforebegin",
            option(id, name),
          );
          present.add(id);
        }
      }
      note.textContent = models?.length
        ? ""
        : "The CLI returned no model list. Enter a model ID if you know it.";
    } catch (error) {
      if (form.isConnected) note.textContent = String(error?.message || error);
    } finally {
      load.disabled = false;
    }
  };
  form.onsubmit = async (event) => {
    event.preventDefault();
    if (save.disabled) return;
    const id = select.value;
    save.disabled = true;
    note.textContent = "";
    try {
      if (["astra_fast", "sol_ultrafast"].includes(id))
        await apply("vessel", id);
      else
        await apply(
          "codex_model",
          id === "custom"
            ? custom.value.trim()
            : id.startsWith("model:")
              ? id.slice(6)
              : "",
        );
      dialog.close();
    } catch (error) {
      note.textContent = String(error?.message || error);
    } finally {
      save.disabled = false;
    }
  };
  dialog.setAttribute("aria-labelledby", "codex-chat-title");
  dialog.onclose = () => {
    dialog.removeAttribute("aria-labelledby");
    dialog.replaceChildren();
  };
  dialog.showModal();
}
