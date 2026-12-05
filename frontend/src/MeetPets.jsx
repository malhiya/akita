import { useRef, useState } from "react";
import Avatar from "./Avatar";
import Brand from "./Brand";
import { PET_COLORS } from "./petColors";
import { Button, Chip, Field } from "./ui";

const KINDS = ["Dog", "Cat", "Other"];

const blankPet = (id) => ({ id, name: "", kind: "Dog", other: "", age: "", notes: "" });

// First-run step 1: who you are and which pets to start with. onFinish(name, pets) creates
// the guest and its pets (see App); it throws an Error with a friendly message if it fails.
export default function MeetPets({ onBack, onFinish }) {
  const [ownerName, setOwnerName] = useState("");
  const [pets, setPets] = useState(() => [blankPet(0)]);
  const nextId = useRef(1);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const setPet = (id, changes) =>
    setPets((list) => list.map((p) => (p.id === id ? { ...p, ...changes } : p)));

  function addPet() {
    const id = nextId.current++;
    setPets((list) => [...list, blankPet(id)]);
  }

  const removePet = (id) => setPets((list) => list.filter((p) => p.id !== id));

  async function handleSubmit(e) {
    e.preventDefault();
    const incomplete =
      !ownerName.trim() ||
      pets.some((p) => !p.name.trim() || (p.kind === "Other" && !p.other.trim()));
    if (incomplete) {
      setError("Please fill in your name, and a name and kind for each pet.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      await onFinish(
        ownerName.trim(),
        pets.map((p) => ({
          name: p.name.trim(),
          species: p.kind === "Other" ? p.other.trim() : p.kind,
          age: parseInt(p.age, 10),
          health_notes: p.notes.trim() || null,
        }))
      );
    } catch (err) {
      setError(err.message || "Something went wrong. Please try again.");
      setBusy(false);
    }
  }

  return (
    <div className="ak-app">
      <div className="ak-meet">
        <header className="ak-meet-top">
          <Brand />
          <Button type="button" onClick={onBack} disabled={busy}>Back</Button>
        </header>

        <form className="ak-meet-card" onSubmit={handleSubmit}>
          <span className="ak-hero-badge">Step 1 of 2</span>
          <h1>Let's meet your pets.</h1>
          <p className="ak-meet-lead">
            Each pet needs a name, a kind and an age. You can add more pets any time.
          </p>

          <Field label="What should we call you?">
            <input
              required
              autoComplete="given-name"
              value={ownerName}
              onChange={(e) => setOwnerName(e.target.value)}
            />
          </Field>

          {pets.map((p, i) => {
            const label = p.name.trim() || `pet ${i + 1}`;
            return (
              <div key={p.id} className="ak-meet-pet">
                <div className="ak-meet-pet-head">
                  <Avatar name={p.name.trim() || "?"} color={PET_COLORS[i % PET_COLORS.length]} size={56} />
                  <div className="ak-meet-grow">
                    <Field label="Pet's name">
                      <input
                        required
                        value={p.name}
                        onChange={(e) => setPet(p.id, { name: e.target.value })}
                      />
                    </Field>
                  </div>
                  {pets.length > 1 && (
                    <Button
                      type="button"
                      size="sm"
                      variant="danger"
                      aria-label={`Remove ${label}`}
                      onClick={() => removePet(p.id)}
                    >
                      Remove
                    </Button>
                  )}
                </div>

                <div className="ak-choice" role="group" aria-labelledby={`kind-${p.id}`}>
                  <span id={`kind-${p.id}`} className="ak-field-label">Kind of pet</span>
                  <div className="ak-chips">
                    {KINDS.map((k) => (
                      <Chip
                        key={k}
                        type="button"
                        selected={p.kind === k}
                        onClick={() => setPet(p.id, { kind: k })}
                      >
                        {k}
                      </Chip>
                    ))}
                  </div>
                </div>

                {p.kind === "Other" && (
                  <Field label="What kind of pet?">
                    <input
                      required
                      value={p.other}
                      onChange={(e) => setPet(p.id, { other: e.target.value })}
                    />
                  </Field>
                )}

                <div className="ak-meet-age">
                  <Field label="Age in years" hint="Use 0 if under one year.">
                    <input
                      type="number"
                      min="0"
                      required
                      inputMode="numeric"
                      value={p.age}
                      onChange={(e) => setPet(p.id, { age: e.target.value })}
                    />
                  </Field>
                </div>

                <Field
                  label="Health notes (optional)"
                  hint="Akita reads these when it picks a task's priority."
                >
                  <textarea
                    rows={2}
                    placeholder="For example: takes joint medicine with breakfast"
                    value={p.notes}
                    onChange={(e) => setPet(p.id, { notes: e.target.value })}
                  />
                </Field>
              </div>
            );
          })}

          <Button type="button" onClick={addPet} disabled={busy}>+ Add another pet</Button>

          <Button variant="primary" type="submit" className="ak-btn-block" disabled={busy}>
            {busy ? "Setting things up..." : "Continue"}
          </Button>
          {error && <p className="ak-error" role="alert">{error}</p>}
          <p className="ak-hint">No email and no password. Next, you'll get a private access code.</p>
        </form>
      </div>
    </div>
  );
}