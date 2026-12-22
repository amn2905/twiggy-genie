import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

function walkFiles(dir: string): string[] {
  const out: string[] = [];
  for (const entry of readdirSync(dir)) {
    const full = join(dir, entry);
    const st = statSync(full);
    if (st.isDirectory()) out.push(...walkFiles(full));
    else if (/\.(ts|tsx)$/.test(entry) && !/\.test\.(ts|tsx)$/.test(entry)) out.push(full);
  }
  return out;
}

describe("Frontend architectural security boundaries", () => {
  it("never connects directly to MCP server or calls checkout/place-order from browser", () => {
    const files = walkFiles(join(process.cwd(), "src"));
    expect(files.length).toBeGreaterThan(10);

    for (const file of files) {
      const content = readFileSync(file, "utf-8");
      expect(content, `${file} must not call /api/checkout/place-order`).not.toContain(
        "/api/checkout/place-order",
      );
      expect(content, `${file} must not connect directly to :8001`).not.toContain(":8001");
      expect(content, `${file} must not read INTERNAL_SERVICE_SECRET`).not.toContain(
        "INTERNAL_SERVICE_SECRET",
      );
      expect(content, `${file} must not read GENIE_LLM_API_KEY`).not.toContain(
        "GENIE_LLM_API_KEY",
      );
      expect(content, `${file} must not read GENIE_ENCRYPTION_KEY`).not.toContain(
        "GENIE_ENCRYPTION_KEY",
      );
      expect(content, `${file} must not use localStorage for sessions`).not.toContain(
        "localStorage",
      );
      expect(content, `${file} must not use rehype-raw`).not.toContain("rehype-raw");
    }
  });
});
