import { useId, useState } from "react";
import Brand from "./Brand";
import { apiFetch, formatAccessCode, saveAccessCode } from "./api";
import { Button } from "./ui";

// Sign in on this device with an existing access code.
export default function EnterCode({ onBack, onSignedIn, onStartFresh }) {
  const [value, setValue] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const inputId = useId();
  const errorId = useId();

  async function handleSubmit(e) {
    e.preventDefault();
    const code = formatAccessCode(value);
    if (!code) {
      setError("Paste your access code first.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      // Passing the code explicitly means a wrong one comes back as a 401 for us to explain.
      const res = await apiFetch("/me", { accessCode: code });
      if (res.ok) {
        const owner = await res.json();
        saveAccessCode(code);
        onSignedIn(owner);
        return;
      }
      setError(
        res.status === 401
          ? "That code doesn't match any pets. Check for a typo and try again."
          : res.status === 429
            ? "Too many tries. Please wait a few minutes and try again."
            : "Something went wrong. Please try again."
      );
    } catch {
      setError("Couldn't reach Akita. Check your connection and try again.");
    }
    setBusy(false);
  }

  return (
    <div className="ak-app">
      <div className="ak-meet">
        <header className="ak-meet-top">
          <Brand />
          <Button type="button" onClick={onBack} disabled={busy}>Back</Button>
        </header>

        <form className="ak-meet-card" onSubmit={handleSubmit}>
          <h1>Welcome back.</h1>
          <p className="ak-meet-lead">Paste your access code to open your pets on this device.</p>

          <div className="ak-code-field">
            <label htmlFor={inputId}>Access code</label>
            <input
              id={inputId}
              className="ak-code-input"
              placeholder="ABCD-EFGH-JKLM-NPQR-STUV"
              autoComplete="off"
              spellCheck={false}
              value={value}
              aria-invalid={error ? "true" : undefined}
              aria-describedby={error ? errorId : undefined}
              onChange={(e) => {
                setValue(e.target.value);
                setError("");
              }}
            />
            {error ? (
              <span id={errorId} className="ak-code-error" role="alert">{error}</span>
            ) : (
              <span className="ak-code-help">Capital letters, spaces and dashes don't matter.</span>
            )}
          </div>

          <Button variant="primary" type="submit" className="ak-btn-block ak-save-open" disabled={busy}>
            {busy ? "Checking..." : "Open my pets"}
          </Button>
        </form>

        <div className="ak-lost">
          <h2>Lost your code?</h2>
          <p>
            We can't recover it, because we never keep a copy. You can start fresh as a guest, and
            Akita will give you a new code.
          </p>
          <Button type="button" onClick={onStartFresh} disabled={busy}>Start fresh as a guest</Button>
        </div>
      </div>
    </div>
  );
}