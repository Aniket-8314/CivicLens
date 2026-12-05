const STORAGE_KEY = 'civiclens_offline_drafts';

export function getOfflineDrafts() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? JSON.parse(raw) : [];
  } catch {
    return [];
  }
}

export function saveOfflineDraft(draft) {
  const existing = getOfflineDrafts();
  existing.push({ ...draft, savedAt: new Date().toISOString() });
  localStorage.setItem(STORAGE_KEY, JSON.stringify(existing));
  return existing.length;
}

export function clearOfflineDrafts() {
  localStorage.removeItem(STORAGE_KEY);
}
