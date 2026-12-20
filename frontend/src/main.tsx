import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import "./styles.css";
import "./workspaces.css";
import "./discover.css";
import "./design.css";

if (import.meta.env.MODE === "rehearsal") {
  const notice = document.createElement("div");
  notice.className = "rehearsal";
  notice.textContent = "Local demo  ·  Simulated activity, evidence and rewards";
  document.body.prepend(notice);
  const response = await fetch("/api/rehearsal");
  if (response.ok) localStorage.setItem("vaaya:participant-profile", JSON.stringify(await response.json()));
  else notice.textContent = "Demo unavailable · Restart the rehearsal server";
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
