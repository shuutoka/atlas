const $ = (s) => document.querySelector(s);
const key = location.hash.slice(1) || sessionStorage.atlasKey;
sessionStorage.atlasKey = key;
history.replaceState(null, "", location.pathname);
const names = {
  id: "Identifiant",
  name: "Nom",
  aliases: "Alias",
  continent: "Continent",
  country: "Pays",
  region: "Région",
  subregion: "Sous-région",
  lat: "Latitude",
  lon: "Longitude",
  altitude: "Altitude (m)",
  status: "Activité",
  kind: "Pictogramme",
  morphology: "Morphologies",
  style: "Styles volcaniques",
  context: "Contextes géologiques",
  tags: "Tags",
  age: "Âge",
  period: "Période",
  eruption: "Dernière éruption",
  description: "Description publique",
  notes: "Notes privées",
  published: "Publiée",
  review: "À vérifier",
  incomplete: "À compléter",
  updated: "Dernière modification",
  parent: "Édifice parent",
};
const statuses = ["Actif", "Dormant", "Éteint", "Incertain", "Inconnu"];
const kinds = ["Volcan", "Maar", "Montagne", "Croix", "Source chaude"];
const arrays = ["aliases", "morphology", "style", "context", "tags"];
const flags = ["published", "review", "incomplete"];
const numbers = ["lat", "lon", "altitude"];
const checks = {
  sans_nom: "Sans nom",
  sans_description: "Sans description",
  sans_sources: "Sans sources",
  coordonnees: "Coordonnées invalides",
  identiques: "Coordonnées identiques",
  doublons: "Noms identiques à vérifier",
  localites: "Sans variable géographique",
  inconnus: "Statut inconnu",
  incomplets: "À compléter",
  a_verifier: "À vérifier",
  non_classes: "Sans dossier",
  orphelins: "Parent absent ou supprimé",
  images: "Images locales manquantes",
  publies: "Publiées",
  brouillons: "Brouillons",
};
const tabs = {
  Général: ["name", "aliases", "status", "kind", "published"],
  Variables: [],
  Volcanologie: ["age", "period", "eruption"],
  Description: ["description"],
  "Sous-édifices": [],
  Sources: [],
  Images: [],
  Avancé: ["review", "incomplete", "notes"],
};
const el = (tag, text = "") =>
  Object.assign(document.createElement(tag), { textContent: text });
const button = (label, fn) => {
  const b = el("button", label);
  b.type = "button";
  b.onclick = () => Promise.resolve().then(fn).catch(fail);
  return b;
};
const options = (items, value = "") => {
  const s = el("select");
  for (const [id, name] of items) s.add(new Option(name, id));
  if ([...s.options].some((o) => o.value === String(value ?? "")))
    s.value = value ?? "";
  return s;
};
function label(text, input) {
  const l = el("label", text);
  input.setAttribute("aria-label", text);
  l.append(input);
  return l;
}
function textInput(value = "", type = "text") {
  const i = el("input");
  i.type = type;
  i.value = value ?? "";
  return i;
}
function download(name, text) {
  const a = el("a");
  a.href = URL.createObjectURL(
    new Blob([text], { type: "text/plain;charset=utf-8" }),
  );
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
let prefs = {
  folder: null,
  scope: "folder",
  recursive: true,
  sort: "name",
  descending: false,
  columns: ["name", "status", "kind", "lat", "lon"],
  expanded: [],
  view: "list",
  theme: "system",
};
let config = await api("settings");
Object.assign(prefs, config.appearance);
prefs.columns = prefs.columns.filter((name) => !["country", "region", "continent", "subregion"].includes(name));
let siteStatus = {},
  saveQueue = Promise.resolve();
let meta,
  rows = [],
  total = 0,
  offset = 0,
  selected = new Set(),
  current = null,
  dirty = false,
  activeTab = "Général",
  trashView = false,
  diagnostic = "",
  clipboard = null,
  requestSerial = 0,
  anchor = 0;
function savePrefs() {
  const snapshot = structuredClone(prefs);
  saveQueue = saveQueue
    .catch(() => {})
    .then(() => api("appearance", { values: snapshot }))
    .catch(fail);
}
function notice(text) {
  $("#notice").textContent = text;
}
let unloading = false;
window.addEventListener("pagehide", () => {
  unloading = true;
  clearTimeout(searchTimer);
});
function fail(e) {
  if (unloading) return;
  notice(e.message || String(e));
  console.error(e);
}
window.onunhandledrejection = (e) => fail(e.reason);
function leave() {
  return !dirty || confirm("Abandonner les modifications non enregistrées ?");
}
window.onbeforeunload = (e) => {
  if (dirty) {
    e.preventDefault();
    e.returnValue = "";
  }
};
async function api(cmd, data = {}) {
  const save = cmd === "save";
  if (save) cmd = "save_site";
  const response = await fetch("/api", {
    method: "POST",
    headers: { "X-Atlas-Key": key, "Content-Type": "application/json" },
    body: JSON.stringify({ cmd, ...data }),
  });
  const result = await response.json();
  if (!response.ok) throw Error(result.error);
  if (save) {
    if (result.value.sync && !result.value.sync.ok)
      notice("Base enregistrée · " + result.value.sync.error);
    return result.value.local;
  }
  return result.value;
}
function modal(title) {
  $("#dialogTitle").textContent = title;
  $("#dialogBody").replaceChildren();
  if (!$("#dialog").open) $("#dialog").showModal();
  return $("#dialogBody");
}
$("#close").onclick = () => $("#dialog").close();
function folderName(id) {
  return meta.folders.find((x) => x.id === id)?.name || "Sans dossier";
}
function folderOptions(value, allowRoot = true) {
  return options(
    [
      ...(allowRoot ? [["", "Sans dossier"]] : []),
      ...meta.folders
        .filter((x) => !x.deleted)
        .map((x) => [x.id, folderPath(x.id)]),
    ],
    value,
  );
}
function folderPath(id) {
  let p = meta.folders.find((x) => x.id === id),
    parts = [],
    seen = new Set();
  while (p && !seen.has(p.id)) {
    seen.add(p.id);
    parts.unshift(p.name);
    p = meta.folders.find((x) => x.id === p.parent);
  }
  return parts.join(" / ");
}
function query() {
  return {
    folder: prefs.scope === "global" ? null : prefs.folder,
    recursive: prefs.recursive,
    q: $("#search").value,
    diagnostic,
    trash: trashView,
    sort: prefs.sort,
    descending: prefs.descending,
    offset,
    limit: 100,
  };
}
async function refresh(reset = false) {
  const seq = ++requestSerial;
  if (reset) offset = 0;
  const [info, list] = await Promise.all([api("info"), api("query", query())]);
  if (seq !== requestSerial) return;
  meta = info;
  rows = list.rows;
  total = list.total;
  if (offset >= total && offset > 0) {
    offset = Math.max(0, Math.floor((total - 1) / 100) * 100);
    return refresh();
  }
  $("#undo").disabled = !meta.undo;
  $("#redo").disabled = !meta.redo;
  renderTree();
  renderTable();
  switchView();
  await updateStatus();
}
async function changed(message = "Modifications enregistrées") {
  await refresh();
  notice(siteStatus.error ? "Base enregistrée · " + siteStatus.error : message);
  if (current && !dirty) {
    try {
      current = await api("detail", { id: current.id });
      dirty = false;
      renderEditor();
    } catch {
      current = null;
      $("#editor").replaceChildren();
    }
  }
}
function selectFolder(id) {
  if (!leave()) return;
  current = null;
  dirty = false;
  ++openRecord.serial;
  $("#editor").replaceChildren(el("h2", "Choisissez une fiche"));
  prefs.folder = id;
  prefs.scope = "folder";
  $("#scope").value = "folder";
  trashView = false;
  diagnostic = "";
  $("#filter").value = "";
  selected.clear();
  savePrefs();
  refresh(true)
    .then(() => {
      if (id)
        document
          .querySelector('.treeRow[data-id="' + CSS.escape(id) + '"]')
          ?.focus({ preventScroll: true });
    })
    .catch(fail);
}
function renderTree() {
  $("#roots").replaceChildren(
    button("Tout le projet", () => {
      prefs.scope = "global";
      prefs.folder = null;
      $("#scope").value = "global";
      trashView = false;
      diagnostic = "";
      $("#filter").value = "";
      savePrefs();
      refresh(true);
    }),
    button("Sans dossier", () => selectFolder("unfiled")),
  );
  for (const root of $("#roots").children) {
    root.ondragover = (e) => e.preventDefault();
    root.ondrop = (e) => drop(e, null);
  }
  const container = $("#tree");
  container.replaceChildren();
  const search = $("#folderSearch").value.toLocaleLowerCase();
  const folders = meta.folders.filter((f) =>
    trashView ? !!f.deleted : !f.deleted,
  );
  const byparent = new Map();
  for (const f of folders) {
    if (!byparent.has(f.parent)) byparent.set(f.parent, []);
    byparent.get(f.parent).push(f);
  }
  const render = (f, depth) => {
    const row = el("div");
    row.className = "treeRow" + (prefs.folder === f.id ? " active" : "");
    row.style.paddingLeft = depth * 13 + "px";
    row.dataset.id = f.id;
    row.tabIndex = 0;
    row.draggable = !f.deleted;
    const expanded = prefs.expanded.includes(f.id);
    const toggle = button(
      byparent.get(f.id)?.length || f.count ? (expanded ? "▾" : "▸") : "·",
      () => {
        prefs.expanded = expanded
          ? prefs.expanded.filter((x) => x !== f.id)
          : [...prefs.expanded, f.id];
        savePrefs();
        renderTree();
      },
    );
    toggle.onclick = (e) => {
      e.stopPropagation();
      prefs.expanded = expanded
        ? prefs.expanded.filter((x) => x !== f.id)
        : [...prefs.expanded, f.id];
      savePrefs();
      renderTree();
    };
    const name = el("span", f.name);
    const icon = el("span", "📁");
    icon.setAttribute("aria-hidden", "true");
    icon.className = "folderIcon";
    row.append(icon);
    name.className = "name";
    row.title = folderPath(f.id);
    const count = el("span", f.count);
    count.className = "number";
    row.append(toggle, name, count);
    row.onclick = () => {
      if (f.deleted) folderMenu(f);
      else selectFolder(f.id);
    };
    row.onkeydown = (e) => folderKeys(e, f);
    row.oncontextmenu = (e) => {
      e.preventDefault();
      folderMenu(f, e);
    };
    row.ondragstart = (e) =>
      e.dataTransfer.setData(
        "application/x-atlas",
        JSON.stringify({ type: "folder", id: f.id }),
      );
    row.ondragover = (e) => e.preventDefault();
    row.ondrop = (e) => drop(e, f.id);
    container.append(row);
    if (!search && expanded) {
      for (const child of byparent.get(f.id) || []) render(child, depth + 1);
      if (!trashView && f.count) {
        const box = el("div");
        box.className = "treeLeaves";
        box.style.paddingLeft = (depth + 1) * 13 + "px";
        container.append(box);
        listLeaves(box, f);
      }
    }
  };
  if (search)
    for (const f of folders.filter((x) =>
      x.name.toLocaleLowerCase().includes(search),
    ))
      render(f, 0);
  else
    for (const f of folders.filter(
      (x) => !folders.some((p) => p.id === x.parent),
    ))
      render(f, 0);
  if (!trashView && !search && prefs.folder === "unfiled") {
    const box = el("div");
    box.className = "treeLeaves";
    container.append(box);
    listLeaves(box, { id: "unfiled" });
  }
  $("#folderTitle").textContent = trashView
    ? "Corbeille"
    : prefs.scope === "global"
      ? "Tout le projet"
      : folderName(prefs.folder);
}
function context(e, actions) {
  const host = $("#context");
  host.replaceChildren(
    ...actions.map(([name, fn]) =>
      button(name, () => {
        host.hidden = true;
        return fn();
      }),
    ),
  );
  host.hidden = false;
  host.style.left = Math.min(e?.clientX ?? 180, innerWidth - 240) + "px";
  host.style.top =
    Math.min(e?.clientY ?? 100, innerHeight - host.offsetHeight - 35) + "px";
}
document.addEventListener("pointerdown", (e) => {
  if (!$("#context").contains(e.target)) $("#context").hidden = true;
});
function folderMenu(f, e) {
  if (f.deleted) {
    context(e, [
      [
        "Restaurer le dossier",
        async () => {
          await api("folder", { action: "restore", id: f.id });
          await changed();
        },
      ],
    ]);
    return;
  }
  context(e, [
    ["Nouvelle fiche", () => quickCreate(f.id)],
    ["Nouveau sous-dossier", () => folderDialog("create", f.id)],
    ["Renommer / propriétés", () => folderDialog("properties", f.id)],
    ["Déplacer", () => folderDestination("move", f.id)],
    ...[["up", "Monter"], ["down", "Descendre"]].map(([action, title]) => [
      title, async () => { await api("folder", { action, id: f.id }); await changed(); },
    ]),
    ["Dupliquer", () => folderDestination("duplicate", f.id)],
    ["Fusionner", () => folderDestination("merge", f.id)],
    [
      "Couper",
      () => {
        clipboard = { type: "folder", id: f.id, cut: true };
        notice("Dossier coupé");
      },
    ],
    [
      "Copier",
      () => {
        clipboard = { type: "folder", id: f.id, cut: false };
        notice("Dossier copié");
      },
    ],
    ["Coller ici", () => pasteObjects(f.id)],
    [
      "Modification en masse",
      async () =>
        bulkDialog(await api("ids", { folder: f.id, recursive: true })),
    ],
    [
      "Exporter le dossier",
      () => exportSelection({ query: { folder: f.id, recursive: true } }),
    ],
    ["Supprimer…", () => removeFolder(f)],
  ]);
}
function folderDialog(action, id = null) {
  const f = meta.folders.find((x) => x.id === id);
  const host = modal(
    action === "create" ? "Créer un dossier" : "Propriétés du dossier",
  );
  const fields = el("div");
  fields.className = "fields";
  const name = textInput(action === "create" ? "" : f.name);
  name.required = true;
  const parent = folderOptions(action === "create" ? id : f.parent);
  parent.options[0].textContent = "Racine";
  fields.append(label("Nom", name), label("Dossier parent", parent));
  host.append(
    fields,
    button("Enregistrer", async () => {
      const savedFolder = await api("folder", {
        action,
        id: action === "create" ? null : id,
        parent: parent.value || null,
        name: name.value,
      });
      if (action === "create") {
        prefs.expanded = [
          ...new Set([...prefs.expanded, parent.value].filter(Boolean)),
        ];
        prefs.scope = "folder";
        prefs.folder = savedFolder;
        $("#scope").value = "folder";
        savePrefs();
      }
      $("#dialog").close();
      await changed();
    }),
  );
}
function folderDestination(action, id) {
  const host = modal(
    {
      move: "Déplacer le dossier",
      duplicate: "Dupliquer le dossier",
      merge: "Fusionner le dossier",
    }[action],
  );
  const target = folderOptions(null, action !== "merge");
  if (action !== "merge") target.options[0].textContent = "Racine";
  host.append(
    label("Destination", target),
    button("Valider", async () => {
      await api("folder", {
        action,
        id,
        parent: target.value || null,
        target: target.value || null,
      });
      $("#dialog").close();
      await changed();
    }),
  );
}
async function drop(e, folder) {
  e.preventDefault();
  e.stopPropagation();
  try {
    const data = JSON.parse(e.dataTransfer.getData("application/x-atlas"));
    if (data.type === "folder")
      await api("folder", { action: "move", id: data.id, parent: folder });
    else await api("bulk", { ids: data.ids, folder });
    await changed("Déplacement terminé");
  } catch (error) {
    fail(error);
  }
}
async function pasteObjects(folder) {
  if (!clipboard)
    throw Error("Copiez ou coupez d’abord un dossier ou une sélection.");
  if (clipboard.type === "folder")
    await api("folder", {
      action: clipboard.cut ? "move" : "duplicate",
      id: clipboard.id,
      parent: folder,
    });
  else
    await api(clipboard.cut ? "bulk" : "duplicate", {
      ids: clipboard.ids,
      folder,
    });
  if (clipboard.cut) clipboard = null;
  await changed("Collage terminé");
}
function display(v, k) {
  if (flags.includes(k)) return v ? "Oui" : "Non";
  if (k === "updated") return new Date(v).toLocaleString("fr-FR");
  return v ?? "";
}
function renderTable() {
  const columns = prefs.view === "list" ? ["name", "status"] : prefs.columns;
  const head = $("#table thead");
  head.replaceChildren();
  const tr = el("tr");
  const check = el("th");
  const all = textInput("", "checkbox");
  all.checked = rows.length > 0 && rows.every((r) => selected.has(r.id));
  all.onchange = () => {
    rows.forEach((r) =>
      all.checked ? selected.add(r.id) : selected.delete(r.id),
    );
    renderTable();
  };
  check.append(all);
  tr.append(check);
  for (const field of columns) {
    const th = el(
      "th",
      names[field] +
        (prefs.sort === field ? (prefs.descending ? " ▾" : " ▴") : ""),
    );
    th.dataset.field = field;
    th.style.width = (prefs.widths?.[field] || 140) + "px";
    th.onclick = (e) => {
      if (e.offsetX > th.clientWidth - 14) return;
      prefs.descending = prefs.sort === field ? !prefs.descending : false;
      prefs.sort = field;
      savePrefs();
      refresh();
    };
    th.onpointerup = () => {
      prefs.widths ??= {};
      prefs.widths[field] = th.offsetWidth;
      savePrefs();
    };
    tr.append(th);
  }
  head.append(tr);
  const body = $("#table tbody");
  body.replaceChildren();
  rows.forEach((r, index) => {
    const row = el("tr");
    row.dataset.id = r.id;
    row.classList.toggle("selected", selected.has(r.id));
    row.draggable = !trashView;
    const cb = textInput("", "checkbox");
    cb.checked = selected.has(r.id);
    cb.onclick = (e) => e.stopPropagation();
    cb.onchange = () => {
      cb.checked ? selected.add(r.id) : selected.delete(r.id);
      renderTable();
    };
    const first = el("td");
    first.append(cb);
    row.append(first);
    columns.forEach((field, col) => {
      const td = el(
        "td",
        field === "name" && !r.name ? r.id : display(r[field], field),
      );
      td.dataset.field = field;
      td.title = String(display(r[field], field));
      td.ondblclick = (e) => {
        e.stopPropagation();
        if (!trashView && !["id", "updated"].includes(field))
          inlineEdit(td, r, field, index, col);
      };
      row.append(td);
    });
    row.onclick = (e) => {
      if (e.target.closest("input,select")) return;
      if (e.shiftKey) {
        const from = Math.min(anchor, index),
          to = Math.max(anchor, index);
        for (let i = from; i <= to; i++) selected.add(rows[i].id);
      } else if (e.ctrlKey || e.metaKey) {
        selected.has(r.id) ? selected.delete(r.id) : selected.add(r.id);
        anchor = index;
      } else {
        selected = new Set([r.id]);
        anchor = index;
        openRecord(r.id);
      }
      reflectSelection();
    };
    row.oncontextmenu = (e) => {
      e.preventDefault();
      if (!selected.has(r.id)) selected = new Set([r.id]);
      renderTable();
      recordMenu(r, e);
    };
    row.ondragstart = (e) => {
      if (!selected.has(r.id)) selected = new Set([r.id]);
      e.dataTransfer.setData(
        "application/x-atlas",
        JSON.stringify({ type: "elements", ids: [...selected] }),
      );
    };
    body.append(row);
  });
  $("#count").textContent = total
    ? Math.min(offset + 1, total) +
      "–" +
      Math.min(offset + rows.length, total) +
      " sur " +
      total +
      " fiches"
    : "Aucune fiche";
  $("#selectedCount").textContent = selected.size
    ? selected.size + " sélectionnées"
    : "";
  $("#previous").disabled = offset === 0;
  $("#next").disabled = offset + 100 >= total;
  $("#delete").textContent = trashView ? "Restaurer" : "Corbeille";
}
function reflectSelection() {
  for (const row of document.querySelectorAll("#table tbody tr")) {
    row.classList.toggle("selected", selected.has(row.dataset.id));
    row.querySelector("input[type=checkbox]").checked = selected.has(
      row.dataset.id,
    );
  }
  $("#table thead input[type=checkbox]").checked =
    rows.length > 0 && rows.every((r) => selected.has(r.id));
  $("#selectedCount").textContent = selected.size
    ? selected.size + " sélectionnées"
    : "";
}

function recordMenu(r, e) {
  const ids = [...selected];
  if (trashView) {
    context(e, [
      [
        "Restaurer",
        async () => {
          await api("restore", { ids });
          selected.clear();
          await changed();
        },
      ],
      [
        "Supprimer définitivement",
        async () => {
          if (
            prompt(
              "Cette action vide les fiches sélectionnées. L’historique Annuler/Rétablir sera effacé. Les sauvegardes et les fichiers KML originaux restent disponibles. Saisissez SUPPRIMER.",
            ) === "SUPPRIMER"
          ) {
            await api("purge", { ids, confirm: "SUPPRIMER" });
            selected.clear();
            await changed();
          }
        },
      ],
    ]);
    return;
  }
  context(e, [
    ["Modifier", () => openRecord(r.id)],
    ["Modifier le lot", () => bulkDialog(ids)],
    [
      "Dupliquer",
      async () => {
        const keys = await api("duplicate", { ids });
        await changed();
        await openRecord(keys[0]);
      },
    ],
    ["Déplacer", () => moveDialog(ids)],
    [
      "Couper",
      () => {
        clipboard = { type: "elements", ids, cut: true };
        notice("Sélection coupée");
      },
    ],
    [
      "Copier",
      () => {
        clipboard = { type: "elements", ids, cut: false };
        notice("Sélection copiée");
      },
    ],
    ["Ajouter un sous-édifice", () => quickCreate(r.folder_id, r.id)],
    [
      "Ouvrir les coordonnées",
      () =>
        window.open(
          "https://www.openstreetmap.org/?mlat=" +
            r.lat +
            "&mlon=" +
            r.lon +
            "#map=12/" +
            r.lat +
            "/" +
            r.lon,
          "_blank",
          "noopener",
        ),
    ],
    ["Changer le statut", () => bulkDialog(ids)],
    ["Publier", () => confirmBulk({ ids, patch: { published: true } })],
    ["Dépublier", () => confirmBulk({ ids, patch: { published: false } })],
    ["Supprimer", () => deleteSelected(ids)],
  ]);
}
async function deleteSelected(ids = [...selected]) {
  if (!ids.length) throw Error("Sélectionnez des fiches.");
  if (!leave()) return;
  if (
    confirm(
      "Mettre " +
        ids.length +
        " fiches et leurs sous-édifices dans la corbeille ?",
    )
  ) {
    await api("delete", { ids });
    selected.clear();
    current = null;
    dirty = false;
    $("#editor").replaceChildren();
    await changed();
  }
}
function moveDialog(ids = [...selected]) {
  if (!ids.length) throw Error("Sélectionnez des fiches.");
  const host = modal("Déplacer " + ids.length + " fiches"),
    folder = folderOptions(prefs.folder);
  host.append(
    folder,
    button("Voir l’aperçu", () =>
      confirmBulk({ ids, folder: folder.value || null }),
    ),
  );
}
function inlineEdit(td, row, field, index, col) {
  if (!leave()) return;
  td.classList.add("editing");
  const input =
    field === "status"
      ? options(
          statuses.map((x) => [x, x]),
          row[field],
        )
      : field === "kind"
        ? options(
            kinds.map((x) => [x, x]),
            row[field],
          )
        : flags.includes(field)
          ? options(
              [
                ["true", "Oui"],
                ["false", "Non"],
              ],
              row[field] ? "true" : "false",
            )
          : textInput(row[field], numbers.includes(field) ? "number" : "text");
  input.step = "any";
  td.replaceChildren(input);
  input.focus();
  input.select?.();
  const commit = async () => {
    const value = numbers.includes(field)
      ? input.value === ""
        ? null
        : Number(input.value)
      : flags.includes(field)
        ? input.value === "true"
        : input.value;
    await api("save", {
      id: row.id,
      updated: row.updated,
      data: { [field]: value },
    });
    dirty = false;
    await changed();
  };
  input.onkeydown = (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      commit().catch(fail);
    }
    if (e.key === "Escape") renderTable();
  };
  input.onpaste = (e) => {
    const t = e.clipboardData.getData("text");
    if (!t.includes("\t") && !t.includes("\n")) return;
    e.preventDefault();
    pasteCells(t, index, col).catch(fail);
  };
}
async function pasteCells(text, index, col) {
  const columns = prefs.view === "list" ? ["name", "status"] : prefs.columns;
  const lines = text.trimEnd().split(/\r?\n/),
    cells = [];
  if (lines.length + index > rows.length)
    throw Error(
      "Le collage dépasse la page affichée. Passez à la page souhaitée ou réduisez le bloc.",
    );
  for (let r = 0; r < lines.length; r++)
    for (const [k, value] of lines[r].split("\t").entries()) {
      const field = columns[col + k];
      if (!field || ["id", "updated"].includes(field))
        throw Error("Le bloc inclut une colonne non modifiable.");
      let v = value;
      if (numbers.includes(field)) {
        v = value.trim() ? Number(value.replace(",", ".")) : null;
        if (v !== null && !Number.isFinite(v)) throw Error("Nombre invalide");
      }
      if (flags.includes(field)) {
        if (
          !["oui", "non", "true", "false", "1", "0"].includes(
            value.toLowerCase(),
          )
        )
          throw Error("Valeur Oui/Non attendue.");
        v = ["oui", "true", "1"].includes(value.toLowerCase());
      }
      cells.push({ id: rows[index + r].id, field, value: v });
    }
  const host = modal("Aperçu du collage");
  host.append(
    el("p", cells.length + " cellules seront modifiées."),
    el("pre", JSON.stringify(cells.slice(0, 100), null, 2)),
    button("Appliquer le bloc", async () => {
      await api("paste", { cells, revision: meta.revision });
      $("#dialog").close();
      await changed();
    }),
  );
}
function columnsDialog() {
  const host = modal("Colonnes du tableau");
  for (const field of [
    "id",
    ...Object.keys(names).filter((k) =>
      [
        "name",
        "lat",
        "lon",
        "status",
        "kind",
        "altitude",
        "published",
        "incomplete",
        "review",
        "updated",
      ].includes(k),
    ),
  ]) {
    const cb = textInput("", "checkbox");
    cb.checked = prefs.columns.includes(field);
    cb.onchange = () => {
      prefs.columns = cb.checked
        ? [...prefs.columns, field]
        : prefs.columns.filter((x) => x !== field);
      savePrefs();
      renderTable();
    };
    host.append(label(names[field], cb));
  }
  host.append(
    el(
      "p",
      "Double-cliquez sur une cellule pour l’éditer. Entrée valide, Échap annule. Le bord droit d’un titre redimensionne sa colonne. Un collage de cellules utilise des tabulations et des retours à la ligne.",
    ),
  );
}
async function openRecord(id) {
  if (!leave()) return;
  const seq = ++openRecord.serial;
  const data = await api("detail", { id });
  if (seq !== openRecord.serial) return;
  current = data;
  dirty = false;
  document.body.classList.remove("hideRight");
  renderEditor();
}
openRecord.serial = 0;
function markDirty() {
  dirty = true;
  paintStatus();
  $("#dirty").textContent = "Modifications non enregistrées";
  $("#dirty").className = "dirty";
}
function fieldInput(field) {
  const value = current[field];
  let input;
  if (field === "status")
    input = options(
      statuses.map((x) => [x, x]),
      value,
    );
  else if (field === "kind")
    input = options(
      kinds.map((x) => [x, x]),
      value,
    );
  else if (flags.includes(field)) {
    input = textInput("", "checkbox");
    input.checked = value;
  } else if (["description", "notes"].includes(field)) {
    input = el("textarea");
    input.value = value;
    input.rows = field === "description" ? 16 : 6;
  } else
    input = textInput(
      arrays.includes(field) ? value.join(" | ") : value,
      numbers.includes(field) ? "number" : "text",
    );
  input.name = field;
  input.step = "any";
  input.oninput = () => {
    current[field] = flags.includes(field)
      ? input.checked
      : numbers.includes(field)
        ? input.value === ""
          ? null
          : Number(input.value)
        : arrays.includes(field)
          ? input.value
              .split("|")
              .map((x) => x.trim())
              .filter(Boolean)
          : input.value;
    markDirty();
  };
  const wrapper = label(
    names[field] + (arrays.includes(field) ? " · séparer par |" : ""),
    input,
  );
  if (flags.includes(field)) wrapper.className = "check";
  if (arrays.includes(field) && field !== "aliases") {
    const terms = meta.vocabulary.filter((v) => v.category === field);
    if (terms.length) {
      const choose = options([
        ["", "Ajouter une valeur…"],
        ...terms.map((v) => [v.name, v.name]),
      ]);
      choose.onchange = () => {
        if (choose.value && !current[field].includes(choose.value)) {
          current[field].push(choose.value);
          input.value = current[field].join(" | ");
          markDirty();
        }
        choose.value = "";
      };
      wrapper.append(choose);
    }
  }
  return wrapper;
}
function renderEditor() {
  if (!current) return;
  const host = $("#editor");
  host.replaceChildren();
  const title = el("div");
  title.className = "editorTitle";
  title.append(el("h2", current.name || "Sans nom"), el("small", current.id));
  host.append(title);
  const actions = el("div");
  actions.className = "editorActions";
  actions.append(
    button("Enregistrer + nouveau", async () => {
      await saveRecord();
      quickCreate(current.folder_id);
    }),
    button("Dupliquer", async () => {
      const keys = await api("duplicate", { ids: [current.id] });
      await changed();
      openRecord(keys[0]);
    }),
  );
  host.append(actions);
  const state = el(
    "small",
    dirty
      ? "Modifications non enregistrées"
      : "Enregistré · " + new Date(current.updated).toLocaleString("fr-FR"),
  );
  state.id = "dirty";
  state.className = dirty ? "dirty" : "";
  host.append(state);
  const bar = el("div");
  bar.className = "tabs";
  for (const tab of Object.keys(tabs)) {
    const b = button(tab, () => {
      activeTab = tab;
      renderEditor();
    });
    b.setAttribute("aria-selected", tab === activeTab);
    bar.append(b);
  }
  host.append(bar);
  const fields = el("div");
  fields.className = "fields";
  host.append(fields);
  if (activeTab === "Variables") {
    renderVariables(fields);
    return;
  }
  for (const field of tabs[activeTab]) fields.append(fieldInput(field));
  if (activeTab === "Général") {
    const folder = folderOptions(current.folder_id);
    folder.onchange = () => {
      current.folder_id = folder.value || null;
      markDirty();
    };
    const breadcrumb = el("p", folderPath(current.folder_id) || "Sans dossier");
    breadcrumb.className = "breadcrumb";
    fields.prepend(breadcrumb, label("Lieu de classement", folder));
    const coords = el("details");
    coords.append(el("summary", "Coordonnées et altitude"));
    fields.append(coords);
    renderLocation(coords);
    const custom = meta.vocabulary.filter(
      (v) => v.category === "kind" && !kinds.includes(v.name),
    );
    if (custom.length) {
      const choose = options([
        ["", "Préréglage de pictogramme…"],
        ...custom.map((v) => [v.id, v.name]),
      ]);
      choose.onchange = () => {
        const preset = custom.find((v) => v.id === choose.value);
        if (preset) {
          current.kind = JSON.parse(preset.data).base;
          markDirty();
          renderEditor();
        }
      };
      fields.append(label("Pictogrammes personnalisés", choose));
    }
  }
  if (activeTab === "Sources" || activeTab === "Images")
    renderResources(fields, activeTab === "Sources" ? "sources" : "images");
  if (activeTab === "Sous-édifices") {
    const parent = textInput(current.parent_id || "");
    parent.placeholder = "VOL-000123 ou vide";
    parent.oninput = () => {
      current.parent_id = parent.value.trim() || null;
      markDirty();
    };
    fields.append(label("Identifiant de l’édifice parent", parent));
    for (const child of current.children)
      fields.append(button(child.name || child.id, () => openRecord(child.id)));
    fields.append(
      button("Ajouter un sous-édifice", () =>
        quickCreate(current.folder_id, current.id),
      ),
    );
  }
  if (activeTab === "Avancé") {
    fields.append(
      el("small", "Création · " + current.created),
      el("small", "Modification · " + current.updated),
    );
    const provenance = el("details");
    provenance.append(
      el("summary", "Provenance Google Earth et import"),
      el("pre", JSON.stringify(current.legacy, null, 2)),
    );
    fields.append(provenance);
    const targets = {
      âge: "age",
      "dernière éruption": "eruption",
      altitude: "altitude",
      activité: "status",
    };
    for (const [source, values] of Object.entries(
      current.legacy?.candidates || {},
    )) {
      for (const raw of values) {
        const target = targets[source];
        let value = raw;
        if (target === "altitude")
          value = /^-?[\d ]+(?:[.,]\d+)?\s*m?$/.test(raw)
            ? Number(raw.replace(/m| /g, "").replace(",", "."))
            : null;
        if (target === "status")
          value = statuses.find(
            (v) => v.toLocaleLowerCase() === raw.toLocaleLowerCase(),
          );
        const row = el("div", source + " · " + raw + " ");
        if (target && value != null && !/^(n\/?a|inconnu[e]?|\?)$/i.test(raw))
          row.append(
            button("Reprendre", () => {
              if (
                current[target]?.length &&
                !confirm(
                  "Remplacer la valeur actuelle de " + names[target] + " ?",
                )
              )
                return;
              current[target] = arrays.includes(target) ? [value] : value;
              markDirty();
              notice(
                "Suggestion reprise ; vérifiez puis enregistrez la fiche.",
              );
            }),
          );
        fields.append(row);
      }
    }
  }
  if (activeTab === "Avancé") {
    const id = current.id;
    api("history", { id })
      .then((history) => {
        if (current?.id !== id || activeTab !== "Avancé") return;
        for (const item of history)
          fields.append(
            button(
              item.created +
                " · " +
                item.label +
                (item.undone ? " · annulée" : ""),
              () => showHistory(item.id),
            ),
          );
      })
      .catch(fail);
  }
}
function renderLocation(fields) {
  const coordinate = textInput("");
  coordinate.placeholder = "Ex. 37.75371, 14.996917 ou 37°45′13″N 14°59′49″E";
  fields.append(
    label("Coller une paire latitude, longitude", coordinate),
    button("Interpréter les coordonnées", () => {
      const values = parseCoordinates(coordinate.value);
      current.lat = values[0];
      current.lon = values[1];
      markDirty();
      renderEditor();
    }),
  );
  fields.append(fieldInput("lat"), fieldInput("lon"), fieldInput("altitude"));
}
function parseCoordinates(text) {
  const dms = [
    ...text.matchAll(
      /(-?\d+(?:[.,]\d+)?)\s*[°º]\s*(\d+(?:[.,]\d+)?)?\s*[′']?\s*(\d+(?:[.,]\d+)?)?\s*[″"]?\s*([NSEWO])/gi,
    ),
  ];
  let result;
  if (dms.length === 2) {
    const parts = {};
    for (const m of dms) {
      const deg = Number(m[1].replace(",", ".")),
        min = Number((m[2] || "0").replace(",", ".")),
        sec = Number((m[3] || "0").replace(",", "."));
      if (min >= 60 || sec >= 60)
        throw Error("Minutes et secondes doivent être inférieures à 60.");
      const dir = m[4].toUpperCase();
      parts["NS".includes(dir) ? "lat" : "lon"] =
        (Math.abs(deg) + min / 60 + sec / 3600) *
        ("SWO".includes(dir) ? -1 : 1);
    }
    result = [parts.lat, parts.lon];
  } else {
    const values = text.includes(";")
      ? text.split(";").map((x) => x.trim().replace(",", "."))
      : text.trim().split(/[,\s]+/);
    result = values.map(Number);
  }
  if (
    result.length !== 2 ||
    !result.every(Number.isFinite) ||
    Math.abs(result[0]) > 90 ||
    Math.abs(result[1]) > 180
  )
    throw Error(
      "Paire attendue dans l’ordre latitude, longitude. Utilisez un point décimal, ou un point-virgule entre deux nombres à virgule.",
    );
  return result;
}
async function saveRecord() {
  if (!current || !dirty) {
    await syncIfEnabled();
    return;
  }
  await api("save", {
    id: current.id,
    updated: current.updated,
    data: current,
    folder: current.folder_id,
    variables: current.variables,
    parent: current.parent_id,
  });
  dirty = false;
  await changed();
}
function renderResources(host, field) {
  const image = field === "images";
  for (const [i, resource] of current[field].entries()) {
    const row = el("div");
    row.className = "entry";
    for (const part of image
      ? ["url", "caption", "credit"]
      : ["url", "title", "author", "note"]) {
      const input = textInput(resource[part]);
      input.placeholder = {
        url: "URL",
        caption: "Légende",
        credit: "Crédit",
        title: "Titre",
        author: "Auteur",
        note: "Note",
      }[part];
      input.oninput = () => {
        resource[part] = input.value;
        markDirty();
      };
      row.append(input);
    }
    row.append(
      button("Retirer", () => {
        current[field].splice(i, 1);
        markDirty();
        renderEditor();
      }),
    );
    if (image)
      row.append(
        button("Voir l’image", () => {
          const u = resource.url;
          if (/^https?:\/\//.test(u)) window.open(u, "_blank", "noopener");
          else if (/^media\/[a-f0-9]{64}\.(png|jpg|jpeg|webp|gif)$/.test(u)) {
            const img = el("img");
            img.alt = resource.caption || "Image locale";
            img.style.maxWidth = "100%";
            img.src = "/" + u;
            modal("Aperçu de l’image").append(img);
          }
        }),
      );
    host.append(row);
  }
  host.append(
    button("Ajouter " + (image ? "une image" : "une source"), () => {
      current[field].push(
        image
          ? { url: "", caption: "", credit: "" }
          : { url: "", title: "", author: "", note: "" },
      );
      markDirty();
      renderEditor();
    }),
  );
  if (image) {
    const input = el("input");
    input.type = "file";
    input.accept = "image/png,image/jpeg,image/gif,image/webp";
    input.onchange = async () => {
      if (!input.files[0]) return;
      const raw = await readBase64(input.files[0]);
      const url = await api("media", { raw });
      current.images.push({ url, caption: "", credit: "" });
      markDirty();
      renderEditor();
    };
    host.append(label("Ajouter un fichier image local", input));
  } else {
    const saved = meta.vocabulary.filter((v) => v.category === "source"),
      select = options([
        ["", "Ajouter une source récurrente…"],
        ...saved.map((v) => [v.id, v.name]),
      ]);
    select.onchange = () => {
      const source = saved.find((x) => x.id === select.value);
      if (source) {
        current.sources.push({
          title: source.name,
          ...JSON.parse(source.data),
        });
        markDirty();
        renderEditor();
      }
    };
    host.append(select);
  }
}
function quickCreate(folder = prefs.folder, parent = null) {
  if (!leave()) return;
  const host = modal(parent ? "Créer un sous-édifice" : "Créer des fiches");
  const fields = el("div");
  fields.className = "fields";
  const name = textInput(),
    coords = textInput(),
    dest = folderOptions(folder === "unfiled" ? null : folder);
  fields.append(
    label("Nom", name),
    label("Coordonnées facultatives · latitude, longitude", coords),
    label("Dossier", dest),
  );
  const geographic = el("small");
  const showGeo = () =>
    (geographic.textContent = dest.value
      ? "Dossier · " + folderPath(dest.value)
      : "Sans classement");
  dest.onchange = showGeo;
  showGeo();
  fields.append(geographic);
  host.append(fields);
  const create = async (again) => {
    const data = { name: name.value };
    if (coords.value.trim()) {
      const [lat, lon] = parseCoordinates(coords.value);
      Object.assign(data, { lat, lon });
    }
    const id = await api("create", {
      data,
      folder: dest.value || null,
      parent,
    });
    dirty = false;
    await changed("Fiche " + id + " créée en brouillon");
    if (again) {
      name.value = "";
      coords.value = "";
      name.focus();
    } else {
      $("#dialog").close();
      await openRecord(id);
    }
  };
  const actions = el("div");
  actions.className = "actions";
  actions.append(
    button("Créer et éditer", () => create(false)),
    button("Créer et continuer", () => create(true)),
  );
  host.append(actions);
  name.focus();
}
async function confirmBulk(data) {
  if (!leave()) return;
  const preview = await api("preview", data);
  const host = modal("Aperçu des modifications");
  host.append(
    el(
      "p",
      preview.count +
        " fiches seront modifiées. " +
        (preview.count > 100 ? "Les 100 premiers aperçus sont affichés." : ""),
    ),
  );
  const table = el("table");
  table.className = "preview";
  const head = el("tr");
  ["Fiche", "Champ", "Avant", "Après"].forEach((x) => head.append(el("th", x)));
  table.append(head);
  for (const sample of preview.examples)
    for (const [field, v] of Object.entries(sample.changes)) {
      const row = el("tr");
      [
        sample.id,
        names[field] || field,
        typeof v.before === "object"
          ? JSON.stringify(v.before)
          : String(v.before ?? ""),
        typeof v.after === "object"
          ? JSON.stringify(v.after)
          : String(v.after ?? ""),
      ].forEach((t) => row.append(el("td", t)));
      table.append(row);
    }
  host.append(
    table,
    button("Appliquer les modifications", async () => {
      await api("bulk", { ...data, revision: preview.revision });
      $("#dialog").close();
      dirty = false;
      await changed();
    }),
  );
}
function bulkDialog(ids = [...selected]) {
  if (!ids.length) throw Error("Sélectionnez des fiches.");
  const host = modal("Modifier " + ids.length + " fiches"),
    fields = el("div");
  fields.className = "fields";
  host.append(fields);
  const choices = {};
  for (const field of [
    "folder",
    "status",
    "kind",
    "published",
    "incomplete",
    "review",
  ]) {
    const check = textInput("", "checkbox");
    const input =
      field === "folder"
        ? folderOptions(null)
        : field === "status"
            ? options(statuses.map((x) => [x, x]))
            : field === "kind"
              ? options(kinds.map((x) => [x, x]))
              : flags.includes(field)
                ? options([
                    ["true", "Oui"],
                    ["false", "Non"],
                  ])
                : textInput();
    const row = el("div");
    row.className = "pair";
    row.append(label(names[field] || "Dossier", check), input);
    fields.append(row);
    choices[field] = { check, input };
  }
  host.append(
    button("Voir l’aperçu", () => {
      const patch = {};
      let folder = "keep";
      for (const [field, {check, input}] of Object.entries(choices)) {
        if (!check.checked) continue;
        if (field === "folder") folder = input.value || null;
        else patch[field] = flags.includes(field) ? input.value === "true" : input.value;
      }
      const data = { ids, patch };
      if (folder !== "keep") data.folder = folder;
      return confirmBulk(data);
    }),
  );
}
function replaceDialog() {
  const host = modal("Rechercher et remplacer");
  const field = options(
    [
      ...[
        "name",
        "description",
        "notes",
      ],
      "aliases",
    ].map((k) => [k, names[k]]),
  );
  const find = textInput(),
    replacement = textInput();
  host.append(
    label("Champ", field),
    label("Texte exact à rechercher", find),
    label("Remplacement", replacement),
    el(
      "p",
      "Le remplacement respecte la casse. Il porte sur la sélection active, ou sur toutes les fiches correspondant à la recherche.",
    ),
    button("Prévisualiser", () =>
      confirmBulk({
        ...(selected.size ? { ids: [...selected] } : { query: query() }),
        replace: {
          field: field.value,
          find: find.value,
          with: replacement.value,
        },
      }),
    ),
  );
}
async function exportSelection(
  data = selected.size ? { ids: [...selected] } : { query: query() },
) {
  const host = modal("Exporter les fiches");
  host.append(
    el(
      "p",
      "CSV et JSON sont des exports de travail. Le JSON contient les notes internes et la provenance. Pour publier, utilisez « Exporter le site ».",
    ),
    button("CSV", async () => {
      const out = await api("export_selection", { ...data, format: "csv" });
      download(out.name, out.text);
    }),
    button("JSON complet", async () => {
      const out = await api("export_selection", { ...data, format: "json" });
      download(out.name, out.text);
    }),
  );
}
const variableFamilies = [
  ["geography", "Géographie"], ["morphology", "Morphologie"],
  ["style", "Style éruptif"], ["context", "Contexte géologique"], ["tags", "Autres variables"],
];
const geographicTypes = [
  ["continent", "Continent"], ["country", "Pays"], ["region", "Région"],
  ["territory", "Territoire"], ["island", "Île"], ["archipelago", "Archipel"],
  ["ocean", "Océan"], ["other", "Autre"],
];
const variableLabel = (v) => v.name + (v.kind ? " · " + new Map(geographicTypes).get(v.kind) : "");
const normalized = (s) => s.normalize("NFD").replace(/\p{M}/gu, "").toLocaleLowerCase();

function renderVariables(host) {
  const family = options(variableFamilies);
  const search = textInput("", "search");
  const list = el("div");
  list.className = "variableList";
  const paint = () => {
    list.replaceChildren();
    for (const v of meta.variables.filter((v) =>
      v.family === family.value && normalized(variableLabel(v)).includes(normalized(search.value))
    )) {
      const input = textInput("", "checkbox");
      input.checked = current.variables.includes(v.id);
      input.onchange = () => {
        current.variables = input.checked
          ? [...current.variables, v.id]
          : current.variables.filter((id) => id !== v.id);
        markDirty();
      };
      list.append(label(variableLabel(v), input));
    }
  };
  family.onchange = search.oninput = paint;
  host.append(label("Famille", family), label("Rechercher", search), list);
  paint();
}

function variableManager(selectedFamily = "geography") {
  const host = modal("Variables");
  const family = options(variableFamilies, selectedFamily);
  const search = textInput("", "search");
  const list = el("div");
  list.className = "variableList";
  const paint = () => {
    list.replaceChildren();
    for (const v of meta.variables.filter((v) =>
      v.family === family.value && normalized(variableLabel(v)).includes(normalized(search.value))
    )) {
      const row = el("div");
      row.className = "variableRow";
      row.append(
        el("strong", variableLabel(v)),
        button(v.usage + " fiche(s)", async () => {
          const records = await api("variable_usage", { id: v.id });
          const panel = modal("Fiches associées à " + v.name);
          panel.append(button("Retour aux variables", () => variableManager(v.family)));
          for (const r of records)
            panel.append(button(r.name || r.id, async () => {
              $("#dialog").close();
              await openRecord(r.id);
            }));
        }),
        button("Modifier", () => variableEdit(family.value, v)),
        button("Fusionner", () => variableRemove(v, true)),
        button("Supprimer", () => variableRemove(v, false)),
      );
      list.append(row);
    }
  };
  family.onchange = search.oninput = paint;
  host.append(label("Famille", family), label("Rechercher", search),
    button("Nouvelle variable", () => variableEdit(family.value)), list);
  paint();
}

function variableEdit(initial, variable = null) {
  const host = modal(variable ? "Modifier la variable" : "Nouvelle variable");
  const name = textInput(variable?.name || "");
  const family = options(variableFamilies, initial);
  const kind = options(geographicTypes, variable?.kind || "other");
  const typeLabel = label("Type géographique", kind);
  const paint = () => (typeLabel.hidden = family.value !== "geography");
  family.onchange = paint;
  paint();
  host.append(label("Nom", name), label("Famille", family), typeLabel,
    button("Enregistrer", async () => {
      await api("variable", { action: variable ? "edit" : "create", id: variable?.id,
        name: name.value, family: family.value, kind: kind.value });
      await changed();
      variableManager(family.value);
    }),
    button("Annuler", () => variableManager(initial)),
  );
  name.focus();
}

function variableRemove(variable, merge) {
  const host = modal((merge ? "Fusionner " : "Supprimer ") + variable.name);
  const target = options([["", "Choisir une variable…"],
    ...meta.variables.filter((v) => v.id !== variable.id && v.family === variable.family)
      .map((v) => [v.id, variableLabel(v)]),
  ]);
  host.append(el("p", variable.usage + " fiche(s) concernée(s). Les fiches sont conservées."));
  if (merge) host.append(label("Variable de destination", target));
  host.append(
    button(merge ? "Confirmer la fusion" : "Confirmer la suppression", async () => {
      await api("variable", { action: merge ? "merge" : "delete", id: variable.id,
        target: target.value, confirmedUsage: variable.usage });
      await changed();
      variableManager(variable.family);
    }),
    button("Annuler", () => variableManager(variable.family)),
  );
}
function vocabularyManager(category) {
  if (!leave()) return;
  const host = modal(
      category === "source" ? "Sources récurrentes" : names[category],
    ),
    list = el("div");
  list.className = "managerRows";
  const records = meta.vocabulary.filter((x) => x.category === category);
  host.append(
    button("Créer", () => termEdit(category)),
    list,
  );
  for (const term of records) {
    const row = el("div");
    row.className = "managerRow";
    row.append(
      el("span", term.name),
      button("Modifier", () => termEdit(category, term)),
      button("Fusionner", () => {
        const box = modal("Fusionner " + term.name),
          target = options(
            records.filter((x) => x.id !== term.id).map((x) => [x.id, x.name]),
          );
        box.append(
          target,
          button("Fusionner les valeurs", async () => {
            await api("vocabulary", {
              action: "merge",
              id: term.id,
              target: target.value,
            });
            await changed();
            vocabularyManager(category);
          }),
        );
      }),
      button("Supprimer", async () => {
        if (confirm("Retirer cette valeur des fiches et du gestionnaire ?")) {
          await api("vocabulary", { action: "delete", id: term.id });
          await changed();
          vocabularyManager(category);
        }
      }),
    );
    list.append(row);
  }
  if (category === "kind")
    host.append(
      el(
        "p",
        "Les pictogrammes personnalisés sont des préréglages nommés des cinq symboles compatibles avec le site public.",
      ),
    );
}
function termEdit(category, term = null) {
  const host = modal(term ? "Modifier la valeur" : "Créer une valeur"),
    name = textInput(term?.name),
    fields = el("div");
  fields.className = "fields";
  fields.append(label("Nom", name));
  const data = term ? JSON.parse(term.data) : {};
  const url = textInput(data.url),
    author = textInput(data.author),
    note = textInput(data.note),
    base = options(
      kinds.map((k) => [k, k]),
      data.base || "Volcan",
    );
  if (category === "source")
    fields.append(
      label("URL", url),
      label("Auteur", author),
      label("Note", note),
    );
  if (category === "kind") fields.append(label("Symbole", base));
  host.append(
    fields,
    button("Enregistrer", async () => {
      if (!name.value.trim()) throw Error("Nom requis.");
      await api("vocabulary", {
        action: term ? "rename" : "create",
        id: term?.id,
        category,
        name: name.value,
        data:
          category === "source"
            ? { url: url.value, author: author.value, note: note.value }
            : category === "kind"
              ? { base: base.value }
              : {},
      });
      await changed();
      vocabularyManager(category);
    }),
  );
}
async function diagnostics() {
  const counts = await api("diagnostics"),
    host = modal("Centre de vérification"),
    list = el("div");
  list.className = "managerRows";
  host.append(list);
  for (const [k, name] of Object.entries(checks)) {
    const b = button(name + " · " + counts[k], () => {
      $("#dialog").close();
      trashView = false;
      diagnostic = k;
      $("#filter").value = k;
      prefs.scope = "global";
      $("#scope").value = "global";
      selected.clear();
      refresh(true);
    });
    list.append(b);
  }
  host.append(
    el(
      "p",
      "Les noms ou coordonnées identiques sont des pistes de vérification. Les images manquantes concernent les fichiers locaux. Les ressources distantes peuvent être ouvertes depuis la fiche.",
    ),
  );
}
async function showHistory(id) {
  const changes = await api("history_detail", { id });
  const host = modal("Détail de l’opération");
  host.append(
    el(
      "pre",
      JSON.stringify(
        changes.map((r) => ({
          ...r,
          before_row: r.before_row ? JSON.parse(r.before_row) : null,
          after_row: r.after_row ? JSON.parse(r.after_row) : null,
        })),
        null,
        2,
      ),
    ),
  );
}
async function historyDialog() {
  const history = await api("history"),
    host = modal("Historique du projet");
  for (const h of history)
    host.append(
      button(h.created + " · " + h.label + (h.undone ? " · annulée" : ""), () =>
        showHistory(h.id),
      ),
    );
}
async function undo(redo = false) {
  if (!leave()) return;
  await api(redo ? "redo" : "undo");
  dirty = false;
  await changed(redo ? "Action rétablie" : "Action annulée");
}
async function readBase64(file) {
  if (file.size > 48 * 1024 * 1024) throw Error("Le fichier dépasse 48 Mo.");
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result.split(",")[1]);
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });
}
$("#importFile").onchange = async () => {
  try {
    const file = $("#importFile").files[0];
    if (!file) return;
    notice("Analyse de l’import…");
    const data = {
      raw: await readBase64(file),
      name: file.name,
      folder: prefs.folder === "unfiled" ? null : prefs.folder,
    };
    const result = await api("import_preview", data),
      host = modal("Aperçu de l’import · " + file.name);
    const dest = folderOptions(data.folder);
    host.append(
      label("Dossier de destination", dest),
      el("pre", JSON.stringify(result.report, null, 2)),
      el("pre", JSON.stringify(result.examples, null, 2)),
      button("Importer", async () => {
        const report = await api("import", {
          ...data,
          folder: dest.value || null,
          revision: result.revision,
        });
        await changed("Import terminé");
        modal("Rapport d’import").append(
          el("pre", JSON.stringify(report, null, 2)),
        );
      }),
    );
  } catch (e) {
    fail(e);
  } finally {
    $("#importFile").value = "";
  }
};
async function backupsDialog() {
  const entries = await api("backups"),
    host = modal("Sauvegardes complètes");
  host.append(
    el(
      "p",
      "Chaque archive comprend la base, les imports d’origine et les images locales. Une sauvegarde de l’état actuel précède toute restauration.",
    ),
  );
  for (const b of entries) {
    const row = el("div");
    row.className = "managerRow";
    row.append(
      el("span", b.name + " · " + Math.round(b.size / 1024) + " Ko"),
      button("Restaurer", async () => {
        if (!leave()) return;
        if (
          prompt(
            "Remplacer la base actuelle par cette sauvegarde ? Saisissez RESTAURER.",
          ) !== "RESTAURER"
        )
          return;
        await api("restore_backup", { name: b.name, confirm: "RESTAURER" });
        current = null;
        dirty = false;
        selected.clear();
        prefs.folder = null;
        $("#dialog").close();
        $("#editor").replaceChildren();
        await changed("Sauvegarde restaurée");
      }),
    );
    host.append(row);
  }
}
$("#undo").onclick = () => undo().catch(fail);
$("#redo").onclick = () => undo(true).catch(fail);
$("#newFolder").onclick = () =>
  folderDialog("create", prefs.folder === "unfiled" ? null : prefs.folder);
$("#new").onclick = $("#newMain").onclick = () => quickCreate();
$("#bulk").onclick = () => {
  try {
    bulkDialog();
  } catch (e) {
    fail(e);
  }
};
$("#move").onclick = () => {
  try {
    moveDialog();
  } catch (e) {
    fail(e);
  }
};
$("#delete").onclick = () =>
  trashView
    ? api("restore", { ids: [...selected] })
        .then(() => {
          selected.clear();
          return changed();
        })
        .catch(fail)
    : deleteSelected().catch(fail);
$("#selectionExport").onclick = () => exportSelection().catch(fail);
$("#replace").onclick = replaceDialog;
$("#columns").onclick = columnsDialog;
for (const control of document.querySelectorAll(".viewToggle")) control.onclick = () => {
  if (trashView) {
    trashView = false;
    prefs.view = "list";
    savePrefs();
    return refresh(true);
  }
  prefs.view = prefs.view === "table" ? "list" : "table";
  savePrefs();
  renderTable();
  switchView();
};
$("#all").onclick = async () => {
  selected = new Set(await api("ids", query()));
  renderTable();
};
$("#none").onclick = () => {
  selected.clear();
  renderTable();
};
$("#previous").onclick = () => {
  offset = Math.max(0, offset - 100);
  refresh();
};
$("#next").onclick = () => {
  offset += 100;
  refresh();
};
let searchTimer;
$("#search").oninput = () => {
  clearTimeout(searchTimer);
  selected.clear();
  searchTimer = setTimeout(() => refresh(true).catch(fail), 200);
};
$("#folderSearch").oninput = renderTree;
$("#scope").value = prefs.scope;
$("#recursive").checked = prefs.recursive;
$("#scope").onchange = () => {
  prefs.scope = $("#scope").value;
  savePrefs();
  selected.clear();
  refresh(true);
};
$("#recursive").onchange = () => {
  prefs.recursive = $("#recursive").checked;
  savePrefs();
  selected.clear();
  refresh(true);
};
for (const [k, v] of Object.entries(checks)) $("#filter").add(new Option(v, k));
$("#filter").onchange = () => {
  diagnostic = $("#filter").value;
  selected.clear();
  refresh(true);
};
$("#checks").onclick = () => diagnostics().catch(fail);
$("#history").onclick = () => historyDialog().catch(fail);
$("#trash").onclick = () => {
  if (!leave()) return;
  trashView = !trashView;
  prefs.scope = "global";
  $("#scope").value = "global";
  diagnostic = "";
  $("#filter").value = "";
  selected.clear();
  refresh(true);
};
$("#import").onclick = () => {
  if (leave()) $("#importFile").click();
};
$("#export").onclick = async () => {
  try {
    if (!leave()) return;
    const path = await api("export");
    modal("Export du site terminé").append(
      el(
        "p",
        "Copiez le dossier data exporté dans biblio-atlas-alpha/site/data, puis commit et push dans GitHub Desktop.",
      ),
      el("pre", path),
    );
  } catch (e) {
    fail(e);
  }
};
$("#backup").onclick = async () => {
  try {
    const path = await api("backup");
    modal("Sauvegarde complète").append(el("pre", path));
  } catch (e) {
    fail(e);
  }
};
$("#backups").onclick = () => backupsDialog().catch(fail);
const systemTheme = matchMedia("(prefers-color-scheme: dark)");
function applyTheme() {
  document.body.classList.toggle(
    "dark",
    prefs.theme === "dark" || (prefs.theme === "system" && systemTheme.matches),
  );
}
applyTheme();
systemTheme.addEventListener("change", applyTheme);
for (const side of ["Left", "Right"]) {
  document.body.classList.toggle("hide" + side, !!prefs["hide" + side]);
  $("#toggle" + side).onclick = () => {
    prefs["hide" + side] = !prefs["hide" + side];
    document.body.classList.toggle("hide" + side, prefs["hide" + side]);
    savePrefs();
  };
  const splitter = $("#split" + side),
    css = side === "Left" ? "--left" : "--right";
  if (prefs[side])
    document.documentElement.style.setProperty(css, prefs[side] + "px");
  splitter.onpointerdown = (e) => {
    splitter.setPointerCapture(e.pointerId);
    splitter.onpointermove = (event) => {
      const w = side === "Left" ? event.clientX : innerWidth - event.clientX;
      const width = Math.max(side === "Left" ? 170 : 300, Math.min(650, w));
      document.documentElement.style.setProperty(css, width + "px");
      prefs[side] = width;
    };
    splitter.onpointerup = () => {
      splitter.onpointermove = null;
      savePrefs();
    };
  };
  splitter.onkeydown = (e) => {
    if (!["ArrowLeft", "ArrowRight"].includes(e.key)) return;
    const n =
      (prefs[side] || (side === "Left" ? 240 : 420)) +
      (e.key === "ArrowRight" ? 15 : -15);
    prefs[side] = Math.max(170, Math.min(650, n));
    document.documentElement.style.setProperty(css, prefs[side] + "px");
    savePrefs();
  };
}
$("#variablesMain").onclick = () => { if (leave()) variableManager(); };
$("#managers").append(

  ...["kind", "source"].map((k) =>
    button(k === "source" ? "Sources récurrentes" : names[k], () =>
      vocabularyManager(k),
    ),
  ),
);
document.addEventListener("keydown", async (e) => {
  if (e.defaultPrevented) return;
  const input = e.target.closest(
    "input,textarea,select,[contenteditable=true]",
  );
  if (e.key === "Escape") $("#context").hidden = true;
  if (
    !$("#dialog").open &&
    (e.ctrlKey || e.metaKey) &&
    e.key.toLowerCase() === "s"
  ) {
    e.preventDefault();
    try {
      await saveRecord();
    } catch (err) {
      fail(err);
    }
  }
  if (input || $("#dialog").open) return;
  try {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") {
      e.preventDefault();
      await undo(e.shiftKey);
    }
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "y") {
      e.preventDefault();
      await undo(true);
    }
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "a") {
      e.preventDefault();
      selected = new Set(await api("ids", query()));
      renderTable();
    }
    if ((e.ctrlKey || e.metaKey) && ["c", "x"].includes(e.key.toLowerCase())) {
      e.preventDefault();
      clipboard = {
        type: "elements",
        ids: [...selected],
        cut: e.key.toLowerCase() === "x",
      };
      if (e.key.toLowerCase() === "c" && selected.size) {
        const out = await api("export_selection", {
          ids: [...selected],
          format: "tsv",
          columns: prefs.columns,
        });
        await navigator.clipboard.writeText(out.text);
      }
      notice(
        clipboard.cut
          ? "Sélection coupée"
          : "Sélection copiée, cellules disponibles dans le presse-papiers",
      );
    }
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "v") {
      e.preventDefault();
      await pasteObjects(prefs.folder === "unfiled" ? null : prefs.folder);
    }
    if (e.key === "Delete") await deleteSelected();
  } catch (error) {
    fail(error);
  }
});
async function listLeaves(box, folder, offset = 0) {
  const list = await api("query", {
    folder: folder.id,
    recursive: false,
    limit: 30,
    offset,
  });
  if (!box.isConnected) return;
  for (const record of list.rows) {
    const leaf = button(record.name || record.id, () => {
      selected = new Set([record.id]);
      prefs.folder = folder.id;
      savePrefs();
      reflectSelection();
      return openRecord(record.id);
    });
    const symbols = { Volcan: "volcan", Maar: "maar", Montagne: "montagne", Croix: "croix", "Source chaude": "source" };
    const namespace = "http://www.w3.org/2000/svg";
    const icon = document.createElementNS(namespace, "svg");
    const shape = document.createElementNS(namespace, "use");
    icon.setAttribute("class", "treeMarker");
    icon.setAttribute("aria-hidden", "true");
    shape.setAttribute("href", "volcans.svg#" + (symbols[record.kind] || "croix"));
    icon.append(shape);
    leaf.prepend(icon);
    leaf.dataset.record = record.id;
    leaf.draggable = true;
    leaf.ondragstart = (e) => {
      e.dataTransfer.setData(
        "application/x-atlas",
        JSON.stringify({ type: "elements", ids: [record.id] }),
      );
    };
    leaf.oncontextmenu = (e) => {
      e.preventDefault();
      selected = new Set([record.id]);
      recordMenu(record, e);
    };
    box.append(leaf);
  }
  const next = offset + list.rows.length;
  if (list.total > next) {
    const more = button("Afficher les fiches suivantes", async () => {
      more.remove();
      await listLeaves(box, folder, next);
    });
    box.append(more);
  }
}
function folderKeys(e, f) {
  const k = e.key.toLowerCase(),
    ctrl = e.ctrlKey || e.metaKey;
  const ops = {
    f2: () => folderDialog("properties", f.id),
    delete: () => removeFolder(f),
    insert: () => folderDialog("create", f.id),
    enter: () => selectFolder(f.id),
  };
  if (ctrl && ["x", "c", "v"].includes(k)) {
    e.preventDefault();
    e.stopPropagation();
    if (k === "v") pasteObjects(f.id).catch(fail);
    else {
      clipboard = { type: "folder", id: f.id, cut: k === "x" };
      notice(k === "x" ? "Dossier coupé" : "Dossier copié");
    }
  } else if (ops[k] && !f.deleted) {
    e.preventDefault();
    e.stopPropagation();
    ops[k]();
  }
}
function removeFolder(f) {
  const host = modal("Supprimer « " + f.name + " »");
  const mode = options(
    [
      ["parent", "Déplacer le contenu vers le parent"],
      ["other", "Déplacer le contenu vers un autre dossier"],
      ["trash", "Placer le dossier et son contenu dans la corbeille"],
    ],
    "parent",
  );
  const dest = folderOptions(null);
  dest.hidden = true;
  mode.onchange = () => (dest.hidden = mode.value !== "other");
  const linked = el(
    "p",
    f.count +
      " fiche(s) dans cette branche. Les associations explicites des autres fiches sont conservées.",
  );
  host.append(
    linked,
    label("Que faire du contenu ?", mode),
    dest,
    button("Confirmer", async () => {
      await api("folder", {
        id: f.id,
        action: mode.value === "trash" ? "delete" : "unpack",
        target: mode.value === "parent" ? f.parent : dest.value || null,
      });
      if (prefs.folder === f.id) {
        prefs.folder = f.parent;
        savePrefs();
      }
      $("#dialog").close();
      await changed("Dossier placé dans la corbeille");
    }),
    button("Annuler", () => $("#dialog").close()),
  );
}
function switchView() {
  const table = prefs.view === "table" || trashView;
  document.body.classList.toggle("tableMode", table);
  for (const control of document.querySelectorAll(".viewToggle"))
    control.textContent = table ? "Arborescence" : "Tableau";
}
function paintStatus() {
  $("#localState").textContent = dirty
    ? "Modifications non enregistrées"
    : "Base enregistrée";
  $("#siteState").textContent = !siteStatus.configured
    ? "Configurer le dépôt"
    : siteStatus.error
      ? "Erreur de synchronisation"
      : siteStatus.synced
        ? "Site synchronisé"
        : "Site à synchroniser";
  $("#siteState").classList.toggle("error", !!siteStatus.error);
  $("#siteState").title = [
    siteStatus.error,
    siteStatus.branch,
    siteStatus.changes ? "Modifications Git en attente" : "",
  ]
    .filter(Boolean)
    .join(" · ");
  if (siteStatus.branch)
    $("#siteState").textContent +=
      " · " + siteStatus.branch + (siteStatus.changes ? " ●" : "");
}
async function updateStatus() {
  siteStatus = await api("status", { git: true });
  paintStatus();
}
async function synchronize() {
  notice("Mise à jour des données du site…");
  const result = await api("sync");
  await updateStatus();
  notice(
    result.ok
      ? "Site synchronisé · " + result.changed + " fichier(s) mis à jour"
      : "Base enregistrée · " + result.error,
  );
  return result;
}
async function syncIfEnabled() {
  if (!config.repo || !config.onSave) {
    notice("Base locale enregistrée");
    return;
  }
  await synchronize();
}
function toolsDialog() {
  const host = modal("Outils du projet");
  for (const [section, ids] of [
    ["Données", ["import", "export", "checks", "history"]],
    ["Sauvegardes", ["backup", "backups"]],
    ["Disposition", ["toggleLeft", "toggleRight"]],
  ]) {
    const group = el("div");
    group.className = "toolGroup";
    group.append(el("h3", section));
    for (const id of ids) {
      const command = $("#" + id);
      group.append(
        button(command.textContent, () => {
          $("#dialog").close();
          command.click();
        }),
      );
    }
    host.append(group);
  }
  const vocab = el("details");
  vocab.append(el("summary", "Pictogrammes et sources récurrentes"));
  for (const b of $("#managers").children)
    vocab.append(button(b.textContent, () => b.click()));
  host.append(vocab, button("Géographie à vérifier", async () => {
    const entries = await api("migration_review");
    const panel = modal("Géographie à vérifier");
    panel.append(el("p", entries.length + " valeur(s) historique(s) à vérifier dans les fiches."));
    const list = el("div");
    list.className = "variableList";
    for (const entry of entries)
      list.append(button(entry.id + " · " + entry.name, async () => {
        $("#dialog").close();
        await openRecord(entry.id);
      }));
    panel.append(list);
  }));
}
async function settingsDialog() {
  config = await api("settings");
  const host = modal("Paramètres"),
    fields = el("div");
  fields.className = "fields settingsFields";
  const inputs = {};
  function pathRow(k, title, file = false) {
    const row = el("div");
    row.className = "pathRow";
    const input = textInput(config[k]);
    inputs[k] = input;
    const browse = button("Parcourir…", async () => {
      const chosen = await api("browse", { file, path: input.value });
      if (chosen) {
        input.value = chosen;
        if (k === "repo") await detectRepository();
      }
    });
    row.append(label(title, input), browse);
    return row;
  }
  const project = el("fieldset");
  project.append(el("legend", "Projet"), pathRow("repo", "Dépôt GitHub local"));
  const feedback = el("output");
  feedback.className = "formFeedback";
  async function detectRepository() {
    try {
      const found = await api("detect", { repo: inputs.repo.value });
      inputs.web.value = found.web;
      inputs.data.value = found.data;
      feedback.textContent = "Catalogue volcan-v1 détecté.";
    } catch (e) {
      feedback.textContent = e.message;
    }
  }
  const paths = () =>
    Object.fromEntries(
      Object.entries(inputs).map(([k, input]) => [k, input.value]),
    );
  project.append(
    button("Détecter les chemins", detectRepository),
    pathRow("web", "Projet web"),
    pathRow("data", "Données publiques"),
    button("Vérifier la configuration", async () => {
      try {
        const path = await api("verify", { values: paths() });
        feedback.textContent = "Données vérifiées · " + path;
      } catch (e) {
        feedback.textContent = e.message;
      }
    }),
    feedback,
  );
  const automatic = textInput("", "checkbox");
  automatic.checked = config.onSave;
  project.append(label("Mettre le site à jour avec Enregistrer", automatic));
  const other = el("details");
  other.append(
    el("summary", "Base et dossiers de travail"),
    pathRow("database", "Base SQLite (au prochain lancement)", true),
    pathRow("exports", "Exports manuels"),
    pathRow("backups", "Sauvegardes"),
  );
  const look = el("fieldset");
  look.append(el("legend", "Apparence"));
  const theme = options(
    [
      ["system", "Système"],
      ["light", "Clair"],
      ["dark", "Sombre"],
    ],
    prefs.theme,
  );
  look.append(label("Thème", theme));
  const backups = el("details");
  backups.append(el("summary", "Sauvegardes automatiques"));
  const enabled = textInput("", "checkbox"),
    important = textInput("", "checkbox"),
    hours = textInput(config.hours, "number"),
    retain = textInput(config.retain, "number");
  enabled.checked = config.automatic;
  important.checked = config.beforeImportant;
  hours.min = retain.min = 1;
  backups.append(
    label("Activer la sauvegarde périodique", enabled),
    label("Intervalle (heures)", hours),
    label("Archives conservées par série", retain),
    label("Sauvegarder avant une opération importante", important),
    button("Restaurer une sauvegarde", backupsDialog),
  );
  const save = button("Enregistrer les paramètres", async () => {
    try {
      config = await api("set_settings", {
        values: {
          ...paths(),
          onSave: automatic.checked,
          automatic: enabled.checked,
          beforeImportant: important.checked,
          hours: hours.value,
          retain: retain.value,
        },
      });
      prefs.theme = theme.value;
      applyTheme();
      savePrefs();
      await saveQueue;
      $("#dialog").close();
      await updateStatus();
      notice(
        "Paramètres enregistrés" +
          (config.database !== activeDatabase
            ? " · redémarrez pour ouvrir la base choisie"
            : ""),
      );
    } catch (e) {
      feedback.textContent = e.message;
    }
  });
  fields.append(project, look, other, backups, save);
  host.append(fields);
}
const activeDatabase = config.activeDatabase;
$("#settings").onclick = () => settingsDialog().catch(fail);
$("#tools").onclick = toolsDialog;
$("#saveMain").onclick = () => saveRecord().catch(fail);
$("#siteState").onclick = async () => {
  if (!config.repo) return settingsDialog();
  const host = modal("Données du site");
  host.append(
    el("p", siteStatus.error || $("#siteState").textContent),
    el("p", config.data),
    button("Relancer la synchronisation", async () => {
      $("#dialog").close();
      await synchronize();
    }),
    button("Paramètres", settingsDialog),
  );
};
switchView();
const firstMeta = await api("info");
if (
  prefs.folder &&
  prefs.folder !== "unfiled" &&
  !firstMeta.folders.some((f) => f.id === prefs.folder && !f.deleted)
)
  prefs.folder = null;
await refresh(true);
notice("Prêt");
