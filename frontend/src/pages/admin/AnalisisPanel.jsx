import { useState, useEffect } from 'react';
import { Activity, Play, RefreshCw, AlertCircle, CheckCircle2 } from 'lucide-react';
import { authFetch } from '../../lib/api';
import AnimalCategorySearch from '../../components/AnimalCategorySearch';
import { animalMatchesQuery } from '../../lib/animalSearch';

const SPECIES_INFO = {
  1: { name: "Perros", emoji: "🐶" },
  2: { name: "Gatos", emoji: "🐱" },
  3: { name: "Loros", emoji: "🦜" },
  4: { name: "Conejos", emoji: "🐰" },
  5: { name: "Tortugas", emoji: "🐢" },
  6: { name: "Erizos", emoji: "🦔" }
};

export default function AnalisisPanel() {
  const [animals, setAnimals] = useState([]);
  const [loadingAnimals, setLoadingAnimals] = useState(true);
  const [analyses, setAnalyses] = useState({}); // { animal_id: { loading: boolean, data: string, error: string } }
  const [selectedSpeciesId, setSelectedSpeciesId] = useState(null);
  const [animalQuery, setAnimalQuery] = useState('');
  
  useEffect(() => {
    fetchAnimals();
  }, []);

  const fetchAnimals = async () => {
    try {
      setLoadingAnimals(true);
      const res = await authFetch('/animals');
      if (!res.ok) throw new Error();
      const data = await res.json();
      const activeAnimals = data.filter(a => a.is_active);
      setAnimals(activeAnimals);
    } catch (error) {
      console.error("Error al cargar mascotas:", error);
    } finally {
      setLoadingAnimals(false);
    }
  };

  const generateAnalysis = async (animalId, currentAnalyses) => {
    // Usamos el estado actual si se provee, o una función de actualización funcional
    setAnalyses(prev => ({
      ...prev,
      [animalId]: { loading: true, data: null, error: null }
    }));

    try {
      const res = await authFetch(`/animals/${animalId}/evolution-analysis`);
      if (!res.ok) throw new Error();
      const data = await res.json();
      setAnalyses(prev => ({
        ...prev,
        [animalId]: { loading: false, data: data.analysis, error: null }
      }));
    } catch (error) {
      console.error(`Error generando análisis para ${animalId}:`, error);
      setAnalyses(prev => ({
        ...prev,
        [animalId]: { loading: false, data: null, error: 'Ocurrió un error al generar el análisis. Revisa la consola.' }
      }));
    }
  };

  const [isGeneratingAll, setIsGeneratingAll] = useState(false);

  const speciesAnimals = selectedSpeciesId
    ? animals.filter((a) => a.species_id === selectedSpeciesId)
    : [];
  const visibleAnimals = speciesAnimals.filter((a) => animalMatchesQuery(a, animalQuery));

  const generateAll = async (animalList = animals) => {
    setIsGeneratingAll(true);
    // Lanzar todas las peticiones en paralelo para que sea más rápido
    const promises = animalList.map(animal => {
      // Solo lanzamos si no está cargando ni tiene datos
      return generateAnalysis(animal.id);
    });
    await Promise.all(promises);
    setIsGeneratingAll(false);
    alert("✅ ¡Análisis múltiple completado!");
  };

  return (
    <div className="pet-panel p-6">
      <div className="flex justify-between items-center mb-6 gap-4">
        <div>
          <h3 className="text-xl font-bold text-gray-900 flex items-center gap-2">
            <Activity className="text-indigo-600" /> Análisis de Evolución IA
          </h3>
          <p className="text-sm text-gray-500 mt-1">
            Genera un reporte del estado de cada mascota basado en sus últimos reportes usando Inteligencia Artificial.
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            const list = selectedSpeciesId ? animals.filter(a => a.species_id === selectedSpeciesId) : animals;
            generateAll(list);
          }}
          disabled={isGeneratingAll || loadingAnimals || animals.length === 0 || (selectedSpeciesId && animals.filter(a => a.species_id === selectedSpeciesId).length === 0)}
          className="pet-btn pet-btn--primary px-4 py-2 text-sm shrink-0"
        >
          {isGeneratingAll ? (
            <><RefreshCw size={16} className="animate-spin" /> Procesando IA...</>
          ) : (
            <><Play size={16} /> Generar {selectedSpeciesId ? "para especie" : "Todos"}</>
          )}
        </button>
      </div>

      {loadingAnimals ? (
        <div className="flex justify-center items-center py-12">
          <RefreshCw className="animate-spin text-indigo-500" size={32} />
        </div>
      ) : animals.length === 0 ? (
        <div className="text-center py-12 text-gray-500 bg-gray-50 rounded-xl border border-gray-200">
          No hay mascotas activas para analizar.
        </div>
      ) : !selectedSpeciesId ? (
        <div className="p-4 md:p-6 animate-fade-in-up">
          <h2 className="text-xl font-bold text-gray-800 mb-6 text-center">Selecciona la especie para analizar</h2>
          <div className="pet-species-grid max-w-3xl mx-auto">
            {Object.entries(SPECIES_INFO).map(([id, info]) => {
              const numId = parseInt(id);
              const count = animals.filter(a => a.species_id === numId).length;
              return (
                <button
                  key={id}
                  type="button"
                  onClick={() => {
                    setSelectedSpeciesId(numId);
                    setAnimalQuery('');
                  }}
                  className="pet-species-tile"
                >
                  <span className="text-4xl">{info.emoji}</span>
                  <span className="text-lg font-bold text-gray-800">{info.name}</span>
                  <span className="text-sm font-medium text-gray-500 bg-gray-100 px-3 py-1 rounded-full">{count} pacientes</span>
                </button>
              );
            })}
          </div>
        </div>
      ) : (
        <div className="animate-fade-in-up">
          <div className="flex items-center gap-4 mb-6 bg-gray-50/50 p-4 rounded-xl border border-gray-100">
             <button 
               type="button"
               onClick={() => {
                 setSelectedSpeciesId(null);
                 setAnimalQuery('');
               }}
               className="pet-icon-btn pet-icon-btn--ghost p-2 rounded-full"
               title="Volver"
             >
               <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" strokeWidth={2.5} stroke="currentColor" className="w-5 h-5">
                 <path strokeLinecap="round" strokeLinejoin="round" d="M10.5 19.5L3 12m0 0l7.5-7.5M3 12h18" />
               </svg>
             </button>
             <h4 className="text-lg font-bold text-gray-800 flex items-center gap-2 m-0">
                <span className="text-3xl">{SPECIES_INFO[selectedSpeciesId].emoji}</span>
                Pacientes: {SPECIES_INFO[selectedSpeciesId].name}
             </h4>
          </div>

          <div className="mb-4 rounded-xl border border-gray-100 overflow-hidden">
            <AnimalCategorySearch
              value={animalQuery}
              onChange={setAnimalQuery}
              resultCount={visibleAnimals.length}
              totalCount={speciesAnimals.length}
            />
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {visibleAnimals.map((animal) => {
              const state = analyses[animal.id] || { loading: false, data: null, error: null };
              
              return (
                <div key={animal.id} className="pet-card pet-card--interactive p-5">
                  <div className="flex items-center justify-between mb-4">
                    <div className="flex items-center gap-3">
                      <div className="w-10 h-10 rounded-full bg-indigo-50 flex items-center justify-center text-indigo-700 font-bold text-lg shrink-0 border border-indigo-100">
                        {SPECIES_INFO[selectedSpeciesId].emoji}
                      </div>
                      <div>
                        <h4 className="font-bold text-gray-900 leading-tight">{animal.name}</h4>
                        <span className="text-xs text-gray-500 font-medium">ID: {animal.id}</span>
                      </div>
                    </div>
                    
                    {!state.data && !state.loading && (
                      <button
                        type="button"
                        onClick={() => generateAnalysis(animal.id)}
                        className="pet-btn pet-btn--ghost px-3 py-1.5 text-sm"
                      >
                        Analizar
                      </button>
                    )}
                  </div>

                  <div className="mt-2 min-h-[60px]">
                    {state.loading ? (
                      <div className="flex items-center gap-2 text-indigo-600 text-sm font-medium py-3">
                        <RefreshCw className="animate-spin" size={16} />
                        <span className="animate-pulse">Analizando historial con IA...</span>
                      </div>
                    ) : state.error ? (
                      <div className="flex gap-2 text-red-600 text-sm bg-red-50 p-3 rounded-lg border border-red-100">
                        <AlertCircle size={16} className="shrink-0 mt-0.5" />
                        <p>{state.error}</p>
                      </div>
                    ) : state.data ? (
                      <div className="text-sm text-gray-700 bg-gray-50/50 p-4 rounded-lg border border-indigo-100 shadow-sm relative">
                        <CheckCircle2 size={16} className="text-emerald-500 absolute top-3 right-3 bg-white rounded-full" />
                        <p className="pr-6 whitespace-pre-wrap">{state.data}</p>
                      </div>
                    ) : (
                      <div className="text-sm text-gray-400 italic text-center py-3">
                        Haz clic en Analizar para evaluar su evolución.
                      </div>
                    )}
                  </div>
                </div>
              );
            })}
            {visibleAnimals.length === 0 && (
              <div className="col-span-full text-center py-12 text-gray-500 bg-gray-50 rounded-xl border border-dashed border-gray-200">
                {animalQuery.trim()
                  ? 'No hay pacientes que coincidan con la búsqueda.'
                  : 'No hay pacientes registrados para esta especie.'}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
