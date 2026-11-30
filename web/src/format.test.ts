import { describe, expect, it } from "vitest";
import { niceTicks } from "./charts";
import { delta, fye, metricValue, pct, shortFye, usd, usdFull } from "./format";
import { parseHash } from "./hooks";
import { parse } from "./markdown";

describe("format", () => {
  it("formats money with sign and scale", () => {
    expect(usd(478_830_000_000)).toBe("$478.83B");
    expect(usd(-82_800_000)).toBe("−$82.80M");
    expect(usd(null)).toBe("—");
    expect(usdFull(-122_000_000)).toBe("−$122,000,000");
  });
  it("keeps percentage points and multiples distinct", () => {
    expect(delta(-0.021, "%")).toBe("−2.1 pp");
    expect(delta(0.13, "x")).toBe("+0.13×");
    expect(metricValue(0.276, "%")).toBe("27.6%");
    expect(metricValue(1.0234, "x")).toBe("1.02×");
    expect(pct(-0.0901, 2)).toBe("−9.01%");
  });
  it("labels periods by fiscal year end date", () => {
    expect(fye("2026-09-26")).toBe("FYE Sep 26, 2026");
    expect(shortFye("2024-02-03")).toBe("Feb 24");
  });
});

describe("charts", () => {
  it("always includes zero so bars and lines are honest", () => {
    const t = niceTicks(0.4, 1.6);
    expect(t[0]).toBe(0);
    expect(t[t.length - 1]).toBeGreaterThanOrEqual(1.6);
    const neg = niceTicks(-0.06, 0.1);
    expect(neg[0]).toBeLessThanOrEqual(-0.06);
    expect(neg).toContain(0);
  });
});

describe("routing", () => {
  it("parses deep links and falls back safely", () => {
    expect(parseHash("#/company/aapl/evidence", "DEMO")).toEqual({ page: "company", ticker: "AAPL", view: "evidence" });
    expect(parseHash("#/company/KO/nonsense", "DEMO")).toEqual({ page: "company", ticker: "KO", view: "overview" });
    expect(parseHash("", "DEMO")).toEqual({ page: "company", ticker: "DEMO", view: "overview" });
    expect(parseHash("#/compare", "DEMO")).toEqual({ page: "compare" });
  });
});

describe("memo markdown", () => {
  it("parses headings, bullets and quotes without HTML", () => {
    const b = parse("# Title\n\n## Section\n- one\n- two\n> note\nplain <b>not html</b>");
    expect(b.map((x) => x.type)).toEqual(["h", "h", "ul", "quote", "p"]);
    expect(b[2]).toEqual({ type: "ul", items: ["one", "two"] });
    expect(b[4]).toEqual({ type: "p", text: "plain <b>not html</b>" });  // rendered as text, never as markup
  });
});
