import { expect, it } from "vitest";
import { cut, fragments } from "./eraser";
const d = {
  x: 0,
  y: 0,
  w: 100,
  h: 0,
  sx: 1,
  sy: 1,
  points: [0, 0, 100, 0],
  color: "#010203",
  stroke: 4,
  text: "",
};
const a = { x: 50, y: -70 },
  b = { x: 50, y: 70 };
it("clips between pointer samples and preserves both sides", () => {
  const result = cut(d, a, b, 8)!;
  expect(fragments(result)).toEqual([
    [0, 0, 40, 0],
    [60, 0, 100, 0],
  ]);
  expect(cut(result, a, b, 8)).toBe(result);
});
it("keeps previous breaks on another tap", () => {
  const p = { x: 20, y: 0 };
  expect(fragments(cut(cut(d, a, b, 8)!, p, p, 3)!)).toEqual([
    [0, 0, 15, 0],
    [25, 0, 40, 0],
    [60, 0, 100, 0],
  ]);
});
it("handles scaled thick strokes, misses and full removal", () => {
  expect(cut({ ...d, sx: 2, sy: 2, stroke: 10 }, a, b, 10)?.points).toEqual([
    0, 0, 15, 0, 35, 0, 100, 0,
  ]);
  expect(cut(d, a, a, 5)).toBe(d);
  expect(cut(d, a, b, 60)).toBeNull();
});
it("cuts both arms of a returning path", () => {
  expect(
    fragments(cut({ ...d, points: [0, 0, 100, 0, 100, 20, 0, 20] }, a, b, 8)!),
  ).toHaveLength(3);
});
