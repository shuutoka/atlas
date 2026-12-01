export const families = {
  geography: "Géographie",
  morphology: "Morphologie",
  style: "Style éruptif",
  context: "Contexte géologique",
  tags: "Autres variables",
};
export const types = {
  continent: "Continents", country: "Pays", region: "Régions",
  territory: "Territoires", island: "Îles", archipelago: "Archipels",
  ocean: "Océans", other: "Autres lieux",
};

export function matchesVariables(ids, selections) {
  return selections.every((group) => group.some((id) => ids.includes(id)));
}

export function catalogTree(catalog, records) {
  const groups = new Map([[null, { folders: [], records: [] }]]);
  for (const folder of catalog.folders) {
    groups.set(folder.id, { ...folder, folders: [], records: [] });
  }
  for (const folder of catalog.folders) {
    groups.get(folder.parent).folders.push(groups.get(folder.id));
  }
  for (const record of records) {
    groups.get(catalog.ficheFolders[record.id] ?? null).records.push(record);
  }
  return groups.get(null);
}
