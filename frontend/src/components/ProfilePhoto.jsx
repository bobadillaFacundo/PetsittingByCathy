import { useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import { X, PawPrint } from 'lucide-react';
import { mediaUrl } from '../lib/api';

/**
 * Foto de perfil clickeable: al tocar se abre maximizada con botón cerrar.
 */
export default function ProfilePhoto({
  src,
  alt = '',
  className = 'w-12 h-12 rounded-xl object-cover',
  fallbackClassName = 'w-12 h-12 rounded-xl bg-indigo-50 text-indigo-400 flex items-center justify-center',
  fallbackEmoji = null,
  fallbackIconSize = 24,
}) {
  const [open, setOpen] = useState(false);
  const url = src ? mediaUrl(src) : '';

  useEffect(() => {
    if (!open) return undefined;
    const onKey = (e) => {
      if (e.key === 'Escape') setOpen(false);
    };
    window.addEventListener('keydown', onKey);
    const prev = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => {
      window.removeEventListener('keydown', onKey);
      document.body.style.overflow = prev;
    };
  }, [open]);

  if (!url) {
    return (
      <div className={fallbackClassName} aria-hidden>
        {fallbackEmoji ? (
          <span className="text-2xl leading-none">{fallbackEmoji}</span>
        ) : (
          <PawPrint size={fallbackIconSize} />
        )}
      </div>
    );
  }

  return (
    <>
      <button
        type="button"
        onClick={(e) => {
          e.stopPropagation();
          setOpen(true);
        }}
        className="p-0 border-0 bg-transparent cursor-zoom-in shrink-0 rounded-[inherit] focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-400"
        title="Ver foto"
        aria-label={`Ver foto de ${alt || 'perfil'}`}
      >
        <img src={url} alt={alt} className={`${className} block pointer-events-none`} />
      </button>

      {open &&
        createPortal(
          <div
            className="fixed inset-0 flex items-center justify-center p-4 bg-black/80"
            style={{ zIndex: 300 }}
            onClick={() => setOpen(false)}
            role="dialog"
            aria-modal="true"
            aria-label="Foto ampliada"
          >
            <button
              type="button"
              onClick={() => setOpen(false)}
              className="absolute top-[max(0.75rem,var(--safe-top))] right-3 sm:right-5 p-2.5 rounded-full bg-white/95 text-gray-900 shadow-lg hover:bg-white"
              title="Cerrar"
              aria-label="Cerrar"
            >
              <X size={22} />
            </button>
            <img
              src={url}
              alt={alt}
              className="max-w-full max-h-[min(90vh,900px)] w-auto h-auto object-contain rounded-xl shadow-2xl"
              onClick={(e) => e.stopPropagation()}
            />
          </div>,
          document.body
        )}
    </>
  );
}
