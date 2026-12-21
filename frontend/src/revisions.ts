import type { Shape } from "./api";
export type Change =
  | (Omit<Shape, "version"> & { type: "object.create" })
  | (Shape & { type: "object.update" })
  | { type: "object.delete"; id: string; version: number };
export type EventRow = {
  revision: number;
  payload: (Change | { type: "objects.edit"; changes: Change[] }) & {
    operation_id: string;
  };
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
      for (const change of p.type === "objects.edit" ? p.changes : [p]) {
        if (change.type === "object.delete") this.objects.delete(change.id);
        else
          this.objects.set(change.id, {
            id: change.id,
            object_type: change.object_type,
            data: change.data,
            version: this.revision,
          });
      }
    }
  }
}
