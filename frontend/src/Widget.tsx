import { useEffect, useRef, useState } from "react";
import { Chat } from "./Chat";

type Props = { api: string; title: string; examples: string[] };

export function Widget({ api, title, examples }: Props) {
  const [open, setOpen] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const launcher = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (open) input.current?.focus();
  }, [open]);

  function close() {
    setOpen(false);
    launcher.current?.focus();
  }

  return (
    <>
      {/* Hidden, not removed: closing the panel must not lose the conversation. */}
      <section
        className="panel"
        role="dialog"
        aria-label={title}
        hidden={!open}
        onKeyDown={(event) => event.key === "Escape" && close()}
      >
        <header className="panel-top">
          <h1>{title}</h1>
          <button className="close" onClick={close}>
            Close
          </button>
        </header>
        <div className="panel-body">
          <Chat api={api} examples={examples} inputRef={input} />
        </div>
      </section>
      <button
        ref={launcher}
        className="launcher"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
      >
        Ask AI
      </button>
    </>
  );
}
