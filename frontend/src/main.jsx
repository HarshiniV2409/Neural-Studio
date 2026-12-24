import React, { useCallback, useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Activity, AlertCircle, AlertTriangle, CheckCircle2, ChevronDown,
  Clapperboard, Clock3, Download, FileJson, Film, HardDrive,
  History, LoaderCircle, Play, RefreshCw, Settings2, Sparkles,
  Upload, WandSparkles, XCircle
} from "lucide-react";
import "./style.css";

const API = import.meta.env.VITE_API_URL || "";
const TERMINAL = new Set(["completed", "failed", "interrupted"]);

const PRESETS = {
  "3d_story": "High-quality stylized 3D cartoon animation, expressive rounded characters, colorful cinematic environment, soft global illumination, consistent character design, vertical mobile framing.",
  "stickman_comedy": "Clean 2D stick figure animation, bold readable silhouettes, simple expressive faces, smooth squash-and-stretch motion, uncluttered backgrounds, visual comedy timing.",
  "stickman_history": "Colorful 2D stick figure historical explainer, expressive simple characters, illustrated period-appropriate locations and props, clean outlines, educational animation aesthetic."
};

function errorMessage(detail, fallback) {
  if (Array.isArray(detail)) {
    return detail.map(item => {
      const location = Array.isArray(item.loc) ? item.loc.join(" → ") : "Input";
      return location + ": " + (item.msg || "Invalid value");
    }).join(" | ");
  }
  if (typeof detail === "string") return detail;
  if (detail && typeof detail === "object") return JSON.stringify(detail);
  return fallback;
}

function App() {
  const [status, setStatus] = useState(null);
  const [topic, setTopic] = useState("A farmer discovers a strange seed");
  const [style, setStyle] = useState("3d_story");
  const [duration, setDuration] = useState(45);
  const [fps, setFps] = useState(24);
  const [storyboard, setStoryboard] = useState(null);
  const [plannerBusy, setPlannerBusy] = useState(false);
  const [prompt, setPrompt] = useState("");
  const [negative, setNegative] = useState("low quality, flicker, distortion, text, watermark");
  const [width, setWidth] = useState(480);
  const [height, setHeight] = useState(832);
  const [frames, setFrames] = useState(49);
  const [seed, setSeed] = useState("");
  const [job, setJob] = useState(null);
  const [jobs, setJobs] = useState([]);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [workflowFile, setWorkflowFile] = useState(null);
  const [bindings, setBindings] = useState({
    prompt: { node_id: "", input_name: "text" },
    negative_prompt: { node_id: "", input_name: "text" },
    seed: { node_id: "", input_name: "seed" },
    width: { node_id: "", input_name: "width" },
    height: { node_id: "", input_name: "height" },
    frames: { node_id: "", input_name: "length" }
  });

  const fileInput = useRef(null);
  const jobTimer = useRef(null);
  const statusTimer = useRef(null);

  const api = useCallback(async (path, options = {}) => {
    const response = await fetch(API + path, options);
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(errorMessage(data.detail, "Request failed (" + response.status + ")"));
    }
    return data;
  }, []);

  const refreshStatus = useCallback(async () => {
    try {
      const data = await api("/api/engine/status");
      setStatus(data);
      return data;
    } catch (e) {
      setError(e.message);
      return null;
    }
  }, [api]);

  const refreshJobs = useCallback(async () => {
    try {
      const data = await api("/api/jobs?limit=12");
      setJobs(data.jobs || []);
      return data.jobs || [];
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

  const pollJob = useCallback(async (jobId) => {
    try {
      const data = await api("/api/jobs/" + jobId);
      setJob(data);
      if (TERMINAL.has(data.status)) {
        stopJobPolling();
        await refreshJobs();
        if (data.status === "failed") setError(data.error || "Generation failed.");
        if (data.status === "interrupted") setNotice("This job stopped because the backend restarted. Submit it again.");
      }
    } catch (e) {
      setError(e.message);
    }
  }, [api, refreshJobs, stopJobPolling]);

  const startJobPolling = useCallback((jobId) => {
    stopJobPolling();
    pollJob(jobId);
    jobTimer.current = setInterval(() => pollJob(jobId), 2500);
  }, [pollJob, stopJobPolling]);

  useEffect(() => {
    let active = true;
    async function initialise() {
      const [engine, recentJobs] = await Promise.all([refreshStatus(), refreshJobs()]);
      if (!active) return;
      const ongoing = recentJobs.find(item => !TERMINAL.has(item.status));
      if (ongoing) {
        setJob(ongoing);
        startJobPolling(ongoing.job_id);
      } else if (recentJobs.length) {
        setJob(recentJobs[0]);
      }
      if (engine?.preview_only) {
        setNotice("Preview mode is ready. Video generation needs a compatible local GPU host.");
      }
    }
    initialise();
    statusTimer.current = setInterval(refreshStatus, 15000);
    return () => {
      active = false;
      stopJobPolling();
      if (statusTimer.current) clearInterval(statusTimer.current);
    };
  }, [refreshStatus, refreshJobs, startJobPolling, stopJobPolling]);

  function updateBinding(key, field, value) {
    setBindings(current => ({
      ...current,
      [key]: { ...current[key], [field]: value }
    }));
  }

  async function makeStoryboard() {
    setPlannerBusy(true);
    setError("");
    setNotice("");
    try {
      const board = await api("/api/storyboard", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ topic, style, duration: Number(duration) })
      });
      setStoryboard(board);
      setNotice(board.notice);
    } catch (e) {
      setError(e.message);
    } finally {
      setPlannerBusy(false);
    }
  }

  async function autoDetectWorkflow(fileOverride) {
    const selectedFile = fileOverride || workflowFile;
    if (!selectedFile) {
      setError("Choose an API-format workflow JSON first.");
      return;
    }
    setBusy("detect");
    setError("");
    setNotice("");
    try {
      const workflow = JSON.parse(await selectedFile.text());
      const result = await api("/api/engine/workflow/inspect", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ workflow })
      });
      const suggestions = result.suggested_bindings || {};
      setBindings(current => {
        const next = { ...current };
        for (const [key, value] of Object.entries(suggestions)) {
          if (!next[key]?.node_id?.trim()) next[key] = value;
        }
        return next;
      });
      const detected = Object.keys(suggestions).length;
      const unresolved = [
        ...(result.ambiguous_fields || []),
        ...(result.missing_fields || [])
      ];
      setNotice(
        "Detected " + detected + " workflow inputs." +
        (unresolved.length ? " Review unresolved fields: " + unresolved.join(", ") + "." : " All supported inputs were identified.")
      );
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy("");
    }
  }

  async function saveWorkflow() {
    if (!workflowFile) {
      setError("Choose a ComfyUI API-format workflow JSON first.");
      return;
    }
    setBusy("workflow");
    setError("");
    setNotice("");
    try {
      const workflow = JSON.parse(await workflowFile.text());
      const compact = Object.fromEntries(
        Object.entries(bindings).filter(([key, value]) => key === "prompt" || value.node_id.trim())
      );
      const result = await api("/api/engine/workflow", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ workflow, bindings: compact })
      });
      setNotice(result.message || "Workflow saved.");
      await refreshStatus();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy("");
    }
  }

  async function generateClip() {
    if (!prompt.trim()) {
      setError("Write a video prompt first.");
      return;
    }
    setBusy("clip");
    setError("");
    setNotice("");
    try {
      const data = await api("/api/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          prompt: PRESETS[style] + " " + prompt.trim(),
          negative_prompt: negative,
          width: Number(width),
          height: Number(height),
          frames: Number(frames),
          seed: seed.trim() ? Number(seed) : null
        })
      });
      setJob(data);
      setBusy("");
      startJobPolling(data.job_id);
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
      const data = await api("/api/generate-story", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          scenes: storyboard.scenes.map(scene => ({
            label: scene.label,
            prompt: scene.prompt,
            seconds: scene.seconds
          })),
          negative_prompt: negative,
          width: Number(width),
          height: Number(height),
          fps: Number(fps),
          seed: seed.trim() ? Number(seed) : null
        })
      });
      setJob(data);
      setBusy("");
      startJobPolling(data.job_id);
      await refreshJobs();
    } catch (e) {
      setError(e.message);
      setBusy("");
    }
  }

  function openPreviousJob(selected) {
    setJob(selected);
    if (!TERMINAL.has(selected.status)) {
      startJobPolling(selected.job_id);
    } else {
      stopJobPolling();
    }
  }

  const previewOnly = Boolean(status?.preview_only);
  const engineReady = Boolean(status?.ready_for_submission);
  const statusLabel = previewOnly
    ? "BROWSER PREVIEW"
    : status?.online
      ? status?.api_accessible ? "ENGINE ONLINE" : "ENGINE RESTRICTED"
      : "ENGINE OFFLINE";

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark"><WandSparkles /></div>
          <div>NEURAL<span>STUDIO</span><small>LOCAL VIDEO WORKSPACE</small></div>
        </div>
        <div className="side-label">WORKSPACE</div>
        <div className="side-item active"><Clapperboard /> Video studio</div>
        <div className="side-bottom">
          <HardDrive />
          <div>{previewOnly ? "Cloud preview workspace" : "Local workspace"}
            <small>{previewOnly ? "Video inference is disabled here" : "Models and exports stay local"}</small>
          </div>
        </div>
      </aside>

      <main className="main">
        <header className="topbar">
          <div>
            <div className="eyebrow">STORY PLANNER · LOCAL VIDEO ENGINE</div>
            <h1>Make your next <em>story.</em></h1>
            <p>{previewOnly
              ? "Explore storyboards in browser preview. Video generation needs a GPU host."
              : "Plan a sequence, render the scenes, and assemble a finished video."}</p>
          </div>
          <button className="icon-button" onClick={refreshStatus} title="Refresh engine status">
            <RefreshCw size={17} />
          </button>
        </header>

        <div className="status-strip">
          <span className={"status-dot " + (status?.online && status?.api_accessible ? "good" : "bad")} />
          <b>{statusLabel}</b>
          <span>{status?.message || "Checking the video engine…"}</span>
          <small>{previewOnly ? "Codespaces" : status?.server || "127.0.0.1:8188"}</small>
        </div>

        <div className="columns">
          <section className="column">
            <div className="panel">
              <div className="panel-heading">
                <div><span className="step">01 / VIDEO BRIEF</span><h2>Build your story</h2></div>
                <WandSparkles />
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
                  <label>TARGET LENGTH</label>
                  <select value={duration} onChange={e => setDuration(Number(e.target.value))}>
                    <option value={30}>30 seconds</option>
                    <option value={45}>45 seconds</option>
                    <option value={60}>60 seconds</option>
                    <option value={90}>90 seconds</option>
                    <option value={120}>2 minutes</option>
                  </select>
                </div>
                <div>
                  <label>FRAME RATE</label>
                  <select value={fps} onChange={e => setFps(Number(e.target.value))}>
                    <option value={24}>24 FPS</option>
                    <option value={25}>25 FPS</option>
                    <option value={30}>30 FPS</option>
                  </select>
                </div>
              </div>

              <button className="secondary" disabled={plannerBusy || !topic.trim()} onClick={makeStoryboard}>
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
                  <button className="primary" disabled={!engineReady || !!busy} onClick={generateStory}>
                    {busy === "story" ? <LoaderCircle className="spin" /> : <Play size={17} />}
                    Generate complete story
                  </button>
                  {!engineReady && (
                    <p className="inline-warning">
                      <AlertTriangle size={15} />
                      {previewOnly
                        ? "Preview mode cannot run video models."
                        : "Start the local engine and configure a valid video workflow."}
                    </p>
                  )}
                </div>
              )}

              <label>SINGLE-SCENE PROMPT</label>
              <textarea rows="6" value={prompt} onChange={e => setPrompt(e.target.value)} placeholder="Describe one shot, character action, location, lighting and camera movement…" />
              <label>NEGATIVE PROMPT</label>
              <textarea rows="2" value={negative} onChange={e => setNegative(e.target.value)} />
              <div className="row-fields">
                <div><label>WIDTH</label><input type="number" min="256" max="1920" value={width} onChange={e => setWidth(e.target.value)} /></div>
                <div><label>HEIGHT</label><input type="number" min="256" max="1920" value={height} onChange={e => setHeight(e.target.value)} /></div>
                <div><label>FRAMES</label><input type="number" min="9" max="241" value={frames} onChange={e => setFrames(e.target.value)} /></div>
              </div>
              <label>SEED <span className="muted">(blank = random)</span></label>
              <input value={seed} onChange={e => setSeed(e.target.value)} placeholder="Random" inputMode="numeric" />
              <button className="primary" disabled={!engineReady || !!busy} onClick={generateClip}>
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
                <div className="empty">Your generated video and job status will appear here.</div>
              ) : (
                <div className="job">
                  <div className="job-line">
                    <b>{String(job.status || "unknown").toUpperCase()}</b>
                    <span>Seed: {job.seed ?? "Random"}</span>
                  </div>
                  <div className={"progress " + (job.status === "running" || job.status === "queued" ? "loading" : "")}>
                    <i style={{ width: (job.progress || (job.status === "running" ? 4 : 0)) + "%" }} />
                  </div>
                  {job.scene_total && (
                    <small>Scenes: {job.scenes_completed || 0} / {job.scene_total}
                      {job.current_scene ? " · " + job.current_scene : ""}
                    </small>
                  )}
                  {job.current_node && <small>Current engine node: {job.current_node}</small>}
                  <small>Job ID: {job.job_id}</small>
                  {job.target_duration_seconds && <small>Target duration: {job.target_duration_seconds}s at {job.fps} FPS</small>}
                  {job.status === "completed" && job.video_url && (
                    <div className="video-result">
                      <video controls playsInline preload="metadata" src={API + job.video_url} />
                      <a href={API + job.video_url} download><Download size={15} /> Save generated video</a>
                      {job.audio_included === false && <p className="muted">Video-only export. Voiceover and subtitles are not included yet.</p>}
                    </div>
                  )}
                  {job.status === "queued" && <p className="muted">Waiting for the local execution slot…</p>}
                  {job.status === "running" && <p className="muted">The engine is processing this job. Progress updates are received from the local runtime where supported.</p>}
                  {job.status === "interrupted" && <p className="inline-warning">The backend restarted before this job finished. Submit it again.</p>}
                  {job.status === "failed" && <p className="job-error">{job.error || "The local runtime reported a failure."}</p>}
                </div>
              )}
            </div>
          </section>

          <section className="column">
            <details className="panel advanced-config">
              <summary className="advanced-summary">
                <div className="panel-heading">
                  <div><span className="step">03 / ENGINE SETUP</span><h2>Advanced local connection</h2></div>
                  <Settings2 />
                </div>
                <span className="muted">Open only when configuring the local ComfyUI bridge.</span>
                <ChevronDown className="advanced-chevron" size={16} />
              </summary>
              <div className="advanced-body">
                <p className="description">
                  Run ComfyUI on this computer at <code>http://127.0.0.1:8188</code>, then export a working text-to-video workflow using <b>Save (API Format)</b>.
                </p>
                <div className="dropzone" onClick={() => fileInput.current?.click()}>
                  <FileJson />
                  <b>{workflowFile?.name || "Choose API workflow JSON"}</b>
                  <span>ComfyUI → Save (API Format)</span>
                  <input ref={fileInput} type="file" accept=".json,application/json" onChange={e => {
                    const selected = e.target.files?.[0] || null;
                    setWorkflowFile(selected);
                    if (selected) autoDetectWorkflow(selected);
                  }} hidden />
                </div>
                <button className="secondary auto-detect" disabled={!workflowFile || !!busy || previewOnly} onClick={() => autoDetectWorkflow()}>
                  {busy === "detect" ? <LoaderCircle className="spin" /> : <Sparkles size={16} />}
                  Auto-detect workflow inputs
                </button>
                <div className="binding-grid">
                  <div className="binding-head">INPUT MAPPING <small>Enter exact node IDs and input names from that workflow.</small></div>
                  {[
                    ["prompt", "Positive prompt", true],
                    ["negative_prompt", "Negative prompt", false],
                    ["seed", "Seed", false],
                    ["width", "Width", false],
                    ["height", "Height", false],
                    ["frames", "Frame count", false]
                  ].map(([key, label, required]) => (
                    <div className="binding-row" key={key}>
                      <span>{label}{required ? " *" : ""}</span>
                      <input placeholder="Node ID" value={bindings[key].node_id} onChange={e => updateBinding(key, "node_id", e.target.value)} />
                      <input placeholder="Input name" value={bindings[key].input_name} onChange={e => updateBinding(key, "input_name", e.target.value)} />
                    </div>
                  ))}
                </div>
                <button className="secondary" disabled={!workflowFile || !!busy || previewOnly} onClick={saveWorkflow}>
                  {busy === "workflow" ? <LoaderCircle className="spin" /> : <Upload size={16} />}
                  Save workflow mapping
                </button>
                <div className="note">The workflow must save a real video file. Neural Studio will not mark a job complete for image-only output.</div>
              </div>
            </details>

            <div className="panel hardware">
              <div className="panel-heading">
                <div><span className="step">04 / MACHINE CHECK</span><h2>Runtime readiness</h2></div>
                <Activity />
              </div>
              <div className="hardware-row">
                <span>{previewOnly ? "Execution mode" : "ComfyUI server"}</span>
                <b className={previewOnly ? "" : status?.online ? "text-good" : "text-bad"}>
                  {previewOnly ? "Browser preview" : status?.online ? "Reachable" : "Not reachable"}
                </b>
              </div>
              <div className="hardware-row">
                <span>API access</span>
                <b className={status?.api_accessible ? "text-good" : "text-bad"}>
                  {previewOnly ? "Disabled in preview" : status?.api_accessible ? "Available" : status?.online ? "Protected" : "Unavailable"}
                </b>
              </div>
              <div className="hardware-row">
                <span>Workflow</span>
                <b>{status?.workflow_configured ? "Configured" : "Not configured"}</b>
              </div>
              <div className="hardware-row">
                <span>Execution device</span>
                <b>{status?.devices?.map(device => device.name || device.type || "Device").join(", ") || "Not reported"}</b>
              </div>
              <p className="note">Server reachability is not proof that a model fits the GPU. Model compatibility must be checked before downloading weights.</p>
            </div>

            <div className="panel history-panel">
              <div className="panel-heading">
                <div><span className="step">05 / RECENT JOBS</span><h2>Generation history</h2></div>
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
                      onClick={() => openPreviousJob(item)}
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

        {notice && <div className="toast success"><CheckCircle2 />{notice}<button onClick={() => setNotice("")} aria-label="Dismiss notice"><XCircle size={15} /></button></div>}
        {error && <div className="toast error"><AlertCircle />{error}<button onClick={() => setError("")}>Dismiss</button></div>}
        <footer>NEURAL STUDIO <span>LOCAL FILES · OPEN-WEIGHT MODELS · HONEST JOB STATUS</span></footer>
      </main>
    </div>
  );
}

createRoot(document.getElementById("root")).render(<App />);
