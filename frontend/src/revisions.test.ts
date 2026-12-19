import { expect, it } from "vitest";
import { Timeline, type EventRow } from "./revisions";
it("buffers gaps and ignores duplicates across snapshots", () => {
  const t = new Timeline();
  const ev = (revision: number) =>
    ({ revision, payload: { id: "a", type: "object.create" } }) as EventRow;
  t.push(ev(3));
  expect(t.revision).toBe(0);
  t.reset(1, []);
  t.push(ev(2));
  t.push(ev(2));
  expect(t.objects.get("a")?.version).toBe(3);
  expect(t.buffer.size).toBe(0);
});
