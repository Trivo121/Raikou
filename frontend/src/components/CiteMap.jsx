import { useEffect, useRef, useState } from 'react';
import { Check, Copy, Download, ExternalLink } from 'lucide-react';
import { externalUrl } from './opticalChat';
import {
  bibtexText,
  copyToClipboard,
  downloadText,
  referencesHtml,
  referencesText,
  sourceLinks,
} from './citationText';

const BUTTON = 'inline-flex items-center gap-1.5 rounded-md border border-white/[0.1] px-2 py-1 text-[11px] font-semibold text-zinc-300 transition hover:bg-white/[0.05]';
const LINK = 'text-sky-300 hover:text-sky-200';
const LINK_ICON = 'ml-1 inline align-[-1px]';
const HEADING = 'text-[10px] font-semibold uppercase tracking-wider text-zinc-500';

// Copies what it is given; says so for two seconds, and says how to do it by hand if the browser refuses.
function CopyButton({ label, text, html }) {
  const [state, setState] = useState('idle');
  const timer = useRef(null);
  useEffect(() => () => clearTimeout(timer.current), []);
  const copy = async () => {
    const copied = await copyToClipboard(text, html);
    setState(copied ? 'copied' : 'failed');
    clearTimeout(timer.current);
    timer.current = setTimeout(() => setState('idle'), 2000);
  };
  return (
    <button type="button" onClick={copy} className={BUTTON}>
      {state === 'copied' ? <Check size={12} aria-hidden="true" /> : <Copy size={12} aria-hidden="true" />}
      {state === 'copied' ? 'Copied' : state === 'failed' ? 'Select the text and press Ctrl+C' : label}
    </button>
  );
}

function SourceLinks({ citation, ids }) {
  const links = sourceLinks(citation, ids).map((link) => ({ ...link, url: externalUrl(link.url) })).filter((link) => link.url);
  if (!links.length) return null;
  return (
    <p className="mt-1 text-[10px] text-zinc-500">
      Source:{' '}
      {links.map((link, index) => (
        <span key={link.id}>
          {index > 0 ? ' · ' : ''}
          <a href={link.url} target="_blank" rel="noopener noreferrer" className={LINK}>{link.title}<ExternalLink size={10} aria-hidden="true" className={LINK_ICON} /></a>
        </span>
      ))}
    </p>
  );
}

/**
 * What to credit and cite when a map from this run is published: the credit lines (each a source's own wording),
 * a methods sentence written from the run's record, the references in APA 7 and BibTeX, and what the licences ask.
 * Everything is composed on the server (citation.py); this card only shows it and copies it.
 */
export default function CiteMap({ citation, fileStem = 'raikou_run' }) {
  if (!citation) return null;
  const lines = citation.credit_lines || [];
  const references = citation.references || [];
  return (
    <details className="group rounded-lg border border-white/[0.08] bg-black/15 px-3 py-2.5">
      <summary className="cursor-pointer list-none text-xs font-semibold text-zinc-300">
        Cite this map <span className="font-normal text-zinc-600">· credit lines, a methods sentence and references</span>
      </summary>
      <div className="mt-3 space-y-5 text-[11px] leading-5 text-zinc-400">
        <section aria-label="Credit lines" className="space-y-2.5">
          <h4 className={HEADING}>Credit lines for a figure or map</h4>
          {lines.map((line) => (
            <div key={line.id}>
              <p className="text-zinc-500">{line.when}</p>
              <div className="mt-1 flex flex-wrap items-start gap-2">
                <p className="min-w-0 flex-1 break-words rounded-md border border-white/[0.08] bg-black/20 px-2.5 py-1.5 font-mono text-zinc-200">{line.text}</p>
                <CopyButton label="Copy" text={line.text} />
              </div>
              <SourceLinks citation={citation} ids={line.source_ids} />
            </div>
          ))}
        </section>

        <section aria-label="Methods sentence" className="space-y-1.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h4 className={HEADING}>For your methods section</h4>
            <CopyButton label="Copy" text={citation.methods} />
          </div>
          <p className="text-zinc-300">{citation.methods}</p>
          <p className="text-[10px] text-zinc-600">Written from this run's record. Adapt it, and keep the reference list below that goes with it.</p>
        </section>

        <section aria-label="References" className="space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h4 className={HEADING}>References (APA 7)</h4>
            <div className="flex flex-wrap gap-2">
              <CopyButton label="Copy APA" text={referencesText(citation)} html={referencesHtml(citation)} />
              <CopyButton label="Copy BibTeX" text={bibtexText(citation)} />
              <button type="button" onClick={() => downloadText(`${fileStem}_references.bib`, bibtexText(citation))} className={BUTTON}>
                <Download size={12} aria-hidden="true" /> .bib file
              </button>
            </div>
          </div>
          <ul className="space-y-2.5">
            {references.map((ref) => {
              const href = externalUrl(ref.url);
              return (
                <li key={ref.id} className="rounded-md border border-white/[0.06] bg-black/10 px-2.5 py-2">
                  <p className="break-words text-zinc-300">
                    {(ref.apa_parts || []).map((part, index) => (part.italic ? <em key={index}>{part.text}</em> : <span key={index}>{part.text}</span>))}
                  </p>
                  <p className="mt-1 flex flex-wrap items-center gap-x-3 text-[10px] text-zinc-500">
                    <span>{ref.label}</span>
                    {href && <a href={href} target="_blank" rel="noopener noreferrer" className={LINK}>Open<ExternalLink size={10} aria-hidden="true" className={LINK_ICON} /></a>}
                  </p>
                </li>
              );
            })}
          </ul>
        </section>

        <section aria-label="What the licences ask" className="space-y-2">
          <h4 className={HEADING}>What the licences ask</h4>
          <ul className="space-y-2">
            {(citation.conditions || []).map((item) => (
              <li key={item.id}>
                <p><span className="font-semibold text-zinc-200">{item.label}.</span> {item.text}</p>
                <SourceLinks citation={citation} ids={item.source_ids} />
              </li>
            ))}
          </ul>
        </section>

        {(citation.notes || []).length > 0 && (
          <ul className="list-disc space-y-1 pl-4 text-[10px] text-zinc-500">
            {citation.notes.map((note) => <li key={note}>{note}</li>)}
          </ul>
        )}
      </div>
    </details>
  );
}
