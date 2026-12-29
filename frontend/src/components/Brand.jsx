/** The Raikou mark: the blue dot and wordmark used in every header, footer and loading screen. */
export default function Brand({ small = false }) {
  return (
    <span className="inline-flex select-none items-center gap-2.5">
      <span
        aria-hidden="true"
        className={`block rounded-full bg-sky-500 ${small ? 'h-1.5 w-1.5' : 'h-2 w-2 shadow-[0_0_10px_rgba(0,136,255,0.9)]'}`}
      />
      <span className={`font-display font-semibold uppercase text-white ${small ? 'text-[13px] tracking-[0.16em]' : 'text-sm tracking-[0.18em]'}`}>
        Raikou
      </span>
    </span>
  );
}
