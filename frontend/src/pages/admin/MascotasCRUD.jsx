import { useState, useEffect, useRef } from 'react';
import { createPortal } from 'react-dom';
import { Pencil, Trash2, Plus, X, Save, Syringe, FileText, UserCircle, BookHeart, RotateCcw, StickyNote, MessageCircle, Link2, Camera, Ban, ImagePlus } from 'lucide-react';
import DesparasitacionesTab from './DesparasitacionesTab';
import LaboratoriosTab from './LaboratoriosTab';
import LibretaTab from './LibretaTab';
import MedicacionTab from './MedicacionTab';
import ObservacionesTab from './ObservacionesTab';
import WeightHistoryList from '../../components/WeightHistoryList';
import ProfilePhoto from '../../components/ProfilePhoto';
import AnimalCategorySearch from '../../components/AnimalCategorySearch';
import { animalMatchesQuery } from '../../lib/animalSearch';
import { redirectToLogin } from '../../lib/auth';
import { authFetch } from '../../lib/api';
import {
  DOG_SOCIABILITY_OPTIONS,
  FAMILIAR_ANIMAL_OPTIONS,
  HOUSING_OPTIONS,
  TRAIT_OPTIONS,
  joinFamiliarList,
  parseFamiliarList,
} from '../../lib/animalProfile';
import {
  SPECIES_INFO,
  emptyForm,
  formatAge,
  traitLabels,
  CARE_OPTIONS,
} from './mascotasHelpers';

function CastrationBadge({ isCastrated }) {
  return isCastrated ? (
    <span className="text-[10px] font-bold uppercase tracking-wide bg-sky-100 text-sky-800 px-2 py-0.5 rounded-full border border-sky-200">
      Castrado
    </span>
  ) : (
    <span className="text-[10px] font-bold uppercase tracking-wide bg-gray-100 text-gray-600 px-2 py-0.5 rounded-full border border-gray-200">
      No castrado
    </span>
  );
}

function WeightBadge({ weightKg }) {
  if (weightKg == null || weightKg === '') return null;
  const n = Number(weightKg);
  if (Number.isNaN(n)) return null;
  const label = Number.isInteger(n) ? `${n} kg` : `${n.toFixed(1)} kg`;
  return (
    <span className="text-[10px] font-bold uppercase tracking-wide bg-violet-100 text-violet-800 px-2 py-0.5 rounded-full border border-violet-200">
      {label}
    </span>
  );
}

function CastrationWeightBadges({ isCastrated, weightKg }) {
  return (
    <span className="inline-flex items-center gap-1 flex-wrap">
      <CastrationBadge isCastrated={isCastrated} />
      <WeightBadge weightKg={weightKg} />
    </span>
  );
}

function sexLabel(sex) {
  if (sex === 'M') return 'Macho';
  if (sex === 'F') return 'Hembra';
  return 'No def.';
}

function modalTabButtonClass(active) {
  return `pet-modal-tab ${active ? 'pet-modal-tab--active' : ''}`;
}

export default function MascotasCRUD({ daycareOnly = true, title, subtitle }) {
  const [mascotas, setMascotas] = useState([]);
  const [speciesList, setSpeciesList] = useState([]);
  const [breedsList, setBreedsList] = useState([]);
  const [isLoading, setIsLoading] = useState(true);
  
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [editingId, setEditingId] = useState(null);
  const [modalTab, setModalTab] = useState('basic');
  const [selectedSpeciesId, setSelectedSpeciesId] = useState(null);
  const [animalQuery, setAnimalQuery] = useState('');
  const [weightHistory, setWeightHistory] = useState([]);
  
  const [formData, setFormData] = useState(() => emptyForm(daycareOnly));
  const [saving, setSaving] = useState(false);
  const [shareBusy, setShareBusy] = useState(false);
  const [photoBusy, setPhotoBusy] = useState(false);
  const formDirtyRef = useRef(false);
  const loadSeqRef = useRef(0);
  const fetchAbortRef = useRef(null);
  const photoGalleryRef = useRef(null);
  const photoCameraRef = useRef(null);

  /** setFormData desde inputs del usuario: marca la ficha como editada (evita que el GET la pise). */
  const setFormField = (patch) => {
    formDirtyRef.current = true;
    setFormData((prev) => ({
      ...prev,
      ...(typeof patch === 'function' ? patch(prev) : patch),
    }));
  };

  const sectionTitle = title || (daycareOnly ? 'Mascotas' : 'Guardería');
  // is_daycare=true → vet/baño (externas); is_daycare=false → estadía/reserva (internas)
  const sectionSubtitle = subtitle || (daycareOnly
    ? 'Vet, baño y servicios sin estadía permanente'
    : 'Pacientes con estadía / reserva');

  // WhatsApp / portal dueño: solo en pestaña Guardería (daycareOnly=false)
  const isGuarderiaStay = !daycareOnly;

  const shareWithWhatsApp = async () => {
    if (!editingId || !isGuarderiaStay) return;
    const phone = String(formData.contact_phone || '').replace(/\D/g, '');
    if (!phone) {
      alert('Cargá y guardá el teléfono del dueño antes de compartir.');
      return;
    }
    if (formDirtyRef.current) {
      alert('Guardá la ficha primero para que el teléfono quede guardado.');
      return;
    }
    setShareBusy(true);
    try {
      const res = await authFetch(`/animals/${editingId}/owner-share`, { method: 'POST' });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(typeof body.detail === 'string' ? body.detail : 'No se pudo generar el link');
      }
      const info = await res.json();
      if (info.whatsapp_url) {
        window.open(info.whatsapp_url, '_blank', 'noopener,noreferrer');
      } else {
        const url = `${window.location.origin}${info.share_path}`;
        await navigator.clipboard.writeText(url).catch(() => {});
        alert(`Link generado (sin WhatsApp):\n${url}`);
      }
    } catch (err) {
      alert(err.message || 'Error al compartir');
    } finally {
      setShareBusy(false);
    }
  };

  const applySavedAnimal = (saved) => {
    if (!saved?.id) return;
    setMascotas((prev) => {
      const idx = prev.findIndex((a) => a.id === saved.id);
      if (idx === -1) return prev;
      const next = [...prev];
      next[idx] = { ...next[idx], ...saved };
      return next;
    });
    if (editingId === saved.id) {
      setFormData((prev) => ({ ...prev, photo_url: saved.photo_url || '' }));
    }
  };

  const uploadProfilePhoto = async (file) => {
    if (!editingId || !file) return;
    if (!file.type?.startsWith('image/')) {
      alert('Solo imágenes');
      return;
    }
    setPhotoBusy(true);
    try {
      const form = new FormData();
      form.append('file', file);
      const res = await authFetch(`/animals/${editingId}/photo`, { method: 'POST', body: form });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(typeof body.detail === 'string' ? body.detail : 'No se pudo subir la foto');
      }
      applySavedAnimal(await res.json());
    } catch (err) {
      alert(err.message || 'Error al subir la foto');
    } finally {
      setPhotoBusy(false);
      if (photoGalleryRef.current) photoGalleryRef.current.value = '';
      if (photoCameraRef.current) photoCameraRef.current.value = '';
    }
  };

  const removeProfilePhoto = async () => {
    if (!editingId || !formData.photo_url) return;
    if (!confirm('¿Quitar la foto de perfil?')) return;
    setPhotoBusy(true);
    try {
      const res = await authFetch(`/animals/${editingId}/photo`, { method: 'DELETE' });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(typeof body.detail === 'string' ? body.detail : 'No se pudo quitar la foto');
      }
      applySavedAnimal(await res.json());
    } catch (err) {
      alert(err.message || 'Error al quitar la foto');
    } finally {
      setPhotoBusy(false);
    }
  };

  useEffect(() => {
    setSelectedSpeciesId(null);
    setIsLoading(true);
    fetchMascotas();
    fetchSpecies();
    fetchBreeds();
  }, [daycareOnly]);

  useEffect(() => {
    if (!editingId || !isModalOpen) {
      setWeightHistory([]);
      return;
    }
    authFetch(`/animals/${editingId}/weights`)
      .then((res) => (res.ok ? res.json() : []))
      .then((rows) => setWeightHistory(Array.isArray(rows) ? rows : []))
      .catch(() => setWeightHistory([]));
  }, [editingId, isModalOpen]);

  const fetchMascotas = async () => {
    try {
      const res = await authFetch(
        `/animals?is_daycare=${daycareOnly}&include_inactive=true`,
      );
      if (!res.ok) {
        if (res.status === 401) {
          redirectToLogin();
          return;
        }
        throw new Error();
      }
      const data = await res.json();
      setMascotas(Array.isArray(data) ? data : []);
    } catch (err) {
      console.error(err);
    } finally {
      setIsLoading(false);
    }
  };

  const fetchSpecies = async () => {
    try {
      const res = await authFetch('/animals/species');
      if (!res.ok) {
        if (res.status === 401) {
          redirectToLogin();
          return;
        }
        throw new Error();
      }
      const data = await res.json();
      setSpeciesList(Array.isArray(data) ? data : []);
    } catch (err) {
      console.error(err);
    }
  };

  const fetchBreeds = async () => {
    try {
      const res = await authFetch('/animals/breeds');
      if (res.ok) {
        const data = await res.json();
        setBreedsList(Array.isArray(data) ? data : []);
      }
    } catch (err) {
      console.error(err);
    }
  };

  const animalToForm = (mascota) => ({
    name: mascota.name,
    species_id: mascota.species_id,
    breed_id: mascota.breed_id || '',
    sex: mascota.sex || '',
    is_castrated: mascota.is_castrated || false,
    weight_kg: mascota.weight_kg ?? '',
    is_active: mascota.is_active,
    is_daycare: mascota.is_daycare ?? daycareOnly,
    photo_url: mascota.photo_url || '',
    coat_color: mascota.coat_color || '',
    is_rescue: Boolean(mascota.is_rescue),
    age_years: mascota.age_years ?? '',
    age_estimate_min: mascota.age_estimate_min ?? '',
    age_estimate_max: mascota.age_estimate_max ?? '',
    is_simil_breed: Boolean(mascota.is_simil_breed),
    is_blind: Boolean(mascota.is_blind),
    is_deaf: Boolean(mascota.is_deaf),
    no_smell: Boolean(mascota.no_smell),
    has_neurological: Boolean(mascota.has_neurological),
    has_involuntary_movements: Boolean(mascota.has_involuntary_movements),
    is_escapist: Boolean(mascota.is_escapist),
    has_attachment_issues: Boolean(mascota.has_attachment_issues),
    dog_sociability: mascota.dog_sociability || '',
    needs_medication: Boolean(mascota.needs_medication),
    needs_diapers: Boolean(mascota.needs_diapers),
    needs_isolation: Boolean(mascota.needs_isolation),
    needs_muzzle: Boolean(mascota.needs_muzzle),
    has_special_diet: Boolean(mascota.has_special_diet),
    care_notes: mascota.care_notes || '',
    housing_type: mascota.housing_type || '',
    aversive_to_people: Boolean(mascota.aversive_to_people),
    aversive_to_dogs: Boolean(mascota.aversive_to_dogs),
    has_bitten_people: Boolean(mascota.has_bitten_people),
    has_bitten_dogs: Boolean(mascota.has_bitten_dogs),
    bites_often: Boolean(mascota.bites_often),
    lives_with_dogs: Boolean(mascota.lives_with_dogs),
    lives_with_dogs_count: mascota.lives_with_dogs_count ?? '',
    plays_with_dogs: Boolean(mascota.plays_with_dogs),
    familiar_with_animals: parseFamiliarList(mascota.familiar_with_animals),
    fears: mascota.fears || '',
    destroys_things: Boolean(mascota.destroys_things),
    destroys_what: mascota.destroys_what || '',
    likes_water: Boolean(mascota.likes_water),
    likes_pool: Boolean(mascota.likes_pool),
    food_brand: mascota.food_brand || '',
    food_amount: mascota.food_amount || '',
    food_times_per_day: mascota.food_times_per_day || '',
    special_diet_details: mascota.special_diet_details || '',
    intake_vaccines: mascota.intake_vaccines || '',
    intake_dewormed_internal: Boolean(mascota.intake_dewormed_internal),
    intake_dewormed_external: Boolean(mascota.intake_dewormed_external),
    intake_medication: mascota.intake_medication || '',
    allergies: mascota.allergies || '',
    health_issues: mascota.health_issues || '',
    walks_outside_neighborhood: Boolean(mascota.walks_outside_neighborhood),
    contact_name: mascota.contact_name || '',
    contact_phone: mascota.contact_phone || '',
    contact_email: mascota.contact_email || '',
    contact_notes: mascota.contact_notes || '',
    residence: mascota.residence || '',
  });

  const loadAnimalIntoForm = (mascota, { markClean = true } = {}) => {
    setEditingId(mascota.id);
    if (markClean) formDirtyRef.current = false;
    setFormData(animalToForm(mascota));
  };

  const refreshAnimalIntoForm = async (animalId, loadSeq) => {
    if (fetchAbortRef.current) {
      try { fetchAbortRef.current.abort(); } catch (_) { /* ignore */ }
    }
    const controller = new AbortController();
    fetchAbortRef.current = controller;
    try {
      const res = await authFetch(`/animals/${animalId}`, {
        signal: controller.signal,
      });
      if (!res.ok) return;
      const fresh = await res.json();
      // No pisar si ya cambiaron de mascota o si el usuario empezó a editar
      if (loadSeqRef.current !== loadSeq) return;
      if (formDirtyRef.current) return;
      loadAnimalIntoForm(fresh, { markClean: true });
    } catch (err) {
      if (err?.name === 'AbortError') return;
      console.error(err);
    }
  };

  const openModal = async (mascota = null) => {
    if (mascota) {
      const loadSeq = ++loadSeqRef.current;
      // Mostrar datos del listado al instante; refrescar solo si el usuario aún no editó
      loadAnimalIntoForm(mascota, { markClean: true });
      setModalTab('basic');
      setIsModalOpen(true);
      await refreshAnimalIntoForm(mascota.id, loadSeq);
    } else {
      loadSeqRef.current += 1;
      formDirtyRef.current = false;
      setEditingId(null);
      setFormData(emptyForm(daycareOnly, speciesList.length > 0 ? speciesList[0].id : ''));
      setModalTab('basic');
      setIsModalOpen(true);
    }
  };

  const switchAnimalInModal = async (mascota) => {
    if (mascota.id === editingId) return;
    if (!window.confirm(`¿Cambiar a ${mascota.name}? Se perderán cambios no guardados.`)) return;
    const loadSeq = ++loadSeqRef.current;
    loadAnimalIntoForm(mascota, { markClean: true });
    setModalTab('basic');
    await refreshAnimalIntoForm(mascota.id, loadSeq);
  };

  useEffect(() => {
    if (!isModalOpen) return;
    const prev = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => { document.body.style.overflow = prev; };
  }, [isModalOpen]);

  const handleRescueToggle = (checked) => {
    setFormField((prev) => ({
      is_rescue: checked,
      is_simil_breed: checked ? true : prev.is_simil_breed,
      age_years: checked ? '' : prev.age_years,
      age_estimate_min: checked ? prev.age_estimate_min : '',
      age_estimate_max: checked ? prev.age_estimate_max : '',
    }));
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (saving) return;

    const path = editingId ? `/animals/${editingId}` : '/animals';
    const method = editingId ? 'PUT' : 'POST';

    const payload = { ...formData };
    // Alta: tipo según pestaña. Edición: conservar el is_daycare real de la mascota
    // (forzarlo movía a Mimo/u otras de Guardería ↔ Mascotas y parecía que "no guardaba").
    if (!editingId) {
      payload.is_daycare = Boolean(daycareOnly);
    } else {
      payload.is_daycare = Boolean(formData.is_daycare ?? daycareOnly);
    }
    if (payload.breed_id === '') payload.breed_id = null;
    if (payload.photo_url === '') payload.photo_url = null;
    if (payload.coat_color === '') payload.coat_color = null;
    if (payload.dog_sociability === '') payload.dog_sociability = null;
    if (payload.care_notes === '') payload.care_notes = null;
    if (payload.housing_type === '') payload.housing_type = null;
    if (payload.residence === '') payload.residence = null;
    payload.familiar_with_animals = joinFamiliarList(payload.familiar_with_animals) || null;
    [
      'fears', 'destroys_what', 'food_brand', 'food_amount', 'food_times_per_day',
      'special_diet_details', 'intake_vaccines', 'intake_medication', 'allergies',
      'health_issues', 'contact_name', 'contact_phone', 'contact_email', 'contact_notes',
    ].forEach((key) => {
      if (payload[key] === '') payload[key] = null;
    });

    // Si cargaron texto de dieta / rotura, marcar el flag correspondiente
    if (payload.destroys_what) payload.destroys_things = true;
    if (payload.special_diet_details) payload.has_special_diet = true;

    const toNumOrNull = (v) => (v === '' || v === null || v === undefined ? null : Number(v));
    payload.lives_with_dogs_count = toNumOrNull(payload.lives_with_dogs_count);

    if (!payload.name || !payload.species_id) {
      alert('Nombre y especie son obligatorios.');
      return;
    }

    if (payload.is_rescue) {
      payload.age_years = null;
      payload.age_estimate_min = toNumOrNull(payload.age_estimate_min);
      payload.age_estimate_max = toNumOrNull(payload.age_estimate_max);
      if (
        payload.age_estimate_min != null &&
        payload.age_estimate_max != null &&
        payload.age_estimate_min > payload.age_estimate_max
      ) {
        alert('El rango de edad estimado es inválido (mínimo mayor que máximo).');
        return;
      }
    } else {
      payload.age_years = toNumOrNull(payload.age_years);
      payload.age_estimate_min = null;
      payload.age_estimate_max = null;
    }

    payload.weight_kg = toNumOrNull(payload.weight_kg);

    setSaving(true);
    try {
      const res = await authFetch(path, {
        method,
        body: JSON.stringify(payload),
      });

      if (res.ok) {
        const saved = await res.json().catch(() => null);
        formDirtyRef.current = false;
        if (saved?.id) {
          setMascotas((prev) => {
            const others = prev.filter((m) => m.id !== saved.id);
            // Si cambió de sección, no la dejes en este listado
            if (Boolean(saved.is_daycare) !== Boolean(daycareOnly)) {
              return others;
            }
            return [...others, saved].sort((a, b) => {
              if (a.is_active !== b.is_active) return a.is_active ? -1 : 1;
              return String(a.name || '').localeCompare(String(b.name || ''), 'es');
            });
          });
        }
        setIsModalOpen(false);
        await fetchMascotas();
      } else {
        const errorText = await res.text();
        alert(`Error al guardar la mascota: ${errorText}`);
      }
    } catch (err) {
      console.error(err);
      alert('Ocurrió un error al conectar con el servidor.');
    } finally {
      setSaving(false);
    }
  };

  const handleDeactivate = async (id, name) => {
    if (
      !window.confirm(
        `¿Dar de baja a ${name}? Seguirá visible aquí para reactivar o ver su historial; no aparecerá en la guardia.`
      )
    ) {
      return;
    }
    try {
      const res = await authFetch(`/animals/${id}`, { method: 'DELETE' });
      if (res.ok || res.status === 204) {
        if (editingId === id) setIsModalOpen(false);
        fetchMascotas();
      } else {
        alert('Error al dar de baja la mascota.');
      }
    } catch (err) {
      console.error(err);
    }
  };

  const handlePermanentDelete = async (id, name) => {
    if (
      !window.confirm(
        `¿ELIMINAR DEFINITIVAMENTE a ${name}?\n\nSe borran sus fotos y no se puede deshacer.`
      )
    ) {
      return;
    }
    const password = window.prompt('Confirmá con tu contraseña de admin:');
    if (password == null) return;
    if (!String(password).trim()) {
      alert('Tenés que ingresar la contraseña.');
      return;
    }
    try {
      const res = await authFetch(`/animals/${id}/permanent-delete`, {
        method: 'POST',
        body: JSON.stringify({ password: String(password) }),
      });
      if (res.ok || res.status === 204) {
        if (editingId === id) setIsModalOpen(false);
        fetchMascotas();
      } else {
        const body = await res.json().catch(() => ({}));
        alert(typeof body.detail === 'string' ? body.detail : 'No se pudo eliminar.');
      }
    } catch (err) {
      console.error(err);
      alert('Error al eliminar la mascota.');
    }
  };

  const handleReactivate = async (id, name) => {
    if (!window.confirm(`¿Dar de alta de nuevo a ${name}? Volverá a aparecer en la guardia.`)) return;
    try {
      const res = await authFetch(`/animals/${id}`, {
        method: 'PUT',
        body: JSON.stringify({ is_active: true }),
      });
      if (res.ok) {
        fetchMascotas();
      } else {
        alert('Error al reactivar la mascota.');
      }
    } catch (err) {
      console.error(err);
    }
  };

  const getSpeciesName = (id) => {
    const s = speciesList.find(x => x.id === id);
    return s ? s.name : 'Desconocida';
  };

  const getBreedLabel = (m) => {
    if (!m.breed_id) return m.is_simil_breed ? 'SÍMIL (sin raza)' : null;
    const b = breedsList.find(x => x.id === m.breed_id);
    const name = b ? b.name : 'Raza';
    return m.is_simil_breed ? `SÍMIL ${name}` : name;
  };

  const speciesPeers = selectedSpeciesId
    ? mascotas.filter((m) => m.species_id === selectedSpeciesId)
    : [];

  const visibleMascotas = selectedSpeciesId
    ? speciesPeers.filter((m) => animalMatchesQuery(m, animalQuery, [getBreedLabel(m)]))
    : [];

  const closeSpecies = () => {
    setSelectedSpeciesId(null);
    setAnimalQuery('');
  };

  const openSpecies = (id) => {
    setSelectedSpeciesId(id);
    setAnimalQuery('');
  };

  if (isLoading) return <div className="text-center p-8 text-gray-500">Cargando mascotas...</div>;

  const sameNamePets = editingId && formData.name
    ? mascotas.filter(
        (m) =>
          m.id !== editingId &&
          String(m.name || '').trim().toLowerCase() === String(formData.name || '').trim().toLowerCase()
      )
    : [];

  return (
    <div className="pet-panel">
      {/* Encabezado */}
      <div className="pet-panel-header">
        <div>
          <h2 className="text-lg sm:text-xl font-bold text-gray-800">{sectionTitle}</h2>
          <p className="text-xs sm:text-sm text-gray-500 mt-0.5 sm:mt-1">{sectionSubtitle}</p>
        </div>
        <button 
          type="button"
          onClick={() => openModal()}
          className="pet-btn pet-btn--primary p-2.5 sm:px-4 sm:py-2 shrink-0"
        >
          <Plus size={20} /> <span className="hidden sm:inline">Nueva Mascota</span>
        </button>
      </div>

      {!selectedSpeciesId ? (
        <div className="p-6 md:p-10">
          <h2 className="text-2xl font-bold text-gray-800 mb-8 text-center">Selecciona la especie para gestionar</h2>
          <div className="pet-species-grid max-w-4xl mx-auto">
            {speciesList.map((s) => {
              const count = mascotas.filter(m => m.species_id === s.id).length;
              const emoji = SPECIES_INFO[s.id]?.emoji || "🐾";
              return (
                <button
                  key={s.id}
                  type="button"
                  onClick={() => openSpecies(s.id)}
                  className="pet-species-tile"
                >
                  <span className="text-5xl">{emoji}</span>
                  <span className="text-xl font-bold text-gray-800">{s.name}</span>
                  <span className="text-sm font-medium text-gray-500 bg-gray-100 px-3 py-1 rounded-full">{count} pacientes</span>
                </button>
              );
            })}
          </div>
        </div>
      ) : (
        <div className="animate-fade-in-up">
          <div className="p-4 border-b border-gray-100 bg-gray-50/30 flex items-center gap-4">
            <button 
              type="button"
              onClick={closeSpecies}
              className="pet-icon-btn pet-icon-btn--ghost p-2 rounded-full"
              title="Volver"
            >
              <svg xmlns="http://www.w3.org/2000/svg" fill="none" viewBox="0 0 24 24" strokeWidth={2.5} stroke="currentColor" className="w-5 h-5">
                <path strokeLinecap="round" strokeLinejoin="round" d="M10.5 19.5L3 12m0 0l7.5-7.5M3 12h18" />
              </svg>
            </button>
            <h2 className="text-xl font-bold text-gray-800 flex items-center gap-2">
              <span className="text-2xl">{SPECIES_INFO[selectedSpeciesId]?.emoji || "🐾"}</span>
              Pacientes: {speciesList.find(s => s.id === selectedSpeciesId)?.name || 'Desconocida'}
            </h2>
          </div>

          <AnimalCategorySearch
            value={animalQuery}
            onChange={setAnimalQuery}
            resultCount={visibleMascotas.length}
            totalCount={speciesPeers.length}
          />

          {/* Grid de Tarjetas (Móvil) */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 md:hidden p-4">
            {visibleMascotas.map((m) => (
              <div
                key={m.id}
                role="button"
                tabIndex={0}
                onClick={() => openModal(m)}
                onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') openModal(m); }}
                className={`pet-mascota-card ${
                  m.is_active ? '' : 'border-red-100 bg-red-50/30 opacity-90'
                }`}
              >
                <div className="flex justify-between items-start mb-4 gap-3">
                  <div className="flex items-start gap-3 min-w-0">
                    <ProfilePhoto
                      src={m.photo_url}
                      alt={m.name}
                      className="w-14 h-14 rounded-2xl object-cover border border-indigo-100 shrink-0 bg-indigo-50"
                      fallbackClassName="w-14 h-14 rounded-2xl bg-indigo-50 text-indigo-400 flex items-center justify-center shrink-0"
                      fallbackIconSize={24}
                    />
                  <div className="min-w-0">
                    <h3 className="text-xl font-black text-gray-900 tracking-tight flex items-center gap-2 flex-wrap">
                      {m.name}
                      {m.is_rescue && (
                        <span className="text-[10px] font-bold uppercase tracking-wide bg-amber-100 text-amber-800 px-2 py-0.5 rounded-full">Rescate</span>
                      )}
                      <CastrationWeightBadges isCastrated={m.is_castrated} weightKg={m.weight_kg} />
                    </h3>
                    <span className="inline-block mt-1 px-3 py-1 rounded-full text-xs font-bold bg-indigo-50 text-indigo-700">
                      {getSpeciesName(m.species_id)}
                    </span>
                    {getBreedLabel(m) && (
                      <p className="text-sm text-gray-600 mt-1.5 font-medium">{getBreedLabel(m)}</p>
                    )}
                    <p className="text-xs text-gray-500 mt-1">
                      {[formatAge(m), m.coat_color].filter(Boolean).join(' · ') || 'Sin edad / pelaje'}
                      {m.residence && ` · ${m.residence}`}
                    </p>
                    {traitLabels(m).length > 0 && (
                      <div className="flex flex-wrap gap-1 mt-2">
                        {traitLabels(m).map((label) => (
                          <span key={label} className="text-[10px] font-bold bg-rose-50 text-rose-700 px-2 py-0.5 rounded-full border border-rose-100">
                            {label}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                  </div>
                  {m.is_active ? (
                    <span className="flex items-center gap-1.5 bg-green-50 text-green-700 px-3 py-1.5 rounded-full text-xs font-bold border border-green-100 shrink-0">
                      <span className="w-2 h-2 rounded-full bg-green-500"></span> Activo
                    </span>
                  ) : (
                    <span className="flex items-center gap-1.5 bg-red-50 text-red-700 px-3 py-1.5 rounded-full text-xs font-bold border border-red-100 shrink-0">
                      <span className="w-2 h-2 rounded-full bg-red-500 animate-pulse"></span> Inactivo
                    </span>
                  )}
                </div>
                
                <div className="flex justify-between items-center mt-2 pt-4 border-t border-gray-50">
                  <span className="text-sm font-bold text-gray-400 uppercase tracking-wider">
                    {sexLabel(m.sex)}
                  </span>
                  <div className="flex gap-2">
                    <button 
                      type="button"
                      onClick={(e) => { e.stopPropagation(); openModal(m); }}
                      className="pet-icon-btn pet-icon-btn--indigo p-3"
                      title="Editar / historial"
                    >
                      <Pencil size={18} />
                    </button>
                    {m.is_active ? (
                      <button
                        type="button"
                        onClick={(e) => { e.stopPropagation(); handleDeactivate(m.id, m.name); }}
                        className="pet-icon-btn pet-icon-btn--red p-3"
                        title="Dar de baja"
                      >
                        <Ban size={18} />
                      </button>
                    ) : (
                      <button
                        type="button"
                        onClick={(e) => { e.stopPropagation(); handleReactivate(m.id, m.name); }}
                        className="pet-icon-btn pet-icon-btn--green p-3"
                        title="Dar de alta"
                      >
                        <RotateCcw size={18} />
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={(e) => { e.stopPropagation(); handlePermanentDelete(m.id, m.name); }}
                      className="pet-icon-btn p-3 text-red-700 bg-red-50 hover:bg-red-100 border border-red-200"
                      title="Eliminar definitivo (pide contraseña)"
                    >
                      <Trash2 size={18} />
                    </button>
                  </div>
                </div>
              </div>
            ))}
            {visibleMascotas.length === 0 && (
              <div className="col-span-full bg-gray-50 rounded-3xl p-12 text-center text-gray-500 border border-dashed border-gray-200">
                <span className="text-4xl mb-4 block">🐾</span>
                <p className="font-medium text-lg">
                  {animalQuery.trim()
                    ? 'No hay mascotas que coincidan con la búsqueda.'
                    : 'No hay mascotas registradas para esta especie.'}
                </p>
              </div>
            )}
          </div>

          {/* Tabla (Desktop) */}
          <div className="hidden md:block overflow-x-auto bg-white rounded-b-2xl">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="bg-gray-50 text-gray-500 text-sm border-y border-gray-100">
                  <th className="px-6 py-4 font-medium">Nombre</th>
                  <th className="px-6 py-4 font-medium">Raza / Símil</th>
                  <th className="px-6 py-4 font-medium">Edad</th>
                  <th className="px-6 py-4 font-medium">Pelaje</th>
                  <th className="px-6 py-4 font-medium">Sexo</th>
                  <th className="px-6 py-4 font-medium">Castración / Peso</th>
                  {!daycareOnly && <th className="px-6 py-4 font-medium">Residencia</th>}
                  <th className="px-6 py-4 font-medium">Estado</th>
                  <th className="px-6 py-4 font-medium text-right">Acciones</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {visibleMascotas.map((m) => (
                  <tr
                    key={m.id}
                    onClick={() => openModal(m)}
                    className={`hover:bg-gray-50/50 transition-colors cursor-pointer ${
                      !m.is_active ? 'bg-red-50/40' : ''
                    }`}
                  >
                    <td className="px-6 py-4 font-bold text-gray-900">
                      <div className="flex items-center gap-3">
                        <ProfilePhoto
                          src={m.photo_url}
                          alt={m.name}
                          className="w-10 h-10 rounded-xl object-cover border border-gray-100 shrink-0 bg-gray-50"
                          fallbackClassName="w-10 h-10 rounded-xl bg-indigo-50 text-indigo-400 flex items-center justify-center shrink-0"
                          fallbackIconSize={18}
                        />
                        <div className="min-w-0">
                      <div className="flex items-center gap-2 flex-wrap">
                        {m.name}
                        {m.is_rescue && (
                          <span className="text-[10px] font-bold uppercase tracking-wide bg-amber-100 text-amber-800 px-2 py-0.5 rounded-full">Rescate</span>
                        )}
                      </div>
                      {traitLabels(m).length > 0 && (
                        <div className="flex flex-wrap gap-1 mt-1">
                          {traitLabels(m).map((label) => (
                            <span key={label} className="text-[10px] font-bold bg-rose-50 text-rose-700 px-1.5 py-0.5 rounded-full">
                              {label}
                            </span>
                          ))}
                        </div>
                      )}
                        </div>
                      </div>
                    </td>
                    <td className="px-6 py-4 text-gray-600 text-sm font-medium">
                      {getBreedLabel(m) || '—'}
                    </td>
                    <td className="px-6 py-4 text-gray-600 text-sm font-medium">
                      {formatAge(m) || '—'}
                    </td>
                    <td className="px-6 py-4 text-gray-600 text-sm font-medium">
                      {m.coat_color || '—'}
                    </td>
                    <td className="px-6 py-4 text-gray-600 text-sm font-medium">
                      {sexLabel(m.sex)}
                    </td>
                    <td className="px-6 py-4">
                      <CastrationWeightBadges isCastrated={m.is_castrated} weightKg={m.weight_kg} />
                    </td>
                    {!daycareOnly && (
                      <td className="px-6 py-4 text-gray-600 text-sm font-medium">
                        {m.residence || '—'}
                      </td>
                    )}
                    <td className="px-6 py-4">
                      {m.is_active ? (
                        <span className="inline-flex items-center gap-1.5 text-xs text-green-700 font-bold bg-green-50 px-2 py-1 rounded-full border border-green-100">
                          <span className="w-2 h-2 rounded-full bg-green-500"></span> Activo
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1.5 text-xs text-red-700 font-bold bg-red-50 px-2 py-1 rounded-full border border-red-100">
                          <span className="w-2 h-2 rounded-full bg-red-500"></span> Inactivo
                        </span>
                      )}
                    </td>
                    <td className="px-6 py-4 flex justify-end gap-2">
                      <button 
                        type="button"
                        onClick={(e) => { e.stopPropagation(); openModal(m); }}
                        className="pet-icon-btn pet-icon-btn--indigo p-2"
                        title="Editar / historial"
                      >
                        <Pencil size={18} />
                      </button>
                      {m.is_active ? (
                        <button
                          type="button"
                          onClick={(e) => { e.stopPropagation(); handleDeactivate(m.id, m.name); }}
                          className="pet-icon-btn pet-icon-btn--red p-2"
                          title="Dar de baja"
                        >
                          <Ban size={18} />
                        </button>
                      ) : (
                        <button
                          type="button"
                          onClick={(e) => { e.stopPropagation(); handleReactivate(m.id, m.name); }}
                          className="pet-icon-btn pet-icon-btn--green p-2"
                          title="Dar de alta"
                        >
                          <RotateCcw size={18} />
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={(e) => { e.stopPropagation(); handlePermanentDelete(m.id, m.name); }}
                        className="pet-icon-btn p-2 text-red-700 bg-red-50 hover:bg-red-100 border border-red-200"
                        title="Eliminar definitivo (pide contraseña)"
                      >
                        <Trash2 size={18} />
                      </button>
                    </td>
                  </tr>
                ))}
                {visibleMascotas.length === 0 && (
                  <tr>
                    <td colSpan="9" className="text-center py-12 text-gray-500">
                      {animalQuery.trim()
                        ? 'No hay mascotas que coincidan con la búsqueda.'
                        : 'No hay mascotas registradas para esta especie.'}
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Modal / Formulario — portal a body para scroll en iOS */}
      {isModalOpen && createPortal(
        <div
          className="modal-overlay"
          onClick={(e) => { if (e.target === e.currentTarget) setIsModalOpen(false); }}
        >
          <div className="modal-overlay-inner">
            <div className="modal-sheet modal-sheet--pet" onClick={(e) => e.stopPropagation()}>
              <div className="pet-modal-header">
                <div>
                  <h3 className="text-lg font-bold text-gray-800">
                    {editingId ? 'Editar Mascota' : 'Nueva Mascota'}
                  </h3>
                  {editingId && (
                    <div className="flex items-center gap-2 mt-1 flex-wrap">
                      <span className="text-sm font-semibold text-gray-700">{formData.name}</span>
                      <span className="text-xs text-gray-500">{sexLabel(formData.sex)}</span>
                    </div>
                  )}
                </div>
                <button
                  type="button"
                  onClick={() => setIsModalOpen(false)}
                  className="pet-modal-close"
                >
                  <X size={20} />
                </button>
              </div>

              {editingId && sameNamePets.length > 0 && (
                <div className="px-4 py-2.5 bg-amber-50 border-b border-amber-200 text-amber-950 text-sm shrink-0">
                  Hay {sameNamePets.length + 1} mascotas llamadas “{formData.name}”. Estás editando el ID {editingId}.
                  Revisá que sea la correcta antes de guardar.
                </div>
              )}

              {editingId && daycareOnly && speciesPeers.length > 1 && (
                <div className="px-4 py-3 border-b border-gray-100 bg-white overflow-x-auto scroll-touch shrink-0">
                  <p className="text-[10px] font-bold uppercase tracking-wide text-gray-400 mb-2 px-1">
                    Misma especie
                  </p>
                  <div className="flex gap-2 min-w-max pb-1">
                    {speciesPeers.map((m) => (
                      <button
                        key={m.id}
                        type="button"
                        onClick={() => switchAnimalInModal(m)}
                        className={`pet-modal-peer ${
                          m.id === editingId ? 'pet-modal-peer--active' : ''
                        }`}
                      >
                        <span className="text-sm font-bold text-gray-900 whitespace-nowrap">{m.name}</span>
                        <span className="text-[10px] text-gray-400 ml-1">#{m.id}</span>
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {editingId && (
                <div className="border-b border-gray-100 shrink-0 bg-white chip-scroll scroll-touch">
                  <div className="chip-scroll-track px-1">
                    {[
                      { id: 'basic', label: 'Básicos', Icon: UserCircle },
                      { id: 'libreta', label: 'Libreta', Icon: BookHeart },
                      { id: 'deworming', label: 'Desparas.', Icon: Syringe },
                      { id: 'labs', label: 'Labs', Icon: FileText },
                      { id: 'medicacion', label: 'Medicación', Icon: Syringe },
                      { id: 'observaciones', label: 'Observaciones', Icon: StickyNote },
                    ].map(({ id, label, Icon }) => (
                      <button
                        key={id}
                        type="button"
                        onClick={(e) => {
                          setModalTab(id);
                          e.currentTarget.scrollIntoView({ behavior: 'smooth', inline: 'center', block: 'nearest' });
                        }}
                        className={modalTabButtonClass(modalTab === id)}
                      >
                        <Icon size={18} className="shrink-0" /> {label}
                      </button>
                    ))}
                  </div>
                </div>
              )}

              <div className="modal-sheet-body">
                <div className="modal-tab-panel">
                  <div className="modal-tab-pane" hidden={modalTab !== 'basic'}>
                    <div className="modal-tab-content">
                <form onSubmit={handleSubmit} className="space-y-4 w-full">
                  <div className="flex items-center gap-4 p-3 rounded-2xl bg-indigo-50/60 border border-indigo-100">
                    <ProfilePhoto
                      src={formData.photo_url}
                      alt={formData.name || 'Foto'}
                      className="w-20 h-20 rounded-2xl object-cover border border-white shadow-sm shrink-0"
                      fallbackClassName="w-20 h-20 rounded-2xl bg-white text-indigo-300 flex items-center justify-center shrink-0 border border-indigo-100"
                      fallbackIconSize={32}
                    />
                    <div className="min-w-0 flex-1 space-y-2">
                      <p className="text-sm font-bold text-indigo-950">Foto de perfil</p>
                      <p className="text-xs text-indigo-800/80">
                        {editingId
                          ? 'Galería o cámara. Tocá la foto para ampliarla.'
                          : 'Guardá la mascota primero y después podés subir la foto.'}
                      </p>
                      <input
                        ref={photoGalleryRef}
                        type="file"
                        accept="image/*"
                        className="hidden"
                        onChange={(e) => uploadProfilePhoto(e.target.files?.[0])}
                      />
                      <input
                        ref={photoCameraRef}
                        type="file"
                        accept="image/*"
                        capture="environment"
                        className="hidden"
                        onChange={(e) => uploadProfilePhoto(e.target.files?.[0])}
                      />
                      <div className="flex flex-wrap gap-2">
                        <button
                          type="button"
                          disabled={!editingId || photoBusy}
                          onClick={() => photoGalleryRef.current?.click()}
                          className="pet-btn pet-btn--secondary px-3 py-1.5 text-xs inline-flex items-center gap-1.5 disabled:opacity-50"
                        >
                          <ImagePlus size={14} />
                          {photoBusy ? 'Subiendo…' : 'Galería'}
                        </button>
                        <button
                          type="button"
                          disabled={!editingId || photoBusy}
                          onClick={() => photoCameraRef.current?.click()}
                          className="pet-btn pet-btn--secondary px-3 py-1.5 text-xs inline-flex items-center gap-1.5 disabled:opacity-50"
                        >
                          <Camera size={14} />
                          Cámara
                        </button>
                        {editingId && formData.photo_url ? (
                          <button
                            type="button"
                            disabled={photoBusy}
                            onClick={removeProfilePhoto}
                            className="pet-btn pet-btn--ghost px-3 py-1.5 text-xs text-red-600"
                          >
                            Quitar
                          </button>
                        ) : null}
                      </div>
                    </div>
                  </div>

                  <div>
                    <label className="block text-sm font-bold text-gray-700 mb-1">Nombre</label>
                    <input
                      type="text"
                      required
                      value={formData.name}
                      onChange={(e) => setFormField({ name: e.target.value})}
                      className="pet-input text-base"
                      placeholder="Nombre de la mascota"
                    />
                  </div>

                  <div>
                    <label className="block text-sm font-bold text-gray-700 mb-1">Especie</label>
                    <select
                      required
                      value={formData.species_id}
                      onChange={(e) => setFormField({ species_id: parseInt(e.target.value), breed_id: ''})}
                      className="pet-select text-base"
                    >
                      <option value="">Seleccione una especie</option>
                      {speciesList.map(s => (
                        <option key={s.id} value={s.id}>{s.name}</option>
                      ))}
                    </select>
                  </div>

                  <div className="flex items-center gap-2 p-3 rounded-xl bg-amber-50 border border-amber-100">
                    <input
                      type="checkbox"
                      id="isRescue"
                      checked={formData.is_rescue}
                      onChange={(e) => handleRescueToggle(e.target.checked)}
                      className="w-5 h-5 text-amber-600 rounded border-gray-300"
                    />
                    <label htmlFor="isRescue" className="text-sm font-bold text-amber-900">
                      Rescate
                    </label>
                    <span className="text-xs text-amber-700">Edad estimada y raza símil</span>
                  </div>

                  <div>
                    <label className="block text-sm font-bold text-gray-700 mb-1">
                      {formData.is_simil_breed ? 'Símil a (raza)' : 'Raza'}
                    </label>
                    <select
                      value={formData.breed_id}
                      onChange={(e) => setFormField({ breed_id: e.target.value ? parseInt(e.target.value) : null})}
                      className="pet-select text-base"
                    >
                      <option value="">Desconocida / Sin raza</option>
                      {breedsList
                        .filter(b => b.species_id === formData.species_id)
                        .map(b => (
                        <option key={b.id} value={b.id}>{b.name}</option>
                      ))}
                    </select>
                    <label className="mt-2 flex items-center gap-2 text-sm text-gray-600">
                      <input
                        type="checkbox"
                        checked={formData.is_simil_breed}
                        onChange={(e) => setFormField({ is_simil_breed: e.target.checked })}
                        className="w-4 h-4 text-indigo-600 rounded border-gray-300"
                      />
                      Marcar como SÍMIL (tamaño / carácter aproximado)
                    </label>
                  </div>

                  <div>
                    <label className="block text-sm font-bold text-gray-700 mb-1">Color del pelaje</label>
                    <input
                      type="text"
                      value={formData.coat_color}
                      onChange={(e) => setFormField({ coat_color: e.target.value })}
                      className="pet-input text-base"
                      placeholder="Ej. negro y blanco, atigrado…"
                    />
                  </div>

                  {formData.is_rescue ? (
                    <div>
                      <label className="block text-sm font-bold text-gray-700 mb-1">Edad estimada (años)</label>
                      <div className="flex items-center gap-2">
                        <input
                          type="number"
                          min="0"
                          step="0.5"
                          inputMode="decimal"
                          value={formData.age_estimate_min}
                          onChange={(e) => setFormField({ age_estimate_min: e.target.value })}
                          className="pet-input text-base"
                          placeholder="Desde"
                        />
                        <span className="text-gray-500 font-bold shrink-0">a</span>
                        <input
                          type="number"
                          min="0"
                          step="0.5"
                          inputMode="decimal"
                          value={formData.age_estimate_max}
                          onChange={(e) => setFormField({ age_estimate_max: e.target.value })}
                          className="pet-input text-base"
                          placeholder="Hasta"
                        />
                      </div>
                    </div>
                  ) : (
                    <div>
                      <label className="block text-sm font-bold text-gray-700 mb-1">Edad (años)</label>
                      <input
                        type="number"
                        min="0"
                        step="0.5"
                        inputMode="decimal"
                        value={formData.age_years}
                        onChange={(e) => setFormField({ age_years: e.target.value })}
                        className="pet-input text-base"
                        placeholder="Ej. 3 o 1.5"
                      />
                    </div>
                  )}

                  <div>
                    <label className="block text-sm font-bold text-gray-700 mb-1">Sexo</label>
                    <select
                      value={formData.sex}
                      onChange={(e) => setFormField({ sex: e.target.value})}
                      className="pet-select text-base"
                    >
                      <option value="">No definido</option>
                      <option value="M">Macho</option>
                      <option value="F">Hembra</option>
                    </select>
                  </div>

                  <div>
                    <p className="block text-sm font-bold text-gray-700 mb-2">Características especiales</p>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                      {TRAIT_OPTIONS.map((t) => (
                        <label
                          key={t.key}
                          className="flex items-center gap-2 px-3 py-2.5 rounded-xl border border-gray-200 bg-gray-50 text-sm text-gray-800"
                        >
                          <input
                            type="checkbox"
                            checked={Boolean(formData[t.key])}
                            onChange={(e) => setFormField({ [t.key]: e.target.checked })}
                            className="w-4 h-4 text-indigo-600 rounded border-gray-300"
                          />
                          {t.label}
                        </label>
                      ))}
                    </div>
                  </div>

                  <div className="p-3 rounded-xl bg-amber-50/70 border border-amber-100 space-y-4">
                    <div>
                      <p className="block text-sm font-bold text-amber-900 mb-1">Formulario de ingreso</p>
                      <p className="text-xs text-amber-800 mb-2">
                        Importar datos completa lo que viene en el CSV de Google Forms. Lo que falte lo termina de cargar el admin acá. El mail y el teléfono se ven solo en esta ficha de admin.
                      </p>
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                        {CARE_OPTIONS.map((t) => (
                          <label
                            key={t.key}
                            className="flex items-center gap-2 px-3 py-2.5 rounded-xl border border-amber-200 bg-white text-sm text-gray-800"
                          >
                            <input
                              type="checkbox"
                              checked={Boolean(formData[t.key])}
                              onChange={(e) => setFormField({ [t.key]: e.target.checked })}
                              className="w-4 h-4 text-amber-600 rounded border-gray-300"
                            />
                            {t.label}
                          </label>
                        ))}
                      </div>
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      <div>
                        <label className="block text-sm font-bold text-amber-900 mb-1">Vive en</label>
                        <select
                          value={formData.housing_type}
                          onChange={(e) => setFormField({ housing_type: e.target.value })}
                          className="pet-select text-base bg-white"
                        >
                          {HOUSING_OPTIONS.map((opt) => (
                            <option key={opt.value || 'none'} value={opt.value}>{opt.label}</option>
                          ))}
                        </select>
                      </div>
                      <div>
                        <label className="block text-sm font-bold text-amber-900 mb-1">Cómo se lleva con otros perros</label>
                        <select
                          value={formData.dog_sociability}
                          onChange={(e) => setFormField({ dog_sociability: e.target.value })}
                          className="pet-select text-base bg-white"
                        >
                          {DOG_SOCIABILITY_OPTIONS.map((opt) => (
                            <option key={opt.value || 'none'} value={opt.value}>{opt.label}</option>
                          ))}
                        </select>
                      </div>
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                      <label className="flex items-center gap-2 px-3 py-2.5 rounded-xl border border-amber-200 bg-white text-sm">
                        <input
                          type="checkbox"
                          checked={formData.lives_with_dogs}
                          onChange={(e) => setFormField({ lives_with_dogs: e.target.checked })}
                          className="w-4 h-4 text-amber-600 rounded border-gray-300"
                        />
                        Convive con perros
                      </label>
                      <input
                        type="number"
                        min="0"
                        placeholder="¿Cuántos?"
                        value={formData.lives_with_dogs_count}
                        onChange={(e) => setFormField({ lives_with_dogs_count: e.target.value })}
                        className="pet-input text-base bg-white"
                        disabled={!formData.lives_with_dogs}
                      />
                      <label className="flex items-center gap-2 px-3 py-2.5 rounded-xl border border-amber-200 bg-white text-sm sm:col-span-2">
                        <input
                          type="checkbox"
                          checked={formData.plays_with_dogs}
                          onChange={(e) => setFormField({ plays_with_dogs: e.target.checked })}
                          className="w-4 h-4 text-amber-600 rounded border-gray-300"
                        />
                        Juega con otros perros
                      </label>
                    </div>

                    <div>
                      <p className="block text-sm font-bold text-amber-900 mb-1">Familiarizado con otros animales</p>
                      <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
                        {FAMILIAR_ANIMAL_OPTIONS.map((opt) => {
                          const checked = (formData.familiar_with_animals || []).includes(opt.key);
                          return (
                            <label key={opt.key} className="flex items-center gap-2 px-3 py-2 rounded-xl border border-amber-200 bg-white text-sm">
                              <input
                                type="checkbox"
                                checked={checked}
                                onChange={(e) => {
                                  setFormField((prev) => {
                                    const current = prev.familiar_with_animals || [];
                                    return {
                                      familiar_with_animals: e.target.checked
                                        ? [...current, opt.key]
                                        : current.filter((k) => k !== opt.key),
                                    };
                                  });
                                }}
                                className="w-4 h-4 text-amber-600 rounded border-gray-300"
                              />
                              {opt.label}
                            </label>
                          );
                        })}
                      </div>
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                      <label className="flex items-center gap-2 px-3 py-2.5 rounded-xl border border-amber-200 bg-white text-sm">
                        <input type="checkbox" checked={formData.likes_water} onChange={(e) => setFormField({ likes_water: e.target.checked })} className="w-4 h-4 text-amber-600 rounded border-gray-300" />
                        Le gusta el agua
                      </label>
                      <label className="flex items-center gap-2 px-3 py-2.5 rounded-xl border border-amber-200 bg-white text-sm">
                        <input type="checkbox" checked={formData.likes_pool} onChange={(e) => setFormField({ likes_pool: e.target.checked })} className="w-4 h-4 text-amber-600 rounded border-gray-300" />
                        Se mete a la pileta
                      </label>
                      <label className="flex items-center gap-2 px-3 py-2.5 rounded-xl border border-amber-200 bg-white text-sm sm:col-span-2">
                        <input type="checkbox" checked={formData.walks_outside_neighborhood} onChange={(e) => setFormField({ walks_outside_neighborhood: e.target.checked })} className="w-4 h-4 text-amber-600 rounded border-gray-300" />
                        Autoriza pasear por los alrededores (además del barrio cerrado)
                      </label>
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      <div>
                        <label className="block text-sm font-bold text-amber-900 mb-1">Miedos</label>
                        <input value={formData.fears} onChange={(e) => setFormField({ fears: e.target.value })} className="pet-input text-base bg-white w-full" placeholder="Truenos, hombres, motos…" />
                      </div>
                      <div>
                        <label className="block text-sm font-bold text-amber-900 mb-1">Si rompe cosas, ¿cuáles?</label>
                        <input value={formData.destroys_what} onChange={(e) => setFormField({ destroys_what: e.target.value })} className="pet-input text-base bg-white w-full" placeholder="Almohadones, zapatos…" />
                      </div>
                      <div>
                        <label className="block text-sm font-bold text-amber-900 mb-1">Alimento (marca)</label>
                        <input value={formData.food_brand} onChange={(e) => setFormField({ food_brand: e.target.value })} className="pet-input text-base bg-white w-full" />
                      </div>
                      <div>
                        <label className="block text-sm font-bold text-amber-900 mb-1">Cantidad y veces/día</label>
                        <div className="flex gap-2">
                          <input value={formData.food_amount} onChange={(e) => setFormField({ food_amount: e.target.value })} className="pet-input text-base bg-white w-full" placeholder="Ej. 150 g" />
                          <input value={formData.food_times_per_day} onChange={(e) => setFormField({ food_times_per_day: e.target.value })} className="pet-input text-base bg-white w-24" placeholder="Veces" />
                        </div>
                      </div>
                      <div className="sm:col-span-2">
                        <label className="block text-sm font-bold text-amber-900 mb-1">Dieta especial (detalle)</label>
                        <input value={formData.special_diet_details} onChange={(e) => setFormField({ special_diet_details: e.target.value })} className="pet-input text-base bg-white w-full" placeholder="Sin pollo, hipoalergénico…" />
                      </div>
                      <div>
                        <label className="block text-sm font-bold text-amber-900 mb-1">Vacunas que tiene</label>
                        <input value={formData.intake_vaccines} onChange={(e) => setFormField({ intake_vaccines: e.target.value })} className="pet-input text-base bg-white w-full" placeholder="Antirrábica, séxtuple…" />
                      </div>
                      <div>
                        <label className="block text-sm font-bold text-amber-900 mb-1">Remedio que toma</label>
                        <input value={formData.intake_medication} onChange={(e) => setFormField({ intake_medication: e.target.value })} className="pet-input text-base bg-white w-full" />
                      </div>
                      <label className="flex items-center gap-2 px-3 py-2.5 rounded-xl border border-amber-200 bg-white text-sm">
                        <input type="checkbox" checked={formData.intake_dewormed_internal} onChange={(e) => setFormField({ intake_dewormed_internal: e.target.checked })} className="w-4 h-4 text-amber-600 rounded border-gray-300" />
                        Desparasitado interno
                      </label>
                      <label className="flex items-center gap-2 px-3 py-2.5 rounded-xl border border-amber-200 bg-white text-sm">
                        <input type="checkbox" checked={formData.intake_dewormed_external} onChange={(e) => setFormField({ intake_dewormed_external: e.target.checked })} className="w-4 h-4 text-amber-600 rounded border-gray-300" />
                        Desparasitación externa
                      </label>
                      <div>
                        <label className="block text-sm font-bold text-amber-900 mb-1">Alergias</label>
                        <input value={formData.allergies} onChange={(e) => setFormField({ allergies: e.target.value })} className="pet-input text-base bg-white w-full" />
                      </div>
                      <div>
                        <label className="block text-sm font-bold text-amber-900 mb-1">Problema de salud</label>
                        <input value={formData.health_issues} onChange={(e) => setFormField({ health_issues: e.target.value })} className="pet-input text-base bg-white w-full" />
                      </div>
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      <div>
                        <label className="block text-sm font-bold text-amber-900 mb-1">Contacto (nombre)</label>
                        <input value={formData.contact_name} onChange={(e) => setFormField({ contact_name: e.target.value })} className="pet-input text-base bg-white w-full" />
                      </div>
                      <div className={isGuarderiaStay ? 'rounded-xl ring-2 ring-teal-300 bg-teal-50/50 p-2 -m-1' : undefined}>
                        <label className="block text-sm font-bold text-amber-900 mb-1">
                          Teléfono{isGuarderiaStay ? ' del dueño *' : ''}
                        </label>
                        <input
                          type="tel"
                          value={formData.contact_phone}
                          onChange={(e) => setFormField({ contact_phone: e.target.value })}
                          className="pet-input text-base bg-white w-full"
                          placeholder={isGuarderiaStay ? 'Ej. 11 5555-5555' : ''}
                        />
                        {isGuarderiaStay && (
                          <p className="text-[11px] text-teal-800 mt-1">
                            Necesario para compartir el seguimiento por WhatsApp.
                          </p>
                        )}
                      </div>
                      <div>
                        <label className="block text-sm font-bold text-amber-900 mb-1">Email</label>
                        <input value={formData.contact_email} onChange={(e) => setFormField({ contact_email: e.target.value })} className="pet-input text-base bg-white w-full" />
                      </div>
                      <div>
                        <label className="block text-sm font-bold text-amber-900 mb-1">Notas de contacto</label>
                        <input value={formData.contact_notes} onChange={(e) => setFormField({ contact_notes: e.target.value })} className="pet-input text-base bg-white w-full" placeholder="Horario, familiar, etc." />
                      </div>
                    </div>

                    {isGuarderiaStay && editingId && (
                      <div className="rounded-xl border border-teal-200 bg-teal-50 p-3 flex flex-col sm:flex-row gap-2 sm:items-center sm:justify-between">
                        <div className="flex items-start gap-2 min-w-0">
                          <Link2 className="text-teal-700 shrink-0 mt-0.5" size={18} />
                          <p className="text-sm text-teal-950">
                            Generá un link temporal para el dueño y abrilo en WhatsApp con un mensaje listo.
                          </p>
                        </div>
                        <button
                          type="button"
                          onClick={shareWithWhatsApp}
                          disabled={shareBusy}
                          className="pet-btn pet-btn--primary px-4 py-2 text-sm shrink-0 bg-emerald-600 hover:bg-emerald-700 border-emerald-700"
                        >
                          <MessageCircle size={16} />
                          {shareBusy ? 'Generando…' : 'Compartir WhatsApp'}
                        </button>
                      </div>
                    )}

                    <div>
                      <label className="block text-sm font-bold text-amber-900 mb-1">Otras notas de cuidado</label>
                      <textarea
                        value={formData.care_notes}
                        onChange={(e) => setFormField({ care_notes: e.target.value })}
                        rows={3}
                        className="pet-input text-base bg-white w-full"
                        placeholder="Cualquier otro dato del formulario…"
                      />
                    </div>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                    <div className="flex items-center gap-2">
                      <input
                        type="checkbox"
                        id="isCastrated"
                        checked={formData.is_castrated}
                        onChange={e => setFormField({ is_castrated: e.target.checked})}
                        className="w-5 h-5 text-indigo-600 rounded border-gray-300"
                      />
                      <label htmlFor="isCastrated" className="text-sm font-medium text-gray-700">
                        Animal castrado
                      </label>
                    </div>
                    <div>
                      <label htmlFor="weightKg" className="block text-sm font-medium text-gray-700 mb-1">
                        Peso (kg)
                      </label>
                      <input
                        id="weightKg"
                        type="number"
                        min="0"
                        step="0.1"
                        placeholder="Ej. 12.5"
                        value={formData.weight_kg}
                        onChange={(e) => setFormField({ weight_kg: e.target.value })}
                        className="pet-select text-base"
                      />
                      {editingId && (
                        <div className="mt-3">
                          <p className="text-[11px] font-bold text-gray-500 uppercase tracking-wide mb-1.5">
                            Historial de peso
                          </p>
                          <WeightHistoryList items={weightHistory} compact />
                        </div>
                      )}
                    </div>
                  </div>

                  <div className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      id="isActive"
                      checked={formData.is_active}
                      onChange={e => setFormField({ is_active: e.target.checked})}
                      className="w-5 h-5 text-indigo-600 rounded border-gray-300"
                    />
                    <label htmlFor="isActive" className="text-sm font-medium text-gray-700">
                      Mascota activa (aparece en la guardia). Desmarcar = baja; marcar = alta de nuevo.
                    </label>
                  </div>

                  {!daycareOnly && (
                    <div>
                      <label className="block text-sm font-bold text-gray-700 mb-1">Residencia</label>
                      <select
                        value={formData.residence}
                        onChange={(e) => setFormField({ residence: e.target.value})}
                        className="pet-select text-base"
                      >
                        <option value="">No definida</option>
                        <option value="BOUQUET">BOUQUET</option>
                        <option value="LA HERRADURA">LA HERRADURA</option>
                        <option value="EL BARRANCO">EL BARRANCO</option>
                      </select>
                    </div>
                  )}

                  {editingId ? (
                    <div className="rounded-xl border border-red-100 bg-red-50/60 p-3 space-y-2">
                      <p className="text-xs font-bold uppercase tracking-wide text-red-800">Acciones</p>
                      <div className="flex flex-col sm:flex-row gap-2">
                        {formData.is_active ? (
                          <button
                            type="button"
                            onClick={() => handleDeactivate(editingId, formData.name || 'esta mascota')}
                            className="pet-btn pet-btn--secondary flex-1 px-3 py-2.5 text-sm inline-flex items-center justify-center gap-2 border-amber-300 text-amber-900 bg-amber-50 hover:bg-amber-100"
                          >
                            <Ban size={16} />
                            Dar de baja
                          </button>
                        ) : (
                          <button
                            type="button"
                            onClick={() => handleReactivate(editingId, formData.name || 'esta mascota')}
                            className="pet-btn pet-btn--secondary flex-1 px-3 py-2.5 text-sm inline-flex items-center justify-center gap-2 border-emerald-300 text-emerald-900 bg-emerald-50 hover:bg-emerald-100"
                          >
                            <RotateCcw size={16} />
                            Dar de alta
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => handlePermanentDelete(editingId, formData.name || 'esta mascota')}
                          className="pet-btn flex-1 px-3 py-2.5 text-sm font-semibold inline-flex items-center justify-center gap-2 bg-red-600 hover:bg-red-700 text-white border border-red-700 rounded-xl"
                        >
                          <Trash2 size={16} />
                          Eliminar definitivo
                        </button>
                      </div>
                      <p className="text-[11px] text-red-800/80">
                        Eliminar pide tu contraseña de admin y borra fotos del Storage. No se puede deshacer.
                      </p>
                    </div>
                  ) : null}

                  <div className="pt-2 flex gap-3 sticky bottom-0 bg-white pb-2">
                    <button
                      type="button"
                      onClick={() => setIsModalOpen(false)}
                      className="pet-btn pet-btn--ghost flex-1 px-4 py-3 font-bold"
                    >
                      Cancelar
                    </button>
                    <button
                      type="submit"
                      disabled={saving}
                      className="pet-btn pet-btn--primary flex-1 px-4 py-3 font-bold disabled:opacity-60"
                    >
                      <Save size={18} /> {saving ? 'Guardando…' : (editingId ? 'Guardar' : 'Crear')}
                    </button>
                  </div>
                </form>
                    </div>
                  </div>

                  {editingId && (
                    <>
                      <div className="modal-tab-pane" hidden={modalTab !== 'libreta'}>
                        <LibretaTab animalId={editingId} />
                      </div>
                      <div className="modal-tab-pane" hidden={modalTab !== 'deworming'}>
                        <DesparasitacionesTab animalId={editingId} />
                      </div>
                      <div className="modal-tab-pane" hidden={modalTab !== 'labs'}>
                        <LaboratoriosTab animalId={editingId} />
                      </div>
                      <div className="modal-tab-pane" hidden={modalTab !== 'medicacion'}>
                        <MedicacionTab animalId={editingId} />
                      </div>
                      <div className="modal-tab-pane" hidden={modalTab !== 'observaciones'}>
                        <ObservacionesTab animalId={editingId} />
                      </div>
                    </>
                  )}
                </div>
              </div>
            </div>
          </div>
        </div>,
        document.body
      )}
    </div>
  );
}
