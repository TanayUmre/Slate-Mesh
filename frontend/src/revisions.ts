import type { Shape } from "./api";
export type EventRow = {
  revision: number;
  payload: Shape & { type: string; operation_id: string };
};
export class Timeline {
  revision = 0;
  objects = new Map<string, Shape>();
  buffer = new Map<number, EventRow>();
  reset(r: number, objects: Shape[]) {
    this.objects = new Map(objects.map((o) => [o.id, o]));
    this.revision = r;
    for (const k of this.buffer.keys()) if (k <= r) this.buffer.delete(k);
    this.drain();
  }
  push(event: EventRow) {
    if (event.revision > this.revision) this.buffer.set(event.revision, event);
    this.drain();
  }
  drain() {
    while (this.buffer.has(this.revision + 1)) {
      const { payload: p } = this.buffer.get(++this.revision)!;
      this.buffer.delete(this.revision);
      if (p.type === "object.delete") this.objects.delete(p.id);
      else
        this.objects.set(p.id, {
          id: p.id,
          object_type: p.object_type,
          data: p.data,
          version: this.revision,
        });
    }
  }
}
