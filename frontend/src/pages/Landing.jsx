import React from 'react';
import { ArrowRight } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import Brand from '../components/Brand';
import { usePageTitle } from '../hooks/usePageTitle';

/* ─────────────────────────────────────────────
   KEYFRAME ANIMATIONS
   (Defined here so no external CSS file needed)
───────────────────────────────────────────── */
const KEYFRAMES = `
  @keyframes sweep {
    from { transform: rotate(0deg); }
    to   { transform: rotate(360deg); }
  }
  @keyframes riseIn {
    from { opacity: 0; transform: translateY(28px); }
    to   { opacity: 1; transform: translateY(0);    }
  }
  @keyframes blink {
    0%, 100% { opacity: 1; }
    50%       { opacity: 0.25; }
  }
`;

/* ─────────────────────────────────────────────
   DESIGN TOKENS  (match your reference site)
───────────────────────────────────────────── */
const T = {
  bg: '#000000',
  text: '#ffffff',
  textMuted: 'rgba(255,255,255,0.58)',
  textFaint: 'rgba(255,255,255,0.5)',
  textGhost: 'rgba(255,255,255,0.42)',
  accent: '#0088ff',               // sky-500 in tailwind.config.js
  accentSoft: '#88c9f7',               // rgb(136,201,247)
  accentBg: 'rgba(0,136,255,0.10)',
  accentBd: 'rgba(0,136,255,0.30)',
  border: 'rgba(255,255,255,0.07)',
  borderSub: 'rgba(255,255,255,0.05)',
};

/* ─────────────────────────────────────────────
   CONTENT DATA
───────────────────────────────────────────── */
const STATS = [
  { val: '2', label: 'Imagery types: SAR and optical' },
  { val: '768-d', label: 'SARCLIP embeddings for radar search' },
  { val: '10 m', label: 'Sentinel-2 land-cover maps' },
];

const FEATURES = [
  {
    eyebrow: 'Radar',
    title: 'All-weather SAR search',
    body: 'Sentinel-1 backscatter sees through cloud, rain, and darkness. Search indexed SAR patches in plain language; each result stays linked to its scene and patch evidence.',
  },
  {
    eyebrow: 'Optical',
    title: 'Land cover at 10 m',
    body: 'Draw an area in India, pick a clear Sentinel-2 date, and a model maps it into five classes, checked against ESA WorldCover 2021. Download the maps for QGIS or ArcGIS.',
  },
  {
    eyebrow: 'Evidence',
    title: 'Answers that show their source',
    body: 'Each project keeps its scenes, artifacts, and model details together. Chat answers are composed from that record, and say so when it cannot answer.',
  },
];

const USE_CASES = [
  {
    tag: 'Use case A',
    modality: 'Text → SAR',
    title: 'Weather-blinded search',
    prompt: '"Commercial cargo vessels traveling south"',
    body: 'A tropical cyclone blankets the strait. Search your indexed SAR scenes and inspect the returned scene and patch evidence before drawing a conclusion.',
  },
  {
    tag: 'Use case B',
    modality: 'Optical → land cover',
    title: 'Land-cover mapping',
    prompt: '"how much forest is there, and how far can I trust it?"',
    body: 'Map an area at 10 m, compare it with ESA WorldCover 2021, then ask how much of each class there is. Answers come from the run\'s own record, and the maps download for your own GIS work.',
  },
];

const PIPELINE = [
  { step: 'Ingest', desc: 'Upload a SAR scene or fetch one from Copernicus. Optical runs fetch the Sentinel-2 date you pick for the area you draw.' },
  { step: 'Process', desc: 'Build overviews, patch tiles, and evidence artifacts. Optical runs also produce the land-cover map and a confidence map.' },
  { step: 'Analyse', desc: 'SARCLIP embeds each SAR patch as a 768-dimensional vector. An OlmoEarth model fine-tuned for India classifies optical scenes.' },
  { step: 'Retrieve', desc: 'Search SAR patches by text, find similar areas on an optical map, and ask questions grounded in the project\'s record.' },
];

const SECTIONS = [
  { id: 'features', label: 'Features' },
  { id: 'use-cases', label: 'Use cases' },
  { id: 'pipeline', label: 'Pipeline' },
];

/* ─────────────────────────────────────────────
   SHARED STYLE HELPERS
───────────────────────────────────────────── */
// Every section uses this container, so their left and right edges line up.
const CONTAINER = 'mx-auto w-full max-w-[1180px] px-5 sm:px-10';

const headingFont = { fontFamily: "'Space Grotesk', sans-serif" };
const bodyFont = { fontFamily: "'Inter', -apple-system, BlinkMacSystemFont, sans-serif" };

const eyebrow = {
  fontSize: '11px',
  letterSpacing: '0.18em',
  textTransform: 'uppercase',
  color: T.accent,
  marginBottom: '14px',
};

const sectionHeading = {
  ...headingFont,
  fontSize: 'clamp(28px, 4vw, 40px)',
  fontWeight: 500,
  color: T.text,
  letterSpacing: '-0.022em',
  lineHeight: 1.15,
};

function SignInButton({ onClick }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="group inline-flex items-center gap-2 rounded-[10px] bg-sky-500 px-8 py-3.5 text-sm font-medium text-white transition duration-150 hover:bg-sky-400 active:scale-[0.97]"
    >
      Sign in
      <ArrowRight size={16} aria-hidden="true" className="transition-transform duration-150 group-hover:translate-x-0.5" />
    </button>
  );
}

function SectionLinks() {
  return SECTIONS.map(({ id, label }) => (
    <a
      key={id}
      href={`#${id}`}
      onClick={(event) => {
        event.preventDefault();
        document.getElementById(id)?.scrollIntoView({ behavior: 'smooth' });
      }}
      className="rounded-sm transition-colors duration-150 hover:text-white"
    >
      {label}
    </a>
  ));
}

/* ─────────────────────────────────────────────
   COMPONENT
───────────────────────────────────────────── */
export default function Landing() {
  const navigate = useNavigate();
  usePageTitle(null);

  const goLogin = () => navigate('/login');

  return (
    <>
      <style>{KEYFRAMES}</style>

      <div
        style={{ ...bodyFont, backgroundColor: T.bg, color: T.text, fontSize: '14px', lineHeight: '1.65', overflowX: 'hidden', minHeight: '100vh' }}
      >

        {/* ══════════════════════════════════════
            NAVBAR
        ══════════════════════════════════════ */}
        <nav
          aria-label="Main"
          className="fixed top-0 left-0 right-0 z-50"
          style={{
            borderBottom: `1px solid ${T.borderSub}`,
            backgroundColor: 'rgba(0,0,0,0.88)',
            backdropFilter: 'blur(18px)',
            WebkitBackdropFilter: 'blur(18px)',
          }}
        >
          <div className={`${CONTAINER} flex h-[60px] items-center justify-between`}>
            <Brand />

            {/* Nav links — hidden on mobile */}
            <div className="hidden md:flex items-center gap-8" style={{ fontSize: '13px', color: T.textMuted }}>
              <SectionLinks />
            </div>

            <button
              type="button"
              onClick={goLogin}
              className="rounded-lg bg-sky-500 px-5 py-2 text-[13px] font-medium text-white transition duration-150 hover:bg-sky-400 active:scale-[0.96]"
            >
              Sign in
            </button>
          </div>
        </nav>

        {/* ══════════════════════════════════════
            HERO
        ══════════════════════════════════════ */}
        <section
          className="relative flex flex-col items-center justify-center min-h-screen px-6 pt-20 pb-16 overflow-hidden"
        >
          {/* — Radar rings + sweep — */}
          <div className="absolute inset-0 flex items-center justify-center pointer-events-none select-none">
            {[160, 300, 440, 580, 720, 860].map((d, i) => (
              <div
                key={d}
                className="absolute rounded-full"
                style={{
                  width: d,
                  height: d,
                  border: `1px solid rgba(255,255,255,${Math.max(0.008, 0.055 - i * 0.009)})`,
                }}
              />
            ))}

            {/* Radar sweep — the signature element of this page */}
            <div
              className="absolute rounded-full"
              style={{
                width: 580,
                height: 580,
                background: 'conic-gradient(from 0deg at 50% 50%, transparent 0deg, transparent 280deg, rgba(0,136,255,0.16) 360deg)',
                animation: 'sweep 8s linear infinite',
              }}
            />

            {/* Crosshairs */}
            <div className="absolute w-[860px] h-px" style={{ backgroundColor: 'rgba(255,255,255,0.022)' }} />
            <div className="absolute h-[860px] w-px" style={{ backgroundColor: 'rgba(255,255,255,0.022)' }} />
          </div>

          {/* — Grid texture — */}
          <div
            className="absolute inset-0 pointer-events-none"
            style={{
              backgroundImage: 'linear-gradient(rgba(255,255,255,0.017) 1px, transparent 1px), linear-gradient(90deg, rgba(255,255,255,0.017) 1px, transparent 1px)',
              backgroundSize: '56px 56px',
              maskImage: 'radial-gradient(ellipse at center, black 45%, transparent 85%)',
              WebkitMaskImage: 'radial-gradient(ellipse at center, black 45%, transparent 85%)',
            }}
          />

          {/* — Hero content — */}
          <div
            className="relative z-10 text-center max-w-[800px] mx-auto"
            style={{ animation: 'riseIn 0.9s ease both' }}
          >
            {/* Status badge */}
            <div
              className="inline-flex items-center gap-2 px-4 py-1.5 rounded-full text-xs tracking-wide mb-9"
              style={{
                border: `1px solid ${T.accentBd}`,
                backgroundColor: T.accentBg,
                color: T.accentSoft,
              }}
            >
              <span
                className="block w-1.5 h-1.5 rounded-full"
                style={{ backgroundColor: T.accent, animation: 'blink 2.2s ease-in-out infinite' }}
              />
              <span><span className="hidden sm:inline">Satellite intelligence · </span>SAR and optical · Private beta</span>
            </div>

            {/* Scales with the screen so each sentence keeps to one line on phones. */}
            <h1
              className="font-medium text-white mb-6"
              style={{
                ...headingFont,
                fontSize: 'clamp(32px, 9.4vw, 72px)',
                lineHeight: 1.07,
                letterSpacing: '-0.026em',
              }}
            >
              Read every scene.
              <br />
              <span style={{ color: T.accent }}>Radar or optical.</span>
            </h1>

            {/* Sub-heading */}
            <p
              className="mx-auto mb-11 leading-[1.78]"
              style={{ fontSize: '16px', color: T.textMuted, maxWidth: '560px' }}
            >
              Raikou works with two kinds of satellite imagery. Search Sentinel-1 radar scenes
              in plain language, or map Sentinel-2 optical scenes into land cover at 10 m.
              Every result stays linked to its source scene and evidence.
            </p>

            {/* CTA buttons */}
            <div className="flex items-center justify-center gap-3 flex-wrap">
              <SignInButton onClick={goLogin} />
            </div>
          </div>
        </section>

        {/* ══════════════════════════════════════
            STAT STRIP
        ══════════════════════════════════════ */}
        <div style={{ borderTop: `1px solid ${T.borderSub}`, borderBottom: `1px solid ${T.borderSub}` }}>
          <div className={`${CONTAINER} grid gap-7 py-9 sm:grid-cols-3 sm:gap-0 sm:divide-x sm:divide-white/[0.07]`}>
            {STATS.map(s => (
              <div key={s.val} className="px-4 text-center">
                <div
                  className="font-medium text-white"
                  style={{ ...headingFont, fontSize: '30px', letterSpacing: '-0.015em' }}
                >
                  {s.val}
                </div>
                <div
                  className="mt-1 text-xs tracking-wide"
                  style={{ color: T.textFaint }}
                >
                  {s.label}
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* ══════════════════════════════════════
            FEATURES
        ══════════════════════════════════════ */}
        <section id="features" className={`${CONTAINER} scroll-mt-[60px] py-20 sm:py-24`}>
          <p style={eyebrow}>Capabilities</p>
          <h2 className="mb-10 sm:mb-12" style={sectionHeading}>
            One workspace for radar and optical imagery
          </h2>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
            {FEATURES.map(f => (
              <div
                key={f.title}
                className="rounded-xl border border-white/[0.08] bg-white/[0.02] p-6 transition-colors duration-200 hover:border-white/[0.16] sm:p-7"
              >
                <p
                  style={{ fontSize: '10px', letterSpacing: '0.15em', textTransform: 'uppercase', color: T.accent, marginBottom: '14px' }}
                >
                  {f.eyebrow}
                </p>
                <h3
                  className="font-medium text-white mb-3"
                  style={{ ...headingFont, fontSize: '17px', letterSpacing: '-0.012em' }}
                >
                  {f.title}
                </h3>
                <p style={{ fontSize: '14px', color: T.textMuted, lineHeight: '1.7' }}>{f.body}</p>
              </div>
            ))}
          </div>
        </section>

        {/* ══════════════════════════════════════
            USE CASES
        ══════════════════════════════════════ */}
        <section id="use-cases" className={`${CONTAINER} scroll-mt-[40px] pb-20 sm:pb-24`}>
          <p style={eyebrow}>Operator scenarios</p>
          <h2 className="mb-10 sm:mb-12" style={sectionHeading}>Built for real conditions</h2>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
            {USE_CASES.map(uc => (
              <div
                key={uc.tag}
                className="rounded-xl border border-white/[0.08] bg-white/[0.02] p-6 transition-colors duration-200 hover:border-white/[0.16] sm:p-8"
              >
                {/* Tag + modality badge */}
                <div className="flex items-center justify-between mb-5">
                  <span style={{ fontSize: '11px', letterSpacing: '0.12em', textTransform: 'uppercase', color: T.textGhost }}>
                    {uc.tag}
                  </span>
                  <span
                    className="text-xs px-3 py-0.5 rounded-full"
                    style={{
                      border: `1px solid ${T.accentBd}`,
                      backgroundColor: T.accentBg,
                      color: T.accentSoft,
                      letterSpacing: '0.04em',
                    }}
                  >
                    {uc.modality}
                  </span>
                </div>

                <h3
                  className="font-medium text-white mb-4"
                  style={{ ...headingFont, fontSize: '20px', letterSpacing: '-0.015em' }}
                >
                  {uc.title}
                </h3>

                {/* Query mock — monospace terminal feel */}
                <div
                  className="flex items-center gap-2 px-4 py-2.5 rounded-lg mb-5 font-mono"
                  style={{
                    border: `1px solid ${T.border}`,
                    backgroundColor: 'rgba(0,136,255,0.05)',
                    fontSize: '12px',
                  }}
                >
                  <span style={{ color: T.accent, flexShrink: 0 }}>›</span>
                  <span style={{ color: 'rgba(255,255,255,0.65)' }}>{uc.prompt}</span>
                </div>

                <p style={{ fontSize: '14px', color: T.textMuted, lineHeight: '1.7' }}>{uc.body}</p>
              </div>
            ))}
          </div>
        </section>

        {/* ══════════════════════════════════════
            PIPELINE
        ══════════════════════════════════════ */}
        <section
          id="pipeline"
          className="scroll-mt-[60px] py-20 sm:py-24"
          style={{ borderTop: `1px solid ${T.borderSub}` }}
        >
          <div className={CONTAINER}>
            <p style={eyebrow}>Ingestion pipeline</p>
            <h2 className="mb-10 sm:mb-12" style={sectionHeading}>
              From raw imagery to grounded answer
            </h2>

            {/* Grid — the 1px gaps show the backing colour, so cells share borders at any column count */}
            <div className="grid gap-px overflow-hidden rounded-xl border border-white/[0.09] bg-white/[0.09] sm:grid-cols-2 lg:grid-cols-4">
              {PIPELINE.map((p, i) => (
                <div
                  key={p.step}
                  className="relative p-6 sm:p-7"
                  style={{ backgroundColor: T.bg }}
                >
                  {/* Accent tick on top border */}
                  <div
                    className="absolute top-0 left-6 h-px w-10 sm:left-7"
                    style={{ backgroundColor: T.accent, opacity: 0.75 }}
                  />

                  <div
                    className="font-mono mb-3"
                    style={{ fontSize: '11px', color: T.textGhost, letterSpacing: '0.08em' }}
                  >
                    {String(i + 1).padStart(2, '0')}
                  </div>
                  <div
                    className="font-medium text-white mb-2.5"
                    style={{ ...headingFont, fontSize: '16px' }}
                  >
                    {p.step}
                  </div>
                  <p style={{ fontSize: '13px', color: T.textMuted, lineHeight: '1.7' }}>{p.desc}</p>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* ══════════════════════════════════════
            CTA STRIP
        ══════════════════════════════════════ */}
        <section className={`${CONTAINER} pb-20`}>
          <div
            className="rounded-2xl px-6 py-14 text-center sm:px-12 sm:py-16"
            style={{
              border: '1px solid rgba(0,136,255,0.18)',
              background: 'radial-gradient(ellipse at 50% 0%, rgba(0,136,255,0.12) 0%, rgba(0,0,0,0) 70%)',
            }}
          >
            <h2
              className="font-medium text-white mb-4"
              style={{ ...headingFont, fontSize: 'clamp(24px, 4vw, 36px)', letterSpacing: '-0.022em' }}
            >
              Ready to explore your imagery?
            </h2>
            <p
              className="mx-auto mb-8"
              style={{ fontSize: '15px', color: T.textMuted, maxWidth: '460px', lineHeight: 1.78 }}
            >
              Sign in to start a SAR or optical project.
            </p>
            <SignInButton onClick={goLogin} />
          </div>
        </section>

        {/* ══════════════════════════════════════
            FOOTER
        ══════════════════════════════════════ */}
        <footer style={{ borderTop: `1px solid ${T.borderSub}` }}>
          <div className={`${CONTAINER} flex flex-wrap items-center justify-between gap-4 py-7`}>
            <Brand small />

            <span style={{ fontSize: '12px', color: T.textFaint }}>
              Satellite intelligence · SAR and optical imagery
            </span>

            <div className="flex gap-6" style={{ fontSize: '12px', color: T.textFaint }}>
              <SectionLinks />
            </div>
          </div>
        </footer>

      </div>
    </>
  );
}
