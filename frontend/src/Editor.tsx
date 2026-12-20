import { useState, useRef, useEffect } from "react";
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
  Eraser,
  Square,
  Circle,
  Minus,
  MoveUpRight,
  Type,
  StickyNote,
  Trash2,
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
  rectangle: Square,
  circle: Circle,
  line: Minus,
  arrow: MoveUpRight,
  text: Type,
  sticky: StickyNote,
  eraser:Eraser,
};
function graphic({ object_type: k, data: d }: Shape) {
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
      return (
        <Line
          {...props}
          points={d.points}
          lineJoin="round"
          lineCap="round"
          hitStrokeWidth={15}
        />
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
}
export default function Editor({
  board,
  exit,
}: {
  board: Board;
  exit: () => void;
}) {
  const {
    send,
    objects,
    revision,
    status,
    role,
    peers,
    self,
    pending,
    notice,
  } = useBoard(board, exit);
  const [tool, choose] = useState("pen"),
    [color, paint] = useState("#30334c"),
    [stroke, width] = useState(3),
    [zoom, scale] = useState(1),
    [pos, pan] = useState({ x: 0, y: 0 }),
    [size, resize] = useState({ width: innerWidth, height: innerHeight }),
    [draft, preview] = useState<Shape>(),
    [selected, select] = useState(""),
    [share, sharing] = useState(false);
  const stage = useRef<Konva.Stage>(null),
    transform = useRef<Konva.Transformer>(null),
    last = useRef(0),
    area = useRef<HTMLDivElement>(null);
  const editable = role !== "viewer" && status === "Live";
  const current = objects.find((o) => o.id === selected);
  const active = role === "viewer" ? "pan" : tool;
  useEffect(() => {
    const observer = new ResizeObserver(([r]) =>
      resize({ width: r.contentRect.width, height: r.contentRect.height }),
    );
    observer.observe(area.current!);
    return () => observer.disconnect();
  }, []);
  useEffect(() => {
    const node = stage.current?.findOne("#" + selected);
    transform.current?.nodes(node && editable && selected ? [node] : []);
  }, [objects, selected, editable]);
  function remove() {
    if (editable && current) {
      send({ type: "object.delete", id: selected, version: current.version });
      select("");
    }
  }
  function erase(e:Konva.KonvaEventObject<PointerEvent>) {
    if (!editable) return;
    const id = e.target.parent?.id();
    if (!id) return;
    const obj = objects.find((o)=>o.id===id);
    if (!obj) return;
    send({
      type: "object.delete",
      id: obj.id,
      version: obj.version,
    });
  }
  useEffect(() => {
    function key(e: KeyboardEvent) {
      if (!share && e.key === "Delete") remove();
    }
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  });
  function point() {
    return stage.current!.getRelativePointerPosition()!;
  }
  function down(e: Konva.KonvaEventObject<PointerEvent>) {
    if (!editable || active === "pan") return;
    if (active === "eraser") {
      erase(e);
      return;
    }
    if (active === "select") {
      if (e.target === stage.current) select("");
      else if (e.target.parent?.id()) select(e.target.parent.id());
      return;
    }
    const { x, y } = point();
    const data = {
      x: Math.round(x),
      y: Math.round(y),
      w: 1,
      h: 1,
      sx: 1,
      sy: 1,
      stroke,
      color,
      text: "",
      points: active === "pen" ? [0, 0, 1, 1] : [],
    };
    const shape = { id: crypto.randomUUID(), object_type: active, data };
    if (active === "text" || active === "sticky") {
      data.text = prompt("Enter text") || "";
      if (data.text) send({ ...shape, type: "object.create" });
    } else preview({ ...shape, version: 0 });
  }
  function move() {
    const { x, y } = point();
    if (Date.now() - last.current > 65) {
      send({ type: "cursor.move", x, y }, false);
      last.current = Date.now();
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
          draft.object_type === "pen" && d.points.length < 4000
            ? [...d.points, w, h]
            : d.points,
      },
    });
  }
  function finish() {
    if (draft && editable)
      send({
        type: "object.create",
        id: draft.id,
        object_type: draft.object_type,
        data: draft.data,
      });
    preview(undefined);
  }
  function update(o: Shape, node: Konva.Node) {
    send({
      ...o,
      type: "object.update",
      data: {
        ...o.data,
        x: node.x(),
        y: node.y(),
        sx: node.scaleX(),
        sy: node.scaleY(),
      },
    });
  }
  function zoomBy(f: number) {
    const z = Math.min(4, Math.max(0.25, zoom * f));
    pan({
      x: size.width / 2 - ((size.width / 2 - pos.x) * z) / zoom,
      y: size.height / 2 - ((size.height / 2 - pos.y) * z) / zoom,
    });
    scale(z);
  }
  function download() {
    const layer = stage.current!.getLayers()[0];
    const r = layer.getClientRect();
    const region = r.width
      ? { x: r.x - 25, y: r.y - 25, width: r.width + 50, height: r.height + 50 }
      : { x: 0, y: 0, ...size };
    const canvas = layer.toCanvas({
      ...region,
      pixelRatio: Math.min(2, 4096 / Math.max(region.width, region.height)),
    });
    const ctx = canvas.getContext("2d")!;
    ctx.globalCompositeOperation = "destination-over";
    ctx.fillStyle = "white";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    const link = document.createElement("a");
    link.download = board.title + ".png";
    link.href = canvas.toDataURL();
    link.click();
  }
  return (
    <div className="editor">
      <header>
        <button title="Dashboard" onClick={exit}>
          <ArrowLeft />
        </button>
        <b className="truncate">{board.title}</b>
        <small className="status">
          {status === "Live" ? "🟢 " : ""}
          {status} · {pending ? "Saving…" : "r" + revision} · {role}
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
        <button title="Export PNG" onClick={download}>
          <Download />
        </button>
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
          onPointerLeave={finish}
          onWheel={(e) => {
            e.evt.preventDefault();
            zoomBy(e.evt.deltaY > 0 ? 0.9 : 1.1);
          }}
        >
          <Layer>
            {objects.map((o) => (
              <Group
                key={o.id + o.version}
                id={o.id}
                x={o.data.x}
                y={o.data.y}
                scaleX={o.data.sx}
                scaleY={o.data.sy}
                draggable={active === "select" && editable}
                onDragEnd={(e) => update(o, e.target)}
                onTransformEnd={(e) => update(o, e.target)}
                onDblClick={() => {
                  if (editable && active === "select" && o.data.text) {
                    const text = prompt("Edit text", o.data.text);
                    if (text)
                      send({
                        ...o,
                        type: "object.update",
                        data: { ...o.data, text },
                      });
                  }
                }}
              >
                {graphic(o)}
              </Group>
            ))}
          </Layer>
          <Layer>
            {draft && (
              <Group x={draft.data.x} y={draft.data.y}>
                {graphic(draft)}
              </Group>
            )}
            <Transformer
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
        {role !== "viewer" && (
          <div className="dock">
            {Object.entries(tools).map(([name, Icon]) => (
              <button
                key={name}
                title={name}
                aria-pressed={tool === name}
                disabled={!editable}
                onClick={() => {
                  select("");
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
              onChange={(e) => paint(e.target.value)}
            />
            <select
              aria-label="Stroke"
              value={stroke}
              onChange={(e) => width(+e.target.value)}
            >
              {[1, 3, 6, 10].map((n) => (
                <option key={n} value={n}>
                  {n}px
                </option>
              ))}
            </select>
            <button
              title="Delete selected"
              disabled={!current}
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
