// Pure helpers for the "Cite this map" card: what is copied, and how.
//
// The server writes every line (backend/app/services/optical/citation.py), each from a source's own wording;
// this file only joins them for the clipboard or a download, and sets the italics that APA asks for.

const ESCAPES = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' };

export function escapeHtml(text) {
  return String(text ?? '').replace(/[&<>"]/g, (ch) => ESCAPES[ch]);
}

// One APA reference as HTML: the runs the server marked italic are set in <em>.
export function partsToHtml(parts) {
  return (Array.isArray(parts) ? parts : [])
    .map((part) => (part.italic ? `<em>${escapeHtml(part.text)}</em>` : escapeHtml(part.text)))
    .join('');
}

export function referencesText(citation) {
  return (citation?.references || []).map((ref) => ref.apa).join('\n\n');
}

export function referencesHtml(citation) {
  return (citation?.references || []).map((ref) => `<p>${partsToHtml(ref.apa_parts)}</p>`).join('');
}

export function bibtexText(citation) {
  const entries = (citation?.references || []).map((ref) => ref.bibtex);
  return entries.length ? `${entries.join('\n\n')}\n` : '';
}

// The credit lines the person asked for, one to a line.
export function creditText(citation, ids) {
  const wanted = ids ? new Set(ids) : null;
  return (citation?.credit_lines || []).filter((line) => !wanted || wanted.has(line.id)).map((line) => line.text).join('\n');
}

// { id, title, url } for each source that has a web address, in the order asked for; the rest are left out.
export function sourceLinks(citation, ids) {
  const byId = new Map((citation?.sources || []).map((source) => [source.id, source]));
  return (ids || [])
    .map((id) => byId.get(id))
    .filter(Boolean)
    .map((source) => ({ id: source.id, title: source.title, url: source.url }))
    .filter((link) => typeof link.url === 'string' && /^https?:\/\//i.test(link.url));
}

// Copies the text and, where the browser allows it, the same words as HTML, so Word and Docs keep the italics.
// Resolves to whether anything was copied.
export async function copyToClipboard(text, html) {
  try {
    if (html && typeof ClipboardItem !== 'undefined' && navigator.clipboard?.write) {
      await navigator.clipboard.write([new ClipboardItem({
        'text/plain': new Blob([text], { type: 'text/plain' }),
        'text/html': new Blob([html], { type: 'text/html' }),
      })]);
      return true;
    }
  } catch {
    // Some browsers refuse rich copies; the plain copy below still works.
  }
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    // Not allowed here (an insecure page, or no permission): try the old way.
  }
  try {
    const area = document.createElement('textarea');
    area.value = text;
    area.setAttribute('readonly', '');
    area.style.position = 'fixed';
    area.style.opacity = '0';
    document.body.appendChild(area);
    area.select();
    const copied = document.execCommand('copy');
    area.remove();
    return copied;
  } catch {
    return false;
  }
}

export function downloadText(filename, text, type = 'text/plain;charset=utf-8') {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
