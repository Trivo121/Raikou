import { useEffect, useRef } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { CheckCircle2, CircleAlert, Clock3, LoaderCircle, RefreshCw, XCircle } from 'lucide-react';
import { useApi } from '../auth/AuthProvider';

const TERMINAL_STATUSES = new Set(['complete', 'completed', 'succeeded', 'ready', 'failed', 'cancelled', 'canceled']);

export function isTerminalJobStatus(status) {
  return TERMINAL_STATUSES.has(String(status || '').toLowerCase());
}

// What the card says for each state: a heading, and what it means for the person reading it.
function copyForStatus(status) {
  const normalized = String(status || 'queued').toLowerCase();
  if (['complete', 'completed', 'succeeded', 'ready'].includes(normalized)) return ['Processing complete', 'This scene is ready to search and ask about.'];
  if (normalized === 'failed') return ['Processing failed', 'The reason is below. You can try again once it is fixed.'];
  if (normalized === 'cancelled' || normalized === 'canceled') return ['Processing stopped', 'Try again whenever you are ready.'];
  if (normalized === 'queued') return ['Waiting to start', 'Runs on the server, so you can leave this page and come back.'];
  return ['Processing', 'Runs on the server, so you can leave this page and come back.'];
}

function iconForStatus(status) {
  const normalized = String(status || '').toLowerCase();
  if (normalized === 'complete' || normalized === 'completed' || normalized === 'succeeded' || normalized === 'ready') return <CheckCircle2 size={18} className="text-emerald-400" />;
  if (normalized === 'failed') return <CircleAlert size={18} className="text-red-400" />;
  if (normalized === 'cancelled' || normalized === 'canceled') return <XCircle size={18} className="text-zinc-400" />;
  if (normalized === 'queued') return <Clock3 size={18} className="text-amber-300" />;
  return <LoaderCircle size={18} className="animate-spin text-sky-400" />;
}

function toneForStatus(status) {
  const normalized = String(status || '').toLowerCase();
  if (normalized === 'complete' || normalized === 'completed' || normalized === 'succeeded' || normalized === 'ready') return 'border-emerald-500/20 bg-emerald-500/[0.05]';
  if (normalized === 'failed') return 'border-red-500/25 bg-red-500/[0.06]';
  if (normalized === 'cancelled' || normalized === 'canceled') return 'border-white/[0.08] bg-[#111114]';
  return 'border-sky-400/25 bg-sky-400/[0.05]';
}

function jobProgress(job) {
  const value = Number(job?.progress ?? job?.progress_percent);
  return Number.isFinite(value) ? Math.max(0, Math.min(100, value)) : null;
}

/** Poll one owner-scoped durable job with increasing intervals until completion. */
export default function JobStatusCard({ jobId, initialJob, userId, onTerminal }) {
  const api = useApi();
  const queryClient = useQueryClient();
  const terminalNotified = useRef(null);

  useEffect(() => {
    if (jobId && initialJob) {
      queryClient.setQueryData(['jobs', userId, jobId], initialJob);
    }
  }, [initialJob, jobId, queryClient, userId]);

  const jobQuery = useQuery({
    queryKey: ['jobs', userId, jobId],
    queryFn: ({ signal }) => api.jobs.get(jobId, { signal }),
    enabled: Boolean(userId && jobId),
    staleTime: 0,
    refetchInterval: (query) => {
      const currentJob = query.state.data;
      if (isTerminalJobStatus(currentJob?.status)) return false;
      // Start responsive for a newly queued job, then back off to 12 seconds.
      const updates = Math.max(0, (query.state.dataUpdateCount || 0) - 1);
      const failures = query.state.fetchFailureCount || 0;
      return Math.min(12_000, 1_500 * (2 ** Math.min(3, Math.max(updates, failures))));
    },
    refetchIntervalInBackground: false,
  });

  const job = jobQuery.data || initialJob;
  const status = job?.status || 'queued';
  const terminal = isTerminalJobStatus(status);

  useEffect(() => {
    if (terminal && job?.id && terminalNotified.current !== job.id) {
      terminalNotified.current = job.id;
      onTerminal?.(job);
    }
  }, [job, onTerminal, terminal]);

  if (!jobId) return null;

  const [title, detail] = copyForStatus(status);
  // A full bar under "Processing complete" says nothing the heading has not.
  const progress = terminal ? null : jobProgress(job);
  const failureMessage = job?.error_detail || job?.error_message || job?.error || job?.detail;

  return (
    <section className={`mt-4 rounded-xl border p-4 ${toneForStatus(status)}`} aria-live="polite">
      <div className="flex items-start gap-3">
        <span className="mt-0.5 shrink-0">{iconForStatus(status)}</span>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="text-sm font-semibold text-white">{title}</h3>
              <p className="mt-1 text-xs text-zinc-400">{detail}</p>
            </div>
            {!terminal && job?.stage && <span className="inline-block rounded-full border border-sky-400/25 bg-sky-400/10 px-2.5 py-1 text-[11px] font-medium text-sky-200 first-letter:uppercase">{String(job.stage).replace(/_/g, ' ')}</span>}
          </div>

          {progress !== null && (
            <div className="mt-3">
              <div className="mb-1 flex justify-between text-[11px] text-zinc-500"><span>Progress</span><span>{Math.round(progress)}%</span></div>
              <div className="h-1.5 overflow-hidden rounded-full bg-white/[0.08]">
                <div className="h-full rounded-full bg-sky-500 transition-[width] duration-300" style={{ width: `${progress}%` }} />
              </div>
            </div>
          )}

          {failureMessage && <p className="mt-3 text-xs leading-5 text-red-300">{failureMessage}</p>}
          {jobQuery.isError && (
            <div className="mt-3 flex flex-wrap items-center gap-3 text-xs text-amber-200">
              <span>Could not refresh the progress: {jobQuery.error.message}</span>
              <button type="button" onClick={() => jobQuery.refetch()} className="inline-flex items-center gap-1 font-medium text-sky-300 hover:text-white"><RefreshCw size={12} /> Retry now</button>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
