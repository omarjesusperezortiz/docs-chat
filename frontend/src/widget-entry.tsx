import { createRoot } from "react-dom/client";
import styles from "./styles.css?inline";
import { Widget } from "./Widget";
import widgetStyles from "./widget.css?inline";

/**
 * <script src="https://your-server/ask-ai.js" data-title="Ask the docs"
 *         data-examples="First question?|Second question?" defer></script>
 *
 * The API is the server that the script came from.
 */
const script = document.currentScript as HTMLScriptElement;
const { title = "Ask AI", examples = "" } = script.dataset;

// A shadow root keeps the website's CSS out of the widget, and ours out of the website.
const host = document.createElement("div");
const shadow = host.attachShadow({ mode: "open" });
const style = document.createElement("style");
style.textContent = styles + widgetStyles;
const root = document.createElement("div");
shadow.append(style, root);

createRoot(root).render(
  <Widget
    api={new URL(script.src).origin}
    title={title}
    examples={examples.split("|").filter(Boolean)}
  />,
);

if (document.body) document.body.append(host);
else addEventListener("DOMContentLoaded", () => document.body.append(host));
