import "@fontsource/barlow/400.css";
import "@fontsource/barlow/500.css";
import "@fontsource/barlow/600.css";
import "@fontsource/barlow-semi-condensed/600.css";
import "@fontsource/barlow-semi-condensed/700.css";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App.tsx";
import { applySavedTheme } from "./components/ThemeButton.tsx";
import "./styles.css";

applySavedTheme(); // before the first paint, so the page does not flash
createRoot(document.getElementById("root")!).render(<StrictMode><App /></StrictMode>);
