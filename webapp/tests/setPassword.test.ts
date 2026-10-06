import { describe, expect, it } from "vitest";
import { generatePassword, hashPassword as scriptHash, refuseIfTooLong, upsertEnvLine } from "../scripts/set-password.mjs";
import { hashPassword, MAX_PASSWORD_LENGTH, samePassword } from "../server/password";

describe("generatePassword", () => {
  // 4 words from 24 (log2 24^4 = 18.3 bits) plus 5 characters from a 31-character
  // alphabet (log2 31^5 = 24.8 bits): 43.1 bits in all, e.g. gold-nock-riser-vane-7K2QM.
  it("is four words and an unambiguous suffix, so it can be read out over a phone", () => {
    expect(generatePassword()).toMatch(/^[a-z]+(-[a-z]+){3}-[2-9A-HJKMNP-Z]{5}$/);
  });

  it("never uses a character that could be mistaken for 1, 0, I, L or O in the suffix", () => {
    for (let i = 0; i < 200; i++) {
      expect(generatePassword().split("-").pop()).not.toMatch(/[01ILOa-z]/);
    }
  });

  it("differs every time", () => {
    expect(generatePassword()).not.toBe(generatePassword());
  });

  it("produces something the checker accepts", () => {
    const password = generatePassword();
    expect(samePassword(hashPassword(password), password)).toBe(true);
  });
});

describe("the script's own hash", () => {
  // The script inlines scrypt so `node scripts/set-password.mjs` needs no TypeScript
  // loader. This is the guard that stops the two copies drifting apart.
  it("is accepted by the server's checker", () => {
    const password = generatePassword();
    expect(samePassword(scriptHash(password), password)).toBe(true);
  });

  it("is rejected by the server's checker for a different password", () => {
    expect(samePassword(scriptHash(generatePassword()), generatePassword())).toBe(false);
  });
});

describe("the script's hash shape", () => {
  // samePassword now insists on a 32-byte key, so drift in KEY_BYTES would already fail
  // the round-trip above; it takes the salt as given, though, so this pins 16 and 32 bytes.
  it("is 32 hex characters of salt and 64 of key", () => {
    expect(scriptHash("x")).toMatch(/^[0-9a-f]{32}:[0-9a-f]{64}$/);
  });
});

describe("refuseIfTooLong", () => {
  it("accepts a password at the server's limit, and the server accepts its hash", () => {
    const password = "a".repeat(MAX_PASSWORD_LENGTH);
    expect(refuseIfTooLong(password)).toBeNull();
    expect(samePassword(scriptHash(password), password)).toBe(true);
  });

  it("refuses one character over, naming the limit, because the site could not accept it", () => {
    const password = "a".repeat(MAX_PASSWORD_LENGTH + 1);
    expect(samePassword(scriptHash(password), password)).toBe(false);
    const message = refuseIfTooLong(password);
    expect(message).toContain(String(MAX_PASSWORD_LENGTH));
    expect(message).toMatch(/could not accept|cannot accept/);
  });

  it("never echoes the password", () => {
    const password = "secretsecret".repeat(30);
    expect(refuseIfTooLong(password)).not.toContain("secretsecret");
  });

  it("accepts a generated password", () => {
    expect(refuseIfTooLong(generatePassword())).toBeNull();
  });
});

describe("upsertEnvLine", () => {
  it("adds the line when the key is absent", () => {
    expect(upsertEnvLine("A=1\n", "SITE_PASSWORD_HASH", "ab:cd")).toBe("A=1\nSITE_PASSWORD_HASH=ab:cd\n");
  });

  it("replaces the line when the key is present, leaving the rest alone", () => {
    const before = "A=1\nSITE_PASSWORD_HASH=old\nB=2\n";
    expect(upsertEnvLine(before, "SITE_PASSWORD_HASH", "new")).toBe("A=1\nSITE_PASSWORD_HASH=new\nB=2\n");
  });

  it("does not touch a key that merely starts the same", () => {
    const before = "SITE_PASSWORD_HASH_OLD=keep\n";
    expect(upsertEnvLine(before, "SITE_PASSWORD_HASH", "new"))
      .toBe("SITE_PASSWORD_HASH_OLD=keep\nSITE_PASSWORD_HASH=new\n");
  });
});

describe("upsertEnvLine, tolerant of how the line was written", () => {
  it.each([
    ["an export prefix", "export SITE_PASSWORD_HASH=old"],
    ["leading whitespace", "  SITE_PASSWORD_HASH=old"],
    ["a space before the equals sign", "SITE_PASSWORD_HASH = old"],
    ["export, a tab and spaces together", "\texport   SITE_PASSWORD_HASH  =  old"],
  ])("replaces a line written with %s, leaving exactly one line for the key", (_label, existing) => {
    const after = upsertEnvLine(`A=1\n${existing}\nB=2\n`, "SITE_PASSWORD_HASH", "new");
    expect(after).toBe("A=1\nSITE_PASSWORD_HASH=new\nB=2\n");
    expect(after.split("\n").filter((l) => /SITE_PASSWORD_HASH\s*=/.test(l))).toHaveLength(1);
  });

  it("collapses a file that already has the key twice into one line", () => {
    const before = "SITE_PASSWORD_HASH=a\nB=2\nexport SITE_PASSWORD_HASH=b\n";
    expect(upsertEnvLine(before, "SITE_PASSWORD_HASH", "new")).toBe("SITE_PASSWORD_HASH=new\nB=2\n");
  });

  it("leaves a commented-out line and a longer key alone", () => {
    const before = "# SITE_PASSWORD_HASH=old\nexport SITE_PASSWORD_HASH_OLD=keep\n";
    expect(upsertEnvLine(before, "SITE_PASSWORD_HASH", "new")).toBe(`${before}SITE_PASSWORD_HASH=new\n`);
  });
});
