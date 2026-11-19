// Pure helpers for chat about what the user selected on an optical map.
//
// The selection is a spot ("Inspect a spot") or a finished outline ("Measure an area"). The server
// reads what the run's stored layers say there and writes the answer in code; this file only
// builds the request, the label on the chip, the suggested questions and the evidence markers.

export const ASK_ID = 'optical-chat';

// Offered as chips. The server's routing table (backend/tests/data/optical_chat_golden.json) holds the
// same strings and checks that each is answered without the language model; keep the two in step.
export const SUGGESTIONS = {
  point: [
    'What is at this spot?',
    'How sure is the map here?',
    'Does WorldCover agree here?',
    'What are the NDVI, MNDWI and NDBI here?',
  ],
  area: [
    'What covers this area?',
    'How much of it agrees with WorldCover 2021?',
    'How reliable is the map here?',
    'What are the typical NDVI, MNDWI and NDBI here?',
  ],
  // The last three are answered with links to where each statement comes from: two from the reference notes,
  // and the credit lines and references for publishing a map from this run.
  run: [
    'How much of each class is there?',
    'How does the map compare with WorldCover 2021?',
    'How far can I trust this map?',
    'When was the image taken?',
    'What does NDVI mean?',
    'How accurate is WorldCover 2021?',
    'How do I cite this map?',
  ],
};

function degrees(value, positive, negative) {
  return `${Math.abs(value).toFixed(4)}° ${value >= 0 ? positive : negative}`;
}

export function spotLabel(point) {
  return `${degrees(point.lat, 'N', 'S')}, ${degrees(point.lng, 'E', 'W')}`;
}

// { kind, label, payload } for a clicked spot, or null before a click.
export function pointSelection(point) {
  if (!point || !Number.isFinite(point.lat) || !Number.isFinite(point.lng)) return null;
  return { kind: 'point', label: `Spot ${spotLabel(point)}`, payload: { kind: 'point', lon: point.lng, lat: point.lat } };
}

// { kind, label, payload } for a finished outline, or null while it is still being drawn.
export function areaSelection(corners, closed, areaSqkm) {
  if (!closed || !Array.isArray(corners) || corners.length < 3) return null;
  const size = Number.isFinite(areaSqkm) ? ` · ${areaSqkm >= 1 ? areaSqkm.toFixed(2) : areaSqkm.toFixed(3)} km²` : '';
  return {
    kind: 'area',
    label: `Outlined area · ${corners.length} corners${size}`,
    payload: { kind: 'area', polygon: corners.map((corner) => [corner.lng, corner.lat]) },
  };
}

// The body of POST /conversations/{id}/stream. `selection` is the payload of a selection above, or nothing.
export function streamBody({ query, sceneId, selection }) {
  const body = { query, scene_id: sceneId || null, limit: 6, filters: { ready_only: true } };
  if (selection) body.selection = selection;
  return body;
}

// An answer about a selection ends its sentences with markers such as [1] that number its citations.
// Splits text into plain parts and marker parts so the markers can be drawn as chips.
export function splitMarkers(text) {
  return String(text ?? '')
    .split(/(\[\d{1,2}\])/g)
    .filter((part) => part !== '')
    .map((part) => {
      const match = /^\[(\d{1,2})\]$/.exec(part);
      return match ? { marker: Number(match[1]) } : { text: part };
    });
}

// Only answers built from the stored layers, or from the reference notes, carry markers; the citations say which they are.
const NUMBERED_SOURCES = new Set(['raster_query', 'reference_doc']);

export function hasMarkers(citations) {
  return Array.isArray(citations) && citations.some((citation) => NUMBERED_SOURCES.has(citation?.source_type));
}

// A link out to a reference, or null. Only web addresses become links, whatever the record says.
export function externalUrl(value) {
  try {
    const url = new URL(String(value));
    return url.protocol === 'https:' || url.protocol === 'http:' ? url.href : null;
  } catch {
    return null;
  }
}
