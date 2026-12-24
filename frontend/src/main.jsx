import React, { useCallback, useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Activity, AlertTriangle, CheckCircle2, Clapperboard, Clock3,
  Cpu, Download, Film, HardDrive, History, LoaderCircle, Play,
  RefreshCw, Settings2, ShieldAlert, Sparkles, Video, WandSparkles,
  XCircle
} from "lucide-react";
import "./style.css";

const API = import.meta.env.VITE_API_URL || "";
const MODEL_ID = "cogvideox-2b";
const TERMINAL = new Set(["completed", "failed", "interrupted"]);

const STYLES = {
  "3d_story": "High-quality stylized 3D cartoon animation, expressive rounded characters, colorful cinematic environment, soft global illumination, consistent character design, vertical mobile framing.",
  "stickman_comedy": "Clean 2D stick figure animation, bold readable silhouettes, simple expressive faces, smooth squash-and-stretch motion, uncluttered backgrounds, visual comedy timing.",
  "stickman_history": "Colorful 2D stick figure historical explainer, expressive simple characters, illustrated period-appropriate locations and props, clean outlines, educational animation aesthetic."
};

function describeError(detail, fallback) {
  if (Array.isArray(detail)) {
    return detail.map(item => {
      const location = Array.isArray(item.loc) ? item.loc.join(" → ") : "Input";
      return location + ": " + (item.msg || "Invalid value");
    }).join(" | ");
  }
  if (typeof detail === "string") return detail;
  if (detail && typeof detail === "object") {
    const reasons = detail.reasons || [];
    return [detail.message, ...reasons].filter(Boolean).join(" ");
  }
  return fallback;
}

function formatBytes(bytes) {
  if (!Number.isFinite(bytes) || bytes <= 0) return "0 GB";
  return (bytes / (1024 ** 3)).toFixed(1) + " GB";
}

function App() {
  const [engine, setEngine] = useState(null);
  const [topic, setTopic] = useState("A farmer discovers a strange seed");
  const [style, setStyle] = useState("3d_story");
  const [duration, setDuration] = useState(30);
  const [storyboard, setStoryboard] = useState(null);
  const [plannerBusy, setPlannerBusy] = useState(false);
  const [prompt, setPrompt] = useState("");
  const [negative, setNegative] = useState("low quality, flicker, distortion, text, watermark");
  const [seed, setSeed] = useState("");
  const [steps, setSteps] = useState(30);
  const [job, setJob] = useState(null);
  const [jobs, setJobs] = useState([]);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const jobTimer = useRef(null);
  const engineTimer = useRef(null);

  const api = useCallback(async (path, options = {}) => {
    const response = await fetch(API + path, options);
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(describeError(data.detail, "Request failed (" + response.status + ")"));
    }
    return data;
  }, []);

  const refreshEngine = useCallback(async () => {
    try {
      const value = await api("/api/engine/status");
      setEngine(value);
      return value;
    } catch (e) {
      setError(e.message);
      return null;
    }
  }, [api]);

  const refreshJobs = useCallback(async () => {
    try {
      const value = await api("/api/jobs?limit=12");
      setJobs(value.jobs || []);
      return value.jobs || [];
    } catch (e) {
      setError(e.message);
      return [];
    }
  }, [api]);

  const stopJobPolling = useCallback(() => {
    if (jobTimer.current) {
      clearInterval(jobTimer.current);
      jobTimer.current = null;
    }
  }, []);

  const pollJob = useCallback(async id => {
    try {
      const value = await api("/api/jobs/" + id);
      setJob(value);
      if (TERMINAL.has(value.status)) {
        stopJobPolling();
        await refreshJobs();
        if (value.status === "failed") setError(value.error || "Video generation failed.");
      }
    } catch (e) {
      setError(e.message);
    }
  }, [api, refreshJobs, stopJobPolling]);

  const startJobPolling = useCallback(id => {
    stopJobPolling();
    pollJob(id);
    jobTimer.current = setInterval(() => pollJob(id), 2500);
  }, [pollJob, stopJobPolling]);

  useEffect(() => {
    let alive = true;
    async function initialise() {
      const [status, recent] = await Promise.all([refreshEngine(), refreshJobs()]);
      if (!alive) return;
      const running = recent.find(item => !TERMINAL.has(item.status));
      if (running) {
        setJob(running);
        startJobPolling(running.job_id);
      } else if (recent.length) {
        setJob(recent[0]);
      }
      if (status?.preview_only) {
        setNotice("Browser preview is ready. Video model execution is disabled in this cloud workspace.");
      }
    }
    initialise();
    engineTimer.current = setInterval(refreshEngine, 10000);
    return () => {
      alive = false;
      stopJobPolling();
      if (engineTimer.current) clearInterval(engineTimer.current);
    };
  }, [refreshEngine, refreshJobs, startJobPolling, stopJobPolling]);

  async function buildStoryboard() {
    setPlannerBusy(true);
    setError("");
    setNotice("");
    try {
      const result = await api("/api/storyboard", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ topic, style, duration: Number(duration) })
      });
      setStoryboard(result);
      setNotice(result.notice);
    } catch (e) {
      setError(e.message);
    } finally {
      setPlannerBusy(false);
    }
  }

  async function setupEngine() {
    setBusy("setup");
    setError("");
    setNotice("");
    try {
      const result = await api("/api/engine/setup", { method: "POST" });
      setNotice(result.message);
      await refreshEngine();
      if (engineTimer.current) clearInterval(engineTimer.current);
      engineTimer.current = setInterval(refreshEngine, 4000);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy("");
    }
  }

  async function generateSingle() {
    if (!prompt.trim()) {
      setError("Write a scene prompt first.");
      return;
    }
    setBusy("clip");
    setError("");
    setNotice("");
    try {
      const result = await api("/api/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          prompt: STYLES[style] + " " + prompt.trim(),
          negative_prompt: negative,
          seed: seed.trim() ? Number(seed) : null,
          width: 720,
          height: 480,
          frames: 48,
          steps: Number(steps)
        })
      });
      setJob(result);
      setBusy("");
      startJobPolling(result.job_id);
      await refreshJobs();
    } catch (e) {
      setError(e.message);
      setBusy("");
    }
  }

  async function generateStory() {
    if (!storyboard?.scenes?.length) return;
    setBusy("story");
    setError("");
    setNotice("");
    try {
      const result = await api("/api/generate-story", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          scenes: storyboard.scenes.map(scene => ({
            label: scene.label,
            prompt: scene.prompt,
            seconds: scene.seconds
          })),
          negative_prompt: negative,
          seed: seed.trim() ? Number(seed) : null,
          width: 480,
          height: 720,
          steps: Number(steps)
        })
      });
      setJob(result);
      setBusy("");
      startJobPolling(result.job_id);
      await refreshJobs();
    } catch (e) {
      setError(e.message);
      setBusy("");
    }
  }

  function openJob(item) {
    setJob(item);
    if (!TERMINAL.has(item.status)) startJobPolling(item.job_id);
    else stopJobPolling();
  }

  const previewOnly = Boolean(engine?.preview_only);
  const ready = Boolean(engine?.ready_for_generation);
  const compatibility = engine?.compatibility || {};
  const hardware = compatibility.hardware || {};
  const accelerator = hardware.accelerator || {};
  const model = engine?.model || {};
  const setup = engine?.setup || {};
  const setupInProgress = ["preparing_runtime", "installing_runtime", "downloading", "verifying"].includes(setup.status || model.status);
  const blocked = !compatibility.compatible;
  const engineLabel = previewOnly
    ? "BROWSER PREVIEW"
    : ready
      ? "VIDEO ENGINE READY"
      : blocked
        ? "HARDWARE CHECK REQUIRED"
        : setupInProgress
          ? "SETTING UP VIDEO ENGINE"
          : "VIDEO ENGINE NOT INSTALLED";

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark"><WandSparkles /></div>
          <div>NEURAL<span>STUDIO</span><small>AI VIDEO WORKSPACE</small></div>
        </div>
        <div className="side-label">WORKSPACE</div>
        <div className="side-item active"><Clapperboard /> Video studio</div>
        <div className="side-bottom">
          <HardDrive />
          <div>{previewOnly ? "Browser preview" : "Local generation"}
            <small>{previewOnly ? "Storyboard mode only" : "Open-weight model runtime"}</small>
          </div>
        </div>
      </aside>

      <main className="main">
        <header className="topbar">
          <div>
            <div className="eyebrow">STORY PLANNER · DIRECT AI INFERENCE</div>
            <h1>Make your next <em>story.</em></h1>
            <p>One studio for story planning, model setup and video rendering.</p>
          </div>
          <button className="icon-button" onClick={refreshEngine} title="Refresh engine status">
            <RefreshCw size={17} />
          </button>
        </header>

        <div className="status-strip">
          <span className={"status-dot " + (ready ? "good" : "bad")} />
          <b>{engineLabel}</b>
          <span>{engine?.message || "Checking Neural Studio engine…"}</span>
          <small>{previewOnly ? "Codespaces" : "Direct local engine"}</small>
        </div>

        <div className="columns">
          <section className="column">
            <div className="panel">
              <div className="panel-heading">
                <div><span className="step">01 / VIDEO BRIEF</span><h2>Build your story</h2></div>
                <Sparkles />
              </div>

              <label>VISUAL FORMAT</label>
              <select value={style} onChange={e => { setStyle(e.target.value); setStoryboard(null); }}>
                <option value="3d_story">3D cartoon story</option>
                <option value="stickman_comedy">Stickman comedy</option>
                <option value="stickman_history">Stickman history explainer</option>
              </select>

              <label>STORY TOPIC</label>
              <input value={topic} onChange={e => setTopic(e.target.value)} placeholder="What should the video be about?" />

              <div className="row-fields story-settings">
                <div>
                  <label>VIDEO LENGTH</label>
                  <select value={duration} onChange={e => setDuration(Number(e.target.value))}>
                    <option value={15}>15 seconds</option>
                    <option value={20}>20 seconds</option>
                    <option value={25}>25 seconds</option>
                    <option value={30}>30 seconds</option>
                  </select>
                </div>
                <div>
                  <label>QUALITY STEPS</label>
                  <select value={steps} onChange={e => setSteps(Number(e.target.value))}>
                    <option value={20}>Fast · 20</option>
                    <option value={30}>Balanced · 30</option>
                    <option value={40}>Detailed · 40</option>
                  </select>
                </div>
              </div>

              <button className="secondary" disabled={plannerBusy || !topic.trim()} onClick={buildStoryboard}>
                {plannerBusy ? <LoaderCircle className="spin" /> : <Clapperboard size={16} />}
                Build five-scene storyboard
              </button>

              {storyboard && (
                <div className="storyboard">
                  <div className="storyboard-title">
                    <b>{storyboard.title}</b>
                    <small>{storyboard.scenes.length} SCENES · {storyboard.duration_seconds}s</small>
                  </div>
                  {storyboard.scenes.map((scene, index) => (
                    <div className="story-scene" key={scene.id}>
                      <div>
                        <b>{String(index + 1).padStart(2, "0")} · {scene.label}</b>
                        <small>{scene.seconds}s · {scene.narration || "Silent visual beat"}</small>
                      </div>
                      <button type="button" onClick={() => setPrompt(scene.prompt)}>Use prompt</button>
                    </div>
                  ))}
                  {storyboard.voiceover_script && (
                    <details className="voiceover-preview">
                      <summary>Review draft voiceover</summary>
                      <p>{storyboard.voiceover_script}</p>
                    </details>
                  )}
                  <p className="note">{storyboard.notice}</p>
                  <button className="primary" disabled={!ready || !!busy} onClick={generateStory}>
                    {busy === "story" ? <LoaderCircle className="spin" /> : <Play size={17} />}
                    Generate complete story
                  </button>
                  {!ready && (
                    <p className="inline-warning">
                      <AlertTriangle size={15} />
                      {previewOnly
                        ? "Video generation is disabled in browser preview."
                        : blocked
                          ? "This computer does not meet the model's hardware requirements."
                          : "Set up the Neural Studio video engine first."}
                    </p>
                  )}
                </div>
              )}

              <label>SINGLE-SCENE PROMPT</label>
              <textarea rows="6" value={prompt} onChange={e => setPrompt(e.target.value)} placeholder="Describe the action, character, location, lighting and camera movement…" />
              <label>NEGATIVE PROMPT</label>
              <textarea rows="2" value={negative} onChange={e => setNegative(e.target.value)} />
              <label>RANDOM SEED <span className="muted">(blank = random)</span></label>
              <input value={seed} onChange={e => setSeed(e.target.value)} placeholder="Random" inputMode="numeric" />
              <button className="primary" disabled={!ready || !!busy} onClick={generateSingle}>
                {busy === "clip" ? <LoaderCircle className="spin" /> : <Play size={17} />}
                Generate one scene
              </button>
            </div>

            <div className="panel">
              <div className="panel-heading">
                <div><span className="step">02 / OUTPUT</span><h2>Generation result</h2></div>
                <Film />
              </div>
              {!job ? (
                <div className="empty">Your video preview, progress and export link will appear here.</div>
              ) : (
                <div className="job">
                  <div className="job-line">
                    <b>{String(job.status || "unknown").toUpperCase()}</b>
                    <span>Seed: {job.seed ?? "Random"}</span>
                  </div>
                  <div className={"progress " + (job.status === "running" || job.status === "queued" ? "loading" : "")}>
                    <i style={{ width: (job.progress || (job.status === "running" ? 3 : 0)) + "%" }} />
                  </div>
                  {job.scene_total && (
                    <small>Scenes: {job.scenes_completed || 0} / {job.scene_total}
                      {job.current_scene ? " · " + job.current_scene : ""}
                    </small>
                  )}
                  {job.current_step && <small>Diffusion steps: {job.current_step} / {job.total_steps}</small>}
                  <small>Job ID: {job.job_id}</small>
                  <small>Model: {job.model_id || MODEL_ID}</small>
                  {job.generated_duration_seconds && <small>Generated duration: {job.generated_duration_seconds}s</small>}
                  {job.status === "completed" && job.video_url && (
                    <div className="video-result">
                      <video controls playsInline preload="metadata" src={API + job.video_url} />
                      <a href={API + job.video_url} download><Download size={15} /> Save generated video</a>
                      <p className="muted">Model output is currently video-only. Voiceover and subtitles are not included yet.</p>
                    </div>
                  )}
                  {job.status === "queued" && <p className="muted">Waiting for the local model runtime…</p>}
                  {job.status === "running" && <p className="muted">CogVideoX is generating frames. Progress is reported from the model's diffusion steps.</p>}
                  {job.status === "interrupted" && <p className="inline-warning">The server restarted before this job finished. Submit it again.</p>}
                  {job.status === "failed" && <p className="job-error">{job.error || "The model runtime reported a failure."}</p>}
                </div>
              )}
            </div>
          </section>

          <section className="column">
            <div className="panel engine-panel">
              <div className="panel-heading">
                <div><span className="step">03 / NEURAL STUDIO ENGINE</span><h2>Model and runtime</h2></div>
                <Cpu />
              </div>
              <div className="model-card">
                <div className="model-symbol"><Video /></div>
                <div className="model-copy">
                  <b>{model.model?.name || "CogVideoX 2B"}</b>
                  <small>Open weights · Apache-2.0 · Text-to-video</small>
                </div>
                <span className={"model-state " + (model.installed ? "installed" : setupInProgress ? "working" : "missing")}>
                  {model.installed ? "INSTALLED" : setupInProgress ? "SETTING UP" : "NOT INSTALLED"}
                </span>
              </div>

              <div className="hardware-grid">
                <div className="hardware-stat">
                  <span><Cpu size={14} /> GPU VRAM</span>
                  <b>{accelerator.vram_gb != null ? accelerator.vram_gb + " GB" : "Not detected"}</b>
                  <small>{accelerator.name ? accelerator.name + " · target 16 GB" : "Target: 16 GB"}</small>
                </div>
                <div className="hardware-stat">
                  <span><Activity size={14} /> System RAM</span>
                  <b>{hardware.ram_gb != null ? hardware.ram_gb + " GB" : "Not detected"}</b>
                  <small>Target: 32 GB</small>
                </div>
                <div className="hardware-stat">
                  <span><HardDrive size={14} /> Free storage</span>
                  <b>{hardware.free_disk_gb != null ? hardware.free_disk_gb + " GB" : "Not detected"}</b>
                  <small>Target: 40 GB</small>
                </div>
                <div className="hardware-stat">
                  <span><Settings2 size={14} /> Runtime</span>
                  <b>{accelerator.backend || "Not installed"}</b>
                  <small>{accelerator.runtime_installed ? "Ready" : "Needs setup"}</small>
                </div>
              </div>

              {previewOnly ? (
                <div className="compatibility-blocked">
                  <ShieldAlert size={18} />
                  <div>
                    <b>Browser preview mode</b>
                    <p>Storyboard planning works here. Model installation and local video inference are disabled in Codespaces preview.</p>
                  </div>
                </div>
              ) : blocked ? (
                <div className="compatibility-blocked">
                  <ShieldAlert size={18} />
                  <div>
                    <b>Model setup blocked by hardware check</b>
                    {(compatibility.reasons || []).map((reason, index) => <p key={index}>{reason}</p>)}
                  </div>
                </div>
              ) : ready ? (
                <div className="compatibility-ready"><CheckCircle2 size={17} /> Video engine is ready for generation.</div>
              ) : (
                <div className="setup-progress">
                  <div className="job-line"><b>{setup.status || model.status || "NOT INSTALLED"}</b><span>{model.progress || setup.progress || 0}%</span></div>
                  <div className="progress"><i style={{ width: (model.progress || setup.progress || 0) + "%" }} /></div>
                  <p>{setup.message || model.message || "Install the direct model runtime and its open weights."}</p>
                  {setup.error && <p className="job-error">{setup.error}</p>}
                </div>
              )}

              <button className="primary" disabled={previewOnly || blocked || ready || setupInProgress || busy === "setup"} onClick={setupEngine}>
                {busy === "setup" || setupInProgress ? <LoaderCircle className="spin" /> : <Download size={16} />}
                {setupInProgress ? "Setting up engine…" : model.installed && !ready ? "Finish runtime setup" : "Install Neural Studio engine"}
              </button>
              <p className="note">
                One setup action installs the compatible runtime and downloads approximately 13.8 GB of model files. Neural Studio does not use ComfyUI or exported workflow JSON in this engine.
              </p>
              <a className="model-link" href={model.model?.model_card || "https://huggingface.co/zai-org/CogVideoX-2b"} target="_blank" rel="noreferrer">
                View model card and license
              </a>
            </div>

            <div className="panel history-panel">
              <div className="panel-heading">
                <div><span className="step">04 / RECENT JOBS</span><h2>Generation history</h2></div>
                <History />
              </div>
              {jobs.length === 0 ? (
                <div className="empty">No generation jobs yet.</div>
              ) : (
                <div className="history-list">
                  {jobs.map(item => (
                    <button
                      className={"history-item " + (job?.job_id === item.job_id ? "selected" : "")}
                      key={item.job_id}
                      onClick={() => openJob(item)}
                    >
                      <span className="history-icon">
                        {item.status === "completed" ? <CheckCircle2 /> : item.status === "failed" || item.status === "interrupted" ? <XCircle /> : <Clock3 />}
                      </span>
                      <span className="history-copy">
                        <b>{item.kind === "story" ? "Story" : "Single scene"}</b>
                        <small>{new Date((item.updated_at || item.created_at) * 1000).toLocaleString()}</small>
                      </span>
                      <span className={"history-status " + item.status}>{item.status}</span>
                    </button>
                  ))}
                </div>
              )}
            </div>
          </section>
        </div>

        {notice && <div className="toast success"><CheckCircle2 />{notice}<button onClick={() => setNotice("")} aria-label="Dismiss"><XCircle size={15} /></button></div>}
        {error && <div className="toast error"><AlertTriangle />{error}<button onClick={() => setError("")}>Dismiss</button></div>}
        <footer>NEURAL STUDIO <span>DIRECT DIFFUSERS · OPEN WEIGHTS · LOCAL OUTPUTS</span></footer>
      </main>
    </div>
  );
}

createRoot(document.getElementById("root")).render(<App />);
