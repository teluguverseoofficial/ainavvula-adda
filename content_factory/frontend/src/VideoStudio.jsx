import React, { useEffect, useState } from "react";

export default function VideoStudio({ api, scripts, health }) {
  const [scriptId, setScriptId] = useState("");
  const [capabilities, setCapabilities] = useState(null);
  const [rendering, setRendering] = useState(false);
  const [render, setRender] = useState(null);
  const [error, setError] = useState("");
  const [voiceEnabled, setVoiceEnabled] = useState(true);
  const [voiceName, setVoiceName] = useState("te-IN-MohanNeural");

  useEffect(() => {
    fetch(api + "/api/video/capabilities")
      .then((r) => r.json())
      .then(setCapabilities)
      .catch(() => setCapabilities({ ffmpeg_available: false, reference_images: 0 }));
  }, [api]);

  async function renderVideo(e) {
    e.preventDefault();
    if (!scriptId) return;
    setRendering(true);
    setError("");
    setRender(null);
    try {
      const response = await fetch(api + "/api/scripts/" + scriptId + "/render", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ voice_enabled: voiceEnabled, voice_name: voiceName }) });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Video rendering failed.");
      setRender({ ...data, video_url: api + data.video_url, download_url: api + data.download_url });
    } catch (err) {
      setError(err.message || "Could not render video.");
    } finally {
      setRendering(false);
    }
  }

  const approved = scripts.filter((s) => s.status === "approved");
  return (
    <section className="studio panel video-studio">
      <div className="panel-heading">
        <div><p className="eyebrow">PHASE 4 · VIDEO GENERATION</p><h2>Render your first video</h2></div>
        <span className="setup">Local · no AI credits</span>
      </div>
      <p className="form-note left video-intro">
        Creates a vertical MP4 from the approved scene plan and uploaded character reference images.
        Slow camera movement is applied to each scene. Add an optional music file at
        <code> content_factory/backend/data/background_music.mp3</code>.
      </p>
      <div className="video-capabilities">
        <span className={capabilities?.ffmpeg_available ? "approved" : "setup"}>
          FFmpeg {capabilities?.ffmpeg_available ? "ready" : "checking / unavailable"}
        </span>
        <span className={capabilities?.reference_images > 0 ? "approved" : "setup"}>
          {capabilities?.reference_images ?? "…"} character reference images
        </span>
        <span className="setup">720 × 1280 · 24 FPS</span>
      </div>
      <div className="voice-controls"><label className="voice-toggle"><input type="checkbox" checked={voiceEnabled} onChange={(e) => setVoiceEnabled(e.target.checked)} /> Generate Telugu dialogue voice</label>{voiceEnabled && <label>Telugu voice<select value={voiceName} onChange={(e) => setVoiceName(e.target.value)}><option value="te-IN-MohanNeural">Mohan · Male</option><option value="te-IN-ShrutiNeural">Shruti · Female</option></select></label>}</div>
      <form className="scene-plan-form" onSubmit={renderVideo}>
        <label>Approved script
          <select value={scriptId} onChange={(e) => setScriptId(e.target.value)} required>
            <option value="">Choose a script with a scene plan</option>
            {approved.map((s) => <option key={s.id} value={s.id}>{s.title}</option>)}
          </select>
        </label>
        <button type="submit" disabled={!scriptId || rendering || health !== "ok" || !capabilities?.ffmpeg_available || !(capabilities?.reference_images > 0)}>
          {rendering ? "Rendering MP4… keep this tab open" : "▶ Render video"}
        </button>
      </form>
      {rendering && <p className="form-note left">Rendering runs on this computer and may take a few minutes. Do not close the backend terminal.</p>}
      {error && <div className="alert video-error">{error}</div>}
      {render && <div className="render-result">
        <div className="panel-heading"><strong>Video render completed</strong><span className="approved">{render.duration_seconds}s MP4</span></div>
        <video controls playsInline preload="metadata" src={render.video_url} />
        <a className="video-download" href={render.download_url}>Download MP4</a>
      </div>}
      <p className="form-note left">Telugu narration is generated from each scene's Dialogue / narration field using the selected online Telugu TTS voice. An internet connection is required; no paid AI credits are used. This does not lip-sync the character images.</p>
    </section>
  );
}
