import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { createElement } from "react";
import { MemoryRouter } from "react-router";
import { Brand } from "../src/components/Brand";

describe("the bar's brand", () => {
  it("leads with the Vijayi Bharat logo, then the BullsAi wordmark", () => {
    const html = renderToStaticMarkup(createElement(MemoryRouter, null, createElement(Brand)));
    const logo = html.indexOf('src="/brand/vbf-logo.jpg"');
    expect(logo).toBeGreaterThan(-1);
    expect(html).not.toContain('class="bm"');
    expect(html.indexOf('class="wm"')).toBeGreaterThan(logo);
  });
});
