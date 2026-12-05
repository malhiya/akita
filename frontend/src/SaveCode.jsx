import { useState } from "react";
import Brand from "./Brand";
import { Button } from "./ui";

// "Luna's schedule", "Luna's and Max's schedule", or "your pets' schedule" for three or more.
function scheduleOf(names) {
  if (names.length === 1) return `${names[0]}'s schedule`;
  if (names.length === 2) return `${names[0]}'s and ${names[1]}'s schedule`;
  return "your pets' schedule";
}

// First-run step 2: show the access code, and make sure it gets saved before moving on.
export default function SaveCode({ guest, onContinue }) {
  const { name, code, petNames } = guest;
  const [saved, setSaved] = useState(false);
  const [copied, setCopied] = useState(false);
  const [copyFailed, setCopyFailed] = useState(false);

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(code);
      setCopyFailed(false);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopyFailed(true);
    }
  }

  function handleDownload() {
    const text =
      `Your Akita access code: ${code}\n\n` +
      "Keep this somewhere safe. Anyone with this code can open your pets and their schedule.\n" +
      'To use it on another device, open Akita and choose "I have an access code".\n';
    const url = URL.createObjectURL(new Blob([text], { type: "text/plain" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = "akita-access-code.txt";
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="ak-app">
      <div className="ak-meet">
        <header className="ak-meet-top">
          <Brand />
        </header>

        <div className="ak-meet-card">
          <span className="ak-hero-badge">Step 2 of 2</span>
          <h1>Here's your access code.</h1>
          <p className="ak-meet-lead">
            {name}, this is the key to {scheduleOf(petNames)}. Paste it on any device to open your
            pets again.
          </p>

          <div className="ak-code-box">
            <div className="ak-code-box-label">Your access code</div>
            <div className="ak-code-box-value">{code}</div>
          </div>

          <div className="ak-save-actions">
            <Button variant="primary" className="ak-btn-ink" onClick={handleCopy}>
              {copied ? "Copied!" : "Copy code"}
            </Button>
            <Button onClick={handleDownload}>Download as a text file</Button>
          </div>
          {copyFailed && (
            <p className="ak-hint" role="status">
              Couldn't copy automatically. Select the code above and copy it by hand.
            </p>
          )}

          <div className="ak-warn">
            <div className="ak-warn-mark" aria-hidden="true">!</div>
            <p>
              <strong>Save it somewhere safe.</strong> We don't keep a copy, so we can't look it up
              for you later. This device remembers it for now, but if you clear your browser data or
              switch devices you'll need it. A password manager or a note to yourself works well.
            </p>
          </div>

          <label className="ak-save-check">
            <input type="checkbox" checked={saved} onChange={(e) => setSaved(e.target.checked)} />
            <span className="ak-save-box" aria-hidden="true">
              {saved && (
                <svg
                  width="18"
                  height="18"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="#FFFFFF"
                  strokeWidth="3.5"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                >
                  <path d="M5 12.5l4.5 4.5L19 7.5" />
                </svg>
              )}
            </span>
            I've saved my code
          </label>

          <Button
            variant="primary"
            className="ak-btn-block ak-save-open"
            disabled={!saved}
            onClick={onContinue}
          >
            Open my schedule
          </Button>
        </div>
      </div>
    </div>
  );
}