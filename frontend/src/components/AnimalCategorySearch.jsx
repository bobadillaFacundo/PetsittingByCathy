import { Search, X } from 'lucide-react';

export default function AnimalCategorySearch({
  value,
  onChange,
  resultCount,
  totalCount,
  placeholder = 'Buscar por nombre, raza, dueño o teléfono…',
}) {
  const searching = Boolean(String(value || '').trim());
  return (
    <div className="px-4 py-3 border-b border-gray-100 bg-white">
      <label className="relative block">
        <Search
          size={16}
          className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400 pointer-events-none"
        />
        <input
          type="search"
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder={placeholder}
          autoComplete="off"
          className="pet-input text-sm w-full"
          style={{ paddingLeft: '2.5rem', paddingRight: '2.5rem' }}
        />
        {searching && (
          <button
            type="button"
            onClick={() => onChange('')}
            className="absolute right-2 top-1/2 -translate-y-1/2 p-1 rounded-full text-gray-400 hover:text-gray-700 hover:bg-gray-100"
            aria-label="Limpiar búsqueda"
          >
            <X size={16} />
          </button>
        )}
      </label>
      {searching && (
        <p className="text-xs text-gray-500 mt-1.5">
          {resultCount} de {totalCount} mascota{totalCount === 1 ? '' : 's'}
        </p>
      )}
    </div>
  );
}
