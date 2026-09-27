import { useState, type FormEvent } from "react";
import { useNavigate, useSearchParams } from "react-router";
import { APP_SUBLINE, APP_TAGLINE, APP_TITLE } from "../../netlify/lib/brand";
import { Wordmark } from "../components/Brand";
import { postJson } from "../lib/api";
import { safeNext } from "../lib/format";

const OFFLINE = "Can't reach the site. Check your connection.";

export function SignIn() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const next = safeNext(params.get("next"));
  const [step, setStep] = useState<"email" | "code">("email");
  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");
  const [info, setInfo] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function sendCode(event?: FormEvent) {
    event?.preventDefault();
    setBusy(true); setError(null); setInfo(null);
    const res = await postJson("/api/auth/request-code", { email }).catch(() => null);
    setBusy(false);
    if (!res) { setError(OFFLINE); return; }
    if (res.status === 200) {
      setStep("code"); setCode("");
      setInfo(`We sent a 6-digit code to ${String(res.body.email ?? email)}. It expires in 10 minutes.`);
      return;
    }
    setError(String(res.body.message ?? "Something went wrong."));
  }

  async function verify(event: FormEvent) {
    event.preventDefault();
    setBusy(true); setError(null);
    const res = await postJson("/api/auth/verify", { email, code }).catch(() => null);
    setBusy(false);
    if (!res) { setError(OFFLINE); return; }
    if (res.status === 200) { navigate(next, { replace: true }); return; }
    setError(String(res.body.message ?? "Something went wrong."));
  }

  return (
    <main className="signin">
      <div className="signin-card">
        <Wordmark height={150} />
        <h1 className="sr-only">{APP_TITLE}</h1>
        <div className="tagline">{APP_TAGLINE}</div>
        <div className="subline">{APP_SUBLINE}</div>
        {step === "email" ? (
          <form onSubmit={sendCode}>
            <p>For Vijayi Bharat staff. Sign in with your VBF email and we'll send you a code.</p>
            <label htmlFor="email">VBF email</label>
            <input id="email" type="email" autoComplete="email" required placeholder="name@vijayibharat.org"
              value={email} onChange={(e) => setEmail(e.target.value)} />
            <button className="primary" disabled={busy}>{busy ? "Sending…" : "Send code"}</button>
          </form>
        ) : (
          <form onSubmit={verify}>
            <p>{info}</p>
            <label htmlFor="code">Code</label>
            <input id="code" className="code" inputMode="numeric" autoComplete="one-time-code"
              pattern="[0-9]{6}" maxLength={6} required value={code}
              onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} />
            <button className="primary" disabled={busy || code.length !== 6}>{busy ? "Checking…" : "Sign in"}</button>
            <button type="button" className="link" onClick={() => sendCode()}>Send a new code</button>
            {" · "}
            <button type="button" className="link" onClick={() => { setStep("email"); setError(null); }}>
              Use a different email
            </button>
          </form>
        )}
        {error && <p className="error" role="alert">{error}</p>}
      </div>
    </main>
  );
}
