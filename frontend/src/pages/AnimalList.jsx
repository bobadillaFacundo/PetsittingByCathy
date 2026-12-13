import { useEffect, useState } from "react";
import { apiUrl, authHeaders } from '../lib/api';

/** Lista de animales desde la API (stub legado; preferir Dashboard / MascotasCRUD). */
export default function AnimalList() {
  const [animals, setAnimals] = useState([]);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      setLoading(true);
      setError('');
      try {
        const res = await fetch(apiUrl(`/animals?t=${Date.now()}`), {
          headers: authHeaders({ "Cache-Control": "no-cache" }),
        });
        if (!res.ok) throw new Error('No se pudieron cargar los animales');
        const data = await res.json();
        if (!cancelled) setAnimals(Array.isArray(data) ? data : []);
      } catch (err) {
        if (!cancelled) setError(err.message || 'Error al cargar');
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => { cancelled = true; };
  }, []);

  return (
    <div className="p-8 max-w-4xl mx-auto">
      <h1 className="text-3xl font-bold mb-6 text-gray-800">Tus Animales</h1>
      {loading && <p className="text-gray-500">Cargando…</p>}
      {error && <p className="text-red-600">{error}</p>}
      {!loading && !error && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {animals.length === 0 ? (
            <p className="text-gray-500">No hay animales activos.</p>
          ) : (
            animals.map((animal) => (
              <div key={animal.id} className="bg-white p-6 rounded-2xl shadow-sm border border-gray-100 hover:shadow-md transition-shadow cursor-pointer">
                <h2 className="text-xl font-semibold text-gray-900">{animal.name}</h2>
                <span className="inline-block mt-3 px-3 py-1 rounded-full text-sm font-medium bg-green-100 text-green-700">
                  {animal.is_active ? 'Activo' : 'Inactivo'}
                </span>
              </div>
            ))
          )}
        </div>
      )}
    </div>
  );
}
