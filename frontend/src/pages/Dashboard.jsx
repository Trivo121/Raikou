import { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Archive,
  ChevronDown,
  FolderPlus,
  LayoutGrid,
  LogOut,
  Plus,
  Radar,
  Search,
  Trees,
  Users,
  X,
} from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { useApi, useAuth } from '../auth/AuthProvider';
import { usePageTitle } from '../hooks/usePageTitle';
import { OPTICAL_DESCRIPTION, isOpticalProject, projectPath } from '../utils/projects';

/* ─── Helpers (unchanged) ──────────────────────────────────────────────────── */

function formatDate(value) {
  if (!value) return 'Recently created';
  const date = new Date(value);
  return Number.isNaN(date.valueOf())
    ? 'Recently created'
    : date.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
}

function projectName(project) {
  return project.name || project.title || 'Untitled project';
}

function plural(count, noun) {
  return `${count} ${noun}${count === 1 ? '' : 's'}`;
}

function timeOf(project) {
  return new Date(project.updated_at || project.created_at || 0).valueOf() || 0;
}

const SORTS = [
  { id: 'recent', label: 'Last updated', compare: (a, b) => timeOf(b) - timeOf(a) },
  { id: 'name', label: 'Name', compare: (a, b) => projectName(a).localeCompare(projectName(b), undefined, { numeric: true }) },
];

// What a new project is for. Chosen after naming it, with no default.
const IMAGERY_KINDS = [
  {
    id: 'sar',
    icon: Radar,
    iconClass: 'text-sky-400',
    title: 'SAR imagery',
    detail: 'Sentinel-1 radar scenes. Upload or fetch scenes, then ask what is in them.',
  },
  {
    id: 'optical',
    icon: Trees,
    iconClass: 'text-emerald-400/80',
    title: 'Optical imagery',
    detail: 'Sentinel-2 land cover. Draw an area in India and map it at 10 m in five classes.',
  },
];

/* ─── Project Card ─────────────────────────────────────────────────────────── */

const MOSAIC = [
  '#34d399', '#34d399', '#a3a380', '#a3a380', '#34d399', '#60a5fa',
  '#34d399', '#a3a380', '#a3a380', '#c08457', '#60a5fa', '#60a5fa',
  '#a3a380', '#a3a380', '#c08457', '#c08457', '#a3a380', '#60a5fa',
  '#a3a380', '#34d399', '#34d399', '#a3a380', '#a3a380', '#34d399',
];

// Which kind of imagery the project holds, as a picture: a radar scope or a class
// grid. It is the same for every project of a kind and shows none of its data.
function ImageryMotif({ optical }) {
  return (
    <svg viewBox="0 0 160 120" aria-hidden="true" className="h-full w-full opacity-60 transition-opacity duration-300 group-hover:opacity-100">
      {optical ? (
        <g opacity="0.5">
          {MOSAIC.map((fill, index) => (
            <rect key={index} x={47 + (index % 6) * 11} y={38 + Math.floor(index / 6) * 11} width="10" height="10" rx="1.5" fill={fill} fillOpacity="0.6" />
          ))}
        </g>
      ) : (
        <g fill="none" stroke="#38a5ff">
          {[10, 20, 30].map((r) => <circle key={r} cx="80" cy="60" r={r} strokeOpacity={0.5 - r / 100} />)}
          <path d="M80 60 L80 30 A30 30 0 0 1 106 45 Z" fill="#38a5ff" fillOpacity="0.14" stroke="none" />
          <path d="M80 60 L106 45" strokeOpacity="0.6" />
          <circle cx="80" cy="60" r="1.5" fill="#38a5ff" stroke="none" />
        </g>
      )}
    </svg>
  );
}

function ProjectCard({ project, onClick }) {
  const optical = isOpticalProject(project);
  return (
    <button type="button" onClick={onClick} className="group flex flex-col text-left w-full">
      {/* Thumbnail */}
      <div className="relative w-full aspect-[4/3] mb-3 rounded-xl overflow-hidden border border-white/[0.08] bg-[#111114] transition duration-200 group-hover:-translate-y-0.5 group-hover:border-white/[0.18] group-hover:bg-[#141418] group-hover:shadow-[0_10px_28px_rgba(0,0,0,0.4)]">
        {/* Dot-grid texture */}
        <div className="absolute inset-0 bg-[radial-gradient(circle,#ffffff_1px,transparent_1px)] [background-size:18px_18px] opacity-[0.03]" />
        {/* Hover tint */}
        <div className="absolute inset-0 bg-gradient-to-br from-sky-500/[0.06] via-transparent to-transparent opacity-0 group-hover:opacity-100 transition-opacity duration-300" />
        <div className="absolute inset-0"><ImageryMotif optical={optical} /></div>
        {/* Imagery type badge */}
        <div className="absolute top-2.5 left-2.5">
          <span className={`rounded-md border border-white/[0.08] bg-[#09090b]/80 px-1.5 py-0.5 text-[10px] font-semibold ${optical ? 'text-emerald-300' : 'text-sky-300'}`}>
            {optical ? 'Optical' : 'SAR'}
          </span>
        </div>
        {/* Scene count badge */}
        <div className="absolute top-2.5 right-2.5">
          <span className="rounded-md border border-white/[0.08] bg-[#09090b]/80 px-1.5 py-0.5 text-[10px] font-medium text-zinc-400">
            {plural(Number(project.scene_count || 0), optical ? 'run' : 'scene')}
          </span>
        </div>
      </div>
      {/* Meta */}
      <div className="px-0.5">
        <h2 title={projectName(project)} className="truncate font-sans text-[13px] font-medium leading-snug text-zinc-200 transition-colors duration-150 group-hover:text-white">
          {projectName(project)}
        </h2>
        <span className="mt-0.5 block text-[11px] text-zinc-500">
          {formatDate(project.updated_at || project.created_at)}
        </span>
      </div>
    </button>
  );
}

// Holds the grid's place while projects load, so the page does not jump when they arrive.
function ProjectSkeletons() {
  return (
    <div role="status" className={PROJECT_GRID}>
      <span className="sr-only">Loading projects</span>
      {[0, 1, 2, 3, 4].map((index) => (
        <div key={index} aria-hidden="true" className="animate-pulse">
          <div className="mb-3 aspect-[4/3] rounded-xl border border-white/[0.06] bg-[#111114]" />
          <div className="h-3 w-2/3 rounded bg-white/[0.07]" />
          <div className="mt-2 h-2.5 w-1/3 rounded bg-white/[0.05]" />
        </div>
      ))}
    </div>
  );
}

/* ─── Dashboard ────────────────────────────────────────────────────────────── */

const PROJECT_GRID = 'grid grid-cols-2 gap-x-4 gap-y-6 sm:gap-x-5 md:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5';

const NAV_ITEMS = [
  { id: 'All', icon: LayoutGrid, label: 'All projects' },
  { id: 'Archive', icon: Archive, label: 'Archive' },
];

export default function Dashboard() {
  /* ── Hooks (unchanged) ── */
  const api = useApi();
  const { user, signOut } = useAuth();
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [activeTab, setActiveTab] = useState('All');
  const [searchTerm, setSearchTerm] = useState('');
  const [sortId, setSortId] = useState(SORTS[0].id);
  const [isCreating, setIsCreating] = useState(false);
  const [newProjectName, setNewProjectName] = useState('');
  const [imageryKind, setImageryKind] = useState(null);
  const [copySuccess, setCopySuccess] = useState(false);

  usePageTitle('Projects');

  const projectsQuery = useQuery({
    queryKey: ['projects', user?.id],
    queryFn: () => api.projects.list(),
    enabled: Boolean(user?.id),
  });

  const createProject = useMutation({
    mutationFn: ({ name, kind }) => api.projects.create(kind === 'optical' ? { name, description: OPTICAL_DESCRIPTION } : { name }),
    onSuccess: (project, { kind }) => {
      queryClient.invalidateQueries({ queryKey: ['projects', user?.id] });
      setNewProjectName('');
      setImageryKind(null);
      setIsCreating(false);
      if (project?.id) navigate(kind === 'optical' ? `/optical?project=${project.id}` : `/projects/${project.id}`);
    },
  });

  const visibleProjects = useMemo(() => {
    if (activeTab === 'Archive') return [];
    const normalizedSearch = searchTerm.trim().toLocaleLowerCase();
    const { compare } = SORTS.find((sort) => sort.id === sortId);
    return (projectsQuery.data || [])
      .filter((p) => projectName(p).toLocaleLowerCase().includes(normalizedSearch))
      .sort(compare);
  }, [activeTab, projectsQuery.data, searchTerm, sortId]);

  const displayName = user?.user_metadata?.full_name || user?.email?.split('@')[0] || 'My Workspace';
  const initials = displayName.slice(0, 1).toUpperCase();

  /* ── Handlers (unchanged) ── */
  function submitProject(event) {
    event.preventDefault();
    const name = newProjectName.trim();
    if (!name || !imageryKind || createProject.isPending) return;
    createProject.mutate({ name, kind: imageryKind });
  }

  // Closing the form forgets the choice, so reopening it never starts pre-selected.
  function closeCreate() {
    setIsCreating(false);
    setImageryKind(null);
  }

  async function copyWorkspaceLink() {
    try {
      await navigator.clipboard.writeText(window.location.href);
      setCopySuccess(true);
      window.setTimeout(() => setCopySuccess(false), 2_000);
    } catch {
      setCopySuccess(false);
    }
  }

  /* ── Render ── */
  return (
    <div className="flex min-h-screen bg-[#09090b] font-['Inter'] text-[13px] text-zinc-400 selection:bg-sky-500/30">

      {/* ── Sidebar ─────────────────────────────────────────────────────────── */}
      <aside className="sticky top-0 hidden md:flex h-screen w-64 shrink-0 flex-col border-r border-white/[0.06] bg-[#0c0c0f]">

        {/* Workspace header */}
        <div className="px-4 pt-5 pb-3">
          <div className="flex w-full items-center gap-3 px-2.5 py-2">
            <div className="h-[22px] w-[22px] shrink-0 rounded-[5px] bg-sky-500 flex items-center justify-center text-[11px] font-bold text-white select-none">
              {initials}
            </div>
            <span className="flex-1 min-w-0 text-[13px] font-medium text-zinc-200 truncate text-left">
              {displayName.split(' ')[0]}&apos;s workspace
            </span>
          </div>
        </div>

        {/* Search */}
        <div className="px-4 pb-4">
          <label className="sr-only" htmlFor="sidebar-search">Search projects</label>
          <div className="relative">
            <Search size={13} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-zinc-500" />
            <input
              id="sidebar-search"
              type="search"
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              placeholder="Search projects"
              className="w-full rounded-lg border border-white/[0.08] bg-white/[0.04] py-[7px] pl-8 pr-3 text-[12px] text-zinc-200 outline-none transition placeholder:text-zinc-500 focus:border-sky-400/60 focus:ring-2 focus:ring-sky-400/10"
            />
          </div>
        </div>

        {/* Nav */}
        <nav aria-label="Project views" className="flex-1 px-3">
          <p className="mb-1.5 px-2.5 text-[11px] font-medium text-zinc-500">
            Projects
          </p>

          <div className="flex flex-col gap-0.5">
            {NAV_ITEMS.map(({ id, icon: Icon, label }) => (
              <button
                key={id}
                type="button"
                onClick={() => setActiveTab(id)}
                className={`w-full flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-left text-[12px] font-medium transition-all duration-150 ${activeTab === id
                    ? 'bg-white/[0.08] text-white'
                    : 'text-zinc-400 hover:bg-white/[0.04] hover:text-zinc-200'
                  }`}
              >
                <Icon size={14} className={activeTab === id ? 'text-sky-400' : 'text-zinc-500'} />
                {label}
              </button>
            ))}

            <div className="my-1.5 h-px bg-white/[0.05]" />

            <p className="mb-1 mt-2 px-2.5 text-[11px] font-medium text-zinc-500">
              Tools
            </p>
            <button
              type="button"
              onClick={() => navigate('/optical')}
              className="w-full flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-left text-[12px] font-medium text-zinc-400 hover:bg-white/[0.04] hover:text-zinc-200 transition-all duration-150"
            >
              <Trees size={14} className="text-emerald-400/80" />
              Optical land cover
            </button>

            <div className="my-1.5 h-px bg-white/[0.05]" />

            <button
              type="button"
              onClick={() => setIsCreating(true)}
              className="w-full flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-left text-[12px] font-medium text-zinc-400 hover:bg-white/[0.04] hover:text-zinc-200 transition-all duration-150"
            >
              <Plus size={14} className="text-zinc-500" />
              New project
            </button>
          </div>
        </nav>

        {/* Footer */}
        <div className="border-t border-white/[0.06] px-4 py-4 flex items-center justify-between gap-3">
          <div className="flex min-w-0 items-center gap-2 text-[11px] text-zinc-500">
            <Users size={13} className="shrink-0" />
            <span className="truncate">Private workspace</span>
          </div>
          <button
            type="button"
            onClick={copyWorkspaceLink}
            className={`shrink-0 rounded-md px-2.5 py-1 text-[11px] font-medium transition-all ${copySuccess
                ? 'bg-emerald-950/50 text-emerald-400'
                : 'border border-white/[0.07] bg-white/[0.05] text-zinc-400 hover:bg-white/[0.09] hover:text-zinc-200'
              }`}
          >
            {copySuccess ? '✓ Copied' : 'Copy link'}
          </button>
        </div>
      </aside>

      {/* ── Main ────────────────────────────────────────────────────────────── */}
      <main className="flex min-w-0 flex-1 flex-col">

        {/* Sticky page header */}
        <header className="sticky top-0 z-10 flex items-center justify-between gap-4 border-b border-white/[0.06] bg-[#09090b]/85 px-5 py-[14px] backdrop-blur-md sm:px-8">
          <h1 className="text-[15px] font-semibold tracking-tight text-white select-none">
            {activeTab === 'All' ? 'All projects' : activeTab}
            {activeTab === 'All' && projectsQuery.isSuccess && visibleProjects.length > 0 && (
              <span className="ml-2 font-sans text-[12px] font-normal tracking-normal text-zinc-500">{visibleProjects.length}</span>
            )}
          </h1>

          <div className="flex items-center gap-2">
            <div className="relative hidden sm:block">
              <select
                aria-label="Sort projects"
                value={sortId}
                onChange={(e) => setSortId(e.target.value)}
                className="cursor-pointer appearance-none rounded-lg border border-white/[0.08] bg-[#09090b] py-1.5 pl-3 pr-7 text-[12px] text-zinc-400 outline-none transition hover:border-white/[0.16] hover:text-zinc-200 focus-visible:border-sky-400/60"
              >
                {SORTS.map(({ id, label }) => <option key={id} value={id}>{label}</option>)}
              </select>
              <ChevronDown size={12} className="pointer-events-none absolute right-2.5 top-1/2 -translate-y-1/2 text-zinc-500" />
            </div>

            <button
              type="button"
              onClick={() => setIsCreating((v) => !v)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-sky-500 px-3 py-1.5 text-[12px] font-semibold text-white transition-all hover:bg-sky-400 active:scale-[0.97]"
            >
              <Plus size={14} />
              New project
            </button>

            <button
              type="button"
              onClick={() => signOut()}
              aria-label="Sign out"
              className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-[12px] font-medium text-zinc-400 transition hover:bg-white/[0.05] hover:text-zinc-200"
            >
              <LogOut size={14} />
              <span className="hidden sm:inline">Sign out</span>
            </button>
          </div>
        </header>

        {/* Page body */}
        <div className="flex-1 p-5 sm:p-8">

          {/* The sidebar is hidden on phones, so its search and tool link move here. */}
          <div className="mb-6 flex gap-2 md:hidden">
            <div className="relative min-w-0 flex-1">
              <Search size={14} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-zinc-500" />
              <input
                type="search"
                aria-label="Search projects"
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                placeholder="Search projects"
                className="h-10 w-full rounded-lg border border-white/[0.08] bg-white/[0.04] pl-9 pr-3 text-[13px] text-zinc-200 outline-none transition placeholder:text-zinc-500 focus:border-sky-400/60 focus:ring-2 focus:ring-sky-400/10"
              />
            </div>
            <button
              type="button"
              onClick={() => navigate('/optical')}
              className="inline-flex h-10 shrink-0 items-center gap-1.5 rounded-lg border border-white/[0.08] px-3 text-[12px] font-medium text-zinc-300 transition hover:bg-white/[0.05]"
            >
              <Trees size={14} className="text-emerald-400/80" /> Land cover
            </button>
          </div>

          {/* Create-project inline form */}
          {isCreating && (
            <div className="mb-8 rounded-xl border border-white/[0.09] bg-[#111114] p-5">
              <div className="mb-4 flex items-start justify-between gap-4">
                <div>
                  <h2 className="text-[13px] font-semibold text-white">Create new project</h2>
                  <p className="mt-0.5 text-[12px] text-zinc-500">Name your project, then choose the kind of imagery it will use.</p>
                </div>
                <button
                  type="button"
                  onClick={closeCreate}
                  aria-label="Close"
                  className="shrink-0 rounded-lg p-1 text-zinc-500 transition-all hover:bg-white/[0.05] hover:text-zinc-300"
                >
                  <X size={15} />
                </button>
              </div>

              <form onSubmit={submitProject} className="flex flex-col gap-5">
                <div className="min-w-0">
                  <label htmlFor="project-name" className="sr-only">Project name</label>
                  <input
                    autoFocus
                    id="project-name"
                    value={newProjectName}
                    onChange={(e) => setNewProjectName(e.target.value)}
                    placeholder="e.g. Rotterdam port review"
                    maxLength={120}
                    className="w-full rounded-lg border border-white/[0.1] bg-[#09090b] px-3 py-2.5 text-[13px] text-white outline-none placeholder:text-zinc-500 focus:border-sky-400/60 focus:ring-2 focus:ring-sky-400/10 transition-all"
                  />
                </div>

                <fieldset>
                  <legend className="mb-2 text-[11px] font-semibold text-zinc-400">What kind of imagery will this project use?</legend>
                  <div role="radiogroup" aria-label="Imagery type" className="grid gap-3 sm:grid-cols-2">
                    {IMAGERY_KINDS.map(({ id, icon: Icon, iconClass, title, detail }) => {
                      const selected = imageryKind === id;
                      return (
                        <button
                          key={id}
                          type="button"
                          role="radio"
                          aria-checked={selected}
                          onClick={() => setImageryKind(id)}
                          className={`flex items-start gap-3 rounded-lg border px-3.5 py-3 text-left transition-all ${selected
                              ? 'border-sky-400/60 bg-sky-500/[0.08]'
                              : 'border-white/[0.08] bg-black/10 hover:border-white/[0.18]'
                            }`}
                        >
                          <Icon size={18} className={`mt-0.5 shrink-0 ${iconClass}`} />
                          <span className="min-w-0 flex-1">
                            <span className="block text-[13px] font-semibold text-zinc-100">{title}</span>
                            <span className="mt-0.5 block text-[11px] leading-4 text-zinc-500">{detail}</span>
                          </span>
                          <span
                            aria-hidden="true"
                            className={`mt-0.5 grid h-4 w-4 shrink-0 place-items-center rounded-full border ${selected ? 'border-sky-400' : 'border-zinc-600'}`}
                          >
                            {selected && <span className="h-2 w-2 rounded-full bg-sky-400" />}
                          </span>
                        </button>
                      );
                    })}
                  </div>
                </fieldset>

                {createProject.error && (
                  <p className="flex items-center gap-1.5 text-[12px] text-red-400">
                    <span className="h-1 w-1 shrink-0 rounded-full bg-red-400" />
                    {createProject.error.message}
                  </p>
                )}

                <div className="flex flex-wrap items-center justify-end gap-2">
                  {!imageryKind && <p className="mr-auto text-[11px] text-zinc-500">Choose SAR or optical imagery to continue.</p>}
                  <button
                    type="button"
                    onClick={closeCreate}
                    className="rounded-lg px-3 py-2.5 text-[12px] text-zinc-500 transition-all hover:bg-white/[0.05] hover:text-zinc-300"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={!newProjectName.trim() || !imageryKind || createProject.isPending}
                    className="rounded-lg bg-sky-500 px-4 py-2.5 text-[12px] font-semibold text-white transition-all hover:bg-sky-400 disabled:cursor-not-allowed disabled:opacity-40"
                  >
                    {createProject.isPending ? 'Creating…' : 'Create project'}
                  </button>
                </div>
              </form>
            </div>
          )}

          {/* Content */}
          {activeTab === 'Archive' ? (
            <ArchivePlaceholder />
          ) : (
            <section aria-label="Projects">
              {projectsQuery.isPending && (
                <ProjectSkeletons />
              )}
              {projectsQuery.isError && (
                <ProjectMessage
                  title="Could not load projects"
                  detail={projectsQuery.error.message}
                  action={() => projectsQuery.refetch()}
                />
              )}
              {projectsQuery.isSuccess && visibleProjects.length === 0 && (
                <EmptyProjects hasSearch={Boolean(searchTerm.trim())} onCreate={() => setIsCreating(true)} />
              )}
              {projectsQuery.isSuccess && visibleProjects.length > 0 && (
                <div className={PROJECT_GRID}>
                  {visibleProjects.map((project) => (
                    <ProjectCard
                      key={project.id}
                      project={project}
                      onClick={() => navigate(projectPath(project))}
                    />
                  ))}
                </div>
              )}
            </section>
          )}
        </div>
      </main>
    </div>
  );
}

/* ─── Supporting components ────────────────────────────────────────────────── */

function PlaceholderShell({ icon: Icon, children }) {
  return (
    <div className="flex min-h-[220px] flex-col items-center justify-center gap-4 rounded-xl border border-white/[0.07] bg-[#0f0f12] px-6 text-center">
      <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-white/[0.08] bg-white/[0.03]">
        <Icon size={18} className="text-zinc-500" />
      </div>
      {children}
    </div>
  );
}

function ProjectMessage({ title, detail, action }) {
  return (
    <PlaceholderShell icon={Radar}>
      <div>
        <h2 className="text-[14px] font-semibold text-zinc-200">{title}</h2>
        <p className="mt-1 max-w-sm text-[12px] text-zinc-500">{detail}</p>
      </div>
      {action && (
        <button
          type="button"
          onClick={action}
          className="rounded-lg border border-white/[0.1] bg-white/[0.04] px-3 py-1.5 text-[12px] font-medium text-zinc-300 transition-all hover:bg-white/[0.08] hover:text-white"
        >
          Try again
        </button>
      )}
    </PlaceholderShell>
  );
}

function EmptyProjects({ hasSearch, onCreate }) {
  return (
    <div className="flex min-h-[220px] flex-col items-center justify-center gap-4 rounded-xl border border-dashed border-white/[0.08] bg-[#0f0f12] px-6 text-center">
      <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-white/[0.08] bg-white/[0.03]">
        <FolderPlus size={18} className="text-zinc-500" />
      </div>
      <div>
        <h2 className="text-[14px] font-semibold text-zinc-200">
          {hasSearch ? 'No matching projects' : 'No projects yet'}
        </h2>
        <p className="mt-1 text-[12px] text-zinc-500">
          {hasSearch
            ? 'Try a different search term.'
            : 'Create a project to start working with SAR or optical imagery.'}
        </p>
      </div>
      {!hasSearch && (
        <button
          type="button"
          onClick={onCreate}
          className="rounded-lg border border-sky-400/25 bg-sky-400/10 px-3 py-1.5 text-[12px] font-medium text-sky-200 transition-all hover:bg-sky-400/20"
        >
          Create your first project
        </button>
      )}
    </div>
  );
}

function ArchivePlaceholder() {
  return (
    <div className="flex min-h-[220px] flex-col items-center justify-center gap-4 rounded-xl border border-dashed border-white/[0.08] bg-[#0f0f12] px-6 text-center">
      <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-white/[0.08] bg-white/[0.03]">
        <Archive size={18} className="text-zinc-500" />
      </div>
      <div>
        <h2 className="text-[14px] font-semibold text-zinc-200">Archive coming soon</h2>
        <p className="mt-1 text-[12px] text-zinc-500">Archived project management isn&apos;t part of the first release.</p>
      </div>
    </div>
  );
}