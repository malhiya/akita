import Brand from "./Brand";
import { Button } from "./ui";

const SAMPLE_EVENTS = [
  { color: "#F9C9BB", title: "Luna · walk", when: "8:00 am, every day" },
  { color: "#C5E2F5", title: "Max · bathtime", when: "4:00 pm, Wednesdays" },
  { color: "#DCCFF8", title: "Kat & Max · dinner", when: "6:00 pm, every day" },
];

const FEATURES = [
  {
    color: "#F9C9BB",
    title: "Plain-words tasks",
    text: "Write “bath Max Wednesdays at 4pm” and Akita fills in the rest.",
    shape: <path d="M4 20l4-1 11-11-3-3L5 16l-1 4z" />,
  },
  {
    color: "#C5E2F5",
    title: "One calendar",
    text: "Every pet in one place. Pets that share a routine show up as a single event.",
    shape: (
      <>
        <rect x="4" y="5" width="16" height="15" rx="3" />
        <path d="M4 10h16M9 3v4M15 3v4" />
      </>
    ),
  },
  {
    color: "#FAE7A2",
    title: "Spots clashes",
    text: "Overlaps, even with your own calendar, get flagged with a free time suggested.",
    shape: (
      <>
        <circle cx="12" cy="12" r="8" />
        <path d="M12 8v4l3 2" />
      </>
    ),
  },
  {
    color: "#DCCFF8",
    title: "Easy to share",
    text: "Send a private link, or subscribe from your calendar app.",
    shape: (
      <>
        <circle cx="6" cy="12" r="2.5" />
        <circle cx="18" cy="6" r="2.5" />
        <circle cx="18" cy="18" r="2.5" />
        <path d="M8.2 10.8l7.6-3.6M8.2 13.2l7.6 3.6" />
      </>
    ),
  },
];

export default function Home({ onStart, onEnterCode }) {
  return (
    <div className="ak-app">
      <div className="ak-home">
        <header className="ak-home-top">
          <Brand />
          <Button onClick={onEnterCode}>I have an access code</Button>
        </header>

        <section className="ak-hero">
          <div className="ak-hero-copy">
            <span className="ak-hero-badge">Pet care, planned</span>
            <h1>Tell us the routine. We'll build the schedule.</h1>
            <p className="ak-hero-lead">
              Type your pets' tasks in plain words, see them on one calendar, and share it with the
              people who help.
            </p>
            <div className="ak-hero-actions">
              <Button variant="primary" className="ak-home-cta" onClick={onStart}>
                Try as guest
              </Button>
              <Button className="ak-home-cta" onClick={onEnterCode}>
                I have an access code
              </Button>
            </div>
            <p className="ak-hero-note">
              No account needed. You'll get a private access code, so you can find your pets again on
              any device.
            </p>
          </div>

          <div className="ak-hero-card">
            <div className="ak-hero-label">You type</div>
            <div className="ak-hero-typed">walk Luna every day at 8am</div>
            <div className="ak-hero-label">Akita adds</div>
            {SAMPLE_EVENTS.map((e) => (
              <div key={e.title} className="ak-hero-event" style={{ background: e.color }}>
                <b>{e.title}</b>
                <span>{e.when}</span>
              </div>
            ))}
          </div>
        </section>

        <section className="ak-features" aria-label="What Akita does">
          {FEATURES.map((f) => (
            <div key={f.title} className="ak-feature">
              <div className="ak-home-icon" style={{ background: f.color }}>
                <svg
                  width="26"
                  height="26"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  aria-hidden="true"
                >
                  {f.shape}
                </svg>
              </div>
              <h2>{f.title}</h2>
              <p>{f.text}</p>
            </div>
          ))}
        </section>

        <p className="ak-home-foot">Scheduling aid, not veterinary advice.</p>
      </div>
    </div>
  );
}