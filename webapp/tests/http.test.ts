import { describe, expect, it } from "vitest";
import { isJsonContentType } from "../netlify/lib/http";

describe("isJsonContentType", () => {
  it("accepts the JSON media type, case-insensitively and with parameters", () => {
    expect(isJsonContentType("application/json")).toBe(true);
    expect(isJsonContentType("Application/JSON; charset=utf-8")).toBe(true);
  });

  it("refuses anything that isn't exactly the JSON media type", () => {
    expect(isJsonContentType("text/plain; x=application/json")).toBe(false);
    expect(isJsonContentType("application/jsonx")).toBe(false);
    expect(isJsonContentType(null)).toBe(false);
    expect(isJsonContentType("")).toBe(false);
  });
});
