import type { Drawing } from "./api";
export type Point = { x: number; y: number };
export function box(a: Point, b: Point, pad = 0) {
  return {
    x: Math.min(a.x, b.x) - pad,
    y: Math.min(a.y, b.y) - pad,
    width: Math.abs(a.x - b.x) + 2 * pad,
    height: Math.abs(a.y - b.y) + 2 * pad,
  };
}
export type Box = ReturnType<typeof box>;
export function intersects(a: Box, b: Box) {
  return (
    a.x <= b.x + b.width &&
    b.x <= a.x + a.width &&
    a.y <= b.y + b.height &&
    b.y <= a.y + a.height
  );
}

export function fragments(d: Drawing) {
  if (!d.breaks?.length) return [d.points];
  let start = 0;
  return [...d.breaks, d.points.length].map((end) => {
    const part = d.points.slice(start, end);
    start = end;
    return part;
  });
}

// Intersect a pen segment P(t) with the full sweep of a circular brush.
// The sweep is a rectangle with a disk at each end, so even fast moves
// across a long, sparsely sampled line leave a continuous cut.
function interval(
  x: number,
  y: number,
  dx: number,
  dy: number,
  length: number,
  r: number,
) {
  let lo = 1,
    hi = 0;
  const sq = dx * dx + dy * dy;
  if (!sq)
    return Math.hypot(y, x - Math.min(length, Math.max(0, x))) <= r
      ? [0, 1]
      : null;
  function disk(cx: number) {
    const u = x - cx;
    const t = -(u * dx + y * dy) / sq;
    const span = (r * r - (u * dy - y * dx) ** 2 / sq) / sq;
    if (span <= 0) return;
    lo = Math.min(lo, t - Math.sqrt(span));
    hi = Math.max(hi, t + Math.sqrt(span));
  }
  disk(0);
  if (length) {
    disk(length);
    const slab = (a: number, v: number, min: number, max: number) => {
      if (!v)
        return a >= min && a <= max
          ? [-Infinity, Infinity]
          : [Infinity, -Infinity];
      return v > 0
        ? [(min - a) / v, (max - a) / v]
        : [(max - a) / v, (min - a) / v];
    };
    const [x0, x1] = slab(x, dx, 0, length),
      [y0, y1] = slab(y, dy, -r, r);
    const start = Math.max(x0, y0),
      end = Math.min(x1, y1);
    if (start < end) {
      lo = Math.min(lo, start);
      hi = Math.max(hi, end);
    }
  }
  lo = Math.max(0, lo);
  hi = Math.min(1, hi);
  return lo < hi ? [lo, hi] : null;
}

export function cut(
  d: Drawing,
  a: Point,
  b: Point,
  radius: number,
): Drawing | null {
  const length = Math.hypot(b.x - a.x, b.y - a.y);
  const cos = length ? (b.x - a.x) / length : 1,
    sin = length ? (b.y - a.y) / length : 0;
  const points: number[] = [],
    breaks: number[] = [];
  let changed = false;
  for (const part of fragments(d)) {
    let open = false;
    for (let i = 2; i < part.length; i += 2) {
      const x = part[i - 2],
        y = part[i - 1],
        dx = part[i] - x,
        dy = part[i + 1] - y;
      const u = d.x + x * d.sx - a.x,
        v = d.y + y * d.sy - a.y;
      const vx = dx * d.sx,
        vy = dy * d.sy;
      const size = Math.hypot(vx, vy);
      const scale = size
        ? Math.hypot(vy * d.sx, vx * d.sy) / size
        : Math.max(d.sx, d.sy);
      const hit = interval(
        u * cos + v * sin,
        v * cos - u * sin,
        vx * cos + vy * sin,
        vy * cos - vx * sin,
        length,
        radius + (d.stroke * scale) / 2,
      );
      function append(t: number) {
        points.push(
          Math.round((x + dx * t) * 1000) / 1000,
          Math.round((y + dy * t) * 1000) / 1000,
        );
      }
      function keep(from: number, to: number) {
        if (!open) {
          if (points.length) breaks.push(points.length);
          append(from);
        }
        append(to);
        open = true;
      }
      if (!hit) {
        keep(0, 1);
        continue;
      }
      changed = true;
      if (hit[0] > 0) keep(0, hit[0]);
      open = false;
      if (hit[1] < 1) keep(hit[1], 1);
    }
  }
  if (!changed) return d;
  return points.length ? { ...d, points, breaks } : null;
}
