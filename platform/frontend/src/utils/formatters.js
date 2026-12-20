/**
 * Format an ISO datetime string concisely as "HH:MM DD/MM/YYYY" (vi-VN).
 */
export function formatDateTimeCompact(iso) {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  const time = d.toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' });
  const date = d.toLocaleDateString('vi-VN', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
  });
  return `${time} ${date}`;
}

/**
 * Format an ISO datetime string using locale formatting, or fallback placeholder.
 */
export function formatDateTimeLocale(iso) {
  if (!iso) return '—';
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? iso : date.toLocaleString('vi-VN');
}

/**
 * Convert an ISO timestamp (or existing local datetime string) into
 * HTML <input type="datetime-local"> format ("YYYY-MM-DDTHH:mm") in local timezone.
 */
export function toLocalDateTimeInput(isoOrLocal) {
  if (!isoOrLocal) return '';
  if (/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(isoOrLocal)) return isoOrLocal;
  const d = new Date(isoOrLocal);
  if (Number.isNaN(d.getTime())) return '';
  const pad = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}
