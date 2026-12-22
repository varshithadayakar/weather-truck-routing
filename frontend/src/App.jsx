import { useState } from "react";
import MapView from "./MapView.jsx";
import { COLORS, NAMES, time } from "./levels";

const soon = () => {
  const d = new Date(Date.now() + 3600e3);
  return new Date(d - d.getTimezoneOffset() * 60e3).toISOString().slice(0, 16);
};

export default function App() {
  const [form, setForm] = useState({ origin: "Denver, CO", destination: "Omaha, NE",
    departure: soon(), load_lb: 35000, interval: 25 });
  const [data, setData] = useState(null);
  const [selected, setSelected] = useState(0);
  const [hour, setHour] = useState(0);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const field = (name) => ({ name, value: form[name], required: true,
    onChange: (e) => setForm({ ...form, [name]: e.target.value }) });

  async function submit(e) {
    e.preventDefault();
    setBusy(true); setError(""); setData(null);
    try {
      const res = await fetch("/api/plan", { method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...form, departure: new Date(form.departure).toISOString() }) });
      const responseText = await res.text();
      let body;
      try {
        body = JSON.parse(responseText);
      } catch {
        if (res.headers.get("content-type")?.includes("text/html") || /^\s*</.test(responseText)) {
          throw new Error("The API returned an HTML page instead of JSON. Check the Django server log for details.");
        }
        throw new Error("The API returned an invalid response. Check the Django server log for details.");
      }
      if (!res.ok) throw new Error(body.error || `The request failed (${res.status}).`);
      setSelected(body.recommended ?? 0); setHour(0); setData(body);
    } catch (err) {
      setError(err.message || "The server did not respond. Try again.");
    } finally { setBusy(false); }
  }

  const route = data?.routes[selected];
  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true">
            <svg viewBox="0 0 32 32" fill="none">
              <path d="M7 24c0-4.1 2.8-5.3 7-7.2s8-3.8 8-8.8" />
              <circle cx="7" cy="24" r="3" />
              <circle cx="22" cy="8" r="3" />
            </svg>
          </span>
          <span className="brand-name">
            <strong>Wayfinder</strong>
            <small>WEATHER-AWARE ROUTING</small>
          </span>
        </div>
        <div className="topbar-meta">
          <span className="service-status"><i /> Route planning workspace</span>
          <span className="topbar-divider" />
          <span className="topbar-note">BUILT FOR THE ROAD AHEAD</span>
        </div>
      </header>

      <main className="workspace">
        <aside className="sidebar">
          <div className="sidebar-intro">
            <span className="eyebrow"><i /> PLAN YOUR NEXT MILE</span>
            <h1>Make a smarter move.</h1>
            <p>Compare routes using the weather each truck is expected to meet along the way.</p>
          </div>

          <form onSubmit={submit} className="trip-form">
            <div className="panel-heading">
              <div>
                <span className="panel-kicker">TRIP SETUP</span>
                <h2>Trip details</h2>
              </div>
              <span className="step-count">01</span>
            </div>

            <label className="field wide">
              <span className="field-label">Origin</span>
              <span className="field-control">
                <i className="point-marker origin-marker" aria-hidden="true" />
                <input {...field("origin")} placeholder="City, state or address" />
              </span>
            </label>
            <label className="field wide">
              <span className="field-label">Destination</span>
              <span className="field-control">
                <i className="point-marker destination-marker" aria-hidden="true" />
                <input {...field("destination")} placeholder="City, state or address" />
              </span>
            </label>
            <label className="field wide">
              <span className="field-label">Departure time</span>
              <input type="datetime-local" {...field("departure")} />
            </label>
            <label className="field">
              <span className="field-label">Load weight <small>lb</small></span>
              <input type="number" min="0" max="200000" {...field("load_lb")} />
            </label>
            <label className="field">
              <span className="field-label">Checkpoints</span>
              <select {...field("interval")}>
                {[10, 25, 50].map((n) => <option key={n} value={n}>{n} miles</option>)}
              </select>
            </label>
            <button className="primary-button wide" disabled={busy}>
              {busy ? <><span className="spinner" /> Comparing routes…</> :
                <>Compare routes <span aria-hidden="true">→</span></>}
            </button>
            <p className="form-note">Weather risk is estimated at each checkpoint’s arrival time.</p>
          </form>

          {error && (
            <div role="alert" className="feedback error-feedback">
              <span className="feedback-icon" aria-hidden="true">!</span>
              <p>{error}</p>
            </div>
          )}
          {data && data.recommended === null && (
            <div role="alert" className="feedback error-feedback">
              <span className="feedback-icon" aria-hidden="true">!</span>
              <p>Do not depart at this time. Every route has No Travel conditions.</p>
            </div>
          )}
          {!data && !busy && !error && (
            <div className="empty-sidebar-card">
              <span className="empty-card-icon" aria-hidden="true">↗</span>
              <div>
                <strong>Ready when you are</strong>
                <p>Add your trip details to see route options and forecast risk.</p>
              </div>
            </div>
          )}

          {data && (
            <div className="results-section">
              <div className="results-heading">
                <div>
                  <span className="panel-kicker">YOUR OPTIONS</span>
                  <h2>Route comparison</h2>
                </div>
                <span className="results-count">{data.routes.length} ROUTES</span>
              </div>
              <div className="route-list">
                {data.routes.map((r, i) => (
                  <button key={i} className="route-card" aria-pressed={i === selected}
                    onClick={() => setSelected(i)}>
                    <span className="route-card-heading">
                      <span className="route-number">0{i + 1}</span>
                      <strong>Route {i + 1}</strong>
                      {i === data.recommended && <em className="recommended-badge">Recommended</em>}
                      <span className="risk-badge" style={{ "--risk-color": COLORS[r.summary.max_level] }}>
                        <i />{NAMES[r.summary.max_level]}
                      </span>
                    </span>
                    <span className="route-stats">
                      <span><b>{r.summary.hours.toFixed(1)}<small>h</small></b><small>Drive time</small></span>
                      <span><b>{Math.round(r.miles)}<small>mi</small></b><small>Distance</small></span>
                      <span><b>{r.summary.average_risk}</b><small>Avg. risk</small></span>
                    </span>
                    <span className="risk-strip" role="img" aria-label="Miles in each risk level">
                      {r.summary.miles_by_level.map((m, l) =>
                        <i key={l} style={{ flexGrow: m, background: COLORS[l] }} />)}
                    </span>
                    <span className="route-card-footer">
                      <small>Arrives {time(r.checkpoints.at(-1).eta)}</small>
                      <small>Severe {r.summary.miles_by_level[3]} mi</small>
                    </span>
                  </button>
                ))}
              </div>
            </div>
          )}

          {route && (
            <div className="checkpoint-panel">
              <div className="checkpoint-heading">
                <div>
                  <span className="panel-kicker">ON THIS ROUTE</span>
                  <h2>Route {selected + 1} checkpoints</h2>
                </div>
                <span className="results-count">{route.checkpoints.length} STOPS</span>
              </div>
              <div className="table-scroll">
                <table>
                  <thead><tr><th>Mile</th><th>Arrival</th><th>Risk</th></tr></thead>
                  <tbody>{route.checkpoints.map((c) => (
                    <tr key={c.mile}>
                      <td>{c.mile}</td>
                      <td>{time(c.eta)}</td>
                      <td><i style={{ background: COLORS[c.level] }} />{NAMES[c.level]}</td>
                    </tr>
                  ))}</tbody>
                </table>
              </div>
            </div>
          )}
        </aside>

        <section className="map-panel" aria-label="Interactive route map">
          <MapView data={data} selected={selected} onSelect={setSelected} hour={hour} />
          <div className="map-caption">
            <span className="map-caption-icon" aria-hidden="true">⌖</span>
            <div>
              <span className="panel-kicker">{data ? "TRIP OVERVIEW" : "ROUTE OVERVIEW"}</span>
              <h2>{data ? "Weather along your route" : "Your map starts here"}</h2>
              <p>{data ? `${data.routes.length} route options · Select a line to inspect it` :
                "Plan a trip to see routes, checkpoints and forecast risk."}</p>
            </div>
          </div>
          {data && (
            <div className="map-status">
              <i /> {data.routes.length} routes compared
            </div>
          )}
          <div className="map-controls">
            <label className="forecast-control">
              <span className="forecast-heading">
                <span><small>FORECAST TIMELINE</small><strong>{hour}h after departure</strong></span>
                <span className="forecast-hour">+{hour}h</span>
              </span>
              <input type="range" min="0" max="48" value={hour} disabled={!data}
                aria-label="Forecast hour after departure"
                onChange={(e) => setHour(+e.target.value)} />
              <span className="range-labels"><small>Departure</small><small>+48 hours</small></span>
            </label>
            <div className="map-legend" aria-label="Weather risk legend">
              <span className="legend-title">RISK LEVEL</span>
              <div className="legend-items">
                {NAMES.map((n, i) => (
                  <span key={n}><i style={{ background: COLORS[i] }} />{n}</span>
                ))}
              </div>
            </div>
          </div>
          <span className="map-attribution-note">Forecast risk by estimated arrival time</span>
        </section>
      </main>
    </div>
  );
}
