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
    <main className="flex min-h-screen items-center justify-center p-4">
      <form
        onSubmit={submit}
        className="w-full max-w-sm space-y-4 rounded-xl bg-white p-6 shadow-sm ring-1 ring-slate-200"
      >
        <h1 className="text-lg font-semibold">ThermoPilot Client</h1>
        <div>
          <label htmlFor="ui-key" className="mb-1 block text-sm font-medium text-slate-700">
            UI-Schlüssel
          </label>
          <input
            id="ui-key"
            type="password"
            className="input"
            autoComplete="current-password"
            autoFocus
            required
            pattern="[\x21-\x7E]+"
            title="Nur Buchstaben ohne Umlaute, Ziffern und Sonderzeichen"
            value={key}
            onChange={(event) => setKey(event.target.value)}
          />
        </div>
        {error && (
          <p role="alert" className="text-sm text-red-700">
            {error}
          </p>
        )}
        <button type="submit" className="btn btn-primary w-full">
          Anmelden
        </button>
      </form>
    </main>
  );
}
