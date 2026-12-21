import { useEffect, useRef, useState } from "react";
import { base, type Shape, type Board } from "./api";
import { Timeline } from "./revisions";
type Peer = {
  user_id: string;
  username: string;
  time: number;
  x?: number;
  y?: number;
};
export function useBoard(board: Board, exit: () => void) {
  const [objects, setObjects] = useState<Shape[]>([]),
    [history, setHistory] = useState({
      revision: -1,
      undo: false,
      redo: false,
    }),
    [acknowledged, setAcknowledged] = useState(0),
    [revision, setRev] = useState(0),
    [role, setRole] = useState(board.role),
    [status, setStatus] = useState("Connecting"),
    [pending, setPending] = useState(0),
    [notice, setNotice] = useState(""),
    [peers, setPeers] = useState<Peer[]>([]);
  const socket = useRef<WebSocket | null>(null),
    queue = useRef(new Map<string, string>()),
    self = useRef("");
  useEffect(() => {
    let stopped = false,
      retry = 0,
      timer = 0,
      last = Date.now(),
      sync = 0;
    const t = new Timeline(),
      people = new Map<string, Peer>();
    function render() {
      setObjects([...t.objects.values()]);
      setRev(t.revision);
    }
    function connect() {
      setStatus("Connecting");
      const ws = new WebSocket(
        (base || location.origin).replace(/^http/, "ws") +
          "/ws/boards/" +
          board.id,
      );
      socket.current = ws;
      last = Date.now();
      function reconcile() {
        if (Date.now() - sync > 500) {
          sync = Date.now();
          ws.send(JSON.stringify({ type: "board.sync", after: t.revision }));
        }
      }
      ws.onopen = () =>
        ws.send(JSON.stringify({ type: "auth", token: sessionStorage.token }));
      ws.onmessage = (e) => {
        if (stopped) return;
        const m = JSON.parse(e.data);
        last = Date.now();
        if (m.role) setRole(m.role);
        if (m.type === "board.state" || m.type === "board.event") {
          setHistory({
            revision: m.history_revision,
            undo: m.can_undo,
            redo: m.can_redo,
          });
        }
        if (m.type === "auth.success") {
          self.current = m.user_id;
          setStatus("Loading " + m.instance);
        }
        if (m.type === "board.state") {
          t.reset(m.revision, m.objects);
          render();
          retry = 0;
          setStatus("Live");
          queue.current.forEach((raw) => ws.send(raw));
        }
        if (m.type === "board.event") {
          t.push(m);
          render();
          if (t.buffer.size) reconcile();
        }
        if (m.type === "pong" && m.revision > t.revision) reconcile();
        if (m.type === "ack" || m.type === "error") {
          if (m.operation_id) queue.current.delete(m.operation_id);
          else if (m.type === "error") queue.current.clear();
          setPending(queue.current.size);
          if (m.type === "error") {
            setNotice(m.detail);
            ws.send('{"type":"board.sync"}');
          } else {
            setAcknowledged((previous) => Math.max(previous, m.revision));
            if (m.revision > t.revision + 1) reconcile();
          }
        }
        if (m.type === "presence.update") {
          const prior = people.get(m.session);
          if (m.active)
            people.set(m.session, { ...prior, ...m, time: Date.now() });
          else people.delete(m.session);
          if ((!prior && m.active) || (prior && !m.active))
            setNotice(m.username + (m.active ? " joined" : " left"));
          refresh();
        }
        if (m.type === "cursor.move" && m.user_id !== self.current) {
          for (const p of people.values())
            if (p.user_id === m.user_id) {
              p.x = m.x;
              p.y = m.y;
            }
          refresh();
        }
        if (m.type === "access.revoked") {
          stopped = true;
          alert("Board access revoked");
          exit();
        }
      };
      ws.onclose = (e) => {
        if (stopped) return;
        if (e.code === 4401) {
          sessionStorage.removeItem("token");
          location.reload();
          return;
        }
        if (e.code === 4403) {
          alert("Room access ended");
          exit();
          return;
        }
        setStatus("Reconnecting");
        timer = window.setTimeout(
          connect,
          Math.min(15000, 500 * 2 ** retry++) + Math.random() * 400,
        );
      };
    }
    function refresh() {
      setPeers([
        ...new Map([...people.values()].map((p) => [p.user_id, p])).values(),
      ]);
    }
    connect();
    const interval = setInterval(() => {
      const ws = socket.current!;
      if (Date.now() - last > 22000) ws.close();
      else if (ws.readyState === 1) ws.send('{"type":"ping"}');
      for (const [k, p] of people)
        if (Date.now() - p.time > 15000) people.delete(k);
      refresh();
    }, 5000);
    return () => {
      stopped = true;
      clearTimeout(timer);
      clearInterval(interval);
      socket.current?.close();
    };
  }, [board.id]);
  useEffect(() => {
    const timer = setTimeout(() => setNotice(""), 3200);
    return () => clearTimeout(timer);
  }, [notice]);
  function send(op: object, durable = true) {
    const ws = socket.current;
    if (status !== "Live" || ws?.readyState !== 1) return;
    const operation_id = crypto.randomUUID();
    const raw = JSON.stringify(durable ? { ...op, operation_id } : op);
    if (durable) {
      queue.current.set(operation_id, raw);
      setPending(queue.current.size);
    }
    ws.send(raw);
    return operation_id;
  }
  const synced =
    !pending && acknowledged <= revision && history.revision === revision;
  return {
    canUndo: synced && history.undo,
    canRedo: synced && history.redo,
    objects,
    revision,
    role,
    status,
    pending,
    peers,
    notice,
    notify: setNotice,
    send,
    self: self.current,
  };
}
