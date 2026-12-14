// Reports and parameter files (scripts/collect.py output) live on a separate data host (R2).
export const DATA_URL = (import.meta.env.VITE_DATA_URL || "/collected/").trim().replace(/\/?$/, "/");

export const reportUrl = (variant) => `${DATA_URL}${variant.path}/report/index.html`;
export const fileRel = (variant, name) => `${variant.path}/params/${name}`;
export const structureUrl = (id) => `data/structures/${id}.svg`;
