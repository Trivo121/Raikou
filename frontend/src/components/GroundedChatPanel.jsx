import { useEffect, useMemo, useRef, useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertTriangle, Bot, Crosshair, ExternalLink, FileImage, Layers, LoaderCircle, MessageSquare, Plus, Ruler, Send, ShieldCheck, X } from 'lucide-react';
import { externalUrl, hasMarkers, splitMarkers, streamBody } from './opticalChat';

function readable(value, fallback = 'Not available') {
  if (!value) return fallback;
  return String(value).replace(/_/g, ' ');
}

function formatDate(value) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? 'Unknown time' : new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(date);
}

function findScatteringMap(citations) {
  if (!Array.isArray(citations)) return null;
  return citations.find((citation) => citation?.source_type === 'scattering_map' && citation?.artifact_id) || null;
}

// The mechanism map is rendered inline rather than behind a citation card: it is
// the answer to "what is the rest of the scene", and a picture the reader has to
// click to discover is a picture most readers never see. It stays clickable for
// the full-size view.
function ScatteringMapFigure({ api, citations, onOpenPreview }) {
  const citation = useMemo(() => findScatteringMap(citations), [citations]);
  const artifactId = citation?.artifact_id || null;
  // Bumped when a rendered grant expires, to force a fresh <img> load rather
  // than let the browser re-serve the failed response from cache.
  const [grantAttempt, setGrantAttempt] = useState(0);
  const previewQuery = useQuery({
    queryKey: ['scattering-map-preview', artifactId, grantAttempt],
    enabled: Boolean(api && artifactId),
    queryFn: ({ signal }) => api.artifacts.preview(artifactId, { signal }),
    // The stored PNG is permanent; only the signed grant is short-lived, and
    // ARTIFACT_PREVIEW_TTL_SECONDS is 90. Holding a cached grant for longer
    // than that hands the <img> a URL that is already dead, which is how a
    // permanent artifact ends up looking like a broken image in old messages.
    staleTime: 45_000,
    gcTime: 45_000,
    refetchOnMount: 'always',
    refetchOnWindowFocus: true,
    retry: 2,
  });

  if (!artifactId) return null;
  const provenance = citation.provenance || {};
  const sampling = Number(provenance.ground_sampling_m);
  const url = previewQuery.data?.url;

  return (
    <figure className="mt-3 overflow-hidden rounded-lg border border-white/[0.08] bg-black/25">
      <div className="flex items-center gap-1.5 border-b border-white/[0.07] px-3 py-2 text-[11px] font-semibold text-zinc-300">
        <Layers size={12} className="text-emerald-300" />
        Scattering mechanism map
        <span className="ml-auto font-normal text-zinc-500">measurement, not classification</span>
      </div>
      {previewQuery.isPending && (
        <div className="flex items-center gap-2 px-3 py-8 text-xs text-zinc-500">
          <LoaderCircle size={13} className="animate-spin" /> Loading mechanism map...
        </div>
      )}
      {previewQuery.isError && (
        <div className="px-3 py-6 text-xs text-amber-200">
          The mechanism map could not be loaded. The text result above is unaffected.
        </div>
      )}
      {url && (
        <button
          type="button"
          onClick={onOpenPreview ? () => onOpenPreview({ id: artifactId, kind: 'scattering_map' }) : undefined}
          className="block w-full cursor-zoom-in"
          title="Open full size"
        >
          <img
            key={`${artifactId}-${grantAttempt}`}
            src={url}
            alt="Scattering mechanism map of the scene"
            // The whole picture, legend included, stays on screen: height is capped
            // and the image is contained rather than cropped. Its backdrop matches
            // the canvas colour, so any spare width is invisible.
            className="mx-auto block h-auto max-h-[70vh] w-full bg-[#121214] object-contain"
            loading="lazy"
            // A grant that expired between issue and load leaves a broken image
            // over a file that is perfectly intact. Mint a new one instead, once
            // -- a second failure is a real error, not an expiry.
            onError={() => setGrantAttempt((attempt) => (attempt < 2 ? attempt + 1 : attempt))}
          />
        </button>
      )}
      <figcaption className="border-t border-white/[0.07] px-3 py-2 text-[11px] leading-5 text-zinc-500">
        Surface geometry from calibrated VV/VH intensity after thermal-noise removal
        {Number.isFinite(sampling) ? ` at ${Math.round(sampling)} m sampling` : ''}. Not a land-use
        classification, and not detector evidence. Radar geometry: this aligns with the scene
        overview, not with a map projection.
      </figcaption>
    </figure>
  );
}

function findOpticalMap(citations) {
  if (!Array.isArray(citations)) return null;
  return citations.find((c) => c?.source_type === 'lulc_map' && c?.artifact_id && c?.provenance?.layer === 'lulc')
    || citations.find((c) => c?.source_type === 'lulc_map' && c?.artifact_id)
    || null;
}

// The optical counterpart of the mechanism map: the run's land-cover map, shown
// with the answer that was composed from it. Same grant handling as above.
function OpticalMapFigure({ api, citations, onOpenPreview }) {
  const citation = useMemo(() => findOpticalMap(citations), [citations]);
  const artifactId = citation?.artifact_id || null;
  const [grantAttempt, setGrantAttempt] = useState(0);
  const previewQuery = useQuery({
    queryKey: ['optical-map-preview', artifactId, grantAttempt],
    enabled: Boolean(api && artifactId),
    queryFn: ({ signal }) => api.artifacts.preview(artifactId, { signal }),
    staleTime: 45_000,
    gcTime: 45_000,
    refetchOnMount: 'always',
    retry: 2,
  });
  if (!artifactId) return null;
  const url = previewQuery.data?.url;
  const isReference = citation.provenance?.layer === 'worldcover2021';
  return (
    <figure className="mt-3 overflow-hidden rounded-lg border border-white/[0.08] bg-black/25">
      <div className="flex items-center gap-1.5 border-b border-white/[0.07] px-3 py-2 text-[11px] font-semibold text-zinc-300">
        <Layers size={12} className="text-emerald-300" />
        {isReference ? 'ESA WorldCover 2021 (reference)' : 'Land-cover map'}
        <span className="ml-auto font-normal text-zinc-500">five classes at 10 m</span>
      </div>
      {previewQuery.isPending && (
        <div className="flex items-center gap-2 px-3 py-8 text-xs text-zinc-500">
          <LoaderCircle size={13} className="animate-spin" /> Loading map...
        </div>
      )}
      {previewQuery.isError && <div className="px-3 py-6 text-xs text-amber-200">The map could not be loaded. The text answer above is unaffected.</div>}
      {url && (
        <button
          type="button"
          onClick={onOpenPreview ? () => onOpenPreview({ id: artifactId, kind: 'lulc_map' }) : undefined}
          className="block w-full cursor-zoom-in"
          title="Open full size"
        >
          <img
            key={`${artifactId}-${grantAttempt}`}
            src={url}
            alt={isReference ? 'WorldCover 2021 reference map' : 'Land-cover map of the run'}
            className="mx-auto block h-auto max-h-[60vh] w-full bg-[#121214] object-contain [image-rendering:pixelated]"
            loading="lazy"
            onError={() => setGrantAttempt((attempt) => (attempt < 2 ? attempt + 1 : attempt))}
          />
        </button>
      )}
      <figcaption className="border-t border-white/[0.07] px-3 py-2 text-[11px] leading-5 text-zinc-500">
        Model output on the image date. Its figures are agreement with WorldCover-2021-derived labels, not
        field-verified accuracy, and it detects no objects.
      </figcaption>
    </figure>
  );
}

// Citations are collapsed rather than removed. Eight cards restating "authorized
// evidence source" after every answer buried the answer, and the mechanism map
// was the worst casualty -- the one citation worth seeing is rendered as a
// figure above, so the rest is provenance a reader consults rather than reads.
// Deleting them outright would take the audit trail with it, which is the one
// thing an evidence-grounded product cannot give up.
function CitationCards({ citations, onOpenPatch, onOpenPreview, onOpenScene }) {
  if (!Array.isArray(citations) || citations.length === 0) return null;
  const shown = citations.filter((citation) => citation?.source_type !== 'scattering_map');
  if (shown.length === 0) return null;
  // An answer about a selection numbers its sources and its [n] markers point at them, so they start open.
  const numbered = hasMarkers(shown);
  return (
    <details className="group mt-3" open={numbered || undefined}>
      <summary className="inline-flex cursor-pointer list-none items-center gap-1.5 rounded-md border border-white/[0.08] bg-black/15 px-2.5 py-1.5 text-[11px] font-semibold text-zinc-400 transition hover:border-sky-400/35 hover:text-zinc-200">
        <ShieldCheck size={12} className="text-sky-300" />
        {shown.length} evidence {shown.length === 1 ? 'source' : 'sources'}
        <span className="font-normal text-zinc-600 group-open:hidden">· show</span>
        <span className="hidden font-normal text-zinc-600 group-open:inline">· hide</span>
      </summary>
      <CitationGrid citations={shown} numbered={numbered} onOpenPatch={onOpenPatch} onOpenPreview={onOpenPreview} onOpenScene={onOpenScene} />
    </details>
  );
}

// What a reader needs to check a reference note against its source: the kind of document, who published it, which
// version, under what licence, when it was last read against the live document, and a link to it.
function ReferenceFacts({ provenance }) {
  const link = externalUrl(provenance.url);
  const about = [provenance.source_kind, provenance.publisher, provenance.version].filter(Boolean).join(' · ');
  return <>
    {about && <p className="mt-1 text-zinc-500">{about}</p>}
    {provenance.license && <p className="text-zinc-500">Licence: {provenance.license}</p>}
    {provenance.citation && <p className="mt-1 line-clamp-3 text-zinc-500" title={provenance.citation}>{provenance.citation}</p>}
    {(link || provenance.verified_on) && <p className="mt-1 flex flex-wrap items-center gap-x-3 text-zinc-500">
      {link && <a href={link} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 font-semibold text-sky-300 hover:text-sky-200">Open the source <ExternalLink size={11} aria-hidden="true" /></a>}
      {provenance.verified_on && <span>Checked {provenance.verified_on}</span>}
    </p>}
  </>;
}

// The sources behind an answer about a selection or a reference note: numbered as its markers are, named by what was read.
function SourceCards({ citations }) {
  return <div className="mt-2 grid gap-2 sm:grid-cols-2">{citations.slice(0, 8).map((citation, index) => {
    const provenance = citation.provenance || {};
    const rasters = Array.isArray(provenance.rasters) ? provenance.rasters : [];
    return <div key={`${citation.source_type}-${citation.source_id}-${index}`} className="rounded-lg border border-white/[0.08] bg-black/15 p-2.5 text-[11px] leading-5 text-zinc-400">
      <div className="flex items-center gap-1.5 font-semibold text-zinc-200"><span className="grid h-4 min-w-4 place-items-center rounded border border-sky-400/30 bg-sky-400/10 px-1 text-[10px] text-sky-200">{index + 1}</span>{provenance.label || readable(citation.source_type)}</div>
      {/* A reference's places in its source are what a reader goes to check, so they are not cut short. */}
      <p className={citation.source_type === 'reference_doc' ? 'mt-1' : 'mt-1 line-clamp-3'}>{citation.why_provided}</p>
      {rasters.length > 0 && <p className="mt-1 text-zinc-500">Read: {rasters.join(' · ')}</p>}
      {citation.source_type === 'reference_doc' && <ReferenceFacts provenance={provenance} />}
    </div>;
  })}</div>;
}

function CitationGrid({ citations, numbered = false, onOpenPatch, onOpenPreview, onOpenScene }) {
  if (numbered) return <SourceCards citations={citations} />;
  return <div className="mt-2 grid gap-2 sm:grid-cols-2">{citations.slice(0, 8).map((citation, index) => {
    const canOpenPatch = citation.patch_id;
    const canOpenArtifact = citation.artifact_id;
    const onClick = canOpenPatch
      ? () => onOpenPatch(citation.patch_id, citation.scene_id)
      : (canOpenArtifact
        ? () => onOpenPreview({ id: citation.artifact_id, kind: citation.source_type })
        : (citation.scene_id ? () => onOpenScene(citation.scene_id) : undefined));
    return <button key={`${citation.source_type}-${citation.source_id}-${index}`} type="button" disabled={!onClick} onClick={onClick} className="rounded-lg border border-white/[0.08] bg-black/15 p-2.5 text-left text-[11px] leading-5 text-zinc-400 transition enabled:hover:border-sky-400/35 enabled:hover:bg-sky-400/[0.04] disabled:cursor-default"><div className="flex items-center gap-1.5 font-semibold capitalize text-zinc-200"><ShieldCheck size={12} className="text-sky-300" /> {readable(citation.source_type)}</div><p className="mt-1 line-clamp-2">{citation.why_provided || 'Authorized evidence source.'}</p>{citation.patch_id && <p className="mt-1 text-sky-300">Patch {String(citation.patch_id).slice(0, 8)}</p>}</button>;
  })}</div>;
}

// Text whose sentences end in markers such as [1]: each marker is drawn as a small numbered chip that
// names the source it points at (the citations arrive in the same order the markers number them).
function MarkedText({ text, citations }) {
  return splitMarkers(text).map((part, index) => {
    if (part.marker === undefined) return part.text;
    const label = citations?.[part.marker - 1]?.provenance?.label;
    return <sup key={index} title={label || undefined} className="mx-px rounded border border-sky-400/30 bg-sky-400/10 px-1 text-[10px] font-semibold text-sky-200">{part.marker}</sup>;
  });
}

const SAR_COPY = {
  eyebrow: 'Grounded ask',
  title: 'Evidence-bound SAR analysis',
  description: 'Answers cite only authorized metadata, overviews, retrieved patches, and approved detector facts. Model observations remain labeled as observations.',
  placeholder: 'Ask about the authorized SAR evidence… (Press Enter to submit, Shift+Enter for new line)',
  emptyTitle: 'Ask from evidence, not guesses',
  emptyText: 'The assistant will explicitly say when authorized retrieval is empty or too weak to support a confident answer.',
};

/**
 * Scene- or project-scoped grounded chat. `copy` overrides the SAR wording for
 * another surface (the optical page), and `conversationSceneId` pins every new
 * conversation to one scene and lists only that scene's history.
 *
 * The optical page also passes `selection` ({ kind, label, payload }: the spot or outline the user
 * selected on the map, sent with each question), `onClearSelection`, and `suggestions` (questions
 * offered as chips). The SAR page passes none of them and is unchanged.
 */
export default function GroundedChatPanel({ api, userId, projectId, scenes, selectedSceneId, conversationId, initialPrompt, onClearInitialPrompt, onConversationChange, onOpenPatch, onOpenPreview, onOpenScene, copy, conversationSceneId = null, selection = null, onClearSelection, suggestions = [] }) {
  const text = { ...SAR_COPY, ...(copy || {}) };
  const textareaRef = useRef(null);
  const queryClient = useQueryClient();
  const [draft, setDraft] = useState('');
  const [scopeSceneId, setScopeSceneId] = useState(selectedSceneId || '');
  const [streamText, setStreamText] = useState('');
  const [streamCitations, setStreamCitations] = useState([]);
  const [streamStatus, setStreamStatus] = useState(null);
  const [error, setError] = useState(null);
  const controllerRef = useRef(null);

  const readyScenes = useMemo(() => scenes.map((item) => item.scene).filter((scene) => scene?.status === 'ready'), [scenes]);
  const conversationsQuery = useQuery({
    // The project key stays the prefix, so invalidating it refreshes this too.
    queryKey: conversationSceneId ? ['m5-conversations', userId, projectId, conversationSceneId] : ['m5-conversations', userId, projectId],
    queryFn: ({ signal }) => api.conversations.list(projectId, { sceneId: conversationSceneId || undefined, signal }),
    enabled: Boolean(userId && projectId),
  });
  const conversations = conversationsQuery.data || [];
  const activeConversation = conversations.find((conversation) => conversation.id === conversationId) || null;
  const messagesQuery = useQuery({
    queryKey: ['m5-conversation-messages', userId, conversationId],
    queryFn: ({ signal }) => api.conversations.messages(conversationId, { signal }),
    enabled: Boolean(userId && conversationId),
  });

  const beginNewConversation = () => {
    if (controllerRef.current) return;
    onConversationChange(null);
    setStreamText('');
    setStreamCitations([]);
    setStreamStatus(null);
    setError(null);
  };

  const send = async (event) => {
    event.preventDefault();
    const query = draft.trim();
    if (!query || controllerRef.current) return;
    setError(null);
    setStreamText('');
    setStreamCitations([]);
    setStreamStatus('Preparing private evidence…');
    let activeId = conversationId;
    const initialScope = activeConversation
      ? (activeConversation.scene_id || null)
      : (conversationSceneId || scopeSceneId || null);
    const controller = new AbortController();
    controllerRef.current = controller;
    try {
      if (!activeId) {
        const conversation = await api.conversations.create({
          project_id: projectId,
          scene_id: initialScope,
          title: query.slice(0, 160),
        }, { signal: controller.signal });
        activeId = conversation.id;
        onConversationChange(activeId);
        await queryClient.invalidateQueries({ queryKey: ['m5-conversations', userId, projectId] });
      }
      setDraft('');
      await api.conversations.stream(activeId, streamBody({
        query,
        // A conversation's stored scope wins after the first turn. This keeps
        // every persisted message in the same authorized scene/project scope.
        sceneId: activeConversation?.scene_id || null,
        selection: selection?.payload,
      }), {
        signal: controller.signal,
        onEvent: (streamEvent) => {
          if (streamEvent.type === 'status') setStreamStatus(streamEvent.data?.message || readable(streamEvent.data?.state));
          if (streamEvent.type === 'citations') setStreamCitations(Array.isArray(streamEvent.data) ? streamEvent.data : []);
          if (streamEvent.type === 'text') setStreamText((value) => value + String(streamEvent.data || ''));
          if (streamEvent.type === 'error') setError(new Error(streamEvent.data?.message || 'Grounded chat is temporarily unavailable.'));
        },
      });
      await queryClient.fetchQuery({
        queryKey: ['m5-conversation-messages', userId, activeId],
        queryFn: ({ signal }) => api.conversations.messages(activeId, { signal }),
      });
      await queryClient.invalidateQueries({ queryKey: ['m5-conversations', userId, projectId] });
      // The API persisted the completed answer before emitting `done`; the
      // query cache now owns the displayed history and avoids a duplicate
      // transient streaming card after a successful response.
      setStreamText('');
      setStreamCitations([]);
    } catch (nextError) {
      if (nextError?.name !== 'AbortError') setError(nextError);
    } finally {
      controllerRef.current = null;
      setStreamStatus(null);
    }
  };

  useEffect(() => {
    if (initialPrompt && initialPrompt.trim()) {
      setDraft(initialPrompt);
      onClearInitialPrompt?.();
    }
  }, [initialPrompt, onClearInitialPrompt]);

  const handleKeyDown = (event) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      if (event.nativeEvent.isComposing) return;
      event.preventDefault();
      if (draft.trim() && !controllerRef.current) {
        send(event);
      }
    }
  };

  return <section className="grid gap-5 xl:grid-cols-[17rem_minmax(0,1fr)]">
    <aside className="overflow-hidden rounded-xl border border-white/[0.08] bg-[#111114] xl:sticky xl:top-24 xl:max-h-[calc(100vh-8rem)] xl:overflow-y-auto">
      <div className="flex items-center justify-between border-b border-white/[0.07] px-4 py-3"><div><h2 className="text-sm font-semibold text-white">Conversations</h2><p className="mt-0.5 text-xs text-zinc-500">Private project history</p></div><button type="button" onClick={beginNewConversation} disabled={Boolean(controllerRef.current)} className="grid h-8 w-8 place-items-center rounded-lg border border-sky-400/25 bg-sky-400/10 text-sky-200 hover:bg-sky-400/20 disabled:opacity-40" aria-label="New conversation"><Plus size={15} /></button></div>
      {conversationsQuery.isLoading && <p className="p-4 text-xs text-zinc-500">Loading conversations…</p>}
      {conversationsQuery.isError && <p className="p-4 text-xs text-red-300">{conversationsQuery.error.message}</p>}
      {!conversationsQuery.isLoading && conversations.length === 0 && <div className="p-6 text-center"><MessageSquare className="mx-auto text-zinc-600" size={20} /><p className="mt-3 text-xs text-zinc-500">Start a question to create private history.</p></div>}
      <ul className="divide-y divide-white/[0.06]">{conversations.map((conversation) => <li key={conversation.id}><button type="button" onClick={() => { if (!controllerRef.current) onConversationChange(conversation.id); }} className={`w-full px-4 py-3 text-left transition ${conversation.id === conversationId ? 'bg-sky-400/[0.08] shadow-[inset_2px_0_0_#38bdf8]' : 'hover:bg-white/[0.03]'}`}><p className="line-clamp-2 text-xs font-medium text-zinc-200">{conversation.title}</p><p className="mt-1 text-[11px] text-zinc-600">{conversation.scene_id ? 'Scene scoped' : 'Project scoped'} · {formatDate(conversation.updated_at)}</p></button></li>)}</ul>
    </aside>

    <div className="min-w-0 rounded-xl border border-white/[0.08] bg-[#111114]">
      <div className="border-b border-white/[0.07] px-5 py-4"><p className="text-[11px] font-bold uppercase tracking-[0.16em] text-sky-300">{text.eyebrow}</p><h2 className="mt-1 text-lg font-semibold text-white">{text.title}</h2><p className="mt-1 text-xs leading-5 text-zinc-500">{text.description}</p></div>
      <div className="max-h-[32rem] min-h-[18rem] space-y-4 overflow-y-auto p-5">
        {messagesQuery.isLoading && <div className="flex items-center gap-2 text-sm text-zinc-500"><LoaderCircle size={15} className="animate-spin" /> Loading saved history…</div>}
        {messagesQuery.isError && <div className="rounded-lg border border-red-500/25 bg-red-500/[0.08] p-3 text-xs text-red-100">Could not load this conversation: {messagesQuery.error.message}</div>}
        {!conversationId && !streamText && <EmptyAsk title={text.emptyTitle} detail={text.emptyText} />}
        {(messagesQuery.data || []).map((message) => <article key={message.id} className={`max-w-3xl rounded-xl border p-4 ${message.role === 'user' ? 'ml-auto border-sky-400/20 bg-sky-400/[0.06]' : 'border-white/[0.08] bg-black/15'}`}><div className="flex items-center gap-2 text-xs font-semibold capitalize text-zinc-300"><Bot size={14} className={message.role === 'assistant' ? 'text-violet-300' : 'text-sky-300'} /> {message.role === 'assistant' ? 'Evidence-grounded response' : 'You'}</div><p className="mt-2 whitespace-pre-wrap text-sm leading-6 text-zinc-200">{hasMarkers(message.citations) ? <MarkedText text={message.content} citations={message.citations} /> : message.content}</p>{message.role === 'assistant' && <ScatteringMapFigure api={api} citations={message.citations} onOpenPreview={onOpenPreview} />}{message.role === 'assistant' && <OpticalMapFigure api={api} citations={message.citations} onOpenPreview={onOpenPreview} />}{message.role === 'assistant' && <CitationCards citations={message.citations} onOpenPatch={onOpenPatch} onOpenPreview={onOpenPreview} onOpenScene={onOpenScene} />}{message.status === 'failed' && <p className="mt-2 text-xs text-amber-200">Generation did not complete. The saved response may be partial.</p>}</article>)}
        {streamStatus && <p className="text-xs text-sky-300">{streamStatus}</p>}
        {(streamText || streamCitations.length > 0) && <article className="max-w-3xl rounded-xl border border-violet-400/20 bg-violet-400/[0.05] p-4"><div className="flex items-center gap-2 text-xs font-semibold text-violet-200"><Bot size={14} /> Generating grounded response</div>{streamText && <p className="mt-2 whitespace-pre-wrap text-sm leading-6 text-zinc-100">{hasMarkers(streamCitations) ? <MarkedText text={streamText} citations={streamCitations} /> : streamText}</p>}<ScatteringMapFigure api={api} citations={streamCitations} onOpenPreview={onOpenPreview} /><OpticalMapFigure api={api} citations={streamCitations} onOpenPreview={onOpenPreview} /><CitationCards citations={streamCitations} onOpenPatch={onOpenPatch} onOpenPreview={onOpenPreview} onOpenScene={onOpenScene} /></article>}
        {error && <div className="rounded-lg border border-red-500/25 bg-red-500/[0.08] p-3 text-xs text-red-100"><div className="flex gap-2"><AlertTriangle size={15} className="shrink-0" />{error.message}</div></div>}
      </div>
      <form onSubmit={send} className="border-t border-white/[0.07] p-4">
        <div className="grid gap-3 sm:grid-cols-[minmax(0,1fr)_auto]">
          <div className="flex flex-col gap-1.5">
            {selection && (
              <div className="flex flex-wrap items-center gap-2 text-[11px]">
                <span
                  title="Questions about this selection are answered from what the run's stored layers say there. Questions about the whole run still use the run's record."
                  className="inline-flex items-center gap-1.5 rounded-md border border-sky-400/30 bg-sky-400/10 px-2 py-1 font-semibold text-sky-100"
                >
                  {selection.kind === 'area' ? <Ruler size={12} /> : <Crosshair size={12} />} Selected: {selection.label}
                </span>
                {onClearSelection && (
                  <button type="button" onClick={onClearSelection} className="inline-flex items-center gap-1 rounded-md border border-white/[0.1] px-2 py-1 text-zinc-400 transition hover:bg-white/[0.05] hover:text-zinc-200">
                    <X size={11} /> Ask about the whole map
                  </button>
                )}
              </div>
            )}
            {suggestions.length > 0 && (
              <div className="flex flex-wrap gap-1.5" aria-label="Suggested questions">
                {suggestions.map((question) => (
                  <button key={question} type="button" onClick={() => { setDraft(question); textareaRef.current?.focus(); }} className="rounded-full border border-white/[0.1] px-2.5 py-1 text-[11px] text-zinc-400 transition hover:border-sky-400/40 hover:text-zinc-100">
                    {question}
                  </button>
                ))}
              </div>
            )}
            <textarea
              ref={textareaRef}
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              onKeyDown={handleKeyDown}
              maxLength={1000}
              rows={3}
              placeholder={text.placeholder}
              className="min-h-[5.5rem] w-full resize-y rounded-lg border border-white/[0.1] bg-black/20 px-3 py-2.5 text-sm text-white outline-none placeholder:text-zinc-600 focus:border-sky-400/55 focus:ring-2 focus:ring-sky-400/10"
            />
            <p className="text-[10px] text-zinc-500">
              Press <kbd className="rounded border border-white/10 bg-white/[0.04] px-1 py-0.5 font-mono text-[9px] text-zinc-400">Enter</kbd> to ask &middot; <kbd className="rounded border border-white/10 bg-white/[0.04] px-1 py-0.5 font-mono text-[9px] text-zinc-400">Shift + Enter</kbd> for a new line
            </p>
          </div>
          <button
            type="submit"
            disabled={!draft.trim() || Boolean(controllerRef.current)}
            className="inline-flex items-center justify-center gap-2 self-start sm:self-end rounded-lg bg-sky-500 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-sky-400 disabled:cursor-not-allowed disabled:opacity-45"
          >
            <Send size={15} /> Ask
          </button>
        </div>
        {conversationSceneId ? (
          <p className="mt-3 text-xs text-zinc-500">Every conversation here is about this run only, and is saved with it.</p>
        ) : (
          <div className="mt-3 flex flex-col gap-2 text-xs text-zinc-500 sm:flex-row sm:items-center sm:justify-between">
            <label className="flex items-center gap-2">Scope for a new conversation<select value={activeConversation?.scene_id || scopeSceneId} disabled={Boolean(activeConversation)} onChange={(event) => setScopeSceneId(event.target.value)} className="rounded-md border border-white/[0.1] bg-black/20 px-2 py-1 text-xs text-zinc-300 disabled:opacity-55"><option value="">Entire project</option>{readyScenes.map((scene) => <option key={scene.id} value={scene.id}>{scene.name}</option>)}</select></label>
            <span>{activeConversation ? (activeConversation.scene_id ? 'This conversation is locked to its selected scene.' : 'This conversation searches the full project.') : 'Choose a scene to create a scene-scoped conversation.'}</span>
          </div>
        )}
      </form>
    </div>
  </section>;
}

function EmptyAsk({ title, detail }) {
  return <div className="grid min-h-[14rem] place-items-center text-center"><div><span className="mx-auto grid h-10 w-10 place-items-center rounded-xl border border-white/[0.08] bg-white/[0.03] text-zinc-500"><FileImage size={18} /></span><p className="mt-3 text-sm font-semibold text-zinc-200">{title}</p><p className="mt-1 max-w-md text-xs leading-5 text-zinc-500">{detail}</p></div></div>;
}
