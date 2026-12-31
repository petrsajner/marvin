import { translate } from "../i18n";
import React, { useEffect, useState, useRef, useCallback, memo } from "react";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  Bot,
  Plus,
  Search,
  FolderOpen,
  MessageSquare,
  Settings2,
  PanelLeft,
  PanelRight,
  Ellipsis,
  Paperclip,
  ArrowUp,
  Square,
  Play,
  RotateCw,
  X,
  Copy,
  FileText,
  Download,
  History,
  GitCompare,
  Lightbulb,
  Brain,
  HardDrive,
  ChevronDown,
  ChevronRight,
  Check,
  CheckCheck,
  LoaderCircle,
  Pin,
  Trash2,
  ExternalLink,
  GitBranch,
  BookOpen,
  Puzzle,
  BookmarkCheck,
  Monitor,
  ListChecks,
  Wrench,
  AlertCircle,
  Globe,
  Archive,
  Upload,
  Save,
  Sparkles,
  Mic,
  Image,
} from "lucide-react";
import {
  api,
  imageFile,
  visibleMessage,
  FileItem,
  Message,
  Chat,
  Job,
} from "../api";

import { DecisionEditor } from "./Decisions";
import { ModelStatus } from "./ModelStatus";
import { OperationProgress } from "./OperationProgress";

const CAPABILITY_CATEGORIES: Record<string, string> = {
  documents: "Documents",
  finding: "Finding and memory",
  web: "Internet",
  images: "Pictures and screen",
  project: "Working on a project",
  long_work: "Longer work",
  skills: "Skills",
};

// Autonomy as consequences, not engine vocabulary: the values stay stable,
// the words describe what the owner is allowing.
const AUTONOMY_LABELS: Record<string, string> = {
  supervised: "Ask me first",
  semi: "Small changes alone",
  auto: "Work on its own",
};

function modeLabel(app: any, id: string, tr: (value: string) => string): string {
  const found = (app?.modes || []).find((m: any) => m.id === id);
  return found ? tr(found.label) : id;
}

// Shared with the command palette, so one list names the settings sections.
// What a search hit is, in words rather than a field name.
function kindLabel(kind: string) {
  return kind === "chat"
    ? "Conversation"
    : kind === "file"
      ? "Project file"
      : kind === "memory"
        ? "Memory"
        : "Project decision";
}


export const SETTINGS_SECTIONS: [string, string][] = [
  ["model", "Model and device"],
  ["behavior", "Behavior"],
  ["memory", "Memory and skills"],
  ["data", "Data and backups"],
  ["appearance", "Appearance and language"],
  ["help", "Help and manuals"],
];


export function DialogView(props: any) {
  const {
    dialog,
    close,
    setDialog,
    app,
    chat,
    detail,
    sid,
    tr,
    cs,
    act,
    settings,
    error,
    setToast,
    refresh,
    setSid,
    pick,
    runtime,
    runtimeCommand,
    setText,
    openPanel,
    actions,
  } = props;
  const [palette, setPalette] = useState("");
  const [paletteHits, setPaletteHits] = useState<any[]>([]);
  const [voiceDevices, setVoiceDevices] = useState<any[] | null>(null);
  const [voiceStatus, setVoiceStatus] = useState<any>(null);
  // The followed status while a download runs, the general one otherwise.
  const voice = voiceStatus || app?.voice || {};
  const [openart, setOpenart] = useState<any>(null);
  const [vividia, setVividia] = useState<any>(null);
  const [brainOverview, setBrainOverview] = useState<any>(null);
  const [content, setContent] = useState(""),
    [name, setName] = useState(""),
    [gitRemote, setGitRemote] = useState(""),
    [scope, setScope] = useState("global"),
    [library, setLibrary] = useState<FileItem[]>([]),
    [backup, setBackup] = useState<any>({}),
    [maintenance, setMaintenance] = useState<any[]>([]),
    [page, setPage] = useState(1),
    [format, setFormat] = useState("pdf"),
    [diff, setDiff] = useState<any>(null),
    [drift, setDrift] = useState<any>(null),
    [capabilities, setCapabilities] = useState<any>(null),
    [everyMode, setEveryMode] = useState(false),
    [diffMode, setDiffMode] = useState("split"),
    [busy, setBusy] = useState(false),
    [skillFilter, setSkillFilter] = useState("all"),
    [skillQuery, setSkillQuery] = useState(""),
    [skillEditMode, setSkillEditMode] = useState(false),
    [skillActiveFile, setSkillActiveFile] = useState("SKILL.md"),
    [skillDraft, setSkillDraft] = useState(""),
    [newSkillName, setNewSkillName] = useState(""),
    [newSkillDesc, setNewSkillDesc] = useState(""),
    [newSkillScope, setNewSkillScope] = useState("user"),
    [newSkillModes, setNewSkillModes] = useState<string[]>([]),
    [newSkillBody, setNewSkillBody] = useState("");
  const skillImportRef = useRef<HTMLInputElement>(null);
  const memoryDirty = useRef(false);
  useEffect(() => {
    if (dialog.type !== "checkpoints") setDrift(null);
  }, [dialog.type]);
  useEffect(() => {
    if (dialog.type !== "capabilities") return;
    setEveryMode(false);
    api("/api/capabilities?mode=" + (chat?.meta.work_mode || "discussion"))
      .then(setCapabilities)
      .catch(error);
  }, [dialog.type, chat?.meta.work_mode, error]);
  const section = dialog.section || "model";
  // Simple holds the everyday settings; Advanced adds the technical ones.
  const settingsMode =
    app.preferences?.settings_mode === "advanced" ? "advanced" : "simple";
  const project = app.projects.find(
    (p: any) => p.path === chat?.meta.workspace,
  );
  const useExample = (example: string) => {
    setText((previous: string) =>
      previous.trim() ? previous.trimEnd() + "\n" + example : example,
    );
    close();
  };
  const openTarget = (opens: string) => {
    const [kind, name] = opens.split(":");
    if (kind === "settings") setDialog({ type: "settings", section: name });
    else if (kind === "dialog") setDialog({ type: name });
    else if (kind === "panel") {
      openPanel(name);
      close();
    }
  };
  const call = async (fn: () => Promise<any>) => {
    setBusy(true);
    try {
      return await fn();
    } catch (e) {
      error(e);
    } finally {
      setBusy(false);
    }
  };
  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null;
    const modal = document.querySelector<HTMLElement>(".modal");
    const surfaces =
      document.querySelectorAll<HTMLElement>(".workspace,.topbar");
    surfaces.forEach((element) => (element.inert = true));
    modal?.querySelector<HTMLButtonElement>("button")?.focus();
    const escape = (e: KeyboardEvent) => {
      if (e.key === "Escape") close();
      if (e.key === "Tab" && modal) {
        const controls = Array.from(
          modal.querySelectorAll<HTMLElement>(
            "button:not(:disabled),input:not(:disabled),select:not(:disabled),textarea:not(:disabled),a[href]",
          ),
        ).filter((element) => element.getClientRects().length > 0);
        const first = controls[0],
          last = controls.at(-1);
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last?.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first?.focus();
        }
      }
    };
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("keydown", escape);
      surfaces.forEach((element) => (element.inert = false));
      previous?.focus();
    };
  }, [close]);
  useEffect(() => {
    setName(dialog.type === "queue-edit" ? dialog.data.payload.text : "");
    if (dialog.type === "missing-project") {
      setGitRemote(dialog.data?.git_remote || "");
    }
    if (dialog.type === "library")
      api("/api/sessions/" + sid + "/library")
        .then(setLibrary)
        .catch(error);
    if (dialog.type === "settings" && section === "data") {
      api("/api/backup").then(setBackup).catch(error);
      api("/api/maintenance").then(setMaintenance).catch(error);
    }
    // Enumerating input devices touches the audio system, so it is asked for
    // only while the section that lists them is open.
    if (dialog.type === "settings" && section === "behavior") {
      api("/api/voice")
        .then((state: any) => {
          setVoiceDevices(state.devices || []);
          setVoiceStatus(state);
        })
        .catch(error);
      api("/api/openart").then(setOpenart).catch(error);
      api("/api/vividia").then(setVividia).catch(error);
    }
  }, [dialog.type, dialog.data?.id, dialog.data?.git_remote, section, sid, error]);
  // Follow live running/stopped status for Vividia while Settings -> Behavior is open.
  useEffect(() => {
    if (dialog.type !== "settings" || section !== "behavior") return;
    if (!vividia?.enabled) return;
    const timer = setInterval(() => {
      api("/api/vividia").then(setVividia).catch(() => null);
    }, 5000);
    return () => clearInterval(timer);
  }, [dialog.type, section, vividia?.enabled]);
  // Sign-in happens in a browser window outside this interface, and the download
  // says nothing while it runs, so both are followed rather than waited for.
  useEffect(() => {
    if (dialog.type !== "settings" || section !== "behavior") return;
    if (!openart?.enabled) return;
    const timer = setInterval(() => {
      api("/api/openart").then(setOpenart).catch(() => null);
    }, 3000);
    return () => clearInterval(timer);
  }, [dialog.type, section, openart?.enabled]);
  // The general state arrives on events, which say nothing while a download
  // runs, so the download is followed here - otherwise 556 MB looks like a
  // sentence that never changes.
  useEffect(() => {
    if (dialog.type !== "settings" || section !== "behavior") return;
    const follow = () =>
      api("/api/voice")
        .then((state: any) => {
          setVoiceStatus(state);
          return state;
        })
        .catch(() => null);
    const timer = setInterval(async () => {
      const state = await follow();
      if (state && !state.installing && !(state.missing || []).length)
        clearInterval(timer);
    }, 1000);
    return () => clearInterval(timer);
  }, [dialog.type, section]);
  useEffect(() => {
    if (
      dialog.type === "settings" &&
      section === "memory" &&
      !memoryDirty.current
    )
      setContent(detail?.memory?.[scope]?.content || "");
  }, [dialog.type, section, scope, detail]);
  useEffect(() => {
    if (
      dialog.type === "settings" &&
      section === "memory" &&
      settingsMode === "advanced"
    ) {
      api("/api/cognitive-memory/overview")
        .then(setBrainOverview)
        .catch(() => {});
    }
  }, [dialog.type, section, settingsMode]);
  useEffect(() => {
    const file = dialog.file;
    if (
      dialog.type === "preview" &&
      file &&
      !imageFile(file) &&
      !file.name.toLowerCase().endsWith(".pdf")
    )
      api("/api/files/" + file.id + "/preview?start=" + page + "&count=50")
        .then((v) => setContent(v.content))
        .catch(error);
  }, [dialog.file, page, error]);
  // Follow the file while it is being written. Writing mode had no feedback at
  // all during work: the preview froze at the moment it was opened.
  useEffect(() => {
    const file = dialog.file;
    if (
      dialog.type !== "preview" || !file ||
      imageFile(file) || file.name.toLowerCase().endsWith(".pdf")
    )
      return;
    const timer = setInterval(() => {
      api("/api/files/" + file.id + "/preview?start=" + page + "&count=50")
        .then((v) => setContent((current) => (v.content === current ? current : v.content)))
        .catch(() => {});
    }, 1500);
    return () => clearInterval(timer);
  }, [dialog.type, dialog.file?.id, page]);
  const title =
    dialog.type === "settings"
      ? tr("Settings")
      : dialog.type === "preview"
        ? dialog.file.name
        : (
            {
              project: tr("Project"),
              "missing-project": dialog.data?.manual
                ? tr("Change project folder")
                : tr("Project folder not found"),
              chat: tr("Conversation"),
              "delete-chat": tr("Delete conversation"),
              "delete-project": tr("Delete project"),
              library: tr("Project documents"),
              sources: tr("Sources"),
              checkpoints: tr("Restore points"),
              export: tr("Export"),
              decisions: tr("Project decisions"),
              "queue-edit": tr("Queued message"),
              confirm: dialog.data?.title || tr("Are you sure?"),
              diff: (dialog.data?.path || "").split(/[\\/]/).pop() || tr("Changes"),
              capabilities: tr("What can I ask for?"),
              palette: tr("Go to"),
              "skill-content":
                (typeof dialog.data === "object" && dialog.data?.skill?.name) || tr("Skills"),
              "skill-create": tr("New skill"),
            } as any
          )[dialog.type] || dialog.type;
  const settingsSections = SETTINGS_SECTIONS;
  const finishSelect = async (result: any) => {
    if (result?.session_id) setSid(result.session_id);
    await refresh();
    close();
  };
  const notifyRelocate = (result: any) => {
    if (!setToast || !result?.new_path) return;
    const git = result.git;
    const warning = git?.warnings?.[0] ? " — " + git.warnings[0] : "";
    if (git?.action === "cloned") {
      setToast(
        tr("Folder created and repository cloned from GitHub:") +
          " " +
          result.new_path,
      );
    } else if (git?.action === "initialized_and_fetched") {
      setToast(
        tr("Folder linked, local Git initialized and fetched from remote:") +
          " " +
          result.new_path,
      );
    } else if (git?.action === "initialized_with_remote") {
      setToast(
        tr(
          "Folder linked, local Git initialized and remote origin restored (sync manually):",
        ) +
          " " +
          result.new_path +
          warning,
      );
    } else if (git?.action === "remote_added") {
      setToast(
        tr("Folder linked and remote origin restored:") + " " + result.new_path,
      );
    } else if (git?.action === "initialized") {
      setToast(
        tr("Folder linked and local Git repository initialized:") +
          " " +
          result.new_path,
      );
    } else if (git?.action === "git_unavailable") {
      setToast(
        tr("Folder linked, but Git is not available on this computer:") +
          " " +
          result.new_path,
      );
    } else {
      setToast(tr("Project folder updated:") + " " + result.new_path);
    }
  };
  useEffect(() => {
    if (dialog.type !== "diff") return;
    setDiff(null);
    const params = new URLSearchParams({ path: dialog.data.path });
    if (dialog.data.task_id) params.set("task_id", dialog.data.task_id);
    api("/api/sessions/" + sid + "/diff?" + params)
      .then(setDiff)
      .catch(error);
  }, [dialog.type, dialog.data, sid, error]);
  useEffect(() => {
    if (dialog.type !== "process-output") return;
    let cancelled = false;
    const load = () =>
      api("/api/sessions/" + sid + "/processes/" + dialog.data.id)
        .then((result) => {
          if (!cancelled) setContent(result.output || "");
        })
        .catch(error);
    load();
    const timer = setInterval(load, 2000);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [dialog.type, dialog.data?.id, sid, error]);
  useEffect(() => {
    if (dialog.type !== "palette") return;
    if (!palette.trim()) {
      setPaletteHits([]);
      return;
    }
    const timer = setTimeout(() => {
      api(
        "/api/find?query=" + encodeURIComponent(palette.trim()) +
          (sid ? "&session_id=" + encodeURIComponent(sid) : ""),
      )
        .then((answer: any) =>
          setPaletteHits(
            (answer.groups || []).flatMap((group: any) =>
              group.items.map((item: any) => ({ ...item, kind: group.kind })),
            ),
          ),
        )
        .catch(() => setPaletteHits([]));
    }, 250);
    return () => clearTimeout(timer);
  }, [dialog.type, palette, sid]);
  useEffect(() => {
    if (dialog.type !== "settings" || section !== "data") return;
    const timer = setInterval(() => {
      api("/api/maintenance").then(setMaintenance).catch(error);
      api("/api/backup").then(setBackup).catch(error);
    }, 3000);
    return () => clearInterval(timer);
  }, [dialog.type, section, error]);
  return (
    <div
      className="modal-shade"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) close();
      }}
    >
      <div
        className={
          "modal " + (dialog.type === "preview" ? "preview-modal" : "")
        }
        role="dialog"
        aria-modal="true"
        aria-label={title}
      >
        <header>
          <h2>{title}</h2>
          <span className="spacer" />
          <button
            className="icon"
            onClick={close}
            aria-label={tr("Close")}
          >
            <X />
          </button>
        </header>
        <div
          className={
            "modal-body " +
            (dialog.type === "settings" ? "settings-layout" : "")
          }
        >
          {dialog.type === "settings" && (
            <nav>
              {settingsSections.map(([id, en]) => (
                <button
                  key={id}
                  className={section === id ? "selected" : ""}
                  onClick={() => setDialog({ ...dialog, section: id })}
                >
                  {tr(en)}
                </button>
              ))}
            </nav>
          )}
          <div className="modal-content">
            {dialog.type === "settings" && (
              <div
                className="segmented"
                role="group"
                aria-label={tr("Settings view")}
              >
                <button
                  className={settingsMode === "simple" ? "selected" : ""}
                  onClick={() => call(() => settings({ settings_mode: "simple" }))}
                >
                  {tr("Simple")}
                </button>
                <button
                  className={settingsMode === "advanced" ? "selected" : ""}
                  onClick={() =>
                    call(() => settings({ settings_mode: "advanced" }))
                  }
                >
                  {tr("Advanced")}
                </button>
              </div>
            )}
            {dialog.type === "settings" && section === "model" && (() => {
              const model = app.models.find(
                (m: any) => m.id === app.preferences.model,
              );
              const profiles = model?.profiles || [];
              const current = profiles.find((p: any) => p.id === model?.profile);
              const twin = (source: any, speculative: boolean) =>
                profiles.find(
                  (p: any) =>
                    !!p.speculative === speculative &&
                    p.ctx_size === source.ctx_size &&
                    p.cache_type === source.cache_type &&
                    (p.value_cache_type || "") === (source.value_cache_type || "") &&
                    p.gpu_class === source.gpu_class,
                );
              const mtpOn = current?.speculative === "mtp";
              const base = mtpOn ? twin(current, false) : current;
              const mtpTwin = base ? twin(base, true) : null;
              return (
              <>
                <label>
                  {tr("Model")}
                  <select
                    value={app.preferences.model}
                    onChange={(e) =>
                      call(() => settings({ model: e.target.value }))
                    }
                  >
                    {app.models.map((m: any) => (
                      <option key={m.id} value={m.id} disabled={m.available === false}>
                        {m.name}
                        {m.available === false && m.unavailable_reason
                          ? " · " + tr(m.unavailable_reason)
                          : !m.installed
                            ? " · " + tr("not installed")
                            : ""}
                      </option>
                    ))}
                  </select>
                </label>
                {app.models.some((m: any) => m.available === false) && (
                  <p className="muted">
                    {tr("Greyed-out models require an NVIDIA RTX 50-series (Blackwell) GPU.")}
                  </p>
                )}
                {profiles.some((p: any) => p.speculative === "mtp") && (
                  <>
                    <div className="row">
                      <button
                        className={mtpOn ? "positive" : "outline"}
                        disabled={!mtpTwin}
                        onClick={() => {
                          const target = mtpOn ? base : mtpTwin;
                          if (target)
                            call(() =>
                              settings({
                                kv_cache_modes: {
                                  [app.preferences.model]: target.id,
                                },
                              }),
                            );
                        }}
                      >
                        <Sparkles />
                        {tr("Speculative decoding (MTP)")}
                      </button>
                    </div>
                    <p>
                      {tr("2–3× faster answers")}.
                      {!mtpTwin && " " + tr("Not available for this cache profile.")}
                    </p>
                    {mtpOn && (
                      <p>
                        {tr(
                          "The MTP profile generates faster using the draft model. It needs about 2.6 GB of extra VRAM; the 1.4 GB draft model is downloaded automatically on the first start.",
                        )}
                      </p>
                    )}
                  </>
                )}
                {model?.speculative_builtin && (
                  <p>
                    {tr("Speculative decoding")}:{" "}
                    <span className="amber">{model.speculative_builtin}</span>{" "}
                    ({tr("always active")})
                  </p>
                )}
                {settingsMode === "advanced" && (
                  <>
                <label>
                  {tr("KV cache profile")}
                  <select
                    value={base?.id ?? ""}
                    onChange={(e) => {
                      const chosen = profiles.find(
                        (p: any) => p.id === e.target.value,
                      );
                      const target =
                        chosen && mtpOn ? twin(chosen, true) || chosen : chosen;
                      if (target)
                        call(() =>
                          settings({
                            kv_cache_modes: {
                              [app.preferences.model]: target.id,
                            },
                          }),
                        );
                    }}
                  >
                    {profiles
                      .filter((p: any) => !p.speculative)
                      .map((p: any) => (
                        <option key={p.id} value={p.id} disabled={p.fits_gpu_budget === false}>
                          {cs ? p.label_cs || p.label : p.label}
                        </option>
                      ))}
                  </select>
                </label>
                  </>
                )}
                <p>
                  {tr("Vision")}:{" "}
                  {model?.vision
                    ? tr("available")
                    : tr("text-only model")}
                </p>
                {settingsMode === "advanced" && (
                  <>
                <label>
                  {tr("GPU memory budget")}
                  <select
                    value={app.preferences.vram_gb || "auto"}
                    onChange={(e) =>
                      call(() =>
                        settings({
                          vram_gb:
                            e.target.value === "auto"
                              ? "auto"
                              : Number(e.target.value),
                        }),
                      )
                    }
                  >
                    {["auto", 12, 16, 24, 32, 48, 64, 96].map((value) => (
                      <option key={value} value={value} disabled={value !== "auto" && app.memory?.vram_detected_gb && Number(value) > Math.ceil(app.memory.vram_detected_gb)}>
                        {value === "auto"
                          ? tr("Automatic detection")
                          : value + " GB"}
                      </option>
                    ))}
                  </select>
                </label>
                <p>{tr("Changing the budget restarts the model automatically when no task is running. A compatible context or smaller model is selected when needed.")}</p>
                {app.models.find((m: any) => m.id === app.preferences.model)?.uses_system_ram && <p>{tr("This profile also uses system RAM. A smaller GPU moves more weights into RAM. Windows can reclaim memory while the model starts.")}</p>}
                  </>
                )}
                <div className="row">
                  <button
                    className={app.semantic_search?.enabled ? "positive" : "outline"}
                    disabled={app.semantic_search?.preparing}
                    onClick={() =>
                      call(() =>
                        settings({
                          semantic_search: !app.semantic_search?.enabled,
                        }),
                      )
                    }
                  >
                    <Sparkles />
                    {tr("Semantic search")}
                  </button>
                </div>
                {app.semantic_search?.enabled && (
                  <p>
                    {app.semantic_search.preparing
                      ? tr("Downloading the embedding model (~635 MB)…")
                      : app.semantic_search.model_ready
                        ? app.semantic_search.server
                          ? tr("Semantic search is ready.")
                          : tr("Ready; the CPU search service starts with the first search.")
                        : tr("The embedding model will be downloaded in the background (~635 MB, CPU only).")}
                  </p>
                )}
                {app.semantic_search?.error && (
                  <p className="error">
                    {tr("The embedding model download failed:")}{" "}
                    {app.semantic_search.error}
                  </p>
                )}
                {settingsMode === "advanced" && (
                  <p>
                    VRAM: {runtime.vram || "—"} · Python {runtime.python || "—"}
                    {app.memory && <> · {tr("Free RAM")}: {app.memory.ram_available_gb} / {app.memory.ram_total_gb} GiB</>}
                  </p>
                )}
                {app.active && (
                  <p className="amber">
                    {tr("New settings apply to the next request.")}
                  </p>
                )}
                {settingsMode === "advanced" && (
                  <>
                    <div className="row">
                      {["start", "stop", "restart"].map((command) => (
                        <button
                          key={command}
                          className={(command === "stop" ? "danger" : "outline") +
                            (["starting", "stopping"].includes(runtime.switch?.status) && runtime.switch.command === command ? " model-busy" : "")}
                          disabled={command === "stop" ? runtime.switch?.status === "stopping" : ["starting", "stopping"].includes(runtime.switch?.status)}
                          aria-busy={["starting", "stopping"].includes(runtime.switch?.status) && runtime.switch.command === command}
                          onClick={() =>
                            call(() => runtimeCommand(command))
                          }
                        >
                          {command === "start" ? (
                            <Play />
                          ) : command === "stop" ? (
                            <Square />
                          ) : (
                            <RotateCw />
                          )}
                          {tr(command === "start" ? "Start" : command === "stop" ? "Stop" : "Restart")}
                        </button>
                      ))}
                    </div>
                    <ModelStatus runtime={runtime} cs={cs} />
                  </>
                )}
              </>
              );
            })()}
            {dialog.type === "settings" && section === "behavior" && (
              <>
                <label>
                  {tr("Autonomy")}
                  <select
                    value={app.preferences.autonomy}
                    onChange={(e) =>
                      call(() => settings({ autonomy: e.target.value }))
                    }
                  >
                    {["supervised", "semi", "auto"].map((value) => (
                      <option key={value} value={value}>
                        {tr(AUTONOMY_LABELS[value])}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  {tr("Default message delivery")}
                  <select
                    value={app.preferences.send_mode}
                    onChange={(e) =>
                      call(() => settings({ send_mode: e.target.value }))
                    }
                  >
                    <option value="steer">
                      {tr("Clarify now")}
                    </option>
                    <option value="queue">
                      {tr("After completion")}
                    </option>
                  </select>
                </label>
                <p>
                  {tr("Drafts and received messages are saved automatically.")}
                </p>
                <h3>{tr("Suggestions")}</h3>
                <div className="row">
                  <button
                    className={
                      app.preferences.next_step_suggestions !== false
                        ? "positive"
                        : "outline"
                    }
                    onClick={() =>
                      call(() =>
                        settings({
                          next_step_suggestions:
                            app.preferences.next_step_suggestions === false,
                        }),
                      )
                    }
                  >
                    <Lightbulb />
                    {tr("Suggest the next step")}
                  </button>
                </div>
                <p>
                  {tr(
                    "While a chat is idle, the empty message field offers the model's idea of your next request. Press → or Tab to use it.",
                  )}
                </p>
                <h3>{tr("Dictation")}</h3>
                <div className="row">
                  <button
                    className={app.preferences.voice_input ? "positive" : "outline"}
                    onClick={() =>
                      call(() =>
                        settings({ voice_input: !app.preferences.voice_input }),
                      )
                    }
                  >
                    <Mic />
                    {tr("Voice input")}
                  </button>
                </div>
                {app.preferences.voice_input && (
                  <>
                    <p>
                      {voice.installing
                        ? tr("Downloading speech recognition") +
                          " " +
                          Math.round((voice.install_done || 0) / 1048576) +
                          "/" +
                          Math.round((voice.install_total || 0) / 1048576) +
                          " MB (" +
                          Math.min(
                            100,
                            Math.round(
                              (100 * (voice.install_done || 0)) /
                                Math.max(1, voice.install_total || 0),
                            ),
                          ) +
                          "%)"
                        : voice.install_error
                          ? voice.install_error
                          : (voice.missing || []).length
                            ? tr("Still needed:") + " " + voice.missing.join(", ")
                            : voice.capture_error
                              ? voice.capture_error
                              : tr("Dictation is ready. It runs on the processor and never leaves this computer.")}
                    </p>
                    <label>
                      {tr("Dictation language")}
                      <select
                        value={app.preferences.voice_language || "auto"}
                        onChange={(e) =>
                          call(() => settings({ voice_language: e.target.value }))
                        }
                      >
                        <option value="auto">{tr("Follow the interface")}</option>
                        <option value="cs">{tr("Czech")}</option>
                        <option value="en">{tr("English")}</option>
                      </select>
                    </label>
                    <p className="muted">
                      {tr("Stating the language is roughly twice as fast as letting it be detected.")}
                    </p>
                    <label>
                      {tr("Microphone")}
                      <select
                        value={String(app.preferences.voice_device ?? "")}
                        onChange={(e) =>
                          call(() =>
                            settings({
                              voice_device:
                                e.target.value === "" ? null : Number(e.target.value),
                            }),
                          )
                        }
                      >
                        <option value="">{tr("System default")}</option>
                        {(voiceDevices || []).map((device: any) => (
                          <option key={device.index} value={device.index}>
                            {device.name}
                          </option>
                        ))}
                      </select>
                    </label>
                  </>
                )}
                <h3>{tr("Image generation")}</h3>
                <div className="row">
                  <button
                    className={openart?.enabled ? "positive" : "outline"}
                    onClick={() =>
                      call(async () =>
                        setOpenart(
                          await api("/api/openart/enabled", "POST", {
                            enabled: !openart?.enabled,
                          }),
                        ),
                      )
                    }
                  >
                    <Image />
                    {tr("Allow paid image generation")}
                  </button>
                  {openart?.signed_in && (
                    <span className="chip positive">
                      {tr("Account connected")}
                      {openart.account?.credits !== null &&
                      openart.account?.credits !== undefined
                        ? " · " +
                          openart.account.credits +
                          " " +
                          tr("credits")
                        : ""}
                    </span>
                  )}
                </div>
                {openart?.enabled && (
                  <>
                    <p>
                      {openart.installing
                        ? tr("Downloading image generation") +
                          " " +
                          Math.min(
                            100,
                            Math.round(
                              (100 * (openart.install_done || 0)) /
                                Math.max(1, openart.install_total || 0),
                            ),
                          ) +
                          "%"
                        : openart.install_error
                          ? openart.install_error
                          : !openart.installed
                            ? tr("Still needed:") +
                              " " +
                              tr("image generation program (4 MB)")
                            : openart.signed_in
                              ? tr(
                                  "Signed in to OpenArt. Pictures are saved in the current project.",
                                )
                              : tr(
                                  "Sign in to OpenArt to finish. The sign-in opens in your browser and Marvin never sees your password.",
                                )}
                    </p>
                    {openart.installed && !openart.signed_in && (
                      <div className="row">
                        <button
                          className="primary"
                          onClick={() => call(() => api("/api/openart/login", "POST"))}
                        >
                          {tr("Sign in to OpenArt")}
                        </button>
                      </div>
                    )}
                    {openart.signed_in && (
                      <div className="row">
                        <button
                          className="outline"
                          onClick={() =>
                            call(async () =>
                              setOpenart(await api("/api/openart/logout", "POST")),
                            )
                          }
                        >
                          {tr("Sign out")}
                        </button>
                      </div>
                    )}
                    <p className="muted">
                      {tr(
                        "Generating a picture spends credits on your OpenArt account. This switch turns it off whatever the account says.",
                      )}
                    </p>
                  </>
                )}
                <h3>{tr("Vividia")}</h3>
                <div className="row">
                  <button
                    className={vividia?.enabled ? "positive" : "outline"}
                    onClick={() =>
                      call(async () =>
                        setVividia(
                          await api("/api/vividia", "POST", {
                            enabled: !vividia?.enabled,
                          }),
                        ),
                      )
                    }
                  >
                    <Sparkles />
                    {tr("Allow Vividia control")}
                  </button>
                  {(vividia?.apps || []).map((item: any) => (
                    <span
                      key={item.id}
                      className={
                        item.running
                          ? "chip positive"
                          : item.installed
                            ? "chip"
                            : "chip muted"
                      }
                    >
                      {item.name}
                      {item.version ? " " + item.version : ""}
                      {" · "}
                      {item.running
                        ? tr("Running")
                        : item.installed
                          ? tr("Installed")
                          : tr("Not found")}
                    </span>
                  ))}
                </div>
                {vividia?.enabled && (
                  <>
                    <label>
                      {tr("Default Vividia app")}
                      <select
                        value={vividia.product || "auto"}
                        onChange={(e) =>
                          call(async () =>
                            setVividia(
                              await api("/api/vividia", "POST", {
                                product: e.target.value,
                              }),
                            ),
                          )
                        }
                      >
                        <option value="auto">
                          {tr("Automatic (prefer running / Pro)")}
                        </option>
                        <option value="vividia-pro">Vividia Pro</option>
                        <option value="vividia">Vividia</option>
                      </select>
                    </label>
                    <div className="row">
                      <button
                        className={vividia.auto_start !== false ? "positive" : "outline"}
                        onClick={() =>
                          call(async () =>
                            setVividia(
                              await api("/api/vividia", "POST", {
                                auto_start: vividia.auto_start === false,
                              }),
                            ),
                          )
                        }
                      >
                        {tr("Start Vividia automatically when needed")}
                      </button>
                    </div>
                    <p className="muted">
                      {tr(
                        "Marvin connects to local Vividia or Vividia Pro directly over its local bridge. Paid cloud generations still ask for confirmation in supervised mode.",
                      )}
                    </p>
                  </>
                )}
              </>
            )}
            {dialog.type === "settings" && section === "appearance" && (
              <>
                <label>
                  {tr("Theme")}
                  <select
                    value={app.preferences.theme}
                    onChange={(e) =>
                      call(() => settings({ theme: e.target.value }))
                    }
                  >
                    <option value="dark">{tr("Dark")}</option>
                    <option value="light">{tr("Light")}</option>
                    <option value="system">
                      {tr("System")}
                    </option>
                  </select>
                </label>
                <label>
                  {tr("Language")}
                  <select
                    value={app.preferences.language}
                    onChange={(e) =>
                      call(() => settings({ language: e.target.value }))
                    }
                  >
                    <option value="en">English</option>
                    <option value="cs">{translate("Czech", "cs")}</option>
                  </select>
                </label>
                <label>
                  {tr("Spacing")}
                  <select
                    value={app.preferences.density}
                    onChange={(e) =>
                      call(() => settings({ density: e.target.value }))
                    }
                  >
                    <option value="comfortable">
                      {tr("Comfortable")}
                    </option>
                    <option value="compact">
                      {tr("Compact")}
                    </option>
                  </select>
                </label>
              </>
            )}
            {dialog.type === "settings" && section === "memory" && (
              <>
                <div className="row">
                  {["global", "mode", "project"].map((s, i) => (
                    <button
                      key={s}
                      className={scope === s ? "positive" : ""}
                      onClick={() => {
                        memoryDirty.current = false;
                        setScope(s);
                      }}
                      disabled={!detail?.memory?.[s]?.path}
                    >
                      {cs
                        ? ["Global", "Mode", "Project"].map((label) => translate(label, "cs"))[i]
                        : ["Global", "Work mode", "Project"][i]}
                    </button>
                  ))}
                </div>
                <textarea
                  className="memory-editor"
                  aria-label={tr("Memory text")}
                  value={content}
                  onChange={(e) => {
                    memoryDirty.current = true;
                    setContent(e.target.value);
                  }}
                />
                <button
                  className="positive"
                  onClick={() => call(() => act("memory", { scope, content }))}
                >
                  <Save />
                  {tr("Save memory")}
                </button>
                <h3>{tr("Skills")}</h3>
                <div className="row skill-toolbar">
                  <button
                    className="positive"
                    onClick={() => {
                      setNewSkillName("");
                      setNewSkillDesc("");
                      setNewSkillScope("user");
                      setNewSkillModes([]);
                      setNewSkillBody("## When to use\n\n## Steps\n1. \n");
                      setDialog({ type: "skill-create" });
                    }}
                  >
                    <Plus />
                    {tr("New skill")}
                  </button>
                  <button onClick={() => skillImportRef.current?.click()}>
                    <Upload />
                    {tr("Import skill")}
                  </button>
                  <input
                    ref={skillImportRef}
                    type="file"
                    accept=".md,.markdown,.zip"
                    hidden
                    onChange={(e) => {
                      const picked = e.target.files?.[0];
                      e.target.value = "";
                      if (!picked || !sid) return;
                      call(async () => {
                        const fd = new FormData();
                        fd.append("file", picked);
                        const resp = await fetch(
                          `/api/sessions/${encodeURIComponent(sid)}/skills/import?scope=user`,
                          { method: "POST", body: fd },
                        );
                        if (!resp.ok) {
                          const body = await resp.json().catch(() => ({}));
                          throw new Error(body.detail || resp.statusText);
                        }
                        const out = await resp.json();
                        setToast(tr("Skill imported") + ": " + (out.skill?.name || picked.name));
                        await refresh();
                      });
                    }}
                  />
                  <button
                    onClick={() =>
                      call(() => act("open_skill_folder", { scope: "user" }))
                    }
                  >
                    <FolderOpen />
                    {tr("User skills")}
                  </button>
                  <button
                    disabled={!project}
                    onClick={() =>
                      call(() => act("open_skill_folder", { scope: "project" }))
                    }
                  >
                    <FolderOpen />
                    {tr("Project skills")}
                  </button>
                </div>
                <div className="row skill-filters">
                  {(["all", "user", "project", "system"] as const).map((f) => (
                    <button
                      key={f}
                      className={skillFilter === f ? "selected" : ""}
                      onClick={() => setSkillFilter(f)}
                    >
                      {tr(
                        f === "all"
                          ? "All"
                          : f === "user"
                            ? "User"
                            : f === "project"
                              ? "Project"
                              : "System",
                      )}
                    </button>
                  ))}
                  <input
                    className="skill-search"
                    placeholder={tr("Filter skills…")}
                    value={skillQuery}
                    onChange={(e) => setSkillQuery(e.target.value)}
                  />
                </div>
                <div className="skill-list">
                  {(detail?.skills || [])
                    .filter((s: any) => {
                      if (skillFilter !== "all" && s.source !== skillFilter) return false;
                      const q = skillQuery.trim().toLowerCase();
                      if (!q) return true;
                      return (
                        s.name.toLowerCase().includes(q) ||
                        (s.description || "").toLowerCase().includes(q) ||
                        (s.tags || []).some((tag: string) => tag.toLowerCase().includes(q))
                      );
                    })
                    .map((s: any) => (
                      <div key={s.name} className="skill-card">
                        <div className="skill-card-head">
                          <button
                            onClick={() =>
                              call(async () => {
                                const value = await act("read_skill", { name: s.name });
                                setSkillActiveFile("SKILL.md");
                                setSkillDraft(value.content || "");
                                setSkillEditMode(false);
                                setDialog({
                                  type: "skill-content",
                                  data: {
                                    content: value.content,
                                    skill: value.skill || s,
                                    files: value.files || ["SKILL.md"],
                                  },
                                });
                              })
                            }
                          >
                            <Puzzle />
                            {s.name}
                          </button>
                          <span className="skill-badges">
                            <span className={"skill-badge source-" + s.source}>
                              {tr(
                                s.source === "user"
                                  ? "User"
                                  : s.source === "project"
                                    ? "Project"
                                    : "System",
                              )}
                            </span>
                            {s.author === "agent" && (
                              <span className="skill-badge agent">
                                {tr("Agent")}
                              </span>
                            )}
                            {s.files?.length > 0 && (
                              <span className="skill-badge">
                                +{s.files.length} {tr("files")}
                              </span>
                            )}
                            {s.usage_count > 0 && (
                              <span className="skill-badge">
                                {s.usage_count}×
                              </span>
                            )}
                          </span>
                        </div>
                        <small>{s.description}</small>
                        <div className="row skill-card-actions">
                          <button
                            onClick={() =>
                              call(() => act("skill", { argument: s.name }))
                            }
                          >
                            {tr("Use skill")}
                          </button>
                          {s.editable ? (
                            <button
                              onClick={() =>
                                call(async () => {
                                  const value = await act("read_skill", { name: s.name });
                                  setSkillActiveFile("SKILL.md");
                                  setSkillDraft(value.content || "");
                                  setSkillEditMode(true);
                                  setDialog({
                                    type: "skill-content",
                                    data: {
                                      content: value.content,
                                      skill: value.skill || s,
                                      files: value.files || ["SKILL.md"],
                                    },
                                  });
                                })
                              }
                            >
                              {tr("Edit")}
                            </button>
                          ) : (
                            <button
                              onClick={() =>
                                call(async () => {
                                  const res = await act("clone_skill", {
                                    name: s.name,
                                    scope: "user",
                                  });
                                  await refresh();
                                  const value = await act("read_skill", { name: res.skill.name });
                                  setSkillActiveFile("SKILL.md");
                                  setSkillDraft(value.content || "");
                                  setSkillEditMode(true);
                                  setDialog({
                                    type: "skill-content",
                                    data: {
                                      content: value.content,
                                      skill: value.skill || res.skill,
                                      files: value.files || ["SKILL.md"],
                                    },
                                  });
                                })
                              }
                            >
                              <Copy />
                              {tr("Customize")}
                            </button>
                          )}
                          {sid && (
                            <a
                              className="button-link"
                              href={`/api/sessions/${encodeURIComponent(sid)}/skills/${encodeURIComponent(s.name)}/export`}
                              download={`${s.name}.skill.zip`}
                            >
                              <Download />
                              {tr("Export")}
                            </a>
                          )}
                          {s.editable && (
                            <button
                              className="danger"
                              onClick={() =>
                                call(async () => {
                                  await act("delete_skill", { name: s.name, scope: s.source });
                                  setToast(tr("Skill deleted") + ": " + s.name);
                                  await refresh();
                                })
                              }
                            >
                              <Trash2 />
                              {tr("Delete")}
                            </button>
                          )}
                        </div>
                      </div>
                    ))}
                </div>
                <label>
                  {tr("New skill topic")}
                  <input
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                  />
                </label>
                <button
                  onClick={() =>
                    call(() => act("skill", { argument: "new " + name }))
                  }
                >
                  <Sparkles />
                  {tr("Design a skill")}
                </button>
                {settingsMode === "advanced" && (
                  <>
                    <h3>{tr("Associative memory diagnostics")}</h3>
                    <p className="muted">
                      {tr("Built-in local memory runs automatically on the CPU without using GPU memory.")}
                    </p>
                    {brainOverview?.stats && (
                      <p className="muted">
                        {tr("Memories")}: {brainOverview.stats.total_nodes || 0} ·{" "}
                        {tr("Patterns")}: {brainOverview.stats.second_order_hubs || 0} ·{" "}
                        {tr("Replaced")}: {brainOverview.stats.superseded || 0} ·{" "}
                        {tr("Archived")}: {brainOverview.stats.archived || 0}
                      </p>
                    )}
                    <div className="row">
                      <button
                        disabled={busy}
                        onClick={() =>
                          call(async () => {
                            const r = await api("/api/cognitive-memory/consolidate", "POST");
                            if (r?.overview) setBrainOverview(r.overview);
                            setToast(tr("Associative memory consolidated."));
                          })
                        }
                      >
                        {tr("Consolidate now")}
                      </button>
                      <button
                        disabled={busy}
                        onClick={() =>
                          call(async () => {
                            const r = await api("/api/cognitive-memory/reset", "POST");
                            setBrainOverview(r);
                            setToast(tr("Associative memory rebuilt from chats."));
                          })
                        }
                      >
                        {tr("Rebuild from chats")}
                      </button>
                    </div>
                    {!!brainOverview?.hubs?.length && (
                      <>
                        <h4>{tr("Learned patterns")}</h4>
                        <div className="skill-list">
                          {brainOverview.hubs.map((h: any) => (
                            <div key={h.id}>
                              <strong>{h.id}</strong>
                              <small style={{ whiteSpace: "pre-wrap" }}>{h.text}</small>
                            </div>
                          ))}
                        </div>
                      </>
                    )}
                    {!!brainOverview?.superseded?.length && (
                      <>
                        <h4>{tr("Outdated facts replaced")}</h4>
                        <div className="skill-list">
                          {brainOverview.superseded.map((item: any) => (
                            <div key={`${item.older_id}->${item.newer_id}`}>
                              <small>
                                {tr("Outdated")}: {item.older_text}
                              </small>
                              <small>
                                {tr("Current")}: {item.newer_text}
                              </small>
                              <button
                                disabled={busy}
                                onClick={() =>
                                  call(async () => {
                                    const r = await api("/api/cognitive-memory/resolve-conflict", "POST", {
                                      action: "restore",
                                      older_id: item.older_id,
                                      newer_id: item.newer_id,
                                    });
                                    if (r?.overview) setBrainOverview(r.overview);
                                  })
                                }
                              >
                                {tr("Restore")}
                              </button>
                            </div>
                          ))}
                        </div>
                      </>
                    )}
                    {!!brainOverview?.conflicts?.length && (
                      <>
                        <h4>{tr("Possible overlapping facts")}</h4>
                        <div className="skill-list">
                          {brainOverview.conflicts.map((item: any) => (
                            <div key={`${item.older_id}~${item.newer_id}`}>
                              <small>
                                {tr("Older")}: {item.older_text}
                              </small>
                              <small>
                                {tr("Newer")}: {item.newer_text}
                              </small>
                              <div className="row">
                                <button
                                  disabled={busy}
                                  onClick={() =>
                                    call(async () => {
                                      const r = await api("/api/cognitive-memory/resolve-conflict", "POST", {
                                        action: "supersede",
                                        older_id: item.older_id,
                                        newer_id: item.newer_id,
                                      });
                                      if (r?.overview) setBrainOverview(r.overview);
                                    })
                                  }
                                >
                                  {tr("Mark outdated")}
                                </button>
                                <button
                                  disabled={busy}
                                  onClick={() =>
                                    call(async () => {
                                      const r = await api("/api/cognitive-memory/resolve-conflict", "POST", {
                                        action: "keep_both",
                                        older_id: item.older_id,
                                        newer_id: item.newer_id,
                                      });
                                      if (r?.overview) setBrainOverview(r.overview);
                                    })
                                  }
                                >
                                  {tr("Keep both")}
                                </button>
                              </div>
                            </div>
                          ))}
                        </div>
                      </>
                    )}
                  </>
                )}
              </>
            )}
            {dialog.type === "settings" && section === "data" && (
              <>
                <h3>{tr("Where new projects are created")}</h3>
                <p className="muted">{app.projects_root}</p>
                <p className="muted">
                  {tr(
                    "Projects that already exist keep their own folder; this only decides where the next one is created.",
                  )}
                </p>
                <div className="row">
                  <button
                    onClick={() =>
                      call(async () => {
                        const chosen = await pick(true);
                        if (!chosen) return;
                        await settings({ projects_root: chosen });
                        await refresh();
                      })
                    }
                  >
                    <FolderOpen />
                    {tr("Choose a folder")}
                  </button>
                  <button
                    className="outline"
                    disabled={!app.preferences?.projects_root}
                    onClick={() =>
                      call(async () => {
                        await settings({ projects_root: "" });
                        await refresh();
                      })
                    }
                  >
                    {tr("Use the default folder")}
                  </button>
                </div>
                <h3>
                  {tr("Projects and conversations")}
                </h3>
                <div className="row">
                  <button
                    disabled={!project}
                    onClick={() =>
                      call(async () => {
                        const file = await api(
                          "/api/projects/" + project.id + "/export",
                          "POST",
                          { session_id: sid },
                        );
                        setDialog({ type: "preview", file });
                      })
                    }
                  >
                    <Download />
                    {tr("Export project")}
                  </button>
                  <label className="file-picker">
                    <Upload />
                    {tr("Import project")}
                    <input
                      type="file"
                      accept=".zip"
                      onChange={(e) =>
                        call(async () => {
                          const file = e.target.files?.[0];
                          if (!file) return;
                          const form = new FormData();
                          form.append("file", file);
                          const stored = await api(
                            "/api/sessions/" + sid + "/attachments",
                            "POST",
                            form,
                          );
                          return finishSelect(
                            await api("/api/projects/import", "POST", {
                              file_id: stored.id,
                            }),
                          );
                        })
                      }
                    />
                  </label>
                  <label className="file-picker">
                    <Upload />
                    {tr("Import chat JSONL")}
                    <input
                      type="file"
                      accept=".jsonl"
                      onChange={(e) =>
                        call(async () => {
                          const file = e.target.files?.[0];
                          if (!file) return;
                          const form = new FormData();
                          form.append("file", file);
                          const stored = await api(
                            "/api/sessions/" + sid + "/attachments",
                            "POST",
                            form,
                          );
                          return finishSelect(
                            await api(
                              "/api/sessions/" + sid + "/import-chat",
                              "POST",
                              { file_id: stored.id },
                            ),
                          );
                        })
                      }
                    />
                  </label>
                </div>
                <h3>
                  {tr("Model and runtime backup")}
                </h3>
                <p>
                  {tr("Internet first, local backup when a download fails.")}
                </p>
                <p className="path">
                  {backup.path ||
                    tr("No fallback selected")}
                </p>
                <div className="row">
                  {["create", "select", "verify", "clear"].map((op, i) => (
                    <button
                      key={op}
                      onClick={() =>
                        call(async () => {
                          let path = backup.path;
                          if (op === "create" || op === "select")
                            path = await pick(true);
                          if (!path && op !== "clear") return;
                          const value = await api("/api/backup/" + op, "POST", {
                            path,
                            session_id: sid,
                          });
                          setBackup(await api("/api/backup"));
                          setMaintenance(await api("/api/maintenance"));
                          return value;
                        })
                      }
                    >
                      {[<Plus />, <FolderOpen />, <CheckCheck />, <X />][i]}
                      {cs
                        ? ["Create","Select","Verify","Clear"].map((label) => translate(label, "cs"))[i]
                        : ["Create", "Select", "Verify", "Clear"][i]}
                    </button>
                  ))}
                </div>
                {maintenance.map((p) => (
                  <OperationProgress key={p.process_id} process={p} cs={cs} />
                ))}
                <button
                  onClick={() =>
                    api("/api/maintenance").then(setMaintenance).catch(error)
                  }
                >
                  <RotateCw />
                  {tr("Refresh operations")}
                </button>
              </>
            )}
            {dialog.type === "settings" && section === "help" && (
              <>
                <h3>Marvin v{app.version}</h3>
                <p>Python 3.12 · Windows · llama.cpp</p>
                <div className="row">
                  <a className="button" href="/api/manual/en" target="_blank">
                    <BookOpen />
                    {tr("English PDF")}
                  </a>
                  <a className="button" href="/api/manual/cs" target="_blank">
                    <BookOpen />
                    {tr("Czech PDF")}
                  </a>
                </div>
                <h3>{tr("Commands")}</h3>
                {Object.entries(app.commands).map(([key, value]) => (
                  <p key={key}>
                    <code>{key}</code> · {tr(String(value))}
                  </p>
                ))}
              </>
            )}
            {dialog.type === "project" && (
              <>
                <label>
                  {tr("New project name")}
                  <input
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                  />
                </label>
                <button
                  className="positive"
                  disabled={!name.trim()}
                  onClick={() =>
                    call(async () =>
                      finishSelect(
                        await api("/api/projects", "POST", {
                          name,
                          mode: chat?.meta.work_mode || "discussion",
                        }),
                      ),
                    )
                  }
                >
                  <Plus />
                  {tr("Create project")}
                </button>
                <button
                  onClick={() =>
                    call(async () => {
                      const path = await pick(true);
                      if (path)
                        return finishSelect(
                          await api("/api/projects", "POST", { path }),
                        );
                    })
                  }
                >
                  <FolderOpen />
                  {tr("Attach existing folder")}
                </button>
                {project && (
                  <>
                    <button
                      className={project.missing ? "positive wide" : "wide"}
                      onClick={() =>
                        setDialog({
                          type: "missing-project",
                          data: { ...project, manual: !project.missing },
                        })
                      }
                    >
                      <FolderOpen />
                      {project.missing
                        ? tr("Locate or create folder")
                        : tr("Change project folder…")}
                    </button>
                    <button
                      className="wide"
                      disabled={!!project.missing}
                      onClick={() =>
                        call(() =>
                          api(`/api/projects/${project.id}/checks/run`, "POST"),
                        )
                      }
                    >
                      <ListChecks />
                      {tr("Run project checks")}
                    </button>
                    <button
                      className="wide"
                      disabled={!!project.missing}
                      onClick={() =>
                        call(async () => {
                          const value = await api(
                            `/api/projects/${project.id}/checks/fix`,
                            "POST",
                          );
                          if (value?.session_id) {
                            setSid(value.session_id);
                            await refresh();
                          }
                          close();
                        })
                      }
                    >
                      <Wrench />
                      {tr("Fix failures with agent")}
                    </button>
                    <div className="row">
                      <button
                        className={project.autocommit ? "positive" : "outline"}
                        onClick={() =>
                          call(() =>
                            api(
                              "/api/projects/" + project.id,
                              "PATCH",
                              { autocommit: !project.autocommit },
                            ),
                          )
                        }
                      >
                        <History />
                        {tr("Commit each finished task automatically")}
                      </button>
                    </div>
                    <p className="muted">
                      {tr(
                        "When enabled, every successfully finished Development or Computer task commits its own changed files in this project. Never pushes.",
                      )}
                    </p>
                    <div className="danger-zone">
                      <p className="path">{project.path}</p>
                      <button
                        className="danger"
                        onClick={() =>
                          setDialog({ type: "delete-project", data: project })
                        }
                      >
                        <Trash2 />
                        {project.managed
                          ? tr("Delete project and folder")
                          : tr("Remove project")}
                      </button>
                    </div>
                  </>
                )}
              </>
            )}
            {dialog.type === "missing-project" && dialog.data && (
              <>
                <p>
                  {dialog.data.manual
                    ? tr(
                        "Point this project and its conversations to another folder, or set up a new folder with Git.",
                      )
                    : tr(
                        "Marvin could not find the moved folder automatically at its previous path or on another drive.",
                      )}
                </p>
                <p className="path">{dialog.data.path}</p>
                {dialog.data.git_remote && (
                  <p className="muted">
                    {tr("Saved GitHub / Git remote:")}{" "}
                    <code>{dialog.data.git_remote}</code>
                  </p>
                )}
                {!dialog.data.manual && (
                  <button
                    className="wide"
                    disabled={busy}
                    onClick={() =>
                      call(async () => {
                        const located = await api(
                          `/api/projects/${dialog.data.id}/locate`,
                          "POST",
                        );
                        if (located?.found) {
                          await finishSelect(located);
                          setToast?.(
                            tr(
                              "Project folder was moved and automatically redirected to:",
                            ) +
                              " " +
                              located.new_path,
                          );
                        } else {
                          setToast?.(
                            tr(
                              "The folder still could not be found automatically.",
                            ),
                          );
                        }
                      })
                    }
                  >
                    <Search />
                    {tr("Search again automatically")}
                  </button>
                )}
                <button
                  className="wide"
                  disabled={busy}
                  onClick={() =>
                    call(async () => {
                      const path = await pick(true, {
                        initialdir: dialog.data.path,
                        title: tr("Select project folder"),
                      });
                      if (!path) return;
                      const result = await api(
                        `/api/projects/${dialog.data.id}/relocate`,
                        "POST",
                        { path, mode: "existing" },
                      );
                      await finishSelect(result);
                      notifyRelocate(result);
                    })
                  }
                >
                  <FolderOpen />
                  {tr("Choose existing folder…")}
                </button>
                <label>
                  {tr("GitHub / Git repository URL (optional)")}
                  <input
                    value={gitRemote}
                    onChange={(e) => setGitRemote(e.target.value)}
                    placeholder="https://github.com/..."
                  />
                </label>
                <p className="muted">
                  {tr(
                    "In a new folder, Marvin opens Windows Explorer so you can select or create it, then restores the GitHub remote and local Git repository without overwriting existing files.",
                  )}
                </p>
                <button
                  className="positive wide"
                  disabled={busy}
                  onClick={() =>
                    call(async () => {
                      const path = await pick(true, {
                        initialdir: app.projects_root || dialog.data.path,
                        title: tr("Select or create a new project folder"),
                      });
                      if (!path) return;
                      const result = await api(
                        `/api/projects/${dialog.data.id}/relocate`,
                        "POST",
                        {
                          path,
                          mode: "new",
                          git_remote: gitRemote.trim(),
                          init_git: true,
                        },
                      );
                      await finishSelect(result);
                      notifyRelocate(result);
                    })
                  }
                >
                  <GitBranch />
                  {tr("Create or choose new folder and restore Git…")}
                </button>
                {!dialog.data.manual && (
                  <div className="danger-zone">
                    <button
                      className="danger"
                      disabled={busy}
                      onClick={() =>
                        setDialog({ type: "delete-project", data: dialog.data })
                      }
                    >
                      <Trash2 />
                      {tr("Remove project")}
                    </button>
                  </div>
                )}
              </>
            )}
            {dialog.type === "delete-project" && (
              <>
                <p>
                  {dialog.data.managed
                    ? tr("Delete this project, its files and conversations?")
                    : tr("Remove this project and its conversations? The folder stays on disk.")}
                </p>
                <p className="path">{dialog.data.path}</p>
                <button
                  className="danger"
                  onClick={() =>
                    call(async () =>
                      finishSelect(
                        await api("/api/projects/" + dialog.data.id, "DELETE"),
                      ),
                    )
                  }
                >
                  <Trash2 />
                  {tr("Delete")}
                </button>
              </>
            )}
            {dialog.type === "chat" && (
              <>
                <label>
                  {tr("Move to project")}
                  <select
                    value={project?.id || ""}
                    onChange={(e) =>
                      call(async () => {
                        await act("move", {
                          project_id: e.target.value || null,
                        });
                        close();
                      })
                    }
                  >
                    <option value="">{tr("No project")}</option>
                    {app.projects.map((p: any) => (
                      <option key={p.id} value={p.id}>
                        {p.name}
                      </option>
                    ))}
                  </select>
                </label>
                <div className="row">
                  <button onClick={() => call(() => act("undo"))}>
                    <History />
                    {tr("Undo last turn")}
                  </button>
                  <button
                    onClick={() =>
                      call(async () => finishSelect(await act("fork")))
                    }
                  >
                    <GitBranch />
                    {tr("Branch")}
                  </button>
                  <button onClick={() => setDialog({ type: "export" })}>
                    <Download />
                    {tr("Export")}
                  </button>
                  <button
                    className="danger"
                    onClick={() => setDialog({ type: "delete-chat" })}
                  >
                    <Trash2 />
                    {tr("Delete chat")}
                  </button>
                </div>
              </>
            )}
            {dialog.type === "delete-chat" && (
              <>
                <p>
                  {tr("Delete this conversation and its attachments?")}
                </p>
                <button
                  className="danger"
                  onClick={() =>
                    call(async () => {
                      await act("delete");
                      const next = await api("/api/state");
                      setSid(next.session_id);
                      await refresh();
                      close();
                    })
                  }
                >
                  {tr("Delete")}
                </button>
              </>
            )}
            {dialog.type === "confirm" && (
              <>
                <p>{dialog.data.message}</p>
                <div className="row">
                  <button
                    className="danger"
                    onClick={() =>
                      call(async () => {
                        await dialog.data.run();
                        close();
                      })
                    }
                  >
                    {dialog.data.confirmLabel || tr("Confirm")}
                  </button>
                  <button className="outline" onClick={close}>
                    {tr("Cancel")}
                  </button>
                </div>
              </>
            )}
            {dialog.type === "preview" && (
              <>
                <div className="preview-toolbar">
                  {/\.(py|exe|bat|cmd|ps1)$/i.test(dialog.file.name) && (
                    <button
                      className="positive"
                      onClick={() =>
                        call(() =>
                          api("/api/files/" + dialog.file.id + "/run", "POST"),
                        )
                      }
                    >
                      <Play />
                      {tr("Run")}
                    </button>
                  )}
                  <button
                    onClick={() =>
                      api(
                        "/api/files/" + dialog.file.id + "/open",
                        "POST",
                        {},
                      ).catch(error)
                    }
                  >
                    <ExternalLink />
                    {tr("Open file")}
                  </button>
                  <button
                    onClick={() =>
                      api("/api/files/" + dialog.file.id + "/open", "POST", {
                        folder: true,
                      }).catch(error)
                    }
                  >
                    <FolderOpen />
                    {tr("Open folder")}
                  </button>
                  <a
                    className="button"
                    href={dialog.file.url + "?download=true"}
                    download
                  >
                    <Download />
                    {tr("Download")}
                  </a>
                </div>
                {/\.html?$/i.test(dialog.file.name) ? (
                  <iframe
                    className="pdf-preview"
                    title={dialog.file.name}
                    sandbox="allow-scripts allow-forms allow-downloads"
                    src={
                      "/api/preview/" +
                      dialog.file.id +
                      "/" +
                      encodeURIComponent(dialog.file.path.split(/[\\/]/).at(-1))
                    }
                  />
                ) : imageFile(dialog.file) ? (
                  <img
                    className="large-image"
                    src={dialog.file.url}
                    alt={dialog.file.name}
                  />
                ) : dialog.file.name.toLowerCase().endsWith(".pdf") ? (
                  <iframe
                    className="pdf-preview"
                    title={dialog.file.name}
                    src={dialog.file.url}
                  />
                ) : (
                  <>
                    <pre className="document-preview">{content}</pre>
                    <div className="row">
                      <button
                        disabled={page <= 1}
                        onClick={() => setPage((p) => Math.max(1, p - 50))}
                      >
                        {tr("Previous range")}
                      </button>
                      <span>
                        {page}–{page + 49}
                      </span>
                      <button onClick={() => setPage((p) => p + 50)}>
                        {tr("Next range")}
                      </button>
                    </div>
                  </>
                )}
              </>
            )}
            {dialog.type === "export" && (
              <>
                <label>
                  {tr("Format")}
                  <select
                    value={format}
                    onChange={(e) => setFormat(e.target.value)}
                  >
                    <option value="pdf">PDF</option>
                    <option value="docx">Word</option>
                    <option value="md">Markdown</option>
                    <option value="jsonl">JSONL</option>
                  </select>
                </label>
                <button
                  className="positive"
                  onClick={() =>
                    call(async () =>
                      setDialog({
                        type: "preview",
                        file: await act("export", { format }),
                      }),
                    )
                  }
                >
                  <Download />
                  {tr("Export")}
                </button>
              </>
            )}
            {dialog.type === "library" && (
              <>
                <div className="library">
                  {library.map((file) => (
                    <div className="file-row" key={file.id}>
                      <FileText />
                      <button
                        onClick={() => setDialog({ type: "preview", file })}
                      >
                        {file.name}
                      </button>
                      <button
                        className="icon"
                        title={tr("Pin")}
                        onClick={() =>
                          call(() => act("pin", { path: file.path }))
                        }
                      >
                        <Pin />
                      </button>
                    </div>
                  ))}
                </div>
                <button
                  onClick={() =>
                    call(async () => {
                      const path = await pick(false);
                      if (path) await act("pin", { path });
                    })
                  }
                >
                  <Plus />
                  {tr("Pin a file")}
                </button>
              </>
            )}
            {dialog.type === "sources" && (
              <div className="sources">
                {detail?.research?.sources
                  ?.filter((s: any) => !dialog.data || s.id === dialog.data)
                  .map((s: any) => (
                    <section key={s.id}>
                      <h3>
                        [{s.id}] {s.title}
                      </h3>
                      <a href={s.url} target="_blank" rel="noreferrer">
                        {s.url}
                      </a>
                      <p className="muted">
                        {tr("Loaded")} ·{" "}
                        {new Date(s.fetched_at * 1000).toLocaleString()}
                      </p>
                      <pre>{s.content}</pre>
                    </section>
                  ))}
                {!dialog.data &&
                  detail?.research?.candidates
                    ?.filter(
                      (c: any) =>
                        !detail.research.sources.some(
                          (s: any) => s.url === c.url,
                        ),
                    )
                    .map((c: any) => (
                      <section key={c.url}>
                        <h3>{c.title}</h3>
                        <a href={c.url} target="_blank" rel="noreferrer">
                          {c.url}
                        </a>
                        <p>{tr("Found, not loaded")}</p>
                      </section>
                    ))}
              </div>
            )}
            {dialog.type === "checkpoints" && (
              <>
                <label>
                  {tr("New restore point")}
                  <input
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                  />
                </label>
                <button
                  className="positive"
                  onClick={() =>
                    call(() => act("checkpoint", { argument: name }))
                  }
                >
                  <Plus />
                  {tr("Create")}
                </button>
                {detail?.checkpoints?.map((cp: any) => (
                  <div className="file-row" key={cp.id}>
                    <History />
                    <div>
                      <strong>{cp.label}</strong>
                      <small>
                        {cp.files} {tr("files")} ·{" "}
                        {new Date(cp.created * 1000).toLocaleString()}
                      </small>
                    </div>
                    <button
                      className="icon"
                      aria-label={tr("Show changes")}
                      title={tr("Show changes since this restore point")}
                      onClick={() =>
                        call(async () =>
                          setDrift(
                            await api(
                              `/api/sessions/${sid}/checkpoint-changes?task_id=` +
                                encodeURIComponent(cp.id),
                            ),
                          ),
                        )
                      }
                    >
                      <GitCompare />
                    </button>
                    <button
                      disabled={cp.restored}
                      onClick={() =>
                        call(async () => {
                          const result = await act("restore", { id: cp.id });
                          if (result.errors?.length && window.confirm(tr("Some files changed after this checkpoint. Replace them with the saved versions?"))) {
                            const forced = await act("restore", { id: cp.id, force: true });
                            if (forced.errors?.length) error(forced.errors.join("\n"));
                          } else if (result.errors?.length)
                            error(result.errors.join("\n"));
                        })
                      }
                    >
                      {cp.restored
                        ? tr("Restored")
                        : tr("Restore")}
                    </button>
                  </div>
                ))}
                {drift && (
                  <>
                    <h3>
                      {tr("Changes since")} {drift.label || drift.task_id}
                    </h3>
                    {!drift.files?.length && (
                      <p className="muted">
                        {tr("Nothing changed since this restore point.")}
                      </p>
                    )}
                    {(drift.files || []).map((f: any) => (
                      <button
                        key={f.path}
                        className="file-diff-link"
                        title={tr("Show changes")}
                        onClick={() =>
                          setDialog({
                            type: "diff",
                            data: { path: f.path, task_id: drift.task_id },
                          })
                        }
                      >
                        <GitCompare />
                        {f.path}
                        <small>{tr(f.change)}</small>
                      </button>
                    ))}
                  </>
                )}
              </>
            )}
            {dialog.type === "queue-edit" && (
              <>
                <textarea
                  className="memory-editor"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                />
                <button
                  className="positive"
                  onClick={() =>
                    call(async () => {
                      await api("/api/queue/" + dialog.data.id, "PATCH", {
                        text: name,
                      });
                      await refresh();
                      close();
                    })
                  }
                >
                  <Save />
                  {tr("Save")}
                </button>
              </>
            )}
            {dialog.type === "skill-content" && (() => {
              const info = typeof dialog.data === "string" ? null : dialog.data?.skill;
              const rawContent = typeof dialog.data === "string" ? dialog.data : (dialog.data?.content || "");
              const files: string[] = typeof dialog.data === "string" ? ["SKILL.md"] : (dialog.data?.files || ["SKILL.md"]);
              const editable = Boolean(info?.editable);
              return (
                <div className="skill-viewer">
                  <div className="row skill-viewer-bar">
                    {files.length > 1 && (
                      <div className="row skill-file-tabs">
                        {files.map((fname) => (
                          <button
                            key={fname}
                            className={skillActiveFile === fname ? "selected" : ""}
                            onClick={() =>
                              call(async () => {
                                const value = await act("read_skill", {
                                  name: info.name,
                                  file: fname === "SKILL.md" ? undefined : fname,
                                });
                                setSkillActiveFile(fname);
                                setSkillDraft(value.content || "");
                                setDialog({
                                  type: "skill-content",
                                  data: {
                                    content: value.content,
                                    skill: value.skill || info,
                                    files: value.files || files,
                                  },
                                });
                              })
                            }
                          >
                            {fname}
                          </button>
                        ))}
                      </div>
                    )}
                    {editable && (
                      <button
                        onClick={() => {
                          if (!skillEditMode) setSkillDraft(rawContent);
                          setSkillEditMode(!skillEditMode);
                        }}
                      >
                        {skillEditMode ? tr("Preview") : tr("Edit")}
                      </button>
                    )}
                    {!editable && info && (
                      <button
                        onClick={() =>
                          call(async () => {
                            const res = await act("clone_skill", {
                              name: info.name,
                              scope: "user",
                            });
                            await refresh();
                            const value = await act("read_skill", { name: res.skill.name });
                            setSkillActiveFile("SKILL.md");
                            setSkillDraft(value.content || "");
                            setSkillEditMode(true);
                            setDialog({
                              type: "skill-content",
                              data: {
                                content: value.content,
                                skill: value.skill || res.skill,
                                files: value.files || ["SKILL.md"],
                              },
                            });
                          })
                        }
                      >
                        <Copy />
                        {tr("Clone to User skills")}
                      </button>
                    )}
                  </div>
                  {skillEditMode && editable && info ? (
                    <>
                      <textarea
                        className="memory-editor"
                        rows={18}
                        value={skillDraft}
                        onChange={(e) => setSkillDraft(e.target.value)}
                      />
                      <div className="row">
                        <button
                          className="positive"
                          disabled={busy}
                          onClick={() =>
                            call(async () => {
                              if (skillActiveFile === "SKILL.md") {
                                await act("save_skill", {
                                  mode: "update",
                                  name: info.name,
                                  scope: info.source,
                                  content: skillDraft,
                                });
                              } else {
                                await act("save_skill_file", {
                                  name: info.name,
                                  scope: info.source,
                                  file: skillActiveFile,
                                  content: skillDraft,
                                });
                              }
                              setToast(tr("Skill saved"));
                              await refresh();
                              setDialog({
                                type: "skill-content",
                                data: { content: skillDraft, skill: info, files },
                              });
                              setSkillEditMode(false);
                            })
                          }
                        >
                          <Save />
                          {tr("Save skill")}
                        </button>
                      </div>
                    </>
                  ) : (
                    <Markdown remarkPlugins={[remarkGfm]}>{rawContent}</Markdown>
                  )}
                </div>
              );
            })()}
            {dialog.type === "skill-create" && (
              <div className="skill-creator">
                <label>
                  {tr("Skill name (slug)")}
                  <input
                    placeholder="my-workflow"
                    value={newSkillName}
                    onChange={(e) => setNewSkillName(e.target.value)}
                  />
                </label>
                <label>
                  {tr("Scope")}
                  <select
                    value={newSkillScope}
                    onChange={(e) => setNewSkillScope(e.target.value)}
                  >
                    <option value="user">{tr("User skills")}</option>
                    {project && <option value="project">{tr("Project skills")}</option>}
                  </select>
                </label>
                <label>
                  {tr("Description (when to use)")}
                  <input
                    placeholder={tr("Short trigger description for the skill")}
                    value={newSkillDesc}
                    onChange={(e) => setNewSkillDesc(e.target.value)}
                  />
                </label>
                <div className="row skill-mode-checks">
                  <span className="muted">{tr("Work modes (optional)")}:</span>
                  {(["discussion", "research", "writing", "development", "computer"] as const).map((m) => (
                    <label key={m} className="inline-check">
                      <input
                        type="checkbox"
                        checked={newSkillModes.includes(m)}
                        onChange={(e) =>
                          setNewSkillModes((prev) =>
                            e.target.checked ? [...prev, m] : prev.filter((x) => x !== m),
                          )
                        }
                      />
                      {tr(m.charAt(0).toUpperCase() + m.slice(1))}
                    </label>
                  ))}
                </div>
                <label>
                  {tr("Skill instructions (Markdown)")}
                  <textarea
                    className="memory-editor"
                    rows={12}
                    value={newSkillBody}
                    onChange={(e) => setNewSkillBody(e.target.value)}
                  />
                </label>
                <div className="row">
                  <button
                    className="positive"
                    disabled={busy || !newSkillName.trim() || !newSkillDesc.trim() || !newSkillBody.trim()}
                    onClick={() =>
                      call(async () => {
                        const res = await act("save_skill", {
                          mode: "create",
                          name: newSkillName.trim(),
                          scope: newSkillScope,
                          description: newSkillDesc.trim(),
                          modes: newSkillModes,
                          content: newSkillBody,
                        });
                        setToast(tr("Skill saved") + ": " + res.skill.name);
                        await refresh();
                        setDialog({ type: "settings", section: "memory" });
                      })
                    }
                  >
                    <Save />
                    {tr("Save skill")}
                  </button>
                  <button onClick={() => setDialog({ type: "settings", section: "memory" })}>
                    {tr("Cancel")}
                  </button>
                </div>
              </div>
            )}
            {dialog.type === "process-output" && (
              <pre className="document-preview">{content}</pre>
            )}
            {dialog.type === "palette" && (
              <>
                <input
                  autoFocus
                  aria-label={tr("Go to")}
                  value={palette}
                  placeholder={tr("An action, or anything you wrote")}
                  onChange={(e) => setPalette(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key !== "Enter") return;
                    const first = (actions || []).filter((action: any) =>
                      action.label.toLowerCase().includes(palette.trim().toLowerCase()),
                    )[0];
                    if (first) {
                      close();
                      Promise.resolve(first.run()).catch(error);
                    }
                  }}
                />
                <div className="palette-list">
                  {(actions || [])
                    .filter((action: any) =>
                      action.label
                        .toLowerCase()
                        .includes(palette.trim().toLowerCase()),
                    )
                    .slice(0, 10)
                    .map((action: any) => (
                      <button
                        key={action.id}
                        onClick={() => {
                          close();
                          Promise.resolve(action.run()).catch(error);
                        }}
                      >
                        {action.label}
                      </button>
                    ))}
                </div>
                {paletteHits.length > 0 && (
                  <>
                    <h3>{tr("Found in your work")}</h3>
                    <div className="palette-list">
                      {paletteHits.slice(0, 10).map((item: any, index: number) => (
                        <button
                          key={"hit" + index}
                          onClick={() => {
                            if (item.open.what === "chat") {
                              setSid(item.open.session_id);
                              close();
                            } else if (item.open.what === "file")
                              setDialog({
                                type: "preview",
                                file: {
                                  id: item.open.path,
                                  name: item.title,
                                  path: item.open.path,
                                  url: "",
                                },
                              });
                            else if (item.open.what === "memory")
                              setDialog({ type: "settings", section: "memory" });
                            else setDialog({ type: "decisions" });
                          }}
                        >
                          <span>
                            {item.title}
                            <small>{tr(kindLabel(item.kind))}</small>
                          </span>
                        </button>
                      ))}
                    </div>
                  </>
                )}
              </>
            )}
            {dialog.type === "capabilities" && (
              <>
                <p className="muted">
                  {tr(
                    "Ask for these in your own words; the example is only a starting point.",
                  )}
                </p>
                <button
                  className="outline"
                  onClick={() => setEveryMode(!everyMode)}
                >
                  {everyMode ? tr("Only this mode") : tr("Show everything")}
                </button>
                {(capabilities?.categories || []).map((category: string) => {
                  const rows = (capabilities?.capabilities || []).filter(
                    (c: any) =>
                      c.category === category && (everyMode || c.available),
                  );
                  if (!rows.length) return null;
                  return (
                    <div key={category}>
                      <h3>{tr(CAPABILITY_CATEGORIES[category] || category)}</h3>
                      {rows.map((c: any) => (
                        <div className="file-row" key={c.id}>
                          <Lightbulb />
                          <div>
                            <strong>{tr(c.title)}</strong>
                            <small>{tr(c.summary)}</small>
                            <small>
                              {c.available
                                ? tr(c.example)
                                : tr("Available in another work mode") +
                                  ": " +
                                  modeLabel(app, c.modes[0], tr)}
                            </small>
                          </div>
                          {c.opens && c.available && (
                            <button
                              className="icon"
                              aria-label={tr("Open")}
                              title={tr("Open")}
                              onClick={() => openTarget(c.opens)}
                            >
                              <ExternalLink />
                            </button>
                          )}
                          <button
                            onClick={() =>
                              c.available
                                ? useExample(tr(c.example))
                                : call(async () => {
                                    await act("mode", { mode: c.modes[0] });
                                    await refresh();
                                    close();
                                  })
                            }
                          >
                            {c.available
                              ? tr("Use this")
                              : tr("Switch the chat to this mode")}
                          </button>
                        </div>
                      ))}
                    </div>
                  );
                })}
              </>
            )}
            {dialog.type === "diff" && (
              <>
                <div className="row">
                  <button
                    className={diffMode === "split" ? "positive" : "outline"}
                    onClick={() => setDiffMode("split")}
                  >
                    {tr("Side by side")}
                  </button>
                  <button
                    className={diffMode === "unified" ? "positive" : "outline"}
                    onClick={() => setDiffMode("unified")}
                  >
                    {tr("Unified")}
                  </button>
                  <span className="spacer" />
                  <button
                    className="danger"
                    disabled={!diff || diff.undone || diff.restorable === false}
                    onClick={() =>
                      call(async () => {
                        const result = await act("restore_file", {
                          path: dialog.data.path,
                          task_id: dialog.data.task_id,
                        });
                        if (
                          result?.errors?.length &&
                          window.confirm(
                            tr(
                              "The file changed after this task. Restore the original version anyway?",
                            ),
                          )
                        ) {
                          await act("restore_file", {
                            path: dialog.data.path,
                            task_id: dialog.data.task_id,
                            force: true,
                          });
                        }
                        const params = new URLSearchParams({
                          path: dialog.data.path,
                        });
                        if (dialog.data.task_id)
                          params.set("task_id", dialog.data.task_id);
                        setDiff(
                          await api(
                            "/api/sessions/" +
                              sid +
                              "/diff?" +
                              params,
                          ),
                        );
                      })
                    }
                  >
                    <History />
                    {tr("Restore this file")}
                  </button>
                </div>
                {diff?.changed_after && (
                  <p className="amber">
                    {tr(
                      "The file was changed after this task; restoring may overwrite newer edits.",
                    )}
                  </p>
                )}
                {diff?.binary && (
                  <p>{tr("Binary file; content preview is not available.")}</p>
                )}
                {!diff && <p>{tr("Loading…")}</p>}
                {diff && !diff.binary && (
                  <div className="diff-body">
                    <table className={"diff-table " + diffMode}>
                      <tbody>
                        {(diff.lines || []).map(
                          (line: any, index: number) =>
                            line.tag === "gap" ? (
                              <tr key={index} className="diff-gap">
                                <td colSpan={diffMode === "split" ? 4 : 3}>
                                  ⋯ {line.count}
                                </td>
                              </tr>
                            ) : diffMode === "split" ? (
                              <tr key={index}>
                                <td className="diff-num">{line.a ?? ""}</td>
                                <td
                                  className={
                                    "diff-side " +
                                    (line.tag === "-" ? "diff-del" : "")
                                  }
                                >
                                  {line.tag === "+" ? "" : line.text}
                                </td>
                                <td className="diff-num">{line.b ?? ""}</td>
                                <td
                                  className={
                                    "diff-side " +
                                    (line.tag === "+" ? "diff-add" : "")
                                  }
                                >
                                  {line.tag === "-" ? "" : line.text}
                                </td>
                              </tr>
                            ) : (
                              <tr key={index}>
                                <td className="diff-num">{line.a ?? ""}</td>
                                <td className="diff-num">{line.b ?? ""}</td>
                                <td
                                  className={
                                    "diff-side " +
                                    (line.tag === "+"
                                      ? "diff-add"
                                      : line.tag === "-"
                                        ? "diff-del"
                                        : "")
                                  }
                                >
                                  {line.tag === " " ? "" : line.tag}{" "}
                                  {line.text}
                                </td>
                              </tr>
                            ),
                        )}
                      </tbody>
                    </table>
                  </div>
                )}
              </>
            )}
            {dialog.type === "context-snapshot" && (
              <>
                <p>
                  {dialog.data.model} · {dialog.data.work_mode} ·{" "}
                  {new Date(dialog.data.created * 1000).toLocaleString()}
                </p>
                {dialog.data.memory.map((memory: any) => (
                  <section key={memory.scope}>
                    <h3>
                      {memory.scope} · {memory.sha256.slice(0, 10)}
                    </h3>
                    <Markdown remarkPlugins={[remarkGfm]}>
                      {memory.content}
                    </Markdown>
                  </section>
                ))}
              </>
            )}
            {dialog.type === "decisions" && (
              <DecisionEditor
                items={detail?.decisions || []}
                tr={tr}
                enabled={!!project}
                save={(value: any) => call(() => act("decision", value))}
                openChat={(id: string) => {
                  setSid(id);
                  close();
                }}
              />
            )}
            {busy && (
              <div className="busy">
                <LoaderCircle className="spin" />
                {tr("Working…")}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
