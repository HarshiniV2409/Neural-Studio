import React, { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Activity, AlertTriangle, CheckCircle2, Clapperboard, Download,
  FileJson, Film, HardDrive, LoaderCircle, Play, RefreshCw, Settings2,
  Upload, WandSparkles
} from "lucide-react";
import "./style.css";

const API = import.meta.env.VITE_API_URL || "";
const presets = {
  "3d_story": "High-quality stylized 3D cartoon animation, expressive rounded characters, colorful cinematic environment, soft global illumination, consistent character design, vertical mobile framing.",
  "stickman_comedy": "Clean 2D stick figure animation, bold readable silhouettes, simple expressive faces, smooth squash-and-stretch motion, uncluttered backgrounds, visual comedy timing.",
  "stickman_history": "Colorful 2D stick figure historical explainer, expressive simple characters, illustrated period-appropriate locations and props, clean outlines, educational animation aesthetic."
};

function App() {
  const [status, setStatus] = useState(null);
  const [topic, setTopic] = useState("A farmer discovers a strange seed");
  const [storyboard, setStoryboard] = useState(null);
  const [plannerBusy, setPlannerBusy] = useState(false);
  const [workflowFile, setWorkflowFile] = useState(null);
  const [bindings, setBindings] = useState({
    prompt: { node_id: "", input_name: "text" },
    negative_prompt: { node_id: "", input_name: "text" },
    seed: { node_id: "", input_name: "seed" },
    width: { node_id: "", input_name: "width" },
    height: { node_id: "", input_name: "height" },
    frames: { node_id: "", input_name: "length" }
  });
  const [prompt, setPrompt] = useState("");
  const [negative, setNegative] = useState("low quality, flicker, distortion, text, watermark");
  const [style, setStyle] = useState("3d_story");
  const [width, setWidth] = useState(480);
  const [height, setHeight] = useState(832);
  const [frames, setFrames] = useState(49);
  const [seed, setSeed] = useState("");
  const [job, setJob] = useState(null);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const fileInput = useRef(null);
  const timer = useRef(null);

  async function api(path, options = {}) {
    const response = await fetch(API + path, options);
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.detail || "Request failed (" + response.status + ")");
    return data;
  }

  async function refreshStatus() {
    try {
      setStatus(await api("/api/engine/status"));
    } catch (e) {
      setError(e.message);
    }
  }

  useEffect(() => {
    refreshStatus();
    return () => clearInterval(timer.current);
  }, []);

  function updateBinding(key, field, value) {
    setBindings(current => ({
      ...current,
      [key]: { ...current[key], [field]: value }
    }));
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
        Object.entries(bindings).filter(([key, val]) => key === "prompt" || val.node_id.trim())
      );
      const result = await api("/api/engine/workflow", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ workflow, bindings: compact })
      });
      setNotice("Workflow saved (" + result.node_count + " nodes).");
      await refreshStatus();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy("");
    }
  }

  async function generate() {
    if (!prompt.trim()) {
      setError("Write a video prompt first.");
      return;
    }
    setBusy("generate");
    setError("");
    setNotice("");
    setJob(null);
    try {
      const fullPrompt = presets[style] + " " + prompt.trim();
      const data = await api("/api/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          prompt: fullPrompt,
          negative_prompt: negative,
          width: Number(width),
          height: Number(height),
          frames: Number(frames),
          seed: seed.trim() ? Number(seed) : null
        })
      });
      setJob(data);
      clearInterval(timer.current);
      timer.current = setInterval(() => pollJob(data.job_id), 2500);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy("");
    }
  }

  async function pollJob(id) {
    try {
      const data = await api("/api/jobs/" + id);
      setJob(data);
      if (["completed", "failed"].includes(data.status)) clearInterval(timer.current);
      if (data.status === "failed") setError(data.error || "Generation failed.");
    } catch (e) {
      clearInterval(timer.current);
      setError(e.message);
    }
  }

  async function makeStoryboard() {
    setPlannerBusy(true);
    setError("");
    setNotice("");
    try {
      const board = await api("/api/storyboard", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ topic, style, duration: 45 })
      });
      setStoryboard(board);
      setNotice(board.notice);
    } catch (e) {
      setError(e.message);
    } finally {
      setPlannerBusy(false);
    }
  }

  async function generateStory() {
    if (!storyboard?.scenes?.length) return;
    setBusy("story");
    setError("");
    setNotice("");
    setJob(null);
    try {
      const data = await api("/api/generate-story", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          scenes: storyboard.scenes.map(scene => ({ label: scene.label, prompt: scene.prompt })),
          negative_prompt: negative,
          width: Number(width),
          height: Number(height),
          frames: Number(frames),
          seed: seed.trim() ? Number(seed) : null
        })
      });
      setJob(data);
      clearInterval(timer.current);
      timer.current = setInterval(() => pollJob(data.job_id), 2500);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy("");
    }
  }

  const statusClass = status?.online ? "good" : "bad";
  const ready = status?.online && status?.workflow_configured;

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark"><WandSparkles /></div>
          <div>NEURAL<span>STUDIO</span><small>LOCAL VIDEO WORKSPACE</small></div>
        </div>
        <div className="side-label">WORKSPACE</div>
        <div className="side-item active"><Clapperboard /> Video generation</div>
        <div className="side-item"><Film /> Local rendering</div>
        <div className="side-bottom"><HardDrive /><div>Files stay on this PC<small>Models and outputs are local</small></div></div>
      </aside>

      <main className="main">
        <header className="topbar">
          <div>
            <div className="eyebrow">OPEN-WEIGHT · LOCAL INFERENCE</div>
            <h1>Make your next <em>story.</em></h1>
            <p>Neural Studio story planning runs in your browser preview. Video inference requires a compatible GPU host.</p>
          </div>
          <button className="icon-button" onClick={refreshStatus} title="Refresh runtime status"><RefreshCw size={17} /></button>
        </header>

        <div className="status-strip">
          <span className={"status-dot " + statusClass} />
          <b>{status?.preview_only ? "PHONE PREVIEW MODE" : status?.online ? "COMFYUI ONLINE" : "COMFYUI OFFLINE"}</b>
          <span>{status?.message || "Checking local runtime…"}</span>
          <small>{status?.server || "127.0.0.1:8188"}</small>
        </div>

        <div className="columns">
          <section className="column">
            <div className="panel">
              <div className="panel-heading"><div><span className="step">01 / VIDEO BRIEF</span><h2>Describe the shot</h2></div><WandSparkles /></div>
              <label>VISUAL FORMAT</label>
              <select value={style} onChange={e => setStyle(e.target.value)}>
                <option value="3d_story">3D cartoon story</option>
                <option value="stickman_comedy">Stickman comedy</option>
                <option value="stickman_history">Stickman history explainer</option>
              </select>
              <label>STORY TOPIC</label>
              <input value={topic} onChange={e => setTopic(e.target.value)} placeholder="What is the story about?" />
              <button className="secondary" disabled={plannerBusy || !topic.trim()} onClick={makeStoryboard}>
                {plannerBusy ? <LoaderCircle className="spin" /> : <Clapperboard size={16} />}
                Build five-scene storyboard
              </button>
              {storyboard && <div className="storyboard">
                <div className="storyboard-title"><b>{storyboard.title}</b><small>{storyboard.scenes.length} SCENES · OFFLINE TEMPLATE</small></div>
                {storyboard.scenes.map((scene, index) => <div className="story-scene" key={scene.id}>
                  <div><b>{String(index + 1).padStart(2, "0")} · {scene.label}</b><small>{scene.narration || "Silent visual beat"}</small></div>
                  <button type="button" onClick={() => setPrompt(scene.prompt)}>Use prompt</button>
                </div>)}
                <button className="primary" disabled={!ready || !!busy} onClick={generateStory}>
                  {busy === "story" ? <LoaderCircle className="spin" /> : <Play size={17} />}
                  Generate all storyboard scenes
                </button>
                {!ready && <p className="inline-warning"><AlertTriangle size={15} /> Connect ComfyUI and configure a workflow first.</p>}
              </div>}
              <label>VIDEO PROMPT</label>
              <textarea rows="7" value={prompt} onChange={e => setPrompt(e.target.value)} placeholder="Describe one scene, the character, action, location, lighting and camera movement…" />
              <label>NEGATIVE PROMPT</label>
              <textarea rows="2" value={negative} onChange={e => setNegative(e.target.value)} />
              <div className="row-fields">
                <div><label>WIDTH</label><input type="number" min="256" max="1920" value={width} onChange={e => setWidth(e.target.value)} /></div>
                <div><label>HEIGHT</label><input type="number" min="256" max="1920" value={height} onChange={e => setHeight(e.target.value)} /></div>
                <div><label>FRAMES</label><input type="number" min="9" max="241" value={frames} onChange={e => setFrames(e.target.value)} /></div>
              </div>
              <label>SEED <span className="muted">(leave blank for random)</span></label>
              <input value={seed} onChange={e => setSeed(e.target.value)} placeholder="Random" inputMode="numeric" />
              <button className="primary" disabled={!ready || !!busy} onClick={generate}>
                {busy === "generate" ? <LoaderCircle className="spin" /> : <Play size={17} />}
                Generate local video
              </button>
              {!ready && <p className="inline-warning"><AlertTriangle size={15} /> Start ComfyUI and import a workflow before generation can be enabled.</p>}
            </div>

            <div className="panel">
              <div className="panel-heading"><div><span className="step">02 / GENERATION JOB</span><h2>Live job status</h2></div><Activity /></div>
              {!job ? <div className="empty">Your generation result will appear here. No sample or placeholder video is shown.</div> :
                <div className="job">
                  <div className="job-line"><b>{job.status.toUpperCase()}</b><span>Seed: {job.seed}</span></div>
                  {job.status === "running" && <div className="progress loading"><i style={{ width: (job.progress || 35) + "%" }} /></div>}
                  {job.status === "completed" && <div className="progress"><i style={{ width: "100%" }} /></div>}
                  {job.scene_total && <small>Scenes completed: {job.scenes_completed || 0} / {job.scene_total}{job.current_scene ? " · " + job.current_scene : ""}</small>}
                  <small>Job ID: {job.job_id}</small>
                  {job.status === "completed" && job.video_url && <div className="video-result"><video controls src={API + job.video_url} /><a href={API + job.video_url} download><Download size={15} /> Save generated video</a></div>}
                  {job.status === "queued" && <p className="muted">Waiting for the local ComfyUI execution slot…</p>}
                  {job.status === "running" && <p className="muted">ComfyUI is processing. Completion is confirmed only after a saved video is retrieved.</p>}
                  {job.status === "failed" && <p className="muted">The local runtime reported a failure. See the error message below.</p>}
                </div>}
            </div>
          </section>

          <section className="column">
            <div className="panel">
              <div className="panel-heading"><div><span className="step">03 / LOCAL ENGINE</span><h2>Connect ComfyUI</h2></div><Settings2 /></div>
              <p className="description">Run ComfyUI on this computer at <code>http://127.0.0.1:8188</code>. Build and test a working text-to-video workflow there, then export it using <b>Save (API Format)</b>.</p>
              <div className="dropzone" onClick={() => fileInput.current?.click()}>
                <FileJson /><b>{workflowFile?.name || "Choose API workflow JSON"}</b><span>ComfyUI → Save (API Format)</span>
                <input ref={fileInput} type="file" accept=".json,application/json" onChange={e => setWorkflowFile(e.target.files?.[0] || null)} hidden />
              </div>
              <div className="binding-grid">
                <div className="binding-head">INPUT MAPPING <small>Use exact node IDs from the exported API workflow</small></div>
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
              <button className="secondary" disabled={!workflowFile || !!busy} onClick={saveWorkflow}>
                {busy === "workflow" ? <LoaderCircle className="spin" /> : <Upload size={16} />} Save workflow mapping
              </button>
              <div className="note"><b>Important:</b> the workflow must include a video-save output node. Neural Studio only marks a job complete after it retrieves a real saved video file.</div>
            </div>

            <div className="panel hardware">
              <div className="panel-heading"><div><span className="step">04 / MACHINE CHECK</span><h2>Runtime readiness</h2></div><Activity /></div>
              <div className="hardware-row"><span>{status?.preview_only ? "Video inference" : "ComfyUI server"}</span><b className={status?.preview_only ? "" : status?.online ? "text-good" : "text-bad"}>{status?.preview_only ? "Disabled in phone preview" : status?.online ? "Reachable" : "Not reachable"}</b></div>
              <div className="hardware-row"><span>API workflow</span><b>{status?.workflow_configured ? "Configured" : "Not imported"}</b></div>
              <div className="hardware-row"><span>Execution device</span><b>{status?.devices?.map(d => d.name || d.type || "Device").join(", ") || "Unknown"}</b></div>
              <p className="note">This checks the local server, not whether every model fits your GPU. ComfyUI validates the selected workflow and hardware at execution time.</p>
            </div>
          </section>
        </div>

        {notice && <div className="toast success"><CheckCircle2 />{notice}</div>}
        {error && <div className="toast error"><AlertTriangle />{error}<button onClick={() => setError("")}>Dismiss</button></div>}
        <footer>NEURAL STUDIO <span>LOCAL FILES · LOCAL MODELS · NO HOSTED VIDEO API</span></footer>
      </main>
    </div>
  );
}

createRoot(document.getElementById("root")).render(<App />);
