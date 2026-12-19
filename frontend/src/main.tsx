import { useEffect, useState, type FormEvent } from "react";
import { createRoot } from "react-dom/client";
import {
  Layers,
  ArrowUpRight,
  Moon,
  Plus,
  LogOut,
  DoorOpen,
  PenLine,
  Trash2,
  Copy,
} from "lucide-react";
import { api, type Board, type Member } from "./api";
import Editor from "./Editor";
import "./style.css";
const invite = new URLSearchParams(location.search).get("join");
const path = "/boards";
function App() {
  const [me, user] = useState(""),
    [boards, list] = useState<Board[]>([]),
    [board, open] = useState<Board>(),
    [modal, show] = useState(""),
    [error, fail] = useState(""),
    [busy, wait] = useState(false);
  const [dark, theme] = useState(localStorage.theme === "dark");
  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    localStorage.theme = dark ? "dark" : "light";
  }, [dark]);
  async function load() {
    const rows: Board[] = await api(path);
    list(rows);
    open(rows.find((b) => b.id === location.hash.slice(1)));
  }
  function visit(b?: Board) {
    location.hash = b?.id || "";
    open(b);
    if (!b) load().catch((e) => fail(e.message));
  }
  useEffect(() => {
    if (sessionStorage.token)
      api("/auth/me")
        .then(async (m) => {
          user(m.username);
          await load();
          if (invite) show("Join room");
        })
        .catch((e) => fail(e.message));
    else if (invite) show("Log in");
    window.onhashchange = () => {
      if (sessionStorage.token) load().catch((e) => fail(e.message));
    };
  }, []);
  function dialog(name: string) {
    fail("");
    show(name);
  }
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    wait(true);
    fail("");
    const data = Object.fromEntries(new FormData(e.currentTarget));
    try {
      if (!me) {
        if (modal === "Create account")
          await api("/auth/register", "POST", data);
        const { email, password } = data;
        sessionStorage.token = (
          await api("/auth/login", "POST", { email, password })
        ).access_token;
        user((await api("/auth/me")).username);
        await load();
        show(invite || sessionStorage.join ? "Join room" : "");
      } else {
        const b = await api(
          path + (modal === "Join room" ? "/join" : ""),
          "POST",
          data,
        );
        history.replaceState(null, "", "/");
        sessionStorage.removeItem("join");
        visit(b);
        show("");
      }
    } catch (e) {
      fail((e as Error).message);
    } finally {
      wait(false);
    }
  }
  function join() {
    if (!me) sessionStorage.join = "yes";
    dialog(me ? "Join room" : "Log in");
  }
  if (board)
    return <Editor key={board.id} board={board} exit={() => visit()} />;
  return (
    <>
      <header>
        <strong>
          <Layers /> Slate Mesh
        </strong>
        <span className="grow" />
        <button aria-label="Toggle theme" onClick={() => theme(!dark)}>
          <Moon />
        </button>
        {me ? (
          <>
            <b>{me}</b>
            <button
              title="Log out"
              onClick={() => {
                sessionStorage.clear();
                location.href = "/";
              }}
            >
              <LogOut />
            </button>
          </>
        ) : (
          <>
            <button onClick={() => dialog("Log in")}>Log in</button>
            <button
              className="primary"
              onClick={() => dialog("Create account")}
            >
              Create account
            </button>
          </>
        )}
      </header>
      {!me ? (
        <main className="hero">
          <section>
            <small>REAL-TIME WHITEBOARD</small>
            <h1>
              Draw it out.
              <br />
              <em>Together.</em>
            </h1>
            <p>
              A private canvas for team sketches, diagrams and the next big
              idea. See every change as it happens.
            </p>
            <div className="flex flex-wrap gap-3">
              <button
                className="primary"
                onClick={() => dialog("Create account")}
              >
                Start drawing <ArrowUpRight />
              </button>
              <button className="surface" onClick={join}>
                Join room <DoorOpen />
              </button>
            </div>
          </section>
          <div className="poster" aria-hidden="true">
            <svg viewBox="0 0 480 440">
              <defs>
                <marker
                  id="tip"
                  orient="auto"
                  markerWidth="6"
                  markerHeight="6"
                  refX="5"
                  refY="3"
                >
                  <path d="M0 0L6 3L0 6Z" fill="#272944" />
                </marker>
              </defs>
              <g
                stroke="#272944"
                strokeWidth="3"
                fill="none"
                markerEnd="url(#tip)"
              >
                <path d="M216 100Q384 92 366 236" />
                <path d="M289 324Q210 375 149 305" />
                <path d="M102 240Q76 210 108 179" />
              </g>
              <g transform="rotate(-8 130 100)">
                <rect x="60" y="44" width="145" height="136" fill="#ffe480" />
                <text x="91" y="115" fontWeight="bold" fontSize="28">
                  What if?
                </text>
                <path
                  d="M94 128q34 -7 78 -1"
                  stroke="#23243b"
                  strokeWidth="3"
                  fill="none"
                />
              </g>
              <g fill="#b9baff" stroke="#262941" strokeWidth="3">
                <ellipse cx="358" cy="298" rx="78" ry="49" />
                <ellipse cx="358" cy="284" rx="78" ry="49" />
              </g>
              <text x="320" y="292" fontSize="24">
                Explore
              </text>
              <path
                fill="#89e1c2"
                stroke="#262941"
                strokeWidth="3"
                d="M120 218l18 27 32-9-6 33 29 17-30 15 4 32-31-11-21 26-12-31-34 2 16-30-22-24 34-5z"
              />
              <g transform="translate(224 146)" fill="#6549ed">
                <path d="M0 0l10 34 6-16 18-4z" />
                <rect x="21" y="22" width="67" height="31" rx="8" />
                <text x="34" y="43" fill="white">
                  Maya
                </text>
              </g>
            </svg>
          </div>
        </main>
      ) : (
        <main className="dashboard">
          <div className="flex items-center flex-wrap gap-3">
            <h2 className="grow">Your workspace</h2>
            <button className="surface" onClick={join}>
              Join room
            </button>
            <button className="primary" onClick={() => dialog("New board")}>
              <Plus /> New board
            </button>
          </div>
          {["My boards", "Shared with me"].map((label, i) => {
            const rows = boards.filter((b) => (b.role === "owner") === !i);
            return (
              <section key={label}>
                <h3>
                  {label} · {rows.length}
                </h3>
                <div className="cards">
                  {rows.map((b) => (
                    <article key={b.id}>
                      <button onClick={() => visit(b)}>
                        <Layers />
                        <b>{b.title}</b>
                        <span>{b.description}</span>
                        <small>
                          {b.role} · r{b.current_revision} ·{" "}
                          {new Date(b.updated_at).toLocaleDateString()}
                        </small>
                      </button>
                      {!i && (
                        <div className="flex">
                          <button
                            title="Rename"
                            onClick={async () => {
                              const title = prompt("Board title", b.title);
                              if (title)
                                await api(path + "/" + b.id, "PATCH", { title })
                                  .then(load)
                                  .catch((e) => alert(e.message));
                            }}
                          >
                            <PenLine />
                          </button>
                          <button
                            title="Delete board"
                            onClick={() => {
                              if (confirm("Permanently delete this board?"))
                                api(path + "/" + b.id, "DELETE")
                                  .then(load)
                                  .catch((e) => alert(e.message));
                            }}
                          >
                            <Trash2 />
                          </button>
                        </div>
                      )}
                    </article>
                  ))}
                  {!rows.length && (
                    <p>
                      {i
                        ? "Join a private room to see it here."
                        : "Create a board to start drawing."}
                    </p>
                  )}
                </div>
              </section>
            );
          })}
        </main>
      )}
      {error && !modal && <p role="alert">{error}</p>}
      {modal && (
        <dialog
          ref={(d) => {
            if (d && !d.open) d.showModal();
          }}
          onCancel={() => show("")}
        >
          <form onSubmit={submit}>
            <h2>{modal}</h2>
            {modal === "Create account" && (
              <label>
                Username
                <input
                  required
                  name="username"
                  pattern="[a-zA-Z0-9_]{3,32}"
                  placeholder="Letters, digits or underscore"
                />
              </label>
            )}
            {!me ? (
              <label>
                Email
                <input type="email" name="email" required />
              </label>
            ) : modal === "Join room" ? (
              <label>
                Room code
                <input name="room_code" required defaultValue={invite || ""} />
              </label>
            ) : (
              <>
                <label>
                  Board name
                  <input required name="title" maxLength={100} />
                </label>
                <label>
                  Description
                  <input name="description" maxLength={500} />
                </label>
              </>
            )}
            <label>
              {me ? "Room password" : "Password"}
              <input
                name="password"
                type="password"
                required
                minLength={8}
                maxLength={128}
                placeholder="8 or more characters"
              />
            </label>
            {error && <p role="alert">{error}</p>}
            <button disabled={busy} className="primary">
              {busy ? "Working…" : modal}
            </button>
            <button type="button" onClick={() => show("")}>
              Cancel
            </button>
            {!me && (
              <button
                type="button"
                onClick={() =>
                  dialog(modal === "Log in" ? "Create account" : "Log in")
                }
              >
                {modal === "Log in" ? "Create account" : "Log in"}
              </button>
            )}
          </form>
        </dialog>
      )}
    </>
  );
}
export function Share({ board, close }: { board: Board; close: () => void }) {
  const [b, set] = useState(board),
    [members, list] = useState<Member[]>([]);
  const root = path + "/" + b.id;
  async function load() {
    list(await api(root + "/members"));
    set(await api(root));
  }
  useEffect(() => {
    load().catch((e) => alert(e.message));
  }, []);
  async function change(s: string, data?: object, method = "PATCH") {
    try {
      await api(root + s, method, data);
      await load();
    } catch (e) {
      alert((e as Error).message);
    }
  }
  const [copied, copy] = useState("");
  return (
    <dialog
      ref={(d) => {
        if (d && !d.open) d.showModal();
      }}
      onCancel={close}
    >
      <h2>Share board</h2>
      {b.role === "owner" && (
        <>
          <p>Room code</p>
          <h3>{b.room_code}</h3>
          {["Copy code", "Copy link"].map((label, i) => (
            <button
              key={label}
              onClick={async () => {
                await navigator.clipboard.writeText(
                  i ? location.origin + "/?join=" + b.room_code : b.room_code,
                );
                copy(label);
              }}
            >
              <Copy />
              {copied === label ? "Copied" : label}
            </button>
          ))}
          <p>Send the room password separately.</p>
          <button
            onClick={() => change("/room/lock", { is_locked: !b.is_locked })}
          >
            {b.is_locked ? "Unlock" : "Lock"} room
          </button>
          <button
            onClick={() => {
              if (confirm("Invalidate current code?"))
                change("/room/regenerate-code", {}, "POST");
            }}
          >
            Rotate code
          </button>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              change("/room/password", {
                password: new FormData(e.currentTarget).get("password"),
              });
              e.currentTarget.reset();
            }}
          >
            <input
              name="password"
              type="password"
              required
              minLength={8}
              placeholder="New room password"
            />
            <button className="surface">Change password</button>
          </form>
        </>
      )}
      <h3>Members</h3>
      {members.map((m) => (
        <div className="flex items-center gap-2 py-2" key={m.user_id}>
          <span className="grow break-all">{m.username}</span>
          {b.role === "owner" && m.role !== "owner" ? (
            <>
              <select
                aria-label={m.username + " role"}
                value={m.role}
                onChange={(e) =>
                  change("/members/" + m.user_id, { role: e.target.value })
                }
              >
                <option>editor</option>
                <option>viewer</option>
              </select>
              <button
                title={"Remove " + m.username}
                onClick={() => {
                  if (confirm("Block this member?"))
                    change("/members/" + m.user_id, undefined, "DELETE");
                }}
              >
                <Trash2 />
              </button>
            </>
          ) : (
            m.role
          )}
        </div>
      ))}
      {b.role === "owner" && (
        <button
          onClick={() => {
            if (confirm("Block all collaborators?"))
              change("/members", undefined, "DELETE");
          }}
        >
          Revoke all
        </button>
      )}
      <button className="primary" onClick={close}>
        Done
      </button>
    </dialog>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
