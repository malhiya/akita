import { useEffect, useId, useRef, useState } from "react";
import Avatar from "./Avatar";
import { OWNER_COLOR } from "./petColors";
import { clearAccessCode, getAccessCode } from "./api";
import { Button, Modal } from "./ui";

function Logo() {
  return (
    <div className="ak-brand-mark">
      <svg width="26" height="26" viewBox="0 0 24 24" fill="#FFFFFF" aria-hidden="true">
        <circle cx="5.5" cy="10" r="2.2" />
        <circle cx="9.5" cy="5.5" r="2.2" />
        <circle cx="14.5" cy="5.5" r="2.2" />
        <circle cx="18.5" cy="10" r="2.2" />
        <path d="M12 11c-3 0-6 3.2-6 6 0 2 1.6 3 3.2 3 1 0 1.8-.4 2.8-.4s1.8.4 2.8.4c1.6 0 3.2-1 3.2-3 0-2.8-3-6-6-6z" />
      </svg>
    </div>
  );
}

// K7M2-ABCD-EFGH-JKLM-P3VC -> K7M2-••••-••••-••••-P3VC (first and last group stay visible)
function maskCode(code) {
  const parts = code.split("-");
  if (parts.length < 3) return "••••";
  return parts.map((p, i) => (i === 0 || i === parts.length - 1 ? p : "••••")).join("-");
}

// The access code (hidden until asked for) with Show / Copy buttons.
function CodeReveal({ code }) {
  const [shown, setShown] = useState(false);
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

  return (
    <>
      <div className="ak-acct-code">{shown ? code : maskCode(code)}</div>
      <div className="ak-code-actions">
        <Button variant="primary" className="ak-btn-ink" onClick={() => setShown((v) => !v)}>
          {shown ? "Hide code" : "Show code"}
        </Button>
        <Button onClick={handleCopy}>{copied ? "Copied!" : "Copy"}</Button>
      </div>
      {copyFailed && (
        <p className="ak-acct-note" role="status">
          Couldn't copy automatically. Show the code and copy it by hand.
        </p>
      )}
    </>
  );
}

export default function TopBar({ ownerName }) {
  const [open, setOpen] = useState(false);
  const [code, setCode] = useState(null); // the code saved on this device, read when the menu opens
  const [confirming, setConfirming] = useState(false); // the "Forget this device?" pop-up
  const wrapRef = useRef(null);
  const menuId = useId();

  useEffect(() => {
    if (!open) return;
    function onMouseDown(e) {
      if (wrapRef.current && !wrapRef.current.contains(e.target)) setOpen(false);
    }
    function onKeyDown(e) {
      if (e.key === "Escape") setOpen(false);
    }
    document.addEventListener("mousedown", onMouseDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onMouseDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  function toggleMenu() {
    if (!open) setCode(getAccessCode());
    setOpen((v) => !v);
  }

  function askToForget() {
    setOpen(false);
    setConfirming(true);
  }

  // Sign this browser out. The pets stay saved on the server; the code opens them again.
  // Reloading drops everything held in memory and lands on the home screen.
  function forgetDevice() {
    clearAccessCode();
    window.location.reload();
  }

  return (
    <>
      <header className="ak-topbar">
        <div className="ak-topbar-inner">
          <div className="ak-brand">
            <Logo />
            <h1 className="ak-brand-name">Akita</h1>
          </div>

          <div className="ak-menu-wrap" ref={wrapRef}>
            <button
              type="button"
              className="ak-btn ak-btn-secondary ak-account-btn"
              aria-expanded={open}
              aria-controls={menuId}
              onClick={toggleMenu}
            >
              <Avatar name={ownerName} color={OWNER_COLOR} size={30} />
              {ownerName}
              <svg
                className="ak-account-chevron"
                width="14"
                height="14"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="3"
                strokeLinecap="round"
                strokeLinejoin="round"
                aria-hidden="true"
              >
                <path d="M6 9l6 6 6-6" />
              </svg>
            </button>

            {open && (
              <div
                id={menuId}
                className="ak-menu ak-menu-wide"
                role="group"
                aria-label="Your account on this device"
              >
                <div>
                  <div className="ak-acct-title">Your access code</div>
                  <p className="ak-acct-note">
                    Saved on this device. Use it to open your pets anywhere else.
                  </p>
                </div>

                {code ? (
                  <CodeReveal code={code} />
                ) : (
                  <p className="ak-acct-note">
                    This device doesn't have your code saved. If you've lost it, we can't look it up
                    for you.
                  </p>
                )}

                <hr className="ak-acct-rule" />

                <div className="ak-acct-block">
                  <Button onClick={askToForget}>Forget this device</Button>
                  <p className="ak-acct-note">
                    Signs this browser out. Your pets stay saved, and your code opens them again.
                  </p>
                </div>

                <hr className="ak-acct-rule" />

                <div className="ak-acct-block">
                  <Button className="ak-menu-delete" disabled>
                    Delete all my data
                  </Button>
                  <p className="ak-acct-note">
                    Coming soon. This will remove your pets, tasks and share link for good.
                  </p>
                </div>
              </div>
            )}
          </div>
        </div>
      </header>

      <Modal
        open={confirming}
        onClose={() => setConfirming(false)}
        title="Forget this device?"
        footer={
          <>
            <Button onClick={() => setConfirming(false)}>Cancel</Button>
            <Button variant="primary" className="ak-btn-ink" onClick={forgetDevice}>
              Forget this device
            </Button>
          </>
        }
      >
        <p className="ak-forget-text">
          This browser will sign out of Akita. Your pets and tasks stay saved, but you'll need your
          access code to open them again.
        </p>
        {confirming && (
          <div className="ak-forget-code">
            <div className="ak-forget-label">Your access code</div>
            {code ? (
              <CodeReveal code={code} />
            ) : (
              <p className="ak-acct-note">This device doesn't have your code saved.</p>
            )}
          </div>
        )}
        <p className="ak-forget-warn">
          Not sure you've saved it? Copy it now. <strong>We can't look it up for you later.</strong>
        </p>
      </Modal>
    </>
  );
}