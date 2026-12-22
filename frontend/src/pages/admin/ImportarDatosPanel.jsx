import { useMemo, useRef, useState } from 'react';
import { Upload, FileSpreadsheet, CheckCircle2, AlertCircle, Search } from 'lucide-react';
import { authFetch } from '../../lib/api';

const STATUS_LABEL = {
  matched: 'Encontrada',
  unmatched: 'Se va a crear en su categoría',
  ambiguous: 'Hay más de una con ese nombre',
};

function formatValue(value) {
  if (value === true) return 'Sí';
  if (value === false) return 'No';
  if (value == null || value === '') return '—';
  return String(value);
}

export default function ImportarDatosPanel() {
  const inputRef = useRef(null);
  const [files, setFiles] = useState([]);
  const [preview, setPreview] = useState(null);
  const [busy, setBusy] = useState(false);
  const [applying, setApplying] = useState(false);
  const [error, setError] = useState('');
  const [overwrite, setOverwrite] = useState(true);
  const [selected, setSelected] = useState({});
  const [chosenAnimal, setChosenAnimal] = useState({});
  const [openKey, setOpenKey] = useState(null);
  const [result, setResult] = useState(null);
  const [query, setQuery] = useState('');

  const rows = preview?.rows || [];

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return rows;
    return rows.filter((row) =>
      [row.display_name, row.raw_name, row.animal_name]
        .filter(Boolean)
        .some((name) => name.toLowerCase().includes(q))
    );
  }, [rows, query]);

  const selectedCount = rows.filter((row) => selected[row.row_key]).length;

  const analyze = async () => {
    if (!files.length) {
      setError('Subí el CSV (o ZIP) de perros y/o gatos.');
      return;
    }
    setBusy(true);
    setError('');
    setResult(null);
    try {
      const body = new FormData();
      files.forEach((file) => body.append('files', file));
      const res = await authFetch('/intake-import/preview', { method: 'POST', body });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || 'No se pudieron leer los formularios');
      setPreview(data);
      const nextSelected = {};
      const nextChosen = {};
      (data.rows || []).forEach((row) => {
        nextSelected[row.row_key] = row.status === 'matched' || row.status === 'unmatched';
        if (row.animal_id) nextChosen[row.row_key] = row.animal_id;
      });
      setSelected(nextSelected);
      setChosenAnimal(nextChosen);
    } catch (err) {
      setPreview(null);
      setError(err.message || 'Error al analizar');
    } finally {
      setBusy(false);
    }
  };

  const apply = async () => {
    const items = rows
      .filter((row) => selected[row.row_key])
      .map((row) => {
        const animalId = chosenAnimal[row.row_key] || row.animal_id || null;
        return {
          row_key: row.row_key,
          animal_id: animalId,
          create: !animalId && row.status === 'unmatched',
          name: row.display_name || row.raw_name,
          species_id: row.species_id || row.fields?.species_id || null,
          fields: row.fields || {},
        };
      })
      .filter((item) => item.animal_id || item.create);
    if (!items.length) {
      setError('Elegí al menos una ficha para completar o crear.');
      return;
    }
    setApplying(true);
    setError('');
    try {
      const res = await authFetch('/intake-import/apply', {
        method: 'POST',
        body: JSON.stringify({ overwrite, items }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || 'No se pudo importar');
      setResult(data);
    } catch (err) {
      setError(err.message || 'Error al importar');
    } finally {
      setApplying(false);
    }
  };

  return (
    <div className="pet-panel p-4 sm:p-6 animate-fade-in-up space-y-5">
      <div>
        <h2 className="text-xl font-bold text-gray-800 flex items-center gap-2">
          <FileSpreadsheet className="text-indigo-600" size={22} />
          Importar datos
        </h2>
        <p className="text-gray-500 text-sm mt-1">
          Subí las descargas de Google Forms (perros y gatos). Se busca cada mascota por nombre; si hay
          varias con el mismo nombre, se distingue por teléfono, email u otros datos. Cada una queda en su
          categoría (perros, gatos, conejos). Si volvés a cargar el ZIP, los datos nuevos pisan a los
          anteriores. Lo que falte lo completa después el admin.
        </p>
      </div>

      <div className="rounded-2xl border border-dashed border-indigo-200 bg-indigo-50/40 p-4 space-y-3">
        <input
          ref={inputRef}
          type="file"
          accept=".csv,.zip,text/csv,application/zip"
          multiple
          className="hidden"
          onChange={(e) => setFiles(Array.from(e.target.files || []))}
        />
        <div className="flex flex-col sm:flex-row gap-2 sm:items-center">
          <button
            type="button"
            onClick={() => inputRef.current?.click()}
            className="pet-btn pet-btn--secondary px-4 py-2 text-sm inline-flex items-center gap-2"
          >
            <Upload size={16} />
            Elegir CSV / ZIP
          </button>
          <button
            type="button"
            disabled={busy || !files.length}
            onClick={analyze}
            className="pet-btn pet-btn--primary px-4 py-2 text-sm disabled:opacity-50"
          >
            {busy ? 'Analizando…' : 'Analizar y buscar nombres'}
          </button>
        </div>
        {files.length > 0 && (
          <p className="text-xs text-indigo-900">
            {files.map((f) => f.name).join(' · ')}
          </p>
        )}
      </div>

      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 text-red-800 px-3 py-2 text-sm flex gap-2">
          <AlertCircle size={16} className="shrink-0 mt-0.5" />
          {error}
        </div>
      )}

      {preview && (
        <>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
            <div className="rounded-xl bg-white border border-gray-100 p-3">
              <p className="text-[11px] uppercase font-bold text-gray-500">Filas</p>
              <p className="text-lg font-black text-gray-900">{preview.total}</p>
            </div>
            <div className="rounded-xl bg-emerald-50 border border-emerald-100 p-3">
              <p className="text-[11px] uppercase font-bold text-emerald-700">Encontradas</p>
              <p className="text-lg font-black text-emerald-900">{preview.matched}</p>
            </div>
            <div className="rounded-xl bg-amber-50 border border-amber-100 p-3">
              <p className="text-[11px] uppercase font-bold text-amber-700">Se crean</p>
              <p className="text-lg font-black text-amber-900">{preview.unmatched}</p>
            </div>
            <div className="rounded-xl bg-orange-50 border border-orange-100 p-3">
              <p className="text-[11px] uppercase font-bold text-orange-700">Ambiguas</p>
              <p className="text-lg font-black text-orange-900">{preview.ambiguous}</p>
            </div>
          </div>

          <div className="flex flex-col sm:flex-row gap-3 sm:items-center sm:justify-between">
            <label className="relative flex-1">
              <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Filtrar por nombre…"
                className="pet-input text-sm w-full pl-9"
              />
            </label>
            <label className="flex items-center gap-2 text-sm text-gray-700">
              <input
                type="checkbox"
                checked={overwrite}
                onChange={(e) => setOverwrite(e.target.checked)}
                className="w-4 h-4 rounded border-gray-300 text-indigo-600"
              />
              Si hay datos distintos, reemplazar los anteriores
            </label>
          </div>

          <div className="space-y-2">
            {filtered.map((row) => {
              const canPick = row.status === 'matched' || row.status === 'ambiguous' || row.status === 'unmatched';
              const animalId = chosenAnimal[row.row_key] || row.animal_id;
              const canSelect = Boolean(animalId) || row.status === 'unmatched';
              return (
                <div key={row.row_key} className="rounded-2xl border border-gray-100 bg-white p-3">
                  <div className="flex items-start gap-3">
                    <input
                      type="checkbox"
                      className="mt-1 w-4 h-4 rounded border-gray-300 text-indigo-600"
                      disabled={!canSelect}
                      checked={Boolean(selected[row.row_key] && canSelect)}
                      onChange={(e) =>
                        setSelected((prev) => ({ ...prev, [row.row_key]: e.target.checked }))
                      }
                    />
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <p className="font-bold text-gray-900">{row.display_name || row.raw_name}</p>
                        <span
                          className={`text-[10px] font-bold uppercase tracking-wide px-2 py-0.5 rounded-full ${
                            row.status === 'matched'
                              ? 'bg-emerald-100 text-emerald-800'
                              : row.status === 'ambiguous'
                                ? 'bg-orange-100 text-orange-800'
                                : 'bg-gray-100 text-gray-600'
                          }`}
                        >
                          {STATUS_LABEL[row.status] || row.status}
                        </span>
                      </div>
                      <p className="text-xs text-gray-500 mt-0.5">
                        Formulario {row.form_kind === 'cat' ? 'gatos' : 'perros'}
                        {row.species_kind === 'rabbit' ? ' · categoría conejos' : row.species_kind === 'cat' ? ' · categoría gatos' : ' · categoría perros'}
                        {row.animal_name ? ` · ficha ${row.animal_name}` : ''}
                        {row.match_reason ? ` · coincide por ${row.match_reason}` : ''}
                        {row.breed_raw ? ` · raza ${row.breed_raw}` : ''}
                      </p>
                      {row.status === 'ambiguous' && (
                        <select
                          className="pet-select text-sm mt-2 w-full sm:w-80"
                          value={animalId || ''}
                          onChange={(e) => {
                            const id = e.target.value ? parseInt(e.target.value, 10) : null;
                            setChosenAnimal((prev) => ({ ...prev, [row.row_key]: id }));
                            setSelected((prev) => ({ ...prev, [row.row_key]: Boolean(id) }));
                          }}
                        >
                          <option value="">Elegí cuál es, mirando teléfono u otros datos</option>
                          {(row.candidates || []).map((c) => (
                            <option key={c.id} value={c.id}>
                              {c.name} ({c.species_name || 'sin especie'})
                              {c.contact_phone ? ` · ${c.contact_phone}` : ''}
                              {c.contact_email ? ` · ${c.contact_email}` : ''}
                              {c.is_active ? '' : ' · inactiva'}
                            </option>
                          ))}
                        </select>
                      )}
                      {canPick && (
                        <button
                          type="button"
                          className="text-xs font-bold text-indigo-700 mt-2"
                          onClick={() => setOpenKey(openKey === row.row_key ? null : row.row_key)}
                        >
                          {openKey === row.row_key ? 'Ocultar campos' : 'Ver campos a completar'}
                        </button>
                      )}
                      {openKey === row.row_key && (
                        <div className="mt-2 overflow-x-auto">
                          <table className="min-w-full text-xs">
                            <thead>
                              <tr className="text-left text-gray-500">
                                <th className="py-1 pr-3">Campo</th>
                                <th className="py-1 pr-3">Ahora</th>
                                <th className="py-1">Formulario</th>
                              </tr>
                            </thead>
                            <tbody>
                              {(row.changes || []).map((change) => (
                                <tr key={change.field} className="border-t border-gray-50">
                                  <td className="py-1 pr-3 font-medium text-gray-700">{change.label}</td>
                                  <td className="py-1 pr-3 text-gray-500">{formatValue(change.current)}</td>
                                  <td className="py-1 text-gray-900">{formatValue(change.incoming)}</td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>

          <div className="flex flex-col sm:flex-row gap-2 sm:items-center sm:justify-between pt-2">
            <p className="text-sm text-gray-600">{selectedCount} fichas seleccionadas</p>
            <button
              type="button"
              disabled={applying || selectedCount === 0}
              onClick={apply}
              className="pet-btn pet-btn--primary px-4 py-2 text-sm disabled:opacity-50"
            >
              {applying ? 'Importando…' : 'Completar o crear fichas'}
            </button>
          </div>
        </>
      )}

      {result && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 text-emerald-950 px-3 py-3 text-sm flex gap-2">
          <CheckCircle2 size={18} className="shrink-0 mt-0.5" />
          <div>
            <p className="font-bold">Importación lista</p>
            <p>
              Se importaron {result.ok} ficha{result.ok === 1 ? '' : 's'}
              {result.created ? ` · ${result.created} nueva${result.created === 1 ? '' : 's'}` : ''}
              {result.failed ? ` · ${result.failed} sin aplicar` : ''}.
            </p>
            <p className="mt-1">
              Abrí Guardería y completá en cada ficha los datos que no vinieron en el formulario
              (residencia, peso, pelaje, foto, etc.).
            </p>
            {(result.results || []).filter((row) => row.ok && row.missing?.length).length > 0 && (
              <ul className="mt-2 space-y-1 text-xs">
                {(result.results || [])
                  .filter((row) => row.ok && row.missing?.length)
                  .map((row) => (
                    <li key={row.row_key}>
                      <span className="font-bold">{row.animal_name}</span>
                      {row.created ? ' (nueva)' : ''}: falta {row.missing.join(', ')}
                    </li>
                  ))}
              </ul>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
