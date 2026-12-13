import React, { useEffect, useMemo, useState } from "react";
import { createRoot } from "react-dom/client";
import "./styles.css";

const API = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

function App() {
  const [health, setHealth] = useState("checking");
  const [categories, setCategories] = useState([]);
  const [channels, setChannels] = useState([]);
  const [error, setError] = useState("");
  const [name, setName] = useState("AI Navvula Adda");
  const [language, setLanguage] = useState("Telugu");
  const [categoryId, setCategoryId] = useState("animated");
  const [style, setStyle] = useState("3d_cartoon");
  const [saving, setSaving] = useState(false);

  const selectedCategory = useMemo(
    () => categories.find((item) => item.id === categoryId),
    [categories, categoryId]
  );

  async function loadDashboard() {
    try {
      const [healthRes, categoriesRes, channelsRes] = await Promise.all([
        fetch(`${API}/api/health`),
        fetch(`${API}/api/categories`),
        fetch(`${API}/api/channels`)
      ]);
      if (!healthRes.ok || !categoriesRes.ok || !channelsRes.ok) {
        throw new Error("API returned an error. Check that the backend is running.");
      }
      const [healthData, categoryData, channelData] = await Promise.all([
        healthRes.json(), categoriesRes.json(), channelsRes.json()
      ]);
      setHealth(healthData.status);
      setCategories(categoryData);
      setChannels(channelData);
      setError("");
    } catch (err) {
      setHealth("offline");
      setError(err.message || "Could not connect to the API.");
    }
  }

  useEffect(() => { loadDashboard(); }, []);

  useEffect(() => {
    if (selectedCategory && !selectedCategory.styles.includes(style)) {
      setStyle(selectedCategory.styles[0]);
    }
  }, [selectedCategory, style]);

  async function addChannel(event) {
    event.preventDefault();
    setSaving(true);
    setError("");
    try {
      const response = await fetch(`${API}/api/channels`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name, language, category_id: categoryId, production_style: style
        })
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Could not create channel.");
      setChannels((current) => [data, ...current]);
    } catch (err) {
      setError(err.message || "Could not create channel.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <main className="shell">
      <header className="topbar">
        <div className="brand"><span className="brand-mark">✦</span><div><strong>CONTENT FACTORY</strong><small>AI production control plane</small></div></div>
        <div className="status"><i className={health === "ok" ? "dot online" : "dot"} /> API {health}</div>
      </header>

      <section className="hero">
        <div>
          <p className="eyebrow">PHASE 1 · FOUNDATION</p>
          <h1>One studio.<br /><span>Every channel.</span></h1>
          <p className="subhead">A single workspace for animated entertainment, realistic AI videos and faceless explainers.</p>
        </div>
        <div className="hero-stat"><strong>{channels.length.toString().padStart(2, "0")}</strong><span>CHANNELS REGISTERED</span></div>
      </section>

      {error && <div className="alert">{error}</div>}

      <section className="section-heading"><div><p className="eyebrow">WORKSPACE</p><h2>Production styles</h2></div><span className="muted">Reusable across channels</span></section>
      <section className="style-grid">
        <article className="style-card animated"><span className="style-icon">✧</span><h3>Animated</h3><p>3D cartoon characters, comedy and family stories.</p><span className="tag">3D · 2D</span></article>
        <article className="style-card realistic"><span className="style-icon">◈</span><h3>Realistic</h3><p>Cinematic scenes and fictional human characters.</p><span className="tag">CINEMATIC</span></article>
        <article className="style-card faceless"><span className="style-icon">◎</span><h3>Faceless</h3><p>Facts, education, explainers and documentaries.</p><span className="tag">VOICE + VISUALS</span></article>
      </section>

      <section className="content-grid">
        <div className="panel">
          <div className="panel-heading"><div><p className="eyebrow">CHANNEL MANAGER</p><h2>Your channels</h2></div><span className="count">{channels.length}</span></div>
          {channels.length === 0 ? <div className="empty"><span>▣</span><strong>No channels added yet</strong><p>Add your first channel to initialize the workspace.</p></div> :
            <div className="channel-list">{channels.map((channel) => <div className="channel-row" key={channel.id}><div className="channel-avatar">{channel.name.slice(0, 1).toUpperCase()}</div><div className="channel-info"><strong>{channel.name}</strong><small>{channel.language} · {channel.category_id} · {channel.production_style}</small></div><span className="setup">{channel.status}</span></div>)}</div>}
        </div>

        <form className="panel form-panel" onSubmit={addChannel}>
          <p className="eyebrow">GET STARTED</p><h2>Register a channel</h2>
          <label>Channel name<input value={name} onChange={(e) => setName(e.target.value)} minLength="2" required /></label>
          <label>Language<input value={language} onChange={(e) => setLanguage(e.target.value)} required /></label>
          <label>Content category<select value={categoryId} onChange={(e) => setCategoryId(e.target.value)}>{categories.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
          <label>Production style<select value={style} onChange={(e) => setStyle(e.target.value)}>{(selectedCategory?.styles || []).map((item) => <option key={item} value={item}>{item.replaceAll("_", " ")}</option>)}</select></label>
          <button disabled={saving || health !== "ok"}>{saving ? "Adding..." : "＋ Add channel"}</button>
          <small className="form-note">No YouTube login or API key is needed in Phase 1.</small>
        </form>
      </section>
      <footer>AI CONTENT FACTORY <span>Built for low-cost, human-approved production.</span></footer>
    </main>
  );
}

createRoot(document.getElementById("root")).render(<App />);
