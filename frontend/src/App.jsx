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
    <div className="shell">
      <header>
        <strong>Truck route planner</strong>
        <span>Weather risk by arrival time</span>
      </header>
      <main>
        <aside>
          <form onSubmit={submit} className="panel">
            <h1>Trip details</h1>
            <label className="wide">Origin<input {...field("origin")} /></label>
            <label className="wide">Destination<input {...field("destination")} /></label>
            <label className="wide">Departure<input type="datetime-local" {...field("departure")} /></label>
            <label>Load (lb)<input type="number" min="0" max="200000" {...field("load_lb")} /></label>
            <label>Check every<select {...field("interval")}>
              {[10, 25, 50].map((n) => <option key={n} value={n}>{n} miles</option>)}
            </select></label>
            <button className="primary wide" disabled={busy}>{busy ? "Checking routes…" : "Compare routes"}</button>
          </form>
          {error && <p role="alert" className="alert">{error}</p>}
          {data && data.recommended === null &&
            <p role="alert" className="alert">Do not depart at this time. Every route has No Travel conditions.</p>}
          {!data && !busy && !error &&
            <p className="hint">Enter your trip and compare routes to see risk, arrival times and the forecast map.</p>}
          {data?.routes.map((r, i) => (
            <button key={i} className="card" aria-pressed={i === selected} onClick={() => setSelected(i)}>
              <span className="row">
                <strong>Route {i + 1}</strong>
                {i === data.recommended && <em>Recommended</em>}
                <b style={{ color: COLORS[r.summary.max_level] }}>● {NAMES[r.summary.max_level]}</b>
              </span>
              <span className="stats">
                <span><b>{r.summary.hours.toFixed(1)} h</b>drive time</span>
                <span><b>{Math.round(r.miles)} mi</b>distance</span>
                <span><b>{r.summary.average_risk}</b>avg risk (0–4)</span>
              </span>
              <span className="strip" aria-hidden="true">
                {r.summary.miles_by_level.map((m, l) =>
                  <span key={l} style={{ flexGrow: m, background: COLORS[l] }} />)}
              </span>
              <small>Severe {r.summary.miles_by_level[3]} mi, High {r.summary.miles_by_level[2]} mi,
                No Travel {r.summary.miles_by_level[4]} mi</small>
              <small>Arrives {time(r.checkpoints.at(-1).eta)}</small>
            </button>
          ))}
          {route && <div className="panel table">
            <h2>Route {selected + 1} checkpoints</h2>
            <table>
              <thead><tr><th>Mile</th><th>Arrival</th><th>Risk</th></tr></thead>
              <tbody>{route.checkpoints.map((c) => (
                <tr key={c.mile}><td>{c.mile}</td><td>{time(c.eta)}</td>
                  <td><i style={{ background: COLORS[c.level] }} />{NAMES[c.level]}</td></tr>
              ))}</tbody>
            </table>
          </div>}
        </aside>
        <section>
          <MapView data={data} selected={selected} onSelect={setSelected} hour={hour} />
          <div className="bar">
            <label>Forecast: {hour} h after departure
              <input type="range" min="0" max="48" value={hour} disabled={!data}
                onChange={(e) => setHour(+e.target.value)} /></label>
            <div className="legend">{NAMES.map((n, i) =>
              <span key={n}><i style={{ background: COLORS[i] }} />{n}</span>)}</div>
          </div>
        </section>
      </main>
    </div>
  );
}
