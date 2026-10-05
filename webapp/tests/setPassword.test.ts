import { describe, expect, it } from "vitest";
import { generatePassword, hashPassword as scriptHash, upsertEnvLine } from "../scripts/set-password.mjs";
import { hashPassword, samePassword } from "../server/password";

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
