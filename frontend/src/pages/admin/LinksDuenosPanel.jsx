import { useCallback, useEffect, useRef, useState } from 'react';
import {
  Link2,
  RefreshCw,
  Trash2,
  MessageCircle,
  Copy,
  AlertCircle,
  ExternalLink,
  ArrowLeft,
  Camera,
  ImagePlus,
  Pencil,
  Eye,
  EyeOff,
  Send,
  PawPrint,
  Video,
  FileText,
  Loader2,
} from 'lucide-react';
import { authFetch, mediaUrl } from '../../lib/api';

function isVideoMedia(msgOrFile) {
  if (!msgOrFile) return false;
  if (msgOrFile.media_type === 'video') return true;
  if (typeof msgOrFile.type === 'string' && msgOrFile.type.startsWith('video/')) return true;
  const url = (msgOrFile.image_url || msgOrFile.name || '').toLowerCase();
  return ['.mp4', '.webm', '.mov', '.m4v', '.avi', '.mkv'].some((ext) => url.endsWith(ext));
}

function MediaPreview({ msg }) {
  if (!msg?.image_url) return null;
  const src = mediaUrl(msg.image_url);
  if (isVideoMedia(msg)) {
    return (
      <video src={src} controls playsInline className="mt-2 max-h-56 w-full rounded-lg bg-black" />
    );
  }
  return (
    <a href={src} target="_blank" rel="noreferrer" className="block mt-2">
      <img src={src} alt="" className="max-h-48 rounded-lg object-cover border border-white/80" />
    </a>
  );
}

function AnimalAvatar({ name, photoUrl, size = 'md' }) {
  const box = size === 'sm' ? 'w-9 h-9' : 'w-11 h-11';
  const icon = size === 'sm' ? 16 : 20;
  if (photoUrl) {
    return (
      <img
        src={mediaUrl(photoUrl)}
        alt={name || ''}
        className={`${box} rounded-xl object-cover border border-teal-100 shrink-0 bg-teal-50`}
      />
    );
  }
  return (
    <div className={`${box} rounded-xl bg-teal-100 text-teal-700 flex items-center justify-center shrink-0`}>
      <PawPrint size={icon} />
    </div>
  );
}

function absoluteShareUrl(path) {
  if (!path) return '';
  if (path.startsWith('http')) return path;
  return `${window.location.origin}${path}`;
}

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

export default function LinksDuenosPanel() {
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [selected, setSelected] = useState(null);
  const [messages, setMessages] = useState([]);
  const [msgLoading, setMsgLoading] = useState(false);
  const [draft, setDraft] = useState('');
  const [pendingFile, setPendingFile] = useState(null);
  const [previewUrl, setPreviewUrl] = useState('');
  const [sending, setSending] = useState(false);
  const [editingId, setEditingId] = useState(null);
  const [editBody, setEditBody] = useState('');
  const [reportBusy, setReportBusy] = useState(false);
  const [draftIsReport, setDraftIsReport] = useState(false);
  const galleryRef = useRef(null);
  const cameraRef = useRef(null);
  const videoRef = useRef(null);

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

  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  const loadMessages = useCallback(async (animalId) => {
    setMsgLoading(true);
    try {
      const res = await authFetch(`/animals/${animalId}/owner-share/messages`);
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || 'No se pudieron cargar los mensajes');
      }
      setMessages(await res.json());
    } catch (err) {
      alert(err.message || 'Error al cargar mensajes');
      setMessages([]);
    } finally {
      setMsgLoading(false);
    }
  }, []);

  const openChat = async (row) => {
    setSelected(row);
    setDraft('');
    setDraftIsReport(false);
    setPendingFile(null);
    setPreviewUrl((prev) => {
      if (prev) URL.revokeObjectURL(prev);
      return '';
    });
    setEditingId(null);
    await loadMessages(row.animal_id);
  };

  const closeChat = () => {
    setSelected(null);
    setMessages([]);
    load();
  };

  const revoke = async (row) => {
    if (
      !confirm(
        `¿Revocar el link de ${row.animal_name}? Se borran los mensajes y fotos temporales del chat.`
      )
    ) {
      return;
    }
    try {
      const res = await authFetch(`/animals/${row.animal_id}/owner-share`, { method: 'DELETE' });
      if (!res.ok && res.status !== 204) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || 'No se pudo revocar');
      }
      if (selected?.animal_id === row.animal_id) closeChat();
      else await load();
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

  const pickFile = (file) => {
    if (!file) return;
    const ok =
      file.type?.startsWith('image/') ||
      file.type?.startsWith('video/') ||
      isVideoMedia(file);
    if (!ok) {
      alert('Solo fotos o videos');
      return;
    }
    setPendingFile(file);
    setPreviewUrl((prev) => {
      if (prev) URL.revokeObjectURL(prev);
      return URL.createObjectURL(file);
    });
  };

  const clearPending = () => {
    setPendingFile(null);
    setPreviewUrl((prev) => {
      if (prev) URL.revokeObjectURL(prev);
      return '';
    });
    if (galleryRef.current) galleryRef.current.value = '';
    if (cameraRef.current) cameraRef.current.value = '';
    if (videoRef.current) videoRef.current.value = '';
  };

  const sendMessage = async () => {
    if (!selected) return;
    const text = draft.trim();
    if (!text && !pendingFile) {
      alert('Escribí un mensaje o adjuntá una foto/video');
      return;
    }
    setSending(true);
    try {
      const form = new FormData();
      if (text) form.append('body', text);
      form.append('is_published', 'true');
      if (pendingFile) form.append('media', pendingFile);
      const res = await authFetch(`/animals/${selected.animal_id}/owner-share/messages`, {
        method: 'POST',
        body: form,
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || 'No se pudo enviar');
      }
      setDraft('');
      setDraftIsReport(false);
      clearPending();
      await loadMessages(selected.animal_id);
    } catch (err) {
      alert(err.message || 'Error al enviar');
    } finally {
      setSending(false);
    }
  };

  const generateReportDraft = async () => {
    if (!selected) return;
    setReportBusy(true);
    try {
      const res = await authFetch(
        `/reports/daycare-stay-report/${selected.animal_id}?format=json`
      );
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        const fallback = [
          `Informe de estadía — ${selected.animal_name}`,
          `Fecha: ${new Date().toLocaleDateString('es-AR')}`,
          '',
          'Comida:',
          'Pis / caca:',
          'Ánimo / convivencia:',
          'Medicación (si aplica):',
          'Notas para el dueño:',
          '',
          '(Editá este borrador y tocá Enviar)',
        ].join('\n');
        if (
          confirm(
            `${typeof data.detail === 'string' ? data.detail : 'No se pudo generar con IA.'}\n\n¿Abrir un borrador editable vacío?`
          )
        ) {
          setDraft(fallback);
          setDraftIsReport(true);
        }
        return;
      }
      const period =
        data.period_start && data.period_end
          ? `Período: ${data.period_start} → ${data.period_end}`
          : '';
      const text = [
        `Informe de estadía — ${data.animal_name || selected.animal_name}`,
        period,
        '',
        data.report || '',
        '',
        '(Podés editar este texto antes de enviarlo al dueño)',
      ]
        .filter(Boolean)
        .join('\n');
      setDraft(text);
      setDraftIsReport(true);
    } catch (err) {
      alert(err.message || 'Error al generar el informe');
    } finally {
      setReportBusy(false);
    }
  };

  const saveEdit = async (msg) => {
    const text = editBody.trim();
    if (!text && !msg.image_url) {
      alert('El mensaje no puede quedar vacío');
      return;
    }
    try {
      const res = await authFetch(
        `/animals/${selected.animal_id}/owner-share/messages/${msg.id}`,
        {
          method: 'PUT',
          body: JSON.stringify({ body: text || null }),
        }
      );
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || 'No se pudo guardar');
      }
      setEditingId(null);
      await loadMessages(selected.animal_id);
    } catch (err) {
      alert(err.message || 'Error');
    }
  };

  const togglePublish = async (msg) => {
    try {
      const res = await authFetch(
        `/animals/${selected.animal_id}/owner-share/messages/${msg.id}`,
        {
          method: 'PUT',
          body: JSON.stringify({ is_published: !msg.is_published }),
        }
      );
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || 'No se pudo actualizar');
      }
      await loadMessages(selected.animal_id);
    } catch (err) {
      alert(err.message || 'Error');
    }
  };

  const removeMessage = async (msg) => {
    if (!confirm('¿Borrar este mensaje y su media temporal?')) return;
    try {
      const res = await authFetch(
        `/animals/${selected.animal_id}/owner-share/messages/${msg.id}`,
        { method: 'DELETE' }
      );
      if (!res.ok && res.status !== 204) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || 'No se pudo borrar');
      }
      await loadMessages(selected.animal_id);
    } catch (err) {
      alert(err.message || 'Error');
    }
  };

  if (selected) {
    const url = absoluteShareUrl(selected.share_path);
    return (
      <div className="pet-panel animate-fade-in-up">
        <div className="pet-panel-header items-start sm:items-center">
          <div className="flex items-center gap-2 sm:gap-3 min-w-0 flex-1 w-full sm:w-auto">
            <button
              type="button"
              onClick={closeChat}
              className="p-2 rounded-xl hover:bg-gray-100 text-gray-600 shrink-0"
              title="Volver"
            >
              <ArrowLeft size={20} />
            </button>
            <AnimalAvatar name={selected.animal_name} photoUrl={selected.photo_url} />
            <div className="min-w-0 flex-1">
              <h2 className="text-lg sm:text-xl font-bold text-gray-800 truncate">{selected.animal_name}</h2>
              <p className="text-xs sm:text-sm text-gray-500 font-medium mt-0.5 truncate">
                Chat del dueño · media temporal
              </p>
            </div>
          </div>
          <div className="flex gap-1 shrink-0">
            <button type="button" onClick={() => copyLink(selected)} className="p-2 rounded-lg hover:bg-gray-100 text-gray-600" title="Copiar link">
              <Copy size={16} />
            </button>
            {selected.whatsapp_url && (
              <a href={selected.whatsapp_url} target="_blank" rel="noreferrer" className="p-2 rounded-lg hover:bg-emerald-50 text-emerald-600" title="WhatsApp">
                <MessageCircle size={16} />
              </a>
            )}
            <a href={url} target="_blank" rel="noreferrer" className="p-2 rounded-lg hover:bg-teal-50 text-teal-700" title="Ver portal">
              <ExternalLink size={16} />
            </a>
          </div>
        </div>

        <div className="p-3 sm:p-4">
        <div className="rounded-2xl border border-gray-200 bg-white flex flex-col min-h-[420px] max-h-[70vh] overflow-hidden">
          <div className="flex-1 overflow-y-auto p-4 space-y-3">
            {msgLoading && <p className="text-center text-gray-400 text-sm py-8">Cargando…</p>}
            {!msgLoading && messages.length === 0 && (
              <p className="text-center text-gray-400 text-sm py-8">
                Todavía no hay novedades. Escribí, mandá foto/video o generá un informe.
              </p>
            )}
            {messages.map((msg) => (
              <div
                key={msg.id}
                className={`rounded-xl border p-3 ${
                  msg.is_published ? 'border-teal-100 bg-teal-50/40' : 'border-amber-100 bg-amber-50/50'
                }`}
              >
                <div className="flex items-start justify-between gap-2 mb-1">
                  <span className="text-[11px] text-gray-500 font-medium">{formatWhen(msg.created_at)}</span>
                  <div className="flex gap-0.5">
                    <button
                      type="button"
                      onClick={() => togglePublish(msg)}
                      className="p-1.5 rounded-lg hover:bg-white/80 text-gray-600"
                      title={msg.is_published ? 'Ocultar del portal' : 'Publicar'}
                    >
                      {msg.is_published ? <Eye size={14} /> : <EyeOff size={14} />}
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setEditingId(msg.id);
                        setEditBody(msg.body || '');
                      }}
                      className="p-1.5 rounded-lg hover:bg-white/80 text-gray-600"
                      title="Editar"
                    >
                      <Pencil size={14} />
                    </button>
                    <button
                      type="button"
                      onClick={() => removeMessage(msg)}
                      className="p-1.5 rounded-lg hover:bg-red-50 text-red-600"
                      title="Borrar"
                    >
                      <Trash2 size={14} />
                    </button>
                  </div>
                </div>
                {editingId === msg.id ? (
                  <div className="space-y-2">
                    <textarea
                      value={editBody}
                      onChange={(e) => setEditBody(e.target.value)}
                      rows={8}
                      className="w-full rounded-lg border border-gray-200 px-3 py-2 text-sm"
                    />
                    <div className="flex gap-2 justify-end">
                      <button type="button" onClick={() => setEditingId(null)} className="pet-btn pet-btn--secondary px-3 py-1.5 text-xs">
                        Cancelar
                      </button>
                      <button type="button" onClick={() => saveEdit(msg)} className="pet-btn pet-btn--primary px-3 py-1.5 text-xs">
                        Guardar
                      </button>
                    </div>
                  </div>
                ) : (
                  <>
                    {msg.body ? (
                      <p className="text-sm text-gray-800 whitespace-pre-wrap leading-relaxed">{msg.body}</p>
                    ) : null}
                    <MediaPreview msg={msg} />
                    {!msg.is_published && (
                      <p className="text-[11px] text-amber-700 font-medium mt-2">Borrador · no lo ve el dueño</p>
                    )}
                  </>
                )}
              </div>
            ))}
          </div>

          <div className="border-t border-gray-100 p-3 space-y-2 bg-gray-50/80">
            {previewUrl ? (
              <div className="relative inline-block max-w-full">
                {isVideoMedia(pendingFile) ? (
                  <video src={previewUrl} className="h-24 rounded-lg border border-gray-200 bg-black" muted />
                ) : (
                  <img src={previewUrl} alt="" className="h-20 rounded-lg object-cover border border-gray-200" />
                )}
                <button
                  type="button"
                  onClick={clearPending}
                  className="absolute -top-2 -right-2 bg-red-500 text-white rounded-full w-6 h-6 text-xs font-bold"
                >
                  ×
                </button>
              </div>
            ) : null}
            {draftIsReport ? (
              <p className="text-[11px] font-semibold text-indigo-700">
                Informe editable · revisalo y tocá Enviar para publicarlo al dueño
              </p>
            ) : null}
            <textarea
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              rows={draftIsReport || draft.length > 180 ? 10 : 2}
              placeholder={`Novedad para el dueño de ${selected.animal_name}…`}
              className="w-full rounded-xl border border-gray-200 px-3 py-2 text-sm bg-white"
            />
            <div className="flex items-center gap-2 flex-wrap">
              <input
                ref={galleryRef}
                type="file"
                accept="image/*,video/*"
                className="hidden"
                onChange={(e) => pickFile(e.target.files?.[0])}
              />
              <input
                ref={cameraRef}
                type="file"
                accept="image/*"
                capture="environment"
                className="hidden"
                onChange={(e) => pickFile(e.target.files?.[0])}
              />
              <input
                ref={videoRef}
                type="file"
                accept="video/*"
                capture="environment"
                className="hidden"
                onChange={(e) => pickFile(e.target.files?.[0])}
              />
              <button
                type="button"
                onClick={() => galleryRef.current?.click()}
                className="p-2.5 rounded-xl border border-gray-200 bg-white text-gray-700 hover:bg-gray-50"
                title="Galería (foto o video)"
              >
                <ImagePlus size={18} />
              </button>
              <button
                type="button"
                onClick={() => cameraRef.current?.click()}
                className="p-2.5 rounded-xl border border-gray-200 bg-white text-gray-700 hover:bg-gray-50"
                title="Foto"
              >
                <Camera size={18} />
              </button>
              <button
                type="button"
                onClick={() => videoRef.current?.click()}
                className="p-2.5 rounded-xl border border-gray-200 bg-white text-gray-700 hover:bg-gray-50"
                title="Video"
              >
                <Video size={18} />
              </button>
              <button
                type="button"
                onClick={generateReportDraft}
                disabled={reportBusy}
                className="p-2.5 rounded-xl border border-indigo-200 bg-indigo-50 text-indigo-800 hover:bg-indigo-100 inline-flex items-center gap-1.5 text-xs font-semibold px-3"
                title="Generar informe editable"
              >
                {reportBusy ? <Loader2 size={16} className="animate-spin" /> : <FileText size={16} />}
                Informe
              </button>
              <button
                type="button"
                onClick={sendMessage}
                disabled={sending}
                className="pet-btn pet-btn--primary ml-auto px-4 py-2 text-sm inline-flex items-center gap-2"
              >
                <Send size={16} />
                {sending ? 'Enviando…' : 'Enviar'}
              </button>
            </div>
          </div>
        </div>
        </div>
      </div>
    );
  }

  return (
    <div className="pet-panel animate-fade-in-up">
      <div className="pet-panel-header items-start sm:items-center">
        <div className="flex items-center gap-3 min-w-0 flex-1 w-full sm:w-auto">
          <div className="bg-teal-100 p-2.5 rounded-xl text-teal-700 shrink-0">
            <Link2 size={24} />
          </div>
          <div className="min-w-0 flex-1">
            <h2 className="text-lg sm:text-xl font-bold text-gray-800">Links a dueños</h2>
            <p className="text-xs sm:text-sm text-gray-500 font-medium mt-1">
              Guardería (estadía). Al dar de baja se borra el link y la media del chat.
            </p>
          </div>
        </div>
        <button type="button" onClick={load} disabled={loading} className="pet-btn pet-btn--secondary px-3 py-2 text-sm shrink-0">
          <RefreshCw size={16} className={loading ? 'animate-spin' : ''} />
          Actualizar
        </button>
      </div>

      <div className="p-3 sm:p-4 space-y-4">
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
                <th className="px-4 py-3">Msgs</th>
                <th className="px-4 py-3">Link</th>
                <th className="px-4 py-3 w-44" />
              </tr>
            </thead>
            <tbody>
              {!loading && items.length === 0 && (
                <tr>
                  <td colSpan={5} className="px-4 py-12 text-center text-gray-400">
                    No hay links activos. Generálos desde la ficha en la pestaña Guardería.
                  </td>
                </tr>
              )}
              {items.map((row) => {
                const url = absoluteShareUrl(row.share_path);
                return (
                  <tr key={row.animal_id} className="border-t border-gray-100 hover:bg-teal-50/30">
                    <td className="px-4 py-3 font-semibold text-gray-900">
                      <button
                        type="button"
                        onClick={() => openChat(row)}
                        className="text-left hover:text-teal-800 inline-flex items-center gap-3 min-w-0"
                      >
                        <AnimalAvatar name={row.animal_name} photoUrl={row.photo_url} size="sm" />
                        <span className="min-w-0">
                          <span className="block truncate">{row.animal_name}</span>
                          {row.contact_name ? (
                            <span className="block text-xs font-normal text-gray-500 truncate">{row.contact_name}</span>
                          ) : null}
                        </span>
                      </button>
                    </td>
                    <td className="px-4 py-3 text-gray-600 whitespace-nowrap">{row.contact_phone || '—'}</td>
                    <td className="px-4 py-3 text-gray-600">{row.messages_count ?? 0}</td>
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
                        <button
                          type="button"
                          onClick={() => openChat(row)}
                          className="px-2.5 py-1.5 rounded-lg bg-teal-600 text-white text-xs font-semibold hover:bg-teal-700"
                        >
                          Chat
                        </button>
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
    </div>
  );
}
