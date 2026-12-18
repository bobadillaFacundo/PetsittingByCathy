import { useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router';
import { PawPrint, AlertCircle, ArrowLeft } from 'lucide-react';
import { apiUrl, mediaUrl } from '../lib/api';
import { isAuthenticated } from '../lib/auth';

function formatWhen(iso) {
  if (!iso) return '';
  try {
    return new Date(iso).toLocaleString('es-AR', {
      day: '2-digit',
      month: 'short',
      hour: '2-digit',
      minute: '2-digit',
    });
  } catch {
    return iso;
  }
}

export default function EstanciaPublica() {
  const { token } = useParams();
  const navigate = useNavigate();
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  const goBack = () => {
    if (window.history.length > 1) {
      navigate(-1);
      return;
    }
    const role = localStorage.getItem('role');
    if (isAuthenticated() && role === 'admin') {
      navigate('/admin', { replace: true });
      return;
    }
    if (isAuthenticated()) {
      navigate('/', { replace: true });
      return;
    }
    navigate('/', { replace: true });
  };

  useEffect(() => {
    let cancelled = false;
    (async () => {
      setLoading(true);
      setError('');
      try {
        const res = await fetch(apiUrl(`/public/estancia/${encodeURIComponent(token || '')}`));
        if (res.status === 410 || res.status === 404) {
          throw new Error('Esta estadía ya no está disponible. El link venció o la mascota egresó.');
        }
        if (!res.ok) {
          const body = await res.json().catch(() => ({}));
          throw new Error(body.detail || 'No se pudo cargar la estadía');
        }
        const json = await res.json();
        if (!cancelled) setData(json);
      } catch (err) {
        if (!cancelled) setError(err.message || 'Error al cargar');
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [token]);

  const hasFeed = data?.note || (data?.messages?.length > 0);

  return (
    <div className="min-h-screen min-h-dvh bg-gradient-to-b from-teal-50 to-white text-gray-900">
      <header className="px-4 py-4 flex items-center gap-3 border-b border-teal-100 bg-white/80 backdrop-blur sticky top-0 z-10 pt-[max(0.75rem,var(--safe-top))]">
        <button
          type="button"
          onClick={goBack}
          className="p-2.5 rounded-xl hover:bg-teal-50 text-teal-800 shrink-0 border border-teal-100 bg-white"
          title="Volver"
          aria-label="Volver"
        >
          <ArrowLeft size={20} />
        </button>
        <img src="/logo.png" alt="Logo" className="w-10 h-10 rounded-xl object-contain shrink-0" />
        <div className="min-w-0 flex-1">
          <p className="text-xs font-bold uppercase tracking-wide text-teal-700">Petsitting by Cathy</p>
          <h1 className="text-lg font-black text-gray-800 truncate">Seguimiento de estadía</h1>
        </div>
      </header>

      <main className="max-w-lg mx-auto px-4 py-8 pb-safe">
        {loading && <p className="text-center text-gray-500 py-16">Cargando…</p>}

        {!loading && error && (
          <div className="rounded-2xl border border-amber-200 bg-amber-50 p-6 text-amber-950 flex gap-3">
            <AlertCircle className="shrink-0 mt-0.5" size={22} />
            <div>
              <p className="font-bold">Link no disponible</p>
              <p className="text-sm mt-1">{error}</p>
            </div>
          </div>
        )}

        {!loading && data && (
          <div className="space-y-6 animate-fade-in-up">
            <div className="flex items-center gap-4">
              {data.photo_url ? (
                <img
                  src={mediaUrl(data.photo_url)}
                  alt={data.animal_name}
                  className="w-20 h-20 rounded-2xl object-cover border border-teal-100"
                />
              ) : (
                <div className="w-20 h-20 rounded-2xl bg-teal-100 text-teal-700 flex items-center justify-center">
                  <PawPrint size={32} />
                </div>
              )}
              <div>
                <h2 className="text-2xl font-black text-gray-900">{data.animal_name}</h2>
                <p className="text-sm text-teal-800 font-medium">Está con nosotros en la guardería</p>
              </div>
            </div>

            {data.note ? (
              <section className="rounded-2xl border border-teal-100 bg-white p-5 shadow-sm">
                <h3 className="text-xs font-bold uppercase tracking-wide text-teal-700 mb-2">Novedad</h3>
                <p className="text-gray-800 whitespace-pre-wrap leading-relaxed">{data.note}</p>
              </section>
            ) : null}

            {data.messages?.length > 0 ? (
              <section className="space-y-3">
                <h3 className="text-xs font-bold uppercase tracking-wide text-gray-500">Actualizaciones</h3>
                {data.messages.map((msg) => (
                  <article key={msg.id} className="rounded-2xl border border-teal-100 bg-white p-4 shadow-sm">
                    {msg.created_at ? (
                      <p className="text-[11px] text-gray-400 font-medium mb-2">{formatWhen(msg.created_at)}</p>
                    ) : null}
                    {msg.body ? (
                      <p className="text-gray-800 whitespace-pre-wrap leading-relaxed">{msg.body}</p>
                    ) : null}
                    {msg.image_url ? (
                      msg.media_type === 'video' ||
                      ['.mp4', '.webm', '.mov', '.m4v'].some((ext) =>
                        (msg.image_url || '').toLowerCase().endsWith(ext)
                      ) ? (
                        <video
                          src={mediaUrl(msg.image_url)}
                          controls
                          playsInline
                          className="mt-3 w-full rounded-xl max-h-80 bg-black border border-teal-50"
                        />
                      ) : (
                        <a href={mediaUrl(msg.image_url)} target="_blank" rel="noreferrer" className="block mt-3">
                          <img
                            src={mediaUrl(msg.image_url)}
                            alt=""
                            className="w-full rounded-xl object-cover max-h-80 border border-teal-50"
                          />
                        </a>
                      )
                    ) : null}
                  </article>
                ))}
              </section>
            ) : null}

            {!hasFeed && (
              <p className="text-sm text-gray-500 text-center py-2">
                Pronto vas a ver novedades y fotos de {data.animal_name} acá.
              </p>
            )}
          </div>
        )}
      </main>
    </div>
  );
}
