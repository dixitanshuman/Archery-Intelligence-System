import { APP_TITLE } from "./brand";
/** Sending the code. Gmail's REST API with a send-only refresh token; no Google library. */
export interface Mailer {
  sendCode(to: string, code: string): Promise<void>;
}

export function codeMessage(code: string): { subject: string; text: string } {
  return {
    subject: `${APP_TITLE} sign-in code: ${code}`,
    text: [
      `Your sign-in code is ${code}.`,
      "",
      "It works once and expires in 10 minutes.",
      "",
      "If you didn't ask for this, ignore this email.",
    ].join("\n"),
  };
}

export function rawMessage(from: string, to: string, code: string): string {
  const { subject, text } = codeMessage(code);
  const mime = [
    `From: ${from}`,
    `To: ${to}`,
    `Subject: ${subject}`,
    "MIME-Version: 1.0",
    'Content-Type: text/plain; charset="UTF-8"',
    "",
    text,
  ].join("\r\n");
  return Buffer.from(mime, "utf-8").toString("base64url");
}

/** Development only: prints the code. mailerFromEnv refuses it outside netlify dev. */
export class ConsoleMailer implements Mailer {
  async sendCode(to: string, code: string): Promise<void> {
    console.log(`[dev mail] sign-in code for ${to}: ${code}`);
  }
}

interface GmailConfig {
  clientId: string;
  clientSecret: string;
  refreshToken: string;
  sender: string;
  fetch?: typeof fetch;
}

export class GmailMailer implements Mailer {
  private token: { value: string; until: number } | null = null;

  constructor(private readonly config: GmailConfig) {}

  private get fetcher(): typeof fetch {
    return this.config.fetch ?? fetch;
  }

  private async accessToken(): Promise<string> {
    if (this.token && this.token.until > Date.now() + 60_000) return this.token.value;
    const res = await this.fetcher("https://oauth2.googleapis.com/token", {
      method: "POST",
      headers: { "content-type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams({
        client_id: this.config.clientId,
        client_secret: this.config.clientSecret,
        refresh_token: this.config.refreshToken,
        grant_type: "refresh_token",
      }),
      signal: AbortSignal.timeout(4000),
    });
    if (!res.ok) throw new Error(`token exchange failed: ${res.status}`);
    const body = (await res.json()) as { access_token: string; expires_in: number };
    this.token = { value: body.access_token, until: Date.now() + body.expires_in * 1000 };
    return body.access_token;
  }

  async sendCode(to: string, code: string): Promise<void> {
    const res = await this.fetcher("https://gmail.googleapis.com/gmail/v1/users/me/messages/send", {
      method: "POST",
      headers: { authorization: `Bearer ${await this.accessToken()}`, "content-type": "application/json" },
      body: JSON.stringify({ raw: rawMessage(this.config.sender, to, code) }),
      signal: AbortSignal.timeout(4000),
    });
    if (!res.ok) throw new Error(`gmail send failed: ${res.status}`);
  }
}

export function mailerFromEnv(env: Record<string, string | undefined> = process.env): Mailer {
  if (env.MAIL_MODE === "console") {
    if (env.NETLIFY_DEV !== "true" && env.CONTEXT !== "dev") {
      throw new Error("MAIL_MODE=console works only under netlify dev.");
    }
    return new ConsoleMailer();
  }
  const need = (name: string): string => {
    const value = env[name];
    if (!value) throw new Error(`${name} is not set`);
    return value;
  };
  return new GmailMailer({
    clientId: need("GMAIL_CLIENT_ID"),
    clientSecret: need("GMAIL_CLIENT_SECRET"),
    refreshToken: need("GMAIL_REFRESH_TOKEN"),
    sender: need("GMAIL_SENDER"),
  });
}
