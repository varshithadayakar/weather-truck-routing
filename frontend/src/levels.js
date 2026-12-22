export const NAMES = ["Low", "Moderate", "High", "Severe", "No Travel"];
export const COLORS = ["#2e8b57", "#e3b505", "#ee7b16", "#c8102e", "#5b1a78"];
export const time = (s) => new Date(s * 1000).toLocaleString([], {
  month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
