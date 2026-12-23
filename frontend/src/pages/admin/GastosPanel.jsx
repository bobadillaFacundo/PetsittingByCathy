import { useCallback, useEffect, useMemo, useState } from 'react';
import { createPortal } from 'react-dom';
import {
  Wallet,
  Plus,
  Pencil,
  Trash2,
  X,
  Save,
  RefreshCw,
  AlertCircle,
} from 'lucide-react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  Cell,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  LineChart,
  Line,
} from 'recharts';
import { authFetch } from '../../lib/api';

const CATEGORY_LABELS = {
  desparasitacion_interna: 'Desparasitación interna',
  desparasitacion_externa: 'Desparasitación externa',
  desparasitacion: 'Desparasitación (legado)',
  veterinario: 'Veterinario',
  guarderia: 'Guardería',
  comida: 'Comida',
  supermercado: 'Supermercado',
  personal: 'Personal',
  agua: 'Agua',
  luz: 'Luz',
  corta_pasto: 'Cortar pasto',
  arreglos: 'Arreglos',
  otros: 'Otros',
};

const CATEGORY_OPTIONS = [
  'desparasitacion_interna',
  'desparasitacion_externa',
  'veterinario',
  'guarderia',
  'comida',
  'supermercado',
  'personal',
  'agua',
  'luz',
  'corta_pasto',
  'arreglos',
  'otros',
];

const CATEGORY_COLORS = {
  desparasitacion_interna: '#6366f1',
  desparasitacion_externa: '#8b5cf6',
  veterinario: '#ef4444',
  guarderia: '#14b8a6',
  comida: '#f59e0b',
  supermercado: '#fb923c',
  personal: '#ec4899',
  agua: '#06b6d4',
  luz: '#eab308',
  corta_pasto: '#22c55e',
  arreglos: '#a855f7',
  otros: '#94a3b8',
};

const CATEGORIES_WITH_ANIMAL = new Set([
  'desparasitacion_interna',
  'desparasitacion_externa',
  'desparasitacion',
  'veterinario',
  'guarderia',
]);

function allowsAnimal(category) {
  return CATEGORIES_WITH_ANIMAL.has(category);
}

const MONTH_NAMES = [
  'Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio',
  'Julio', 'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre',
];

function money(n) {
  const v = Number(n || 0);
  return v.toLocaleString('es-AR', { style: 'currency', currency: 'ARS', maximumFractionDigits: 0 });
}

function apiErrorMessage(detail, fallback) {
  if (typeof detail === 'string' && detail.trim()) return detail;
  if (Array.isArray(detail)) {
    const parts = detail
      .map((item) => {
        if (typeof item === 'string') return item;
        if (item && typeof item.msg === 'string') return item.msg;
        return '';
      })
      .filter(Boolean);
    if (parts.length) return parts.join('. ');
  }
  return fallback;
}

function emptyForm() {
  const today = new Date();
  const iso = today.toISOString().slice(0, 10);
  return {
    date: iso,
    category: 'comida',
    amount: '',
    notes: '',
    animal_id: '',
  };
}

export default function GastosPanel() {
  const now = new Date();
  const [year, setYear] = useState(now.getFullYear());
  const [month, setMonth] = useState(now.getMonth() + 1);
  const [categoryFilter, setCategoryFilter] = useState('');
  const [items, setItems] = useState([]);
  const [summary, setSummary] = useState(null);
  const [trends, setTrends] = useState(null);
  const [animals, setAnimals] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [modalOpen, setModalOpen] = useState(false);
  const [editingId, setEditingId] = useState(null);
  const [form, setForm] = useState(emptyForm());
  const [saving, setSaving] = useState(false);

  const years = useMemo(() => {
    const start = 2024;
    const end = 2030;
    const list = [];
    for (let y = end; y >= start; y -= 1) list.push(y);
    return list;
  }, []);

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const qs = new URLSearchParams({ year: String(year), month: String(month) });
      if (categoryFilter) qs.set('category', categoryFilter);
      const [listRes, sumRes, trendRes, animalsRes] = await Promise.all([
        authFetch(`/expenses?${qs}`),
        authFetch(`/expenses/summary?year=${year}&month=${month}`),
        authFetch('/expenses/trends?months=12'),
        authFetch('/animals?include_inactive=true'),
      ]);
      if (!listRes.ok) throw new Error('No se pudo cargar el listado');
      if (!sumRes.ok) throw new Error('No se pudo cargar el resumen');
      if (!trendRes.ok) throw new Error('No se pudo cargar la tendencia');
      setItems(await listRes.json());
      setSummary(await sumRes.json());
      setTrends(await trendRes.json());
      if (animalsRes.ok) {
        const a = await animalsRes.json();
        setAnimals(Array.isArray(a) ? a : []);
      }
    } catch (err) {
      console.error(err);
      setError(err.message || 'Error al cargar gastos');
    } finally {
      setLoading(false);
    }
  }, [year, month, categoryFilter]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    if (!modalOpen) return undefined;
    const prev = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => {
      document.body.style.overflow = prev;
    };
  }, [modalOpen]);

  const categoryBars = useMemo(() => {
    if (!summary?.by_category?.length) return [];
    return summary.by_category.map((c) => ({
      name: CATEGORY_LABELS[c.category] || c.category,
      total: c.total,
      fill: CATEGORY_COLORS[c.category] || '#64748b',
    }));
  }, [summary]);

  const trendLine = useMemo(() => {
    if (!trends?.series?.length) return [];
    return trends.series.map((p) => ({
      label: p.label,
      total: p.total,
    }));
  }, [trends]);

  const openCreate = () => {
    setEditingId(null);
    setForm(emptyForm());
    setModalOpen(true);
  };

  const openEdit = (row) => {
    setEditingId(row.id);
    setForm({
      date: String(row.date).slice(0, 10),
      category: row.category,
      amount: String(row.amount),
      notes: row.notes || '',
      animal_id: row.animal_id ? String(row.animal_id) : '',
    });
    setModalOpen(true);
  };

  const handleSave = async (e) => {
    e.preventDefault();
    const amount = Number(form.amount);
    if (!form.date || !form.category || !(amount > 0)) {
      alert('Completá fecha, categoría y un monto mayor a 0');
      return;
    }
    if (form.category === 'otros' && !(form.notes || '').trim()) {
      alert('En “Otros” conviene aclarar el detalle en la nota');
    }
    setSaving(true);
    try {
      const withAnimal = allowsAnimal(form.category);
      const body = {
        date: form.date,
        category: form.category,
        amount,
        notes: form.notes?.trim() || null,
        animal_id: withAnimal && form.animal_id ? Number(form.animal_id) : null,
      };
      const res = await authFetch(editingId ? `/expenses/${editingId}` : '/expenses', {
        method: editingId ? 'PUT' : 'POST',
        body: JSON.stringify(body),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(apiErrorMessage(err.detail, 'No se pudo guardar'));
      }
      setModalOpen(false);
      await load();
    } catch (err) {
      alert(err.message || 'Error al guardar');
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (row) => {
    if (!confirm(`¿Eliminar gasto de ${money(row.amount)} (${CATEGORY_LABELS[row.category] || row.category})?`)) {
      return;
    }
    try {
      const res = await authFetch(`/expenses/${row.id}`, { method: 'DELETE' });
      if (!res.ok && res.status !== 204) {
        const err = await res.json().catch(() => ({}));
        throw new Error(apiErrorMessage(err.detail, 'No se pudo eliminar'));
      }
      await load();
    } catch (err) {
      alert(err.message || 'Error al eliminar');
    }
  };

  const delta = summary?.delta_percent;
  const deltaLabel =
    delta == null
      ? 'Sin mes anterior'
      : `${delta >= 0 ? '+' : ''}${delta.toFixed(0)}% vs mes ant.`;

  return (
    <div className="pet-panel animate-fade-in-up !overflow-visible">
      <div className="pet-panel-header items-start sm:items-center">
        <div className="flex items-center gap-3 min-w-0 flex-1 w-full sm:w-auto">
          <div className="bg-emerald-100 p-2.5 rounded-xl text-emerald-700 shrink-0">
            <Wallet size={24} />
          </div>
          <div className="min-w-0 flex-1">
            <h2 className="text-lg sm:text-xl font-bold text-gray-800">Gastos</h2>
            <p className="text-xs sm:text-sm text-gray-500 font-medium mt-1">
              Desparasitación, vet, comida, servicios y otros.
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2 shrink-0">
          <button type="button" onClick={load} disabled={loading} className="pet-btn pet-btn--secondary px-3 py-2 text-sm">
            <RefreshCw size={16} className={loading ? 'animate-spin' : ''} />
          </button>
          <button type="button" onClick={openCreate} className="pet-btn pet-btn--primary px-4 py-2 text-sm">
            <Plus size={16} />
            Nuevo
          </button>
        </div>
      </div>

      <div className="p-3 sm:p-4 md:p-6 space-y-5 pb-[calc(6rem+var(--safe-bottom))] md:pb-6">
      <div className="flex flex-wrap gap-3 items-end">
        <label className="text-sm">
          <span className="block text-xs font-bold text-gray-500 mb-1">Mes</span>
          <select
            className="pet-input"
            value={month}
            onChange={(e) => setMonth(Number(e.target.value))}
          >
            {MONTH_NAMES.map((name, i) => (
              <option key={name} value={i + 1}>{name}</option>
            ))}
          </select>
        </label>
        <label className="text-sm">
          <span className="block text-xs font-bold text-gray-500 mb-1">Año</span>
          <select
            className="pet-input"
            value={year}
            onChange={(e) => setYear(Number(e.target.value))}
          >
            {years.map((y) => (
              <option key={y} value={y}>{y}</option>
            ))}
          </select>
        </label>
        <label className="text-sm">
          <span className="block text-xs font-bold text-gray-500 mb-1">Categoría</span>
          <select
            className="pet-input"
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
          >
            <option value="">Todas</option>
            {CATEGORY_OPTIONS.map((id) => (
              <option key={id} value={id}>{CATEGORY_LABELS[id]}</option>
            ))}
          </select>
        </label>
      </div>

      {error && (
        <div className="flex items-center gap-2 text-red-700 bg-red-50 border border-red-100 rounded-xl px-4 py-3 text-sm">
          <AlertCircle size={18} />
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        <div className="rounded-2xl border border-gray-200 bg-white p-4">
          <p className="text-xs font-bold uppercase tracking-wide text-gray-500">Total del mes</p>
          <p className="mt-2 text-2xl font-black text-gray-900">{money(summary?.total)}</p>
          <p className="text-xs text-gray-500 mt-1">{summary?.count || 0} movimientos</p>
        </div>
        <div className="rounded-2xl border border-gray-200 bg-white p-4">
          <p className="text-xs font-bold uppercase tracking-wide text-gray-500">Vs mes anterior</p>
          <p className={`mt-2 text-2xl font-black ${delta != null && delta > 0 ? 'text-red-600' : delta != null && delta < 0 ? 'text-emerald-600' : 'text-gray-900'}`}>
            {deltaLabel}
          </p>
          <p className="text-xs text-gray-500 mt-1">Antes: {money(summary?.previous_month_total)}</p>
        </div>
        <div className="rounded-2xl border border-gray-200 bg-white p-4">
          <p className="text-xs font-bold uppercase tracking-wide text-gray-500">Proyección</p>
          <p className="mt-2 text-2xl font-black text-gray-900">
            {summary?.projected_month_total != null ? money(summary.projected_month_total) : '—'}
          </p>
          <p className="text-xs text-gray-500 mt-1">
            Prom. diario {money(summary?.daily_average)}
          </p>
        </div>
        <div className="rounded-2xl border border-gray-200 bg-white p-4">
          <p className="text-xs font-bold uppercase tracking-wide text-gray-500">Mayor rubro</p>
          <p className="mt-2 text-xl font-black text-gray-900">
            {summary?.top_category ? (CATEGORY_LABELS[summary.top_category] || summary.top_category) : '—'}
          </p>
          <p className="text-xs text-gray-500 mt-1">
            {summary?.by_category?.[0] ? money(summary.by_category[0].total) : '—'}
          </p>
        </div>
      </div>

      {(summary?.insight || trends?.insight) && (
        <p className="text-sm text-gray-600 bg-emerald-50/80 border border-emerald-100 rounded-xl px-4 py-3">
          {summary?.insight}{' '}
          {trends?.insight && trends.insight !== summary?.insight ? trends.insight : ''}
        </p>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="rounded-2xl border border-gray-200 bg-white p-4">
          <h3 className="text-sm font-bold text-gray-700 mb-3">Por categoría (mes)</h3>
          {categoryBars.length === 0 ? (
            <p className="text-sm text-gray-400 py-10 text-center">Sin datos este mes</p>
          ) : (
            <ResponsiveContainer width="100%" height={240} minHeight={240}>
              <BarChart data={categoryBars} margin={{ top: 8, right: 8, left: -8, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                <XAxis dataKey="name" tick={{ fontSize: 10 }} interval={0} angle={-20} textAnchor="end" height={60} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip formatter={(v) => money(v)} />
                <Bar dataKey="total" name="Total" radius={[6, 6, 0, 0]}>
                  {categoryBars.map((entry) => (
                    <Cell key={entry.name} fill={entry.fill} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          )}
        </div>
        <div className="rounded-2xl border border-gray-200 bg-white p-4">
          <h3 className="text-sm font-bold text-gray-700 mb-3">Tendencia (12 meses)</h3>
          {trendLine.length === 0 ? (
            <p className="text-sm text-gray-400 py-10 text-center">Sin historial</p>
          ) : (
            <ResponsiveContainer width="100%" height={240} minHeight={240}>
              <LineChart data={trendLine} margin={{ top: 8, right: 8, left: -8, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" />
                <XAxis dataKey="label" tick={{ fontSize: 10 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip formatter={(v) => money(v)} />
                <Legend />
                <Line type="monotone" dataKey="total" name="Total" stroke="#059669" strokeWidth={2} dot={{ r: 3 }} />
              </LineChart>
            </ResponsiveContainer>
          )}
        </div>
      </div>

      <div className="rounded-2xl border border-gray-200 bg-white overflow-hidden">
        <div className="px-4 py-3 border-b border-gray-100 flex items-center justify-between">
          <h3 className="text-sm font-bold text-gray-700">Movimientos</h3>
          {loading && <span className="text-xs text-gray-400">Cargando…</span>}
        </div>

        {/* Móvil: tarjetas con toda la info */}
        <div className="md:hidden divide-y divide-gray-100">
          {items.length === 0 && !loading && (
            <p className="px-4 py-10 text-center text-gray-400 text-sm">No hay gastos en este periodo</p>
          )}
          {items.map((row) => (
            <div key={row.id} className="px-4 py-3 space-y-2">
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <p className="text-xs text-gray-500">{String(row.date).slice(0, 10)}</p>
                  <span
                    className="inline-flex mt-1 px-2 py-0.5 rounded-lg text-xs font-semibold text-white"
                    style={{ background: CATEGORY_COLORS[row.category] || '#64748b' }}
                  >
                    {CATEGORY_LABELS[row.category] || row.category}
                  </span>
                </div>
                <p className="font-bold text-gray-900 whitespace-nowrap">{money(row.amount)}</p>
              </div>
              {row.animal_name ? (
                <p className="text-sm text-gray-700">
                  <span className="text-gray-500">Mascota:</span> {row.animal_name}
                </p>
              ) : null}
              {row.notes ? (
                <p className="text-sm text-gray-600 whitespace-pre-wrap break-words">{row.notes}</p>
              ) : null}
              <div className="flex gap-1 justify-end">
                <button type="button" onClick={() => openEdit(row)} className="p-2 rounded-lg hover:bg-indigo-50 text-indigo-600" title="Editar">
                  <Pencil size={16} />
                </button>
                <button type="button" onClick={() => handleDelete(row)} className="p-2 rounded-lg hover:bg-red-50 text-red-600" title="Eliminar">
                  <Trash2 size={16} />
                </button>
              </div>
            </div>
          ))}
        </div>

        {/* Desktop: tabla */}
        <div className="hidden md:block overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-gray-50 text-left text-xs uppercase text-gray-500">
              <tr>
                <th className="px-4 py-3">Fecha</th>
                <th className="px-4 py-3">Categoría</th>
                <th className="px-4 py-3">Monto</th>
                <th className="px-4 py-3">Mascota</th>
                <th className="px-4 py-3">Nota</th>
                <th className="px-4 py-3 w-24" />
              </tr>
            </thead>
            <tbody>
              {items.length === 0 && !loading && (
                <tr>
                  <td colSpan={6} className="px-4 py-10 text-center text-gray-400">
                    No hay gastos en este periodo
                  </td>
                </tr>
              )}
              {items.map((row) => (
                <tr key={row.id} className="border-t border-gray-100 hover:bg-gray-50/80">
                  <td className="px-4 py-3 whitespace-nowrap align-top">{String(row.date).slice(0, 10)}</td>
                  <td className="px-4 py-3 align-top">
                    <span
                      className="inline-flex px-2 py-0.5 rounded-lg text-xs font-semibold text-white"
                      style={{ background: CATEGORY_COLORS[row.category] || '#64748b' }}
                    >
                      {CATEGORY_LABELS[row.category] || row.category}
                    </span>
                  </td>
                  <td className="px-4 py-3 font-semibold whitespace-nowrap align-top">{money(row.amount)}</td>
                  <td className="px-4 py-3 text-gray-600 align-top">{row.animal_name || '—'}</td>
                  <td className="px-4 py-3 text-gray-600 align-top max-w-xs whitespace-pre-wrap break-words">
                    {row.notes || '—'}
                  </td>
                  <td className="px-4 py-3 align-top">
                    <div className="flex gap-1 justify-end">
                      <button type="button" onClick={() => openEdit(row)} className="p-2 rounded-lg hover:bg-indigo-50 text-indigo-600" title="Editar">
                        <Pencil size={16} />
                      </button>
                      <button type="button" onClick={() => handleDelete(row)} className="p-2 rounded-lg hover:bg-red-50 text-red-600" title="Eliminar">
                        <Trash2 size={16} />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
      </div>

      {modalOpen &&
        createPortal(
          <div
            className="fixed inset-0 flex items-center justify-center p-3 sm:p-4 bg-black/45"
            style={{ zIndex: 200, overflow: 'hidden' }}
            onClick={() => setModalOpen(false)}
            role="presentation"
          >
            <div
              className="w-full max-w-md bg-white rounded-2xl shadow-xl overflow-hidden"
              onClick={(e) => e.stopPropagation()}
            >
              <div className="flex items-center justify-between px-4 py-3 border-b border-gray-100">
                <h3 className="font-bold text-gray-800 text-base">
                  {editingId ? 'Editar gasto' : 'Nuevo gasto'}
                </h3>
                <button type="button" onClick={() => setModalOpen(false)} className="p-1.5 rounded-lg hover:bg-gray-100">
                  <X size={18} />
                </button>
              </div>
              <form onSubmit={handleSave} className="p-4 space-y-2.5">
                <div className="grid grid-cols-2 gap-2.5">
                  <label className="block text-sm min-w-0">
                    <span className="text-[11px] font-bold text-gray-500">Fecha</span>
                    <input
                      type="date"
                      required
                      className="pet-input w-full mt-0.5 py-2 text-sm"
                      value={form.date}
                      onChange={(e) => setForm((f) => ({ ...f, date: e.target.value }))}
                    />
                  </label>
                  <label className="block text-sm min-w-0">
                    <span className="text-[11px] font-bold text-gray-500">Monto</span>
                    <input
                      type="number"
                      min="0"
                      step="0.01"
                      required
                      className="pet-input w-full mt-0.5 py-2 text-sm"
                      value={form.amount}
                      onChange={(e) => setForm((f) => ({ ...f, amount: e.target.value }))}
                      placeholder="0"
                    />
                  </label>
                </div>
                <label className="block text-sm">
                  <span className="text-[11px] font-bold text-gray-500">Categoría</span>
                  <select
                    required
                    className="pet-input w-full mt-0.5 py-2 text-sm"
                    value={form.category}
                    onChange={(e) => {
                      const category = e.target.value;
                      setForm((f) => ({
                        ...f,
                        category,
                        animal_id: allowsAnimal(category) ? f.animal_id : '',
                      }));
                    }}
                  >
                    {CATEGORY_OPTIONS.map((id) => (
                      <option key={id} value={id}>{CATEGORY_LABELS[id]}</option>
                    ))}
                  </select>
                </label>
                <label className={`block text-sm ${allowsAnimal(form.category) ? '' : 'opacity-50'}`}>
                  <span className="text-[11px] font-bold text-gray-500">Mascota (opcional)</span>
                  <select
                    className="pet-input w-full mt-0.5 py-2 text-sm"
                    value={allowsAnimal(form.category) ? form.animal_id : ''}
                    disabled={!allowsAnimal(form.category)}
                    onChange={(e) => setForm((f) => ({ ...f, animal_id: e.target.value }))}
                  >
                    <option value="">
                      {allowsAnimal(form.category) ? 'Ninguna / gasto general' : 'No aplica a esta categoría'}
                    </option>
                    {allowsAnimal(form.category) &&
                      animals.map((a) => (
                        <option key={a.id} value={a.id}>
                          {a.name}{a.species?.name ? ` (${a.species.name})` : ''}
                        </option>
                      ))}
                  </select>
                </label>
                <label className="block text-sm">
                  <span className="text-[11px] font-bold text-gray-500">
                    Nota{form.category === 'otros' ? ' (recomendada)' : ''}
                  </span>
                  <input
                    type="text"
                    className="pet-input w-full mt-0.5 py-2 text-sm"
                    value={form.notes}
                    onChange={(e) => setForm((f) => ({ ...f, notes: e.target.value }))}
                    placeholder={form.category === 'otros' ? 'Detalle del gasto…' : 'Opcional'}
                  />
                </label>
                <div className="flex justify-end gap-2 pt-1">
                  <button type="button" onClick={() => setModalOpen(false)} className="pet-btn pet-btn--ghost px-3 py-2 text-sm">
                    Cancelar
                  </button>
                  <button type="submit" disabled={saving} className="pet-btn pet-btn--primary px-3 py-2 text-sm">
                    <Save size={16} />
                    {saving ? 'Guardando…' : 'Guardar'}
                  </button>
                </div>
              </form>
            </div>
          </div>,
          document.body,
        )}
    </div>
  );
}
