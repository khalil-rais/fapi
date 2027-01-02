import { type FormEvent, useState } from "react";

interface Props {
  error: string;
  onLogin: (key: string) => void;
}

export function Login({ error, onLogin }: Props) {
  const [key, setKey] = useState("");

  function submit(event: FormEvent) {
    event.preventDefault();
    onLogin(key);
  }

  return (
    <main className="min-vh-100 d-flex align-items-center justify-content-center p-3">
      <form onSubmit={submit} className="card shadow-sm w-100" style={{ maxWidth: "24rem" }}>
        <div className="card-body p-4">
          <h1 className="h5 mb-3">ThermoPilot Backend</h1>
          <label htmlFor="api-key" className="form-label">
            API-Key
          </label>
          <input
            id="api-key"
            type="password"
            className="form-control"
            autoComplete="current-password"
            autoFocus
            required
            // Header erlauben nur ASCII-Zeichen.
            pattern="[\x21-\x7E]+"
            title="Nur Buchstaben ohne Umlaute, Ziffern und Sonderzeichen"
            value={key}
            onChange={(event) => setKey(event.target.value)}
          />
          {error && (
            <div role="alert" className="alert alert-danger py-2 mt-3 mb-0">
              {error}
            </div>
          )}
          <button type="submit" className="btn btn-primary w-100 mt-3">
            Anmelden
          </button>
        </div>
      </form>
    </main>
  );
}
