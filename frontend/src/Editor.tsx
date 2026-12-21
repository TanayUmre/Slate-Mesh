import { InlineText } from "./InlineText";
import { SizePicker } from "./SizePicker";
import {
  box,
  cut,
  fragments,
  intersects,
  type Box,
  type Point,
} from "./eraser";
import type { Change } from "./revisions";
import {
  memo,
  useMemo,
  useLayoutEffect,
  useState,
  useRef,
  useEffect,
} from "react";
import {
  Stage,
  Layer,
  Line,
  Rect,
  Ellipse,
  Text,
  Arrow,
  Group,
  Transformer,
} from "react-konva";
import type Konva from "konva";
import {
  MousePointer2,
  Hand,
  Pencil,
  Highlighter,
  Eraser,
  Square,
  Circle,
  Minus,
  MoveUpRight,
  Type,
  StickyNote,
  Trash2,
  Undo2,
  Redo2,
  Plus,
  Download,
  ArrowLeft,
  Share2,
} from "lucide-react";
import { type Board, type Shape, tint } from "./api";
import { useBoard } from "./useBoard";
import { Share } from "./main";
const tools = {
  select: MousePointer2,
  pan: Hand,
  pen: Pencil,
  highlighter: Highlighter,
  rectangle: Square,
  circle: Circle,
  line: Minus,
  arrow: MoveUpRight,
  text: Type,
  sticky: StickyNote,
  eraser: Eraser,
};
function freehand(type: string) {
  return type === "pen" || type === "highlighter";
}
const Graphic = memo(function Graphic({
  shape: { object_type: k, data: d },
}: {
  shape: Shape;
}) {
  const props = { stroke: d.color, strokeWidth: d.stroke };
  const box = {
    x: Math.min(0, d.w),
    y: Math.min(0, d.h),
    width: Math.abs(d.w),
    height: Math.abs(d.h),
  };
  const path = { ...props, points: [0, 0, d.w, d.h], hitStrokeWidth: 15 };
  switch (k) {
    case "rectangle":
      return <Rect {...box} {...props} fill="transparent" />;
    case "circle":
      return (
        <Ellipse
          x={d.w / 2}
          y={d.h / 2}
          radiusX={box.width / 2}
          radiusY={box.height / 2}
          {...props}
          fill="transparent"
        />
      );
    case "pen":
    case "highlighter":
      return (
        <>
          {fragments(d).map((points, i) => (
            <Line
              key={i}
              {...props}
              points={points}
              opacity={d.opacity ?? 1}
              lineJoin="round"
              lineCap="round"
              hitStrokeWidth={Math.max(15, d.stroke)}
            />
          ))}
        </>
      );
    case "line":
      return <Line {...path} />;
    case "arrow":
      return <Arrow {...path} fill={d.color} />;
    case "sticky":
      return (
        <>
          <Rect
            width={180}
            height={160}
            fill="#ffe995"
            shadowBlur={6}
            shadowOpacity={0.12}
          />
          <Text
            text={d.text}
            fill={d.color}
            width={180}
            height={160}
            padding={14}
            fontSize={20}
          />
        </>
      );
    default:
      return <Text text={d.text} fontSize={18 + d.stroke * 2} fill={d.color} />;
  }
});
export default function Editor({
  board,
  exit,
}: {
  board: Board;
  exit: () => void;
}) {
  const {
    send,
    canUndo,
    canRedo,
    objects,
    revision,
    status,
    role,
    peers,
    self,
    pending,
    notice,
    notify,
  } = useBoard(board, exit);
  const [tool, choose] = useState("pen"),
    [ink, paint] = useState("#30334c"),
    [highlight, setHighlight] = useState("#ffdb00"),
    [opacity, setOpacity] = useState(40),
    [widths, setWidths] = useState<Record<string, number>>({
      pen: 3,
      eraser: 20,
      highlighter: 20,
    }),
    [zoom, scale] = useState(1),
    [pos, pan] = useState({ x: 0, y: 0 }),
    [size, resize] = useState({ width: innerWidth, height: innerHeight }),
    [draft, preview] = useState<Shape>(),
    [share, sharing] = useState(false);
  const stage = useRef<Konva.Stage>(null),
    transform = useRef<Konva.Transformer>(null),
    last = useRef(0),
    area = useRef<HTMLDivElement>(null);
  const editable = role !== "viewer" && status === "Live";
  useEffect(() => {
    const observer = new ResizeObserver(([r]) =>
      resize({ width: r.contentRect.width, height: r.contentRect.height }),
    );
    observer.observe(area.current!);
    return () => observer.disconnect();
  }, []);
  const [selected, select] = useState<string[]>([]);
  const clipboard = useRef<{
    items: Pick<Shape, "object_type" | "data">[];
    offset: number | null;
  }>({ items: [], offset: 0 });
  const [editing, edit] = useState<Shape>();
  const [marquee, mark] = useState<Box>();
  const [brush, setBrush] = useState<Point>();
  const [cuts, showCuts] = useState(new Map<string, Shape | null>());
  const changes = useRef(new Map<string, Shape | null>());
  const original = useRef(new Map<string, Shape>());
  const sweep = useRef<Point | null>(null);
  const drag = useRef<{ start: Point; initial: string[] } | null>(null);
  const nodes = useRef(new Map<string, Konva.Group>());
  const index = useMemo(
    () => new Map(objects.map((o) => [o.id, o])),
    [objects],
  );
  // Retain the preview until the authoritative update or a sync arrives.
  useEffect(() => {
    if (!sweep.current) showCuts((prev) => (prev.size ? new Map() : prev));
    select((prev) => {
      const next = prev.filter((id) => index.has(id));
      return next.length === prev.length ? prev : next;
    });
  }, [objects, index]);

  const [bounds, setBounds] = useState(new Map<string, Box>());
  // Eraser diameter is measured on screen, while cuts use board coordinates.
  const radius = widths.eraser / (2 * zoom);
  const active = role === "viewer" ? "pan" : tool;
  const highlighting = active === "highlighter";
  const color = highlighting ? highlight : ink;
  const stroke = widths[active] ?? 3;
  const writable = editable && !editing;
  useLayoutEffect(() => {
    const map = new Map<string, Box>();
    for (const [id, node] of nodes.current)
      map.set(id, node.getClientRect({ relativeTo: stage.current! }));
    setBounds(map);
  }, [objects, editing]);
  useLayoutEffect(() => {
    const targets = selected.flatMap((id) => nodes.current.get(id) ?? []);
    transform.current?.nodes(writable && active === "select" ? targets : []);
  }, [selected, objects, writable, active]);
  useEffect(() => {
    if (!editable) {
      edit(undefined);
      select([]);
      cancel();
    }
  }, [editable]);
  function commit(items: Change[]) {
    // Keep batches within the server's 64 KiB frame limit, including UTF-8 text.
    let batch: Change[] = [],
      bytes = 0;
    function flush() {
      if (batch.length === 1) send(batch[0]);
      else if (batch.length) send({ type: "objects.edit", changes: batch });
      batch = [];
      bytes = 0;
    }
    for (const item of items) {
      const size = new TextEncoder().encode(JSON.stringify(item)).length + 1;
      if (
        size > 65000 ||
        (item.type !== "object.delete" &&
          (item.data.points.length > 8000 ||
            (item.data.breaks?.length ?? 0) > 1999))
      ) {
        showCuts(new Map());
        alert("This stroke is too detailed to save. Try a shorter stroke.");
        return;
      }
      if (batch.length === 500 || bytes + size > 65000) flush();
      batch.push(item);
      bytes += size;
    }
    flush();
  }
  function deletion(o: Shape): Change {
    return { type: "object.delete", id: o.id, version: o.version };
  }
  function remove() {
    if (!writable) return;
    commit(
      selected.flatMap((id) =>
        index.has(id) ? [deletion(index.get(id)!)] : [],
      ),
    );
    select([]);
  }
  function erase(p: Point) {
    const a = sweep.current ?? p;
    sweep.current = p;
    const region = box(a, p, radius);
    let changed = false;
    for (const [id, rect] of bounds) {
      if (!intersects(region, rect)) continue;
      const o = changes.current.has(id)
        ? changes.current.get(id)
        : index.get(id);
      if (!o || !freehand(o.object_type)) continue;
      const data = cut(o.data, a, p, radius);
      if (data === o.data) continue;
      original.current.set(id, o);
      changes.current.set(id, data ? { ...o, data } : null);
      changed = true;
    }
    if (changed) showCuts(new Map(changes.current));
  }
  function requestHistory(redo: boolean) {
    if (!writable || draft || drag.current || sweep.current || moving.current)
      return;
    send({ type: redo ? "history.redo" : "history.undo" });
  }
  function clipboardOperation(changes: Change[]) {
    // Keep each cut or paste in one undo step, reserving space for the operation ID.
    if (!changes.length || changes.length > 500) return;
    const op =
      changes.length === 1 ? changes[0] : { type: "objects.edit", changes };
    if (new TextEncoder().encode(JSON.stringify(op)).length <= 65536 - 64)
      return op;
  }
  function copySelection(cut: boolean) {
    const ids = new Set(selected);
    // Preserve stacking order regardless of the order objects were selected.
    const targets = objects.filter((o) => ids.has(o.id));
    const items = targets.map(({ object_type, data }) => ({
      object_type,
      data,
    }));
    if (!items.length) return;
    const snapshot = structuredClone(items);
    if (cut) {
      // A delete is smaller than a create. Check that the clipboard will fit
      // on the first paste before removing anything from the board.
      const restore = targets.map(({ id, object_type, data }) => ({
        type: "object.create" as const,
        id,
        object_type,
        data,
      }));
      const op = clipboardOperation(targets.map(deletion));
      if (!op || !clipboardOperation(restore)) {
        notify("Selection too large to cut. Select fewer objects.");
        return;
      }
      if (!send(op)) return;
      select([]);
    }
    clipboard.current = { items: snapshot, offset: cut ? null : 0 };
    notify(
      `${cut ? "Cut" : "Copied"} ${items.length} object${items.length === 1 ? "" : "s"}`,
    );
  }
  function pasteSelection() {
    const clip = clipboard.current;
    if (!clip.items.length) return;
    const offset = clip.offset === null ? 0 : clip.offset + 24 / zoom;
    const changes = clip.items.map(({ object_type, data }) => ({
      type: "object.create" as const,
      id: crypto.randomUUID(),
      object_type,
      data: { ...data, x: data.x + offset, y: data.y + offset },
    }));
    if (
      changes.some(
        ({ data }) => Math.abs(data.x) > 100000 || Math.abs(data.y) > 100000,
      )
    ) {
      notify("Paste would exceed the canvas bounds.");
      return;
    }
    const op = clipboardOperation(changes);
    if (!op) {
      notify("Selection too large to paste at once. Copy fewer objects.");
      return;
    }
    if (!send(op)) return;
    clip.offset = offset;
    choose("select");
    select(changes.map((o) => o.id));
  }
  useEffect(() => {
    function key(e: KeyboardEvent) {
      if (
        share ||
        editing ||
        e.isComposing ||
        (e.target instanceof HTMLElement && e.target.isContentEditable) ||
        e.target instanceof HTMLInputElement ||
        e.target instanceof HTMLTextAreaElement ||
        e.target instanceof HTMLSelectElement
      )
        return;
      const key = e.key.toLowerCase();
      if (
        (e.ctrlKey || e.metaKey) &&
        !e.altKey &&
        !e.shiftKey &&
        (key === "a" || key === "c" || key === "x" || key === "v")
      ) {
        if (
          !writable ||
          draft ||
          drag.current ||
          sweep.current ||
          moving.current
        )
          return;
        if ((key === "c" || key === "x") && !selected.length) return;
        if (key === "v" && !clipboard.current.items.length) return;
        e.preventDefault();
        if (e.repeat) return;
        if (key === "a") {
          choose("select");
          select(objects.map((o) => o.id));
        } else if (key === "v") pasteSelection();
        else copySelection(key === "x");
        return;
      }
      if (
        (e.ctrlKey || e.metaKey) &&
        !e.altKey &&
        (key === "z" || key === "y")
      ) {
        e.preventDefault();
        if (!e.repeat) requestHistory(key === "y" || e.shiftKey);
        return;
      }
      if (e.key === "Escape") {
        select([]);
        cancel();
      }
      if (
        !e.repeat &&
        selected.length &&
        (e.key === "Delete" || e.key === "Backspace")
      ) {
        e.preventDefault();
        remove();
      }
    }
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  });
  function point() {
    return stage.current!.getRelativePointerPosition()!;
  }
  function down(e: Konva.KonvaEventObject<PointerEvent>) {
    if (!writable || active === "pan" || e.evt.button !== 0) return;
    const p = point();
    const id = e.target.parent?.id();
    const o = id ? index.get(id) : undefined;
    if (active === "eraser") {
      changes.current.clear();
      setBrush(p);
      if (o && !freehand(o.object_type)) {
        commit([deletion(o)]);
        return;
      }
      erase(p);
      return;
    }
    if (active === "select") {
      const add = e.evt.shiftKey || e.evt.ctrlKey || e.evt.metaKey;
      if (o) {
        if (add)
          select(
            selected.includes(o.id)
              ? selected.filter((i) => i !== o.id)
              : [...selected, o.id],
          );
        else if (!selected.includes(o.id)) select([o.id]);
      } else if (e.target === stage.current) {
        drag.current = { start: p, initial: add ? selected : [] };
        if (!add) select([]);
      }
      return;
    }
    const { x, y } = p;

    const data = {
      x: Math.round(x),
      y: Math.round(y),
      w: 1,
      h: 1,
      sx: 1,
      sy: 1,
      stroke,
      color,
      ...(highlighting ? { opacity: opacity / 100 } : {}),
      text: "",
      points: freehand(active) ? [0, 0, 1, 1] : [],
    };
    const shape = { id: crypto.randomUUID(), object_type: active, data };
    if (active === "text" || active === "sticky") {
      e.evt.preventDefault();
      edit({ ...shape, version: 0 });
      choose("select");
    } else preview({ ...shape, version: 0 });
  }
  function move() {
    const { x, y } = point();
    if (Date.now() - last.current > 65) {
      send({ type: "cursor.move", x, y }, false);
      last.current = Date.now();
    }
    if (active === "eraser" && writable) {
      setBrush({ x, y });
      if (sweep.current) erase({ x, y });
      return;
    }
    if (drag.current) {
      const rect = box(drag.current.start, { x, y });
      mark(rect);
      return;
    }
    if (!draft) return;
    const d = draft.data,
      w = Math.round(x - d.x),
      h = Math.round(y - d.y);
    preview({
      ...draft,
      data: {
        ...d,
        w,
        h,
        points:
          freehand(draft.object_type) && d.points.length < 4000
            ? [...d.points, w, h]
            : d.points,
      },
    });
  }
  function cancel() {
    sweep.current = null;
    changes.current.clear();
    original.current.clear();
    showCuts(new Map());
    drag.current = null;
    mark(undefined);
    preview(undefined);
  }
  function finish() {
    if (drag.current && marquee && writable) {
      const ids = new Set(drag.current.initial);
      for (const [id, rect] of bounds)
        if (intersects(marquee, rect)) ids.add(id);
      select([...ids]);
    }
    if (sweep.current && writable) {
      commit(
        [...changes.current].map(([id, o]) =>
          o
            ? { ...o, type: "object.update" }
            : deletion(original.current.get(id)!),
        ),
      );
    }
    if (sweep.current) {
      sweep.current = null;
      changes.current.clear();
      original.current.clear();
      return;
    }
    if (drag.current) {
      cancel();
      return;
    }

    if (draft && editable)
      send({
        type: "object.create",
        id: draft.id,
        object_type: draft.object_type,
        data: draft.data,
      });
    preview(undefined);
  }
  function done(text?: string) {
    const o = editing;
    edit(undefined);
    if (!editable || !o || !text?.trim() || text === o.data.text) return;
    const data = { ...o.data, text };
    if (o.version) send({ ...o, data, type: "object.update" });
    else
      send({
        id: o.id,
        object_type: o.object_type,
        data,
        type: "object.create",
      });
  }
  function beginEdit(o: Shape) {
    if (!writable || active !== "select" || !o.data.text) return;
    select([]);
    edit(o);
  }
  const moving = useRef(false);
  const [inMotion, setInMotion] = useState(false);
  function beginMove() {
    moving.current = true;
    setInMotion(true);
  }
  function savePositions() {
    if (!moving.current || !writable) return;
    moving.current = false;
    setInMotion(false);
    const items: Change[] = [];
    for (const id of selected) {
      const node = nodes.current.get(id),
        o = index.get(id);
      if (!node || !o) continue;
      const { x, y } = node.position(),
        sx = node.scaleX(),
        sy = node.scaleY();
      if (
        x === o.data.x &&
        y === o.data.y &&
        sx === o.data.sx &&
        sy === o.data.sy
      )
        continue;
      items.push({
        ...o,
        type: "object.update",
        data: { ...o.data, x, y, sx, sy },
      });
    }
    commit(items);
  }
  // Keep the shape layer stable during cursor pulses and pointer previews.
  const handlers = useRef({ beginEdit, savePositions, beginMove });
  useLayoutEffect(() => {
    handlers.current = { beginEdit, savePositions, beginMove };
  });
  const canDrag = active === "select" && writable;
  const rendered = useMemo(
    () =>
      objects.map((item) => {
        const o = cuts.has(item.id) ? cuts.get(item.id) : item;
        if (!o || editing?.id === o.id) return null;
        return (
          <Group
            ref={(node) => {
              if (node) nodes.current.set(o.id, node);
              else nodes.current.delete(o.id);
            }}
            key={o.id + o.version}
            id={o.id}
            x={o.data.x}
            y={o.data.y}
            scaleX={o.data.sx}
            scaleY={o.data.sy}
            draggable={canDrag}
            onDragStart={() => handlers.current.beginMove()}
            onDragEnd={() => handlers.current.savePositions()}
            onTransformStart={() => handlers.current.beginMove()}
            onTransformEnd={() => handlers.current.savePositions()}
            onDblClick={() => handlers.current.beginEdit(o)}
            onDblTap={() => handlers.current.beginEdit(o)}
          >
            <Graphic shape={o} />
          </Group>
        );
      }),
    [objects, cuts, editing, canDrag],
  );
  function zoomBy(f: number) {
    const z = Math.min(4, Math.max(0.25, zoom * f));
    pan({
      x: size.width / 2 - ((size.width / 2 - pos.x) * z) / zoom,
      y: size.height / 2 - ((size.height / 2 - pos.y) * z) / zoom,
    });
    scale(z);
  }
  const [exporting, setExporting] = useState(false);
  const [exportScope, setExportScope] = useState<"all" | "selected">("all");
  const selectedObjects = selected.filter((id) => index.has(id));
  async function download(
    format: "png" | "jpeg" | "pdf",
    scope: "all" | "selected" = exportScope,
  ) {
    setExporting(true);
    const hidden = new Map<Konva.Group, boolean>();
    try {
      const layer = stage.current!.getLayers()[0];
      if (scope === "selected") {
        const wanted = new Set(selectedObjects);
        for (const object of objects) {
          const node = nodes.current.get(object.id);
          if (node && !wanted.has(object.id)) {
            hidden.set(node, node.visible());
            node.visible(false);
          }
        }
        layer.draw();
      }
      const r = layer.getClientRect();
      const region = r.width
        ? {
            x: r.x - 25,
            y: r.y - 25,
            width: r.width + 50,
            height: r.height + 50,
          }
        : { x: 0, y: 0, ...size };
      const canvas = layer.toCanvas({
        ...region,
        pixelRatio: Math.min(2, 4096 / Math.max(region.width, region.height)),
      });
      const ctx = canvas.getContext("2d")!;
      ctx.globalCompositeOperation = "destination-over";
      ctx.fillStyle = "white";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      const image = await new Promise<Blob>((resolve, reject) =>
        canvas.toBlob(
          (blob) =>
            blob ? resolve(blob) : reject(new Error("Image export failed")),
          format === "png" ? "image/png" : "image/jpeg",
          0.98,
        ),
      );
      let file = image;
      if (format === "pdf") {
        const { PDFDocument } = await import("pdf-lib");
        const doc = await PDFDocument.create();
        doc.setTitle(board.title);
        const drawing = await doc.embedJpg(await image.arrayBuffer());
        const { width, height } = drawing.scaleToFit(842, 842);
        doc.addPage([width, height]).drawImage(drawing, { width, height });
        file = new Blob([new Uint8Array(await doc.save())], {
          type: "application/pdf",
        });
      }
      const link = document.createElement("a");
      link.download = board.title + "." + format;
      link.href = URL.createObjectURL(file);
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 60000);
    } catch {
      alert("Could not download the board. Please try again.");
    } finally {
      for (const [node, visible] of hidden) node.visible(visible);
      if (hidden.size) stage.current!.getLayers()[0].draw();
      setExporting(false);
    }
  }
  return (
    <div className="editor">
      <header>
        <button title="Dashboard" onClick={exit}>
          <ArrowLeft />
        </button>
        <b className="truncate">{board.title}</b>
        <small
          className="status"
          data-revision={pending ? undefined : revision}
        >
          {status === "Live" ? "🟢 " : ""}
          {status}
          {pending && " · Saving…"} · {role}
        </small>
        <span className="grow" />
        <details>
          <summary>{peers.length} online</summary>
          <aside>
            {peers.map((p) => (
              <p key={p.user_id} style={{ color: tint(p.user_id) }}>
                {p.username}
              </p>
            ))}
          </aside>
        </details>
        <button
          title="Download board"
          aria-label="Download board"
          popoverTarget="download-board"
          disabled={exporting}
        >
          <Download />
        </button>
        <div
          id="download-board"
          className="surface download-panel"
          popover="auto"
        >
          <small>Download as</small>
          <div
            className="download-scope"
            role="group"
            aria-label="Download scope"
          >
            <button
              aria-pressed={exportScope === "all"}
              onClick={() => setExportScope("all")}
            >
              Entire whiteboard
            </button>
            <button
              aria-pressed={exportScope === "selected"}
              disabled={!selectedObjects.length}
              onClick={() => setExportScope("selected")}
            >
              Selected objects ({selectedObjects.length})
            </button>
          </div>
          {(["png", "jpeg", "pdf"] as const).map((format) => (
            <button
              key={format}
              disabled={exportScope === "selected" && !selectedObjects.length}
              popoverTarget="download-board"
              popoverTargetAction="hide"
              onClick={() => download(format)}
            >
              {format.toUpperCase()}
            </button>
          ))}
        </div>
        <button className="primary" onClick={() => sharing(true)}>
          <Share2 />
          Share
        </button>
      </header>
      <div ref={area} className="canvas">
        <Stage
          ref={stage}
          {...size}
          {...pos}
          scaleX={zoom}
          scaleY={zoom}
          draggable={active === "pan"}
          onDragEnd={(e) => {
            if (e.target === stage.current) pan(e.target.position());
          }}
          onPointerDown={down}
          onPointerMove={move}
          onPointerUp={finish}
          onPointerLeave={() => {
            setBrush(undefined);
            finish();
          }}
          onPointerCancel={cancel}
          style={{
            cursor:
              active === "eraser"
                ? "crosshair"
                : active === "pan"
                  ? "grab"
                  : "default",
          }}
          onWheel={(e) => {
            e.evt.preventDefault();
            zoomBy(e.evt.deltaY > 0 ? 0.9 : 1.1);
          }}
        >
          <Layer>{rendered}</Layer>
          <Layer>
            {draft && (
              <Group x={draft.data.x} y={draft.data.y}>
                <Graphic shape={draft} />
              </Group>
            )}
            {marquee && (
              <Rect
                {...marquee}
                stroke="#6047ee"
                strokeWidth={1 / zoom}
                fill="#6047ee1a"
                listening={false}
              />
            )}
            {brush && active === "eraser" && (
              <Ellipse
                {...brush}
                radiusX={radius}
                radiusY={radius}
                stroke="#6047ee"
                strokeWidth={1 / zoom}
                listening={false}
              />
            )}
            {canDrag &&
              !inMotion &&
              selected.length > 1 &&
              selected.map((id) => {
                const rect = bounds.get(id);
                return (
                  rect && (
                    <Rect
                      key={id}
                      {...rect}
                      stroke="#6047ee"
                      strokeWidth={1 / zoom}
                      dash={[4 / zoom, 3 / zoom]}
                      listening={false}
                    />
                  )
                );
              })}
            <Transformer
              borderStroke="#6047ee"
              anchorStroke="#6047ee"
              ref={transform}
              rotateEnabled={false}
              flipEnabled={false}
            />
            {peers
              .filter((p) => p.user_id !== self && p.x !== undefined)
              .map((p) => (
                <Group listening={false} key={p.user_id} x={p.x} y={p.y}>
                  <Line
                    points={[0, 0, 5, 18, 9, 10, 18, 6]}
                    closed
                    fill={tint(p.user_id)}
                  />
                  <Text
                    x={14}
                    y={12}
                    text={p.username}
                    fill={tint(p.user_id)}
                    fontStyle="bold"
                  />
                </Group>
              ))}
          </Layer>
        </Stage>
        {editing && (
          <InlineText shape={editing} pos={pos} zoom={zoom} done={done} />
        )}

        {role !== "viewer" && (
          <div className="dock">
            <button
              title="Undo (Ctrl+Z)"
              aria-label="Undo"
              disabled={!writable || !canUndo || inMotion}
              onClick={() => requestHistory(false)}
            >
              <Undo2 />
            </button>
            <button
              title="Redo (Ctrl+Y)"
              aria-label="Redo"
              disabled={!writable || !canRedo || inMotion}
              onClick={() => requestHistory(true)}
            >
              <Redo2 />
            </button>
            {Object.entries(tools).map(([name, Icon]) => (
              <button
                key={name}
                title={name}
                aria-pressed={tool === name}
                disabled={!editable}
                onClick={() => {
                  cancel();
                  select([]);
                  setBrush(undefined);
                  choose(name);
                }}
              >
                <Icon />
              </button>
            ))}
            <input
              aria-label="Color"
              type="color"
              value={color}
              onChange={(e) =>
                (highlighting ? setHighlight : paint)(e.target.value)
              }
            />
            <SizePicker
              key={active}
              label={
                active === "eraser"
                  ? "Eraser size"
                  : highlighting
                    ? "Highlighter size"
                    : active === "pen"
                      ? "Pencil size"
                      : "Stroke width"
              }
              value={stroke}
              onChange={(value) =>
                setWidths((prev) => ({ ...prev, [active]: value }))
              }
            />
            {highlighting && (
              <SizePicker
                label="Opacity"
                unit="%"
                previewColor={highlight}
                value={opacity}
                onChange={setOpacity}
              />
            )}
            <button
              title="Delete selected"
              disabled={!selected.some((id) => index.has(id))}
              onClick={remove}
            >
              <Trash2 />
            </button>
          </div>
        )}
        <div className="zoom">
          <button title="Zoom out" onClick={() => zoomBy(0.8)}>
            <Minus />
          </button>
          {Math.round(zoom * 100)}%
          <button title="Zoom in" onClick={() => zoomBy(1.25)}>
            <Plus />
          </button>
        </div>
        {notice && <aside className="toast">{notice}</aside>}
      </div>
      {share && <Share board={board} close={() => sharing(false)} />}
    </div>
  );
}
