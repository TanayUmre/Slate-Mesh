import { useRef } from "react";
import type { Shape } from "./api";
import type { Point } from "./eraser";

export function InlineText({
  shape,
  pos,
  zoom,
  done,
}: {
  shape: Shape;
  pos: Point;
  zoom: number;
  done: (text?: string) => void;
}) {
  const d = shape.data,
    sticky = shape.object_type === "sticky";
  const closed = useRef(false);
  function close(value?: string) {
    if (closed.current) return;
    closed.current = true;
    done(value);
  }
  const focusField = useRef((el: HTMLTextAreaElement | null) => {
    if (el)
      requestAnimationFrame(() => {
        if (el.isConnected) el.focus();
      });
  }).current;
  return (
    <textarea
      ref={focusField}
      aria-label={sticky ? "Sticky note text" : "Edit text"}
      maxLength={1000}
      defaultValue={d.text}
      style={{
        position: "absolute",
        zIndex: 2,
        top: pos.y + d.y * zoom,
        left: pos.x + d.x * zoom,
        transformOrigin: "top left",
        transform: "scale(" + zoom * d.sx + "," + zoom * d.sy + ")",
        background: sticky ? "#ffe995" : "white",
        padding: sticky ? 14 : 0,
        width: sticky ? 180 : "15ch",
        height: sticky ? 160 : "2em",
        color: d.color,
        fontFamily: "Arial",
        fontSize: sticky ? 20 : 18 + d.stroke * 2,
        lineHeight: 1,
        outline: "1px solid var(--accent)",
        resize: "none",
        whiteSpace: sticky ? "pre-wrap" : "pre",
        touchAction: "auto",
      }}
      onFocus={(e) => {
        e.currentTarget.select();
      }}
      onBlur={(e) => close(e.currentTarget.value)}
      onKeyDown={(e) => {
        e.stopPropagation();
        if (e.nativeEvent.isComposing) return;
        if (e.key === "Escape") {
          e.preventDefault();
          close();
        }
        if (e.key === "Enter" && !e.shiftKey) {
          e.preventDefault();
          close(e.currentTarget.value);
        }
      }}
    />
  );
}
