/** Cola offline de reportes de voz (IndexedDB vía idb-keyval). */

const PREFIX = 'offline_report_';

export async function listOfflineReportKeys() {
  const { keys } = await import('idb-keyval');
  const all = await keys();
  return all.filter((k) => k.toString().startsWith(PREFIX));
}

export async function countOfflineReports() {
  return (await listOfflineReportKeys()).length;
}

export async function saveOfflineReport({ animal_name, animal_id, audioBlob }) {
  const { set } = await import('idb-keyval');
  const key = `${PREFIX}${Date.now()}`;
  await set(key, { animal_name, animal_id: animal_id || null, audioBlob, saved_at: Date.now() });
  return key;
}

export async function getOfflineReport(key) {
  const { get } = await import('idb-keyval');
  return get(key);
}

export async function deleteOfflineReport(key) {
  const { del } = await import('idb-keyval');
  await del(key);
}

export async function peekNextOfflineReport() {
  const keys = (await listOfflineReportKeys()).sort((a, b) =>
    String(a).localeCompare(String(b))
  );
  if (!keys.length) return null;
  const key = keys[0];
  const item = await getOfflineReport(key);
  return item ? { key, item } : null;
}
