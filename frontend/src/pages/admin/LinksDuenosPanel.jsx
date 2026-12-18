import { useCallback, useEffect, useState } from 'react';
import { Link2, RefreshCw, Trash2, MessageCircle, Copy, AlertCircle, ExternalLink } from 'lucide-react';
import { authFetch } from '../../lib/api';

function absoluteShareUrl(path) {
  if (!path) return '';
  if (path.startsWith('http')) return path;
  return `${window.location.origin}${path}`;
}

export default function LinksDuenosPanel() {
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await authFetch('/animals/owner-shares');
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || 'No se pudo cargar el listado');
      }
      setItems(await res.json());
    } catch (err) {
      setError(err.message || 'Error');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const revoke = async (row) => {
    if (!confirm(`¿Revocar el link de ${row.animal_name}? El dueño ya no podrá verlo.`)) return;
    try {
      const res = await authFetch(`/animals/${row.animal_id}/owner-share`, { method: 'DELETE' });
      if (!res.ok && res.status !== 204) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || 'No se pudo revocar');
      }
      await load();
    } catch (err) {
      alert(err.message || 'Error al revocar');
    }
  };

  const copyLink = async (row) => {
    const url = absoluteShareUrl(row.share_path);
    try {
      await navigator.clipboard.writeText(url);
      alert('Link copiado');
    } catch {
      prompt('Copiá el link:', url);
    }
  };

  return (
    <div className="pet-panel overflow-hidden animate-fade-in-up space-y-4">
      <div className="pet-panel-header">
        <div className="flex items-center gap-3 min-w-0">
          <div className="bg-teal-100 p-2.5 rounded-xl text-teal-700 shrink-0">
            <Link2 size={24} />
          </div>
          <div className="min-w-0">
            <h2 className="text-xl font-bold text-gray-800">Links a dueños</h2>
            <p className="text-sm text-gray-500 font-medium mt-1">
              Solo guardería activa. Al dar de baja la mascota el link se borra solo.
            </p>
          </div>
        </div>
        <button type="button" onClick={load} disabled={loading} className="pet-btn pet-btn--secondary px-3 py-2 text-sm">
          <RefreshCw size={16} className={loading ? 'animate-spin' : ''} />
          Actualizar
        </button>
      </div>

      {error && (
        <div className="flex items-center gap-2 text-red-700 bg-red-50 border border-red-100 rounded-xl px-4 py-3 text-sm">
          <AlertCircle size={18} />
          {error}
        </div>
      )}

      <div className="rounded-2xl border border-gray-200 bg-white overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-gray-50 text-left text-xs uppercase text-gray-500">
              <tr>
                <th className="px-4 py-3">Mascota</th>
                <th className="px-4 py-3">Teléfono</th>
                <th className="px-4 py-3">Link</th>
                <th className="px-4 py-3 w-40" />
              </tr>
            </thead>
            <tbody>
              {!loading && items.length === 0 && (
                <tr>
                  <td colSpan={4} className="px-4 py-12 text-center text-gray-400">
                    No hay links activos. Generálos desde la ficha de una mascota de guardería.
                  </td>
                </tr>
              )}
              {items.map((row) => {
                const url = absoluteShareUrl(row.share_path);
                return (
                  <tr key={row.animal_id} className="border-t border-gray-100">
                    <td className="px-4 py-3 font-semibold text-gray-900">
                      {row.animal_name}
                      {row.contact_name ? (
                        <span className="block text-xs font-normal text-gray-500">{row.contact_name}</span>
                      ) : null}
                    </td>
                    <td className="px-4 py-3 text-gray-600 whitespace-nowrap">{row.contact_phone || '—'}</td>
                    <td className="px-4 py-3">
                      <a
                        href={url}
                        target="_blank"
                        rel="noreferrer"
                        className="text-teal-700 hover:underline inline-flex items-center gap-1 text-xs font-medium break-all"
                      >
                        {url.replace(/^https?:\/\//, '')}
                        <ExternalLink size={12} className="shrink-0" />
                      </a>
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex gap-1 justify-end">
                        <button type="button" onClick={() => copyLink(row)} className="p-2 rounded-lg hover:bg-gray-100 text-gray-600" title="Copiar">
                          <Copy size={16} />
                        </button>
                        {row.whatsapp_url && (
                          <a
                            href={row.whatsapp_url}
                            target="_blank"
                            rel="noreferrer"
                            className="p-2 rounded-lg hover:bg-emerald-50 text-emerald-600"
                            title="WhatsApp"
                          >
                            <MessageCircle size={16} />
                          </a>
                        )}
                        <button type="button" onClick={() => revoke(row)} className="p-2 rounded-lg hover:bg-red-50 text-red-600" title="Revocar">
                          <Trash2 size={16} />
                        </button>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
