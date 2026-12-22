export function normalizeSearch(value) {
  return String(value || '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .trim();
}

function digitsOnly(value) {
  return String(value || '').replace(/\D+/g, '');
}

export function animalMatchesQuery(animal, query, extra = []) {
  const q = normalizeSearch(query);
  if (!q) return true;
  const fields = [
    animal?.name,
    animal?.breed_name,
    animal?.coat_color,
    animal?.residence,
    animal?.contact_name,
    animal?.contact_phone,
    animal?.contact_email,
    ...extra,
  ];
  if (fields.some((part) => normalizeSearch(part).includes(q))) return true;
  const qDigits = digitsOnly(query);
  if (qDigits.length >= 3) {
    const phone = digitsOnly(animal?.contact_phone);
    if (phone && (phone.includes(qDigits) || qDigits.includes(phone))) return true;
  }
  return false;
}
