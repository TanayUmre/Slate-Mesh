import { useEffect, useId, useRef, useState } from "react";
import { ChevronDown } from "lucide-react";

const sizes = [1, 3, 6, 10, 16, 20, 30, 40];
const percentages = [10, 20, 30, 40, 50, 60, 80, 100];

export function SizePicker({
  label,
  value,
  onChange,
  unit = "px",
  previewColor,
}: {
  label: string;
  value: number;
  onChange: (size: number) => void;
  unit?: "px" | "%";
  previewColor?: string;
}) {
  const percent = unit === "%";
  const max = percent ? 100 : 40;
  const presets = percent ? percentages : sizes;
  const units = percent ? "percent" : "pixels";
  const diameter = percent ? 36 : value;
  const id = useId();
  const trigger = useRef<HTMLButtonElement>(null);
  const panel = useRef<HTMLDivElement>(null);
  const [entry, setEntry] = useState<string>();

  // The native popover escapes the scrollable toolbar on narrow screens.
  function position() {
    const menu = panel.current;
    if (!menu || !trigger.current || !menu.matches(":popover-open")) return;
    const rect = trigger.current.getBoundingClientRect();
    const x = rect.left + (rect.width - menu.offsetWidth) / 2;
    const y =
      trigger.current.closest(".dock")!.getBoundingClientRect().bottom + 8;
    menu.style.left =
      Math.max(8, Math.min(x, innerWidth - menu.offsetWidth - 8)) + "px";
    menu.style.top =
      Math.max(8, Math.min(y, innerHeight - menu.offsetHeight - 8)) + "px";
  }

  useEffect(() => {
    window.addEventListener("resize", position);
    return () => window.removeEventListener("resize", position);
  }, []);

  function finishEntry() {
    if (entry) onChange(Math.max(1, Math.min(max, Math.round(Number(entry)))));
    setEntry(undefined);
  }

  return (
    <>
      <button
        ref={trigger}
        className="size-trigger"
        popoverTarget={id}
        aria-label={label}
        title={label}
      >
        {value}
        {percent ? "%" : " px"} <ChevronDown />
      </button>
      <div
        ref={panel}
        id={id}
        popover="auto"
        className="size-panel"
        role="group"
        aria-label={label + " options"}
        onToggle={position}
      >
        <div className="size-heading">
          <strong>{label}</strong>
          <div className="size-preview" aria-hidden="true">
            <span
              style={{
                width: diameter,
                height: diameter,
                backgroundColor: previewColor,
                opacity: percent ? value / 100 : 1,
              }}
            />
          </div>
        </div>
        <div className="size-controls">
          <input
            type="range"
            aria-label={label + " slider"}
            aria-orientation="vertical"
            aria-valuetext={value + " " + units}
            min={1}
            max={max}
            step={1}
            value={value}
            onChange={(e) => onChange(e.currentTarget.valueAsNumber)}
          />
          <div className="size-options">
            <label>
              <input
                type="number"
                min={1}
                max={max}
                step={1}
                inputMode="numeric"
                aria-label={label + " in " + units}
                value={entry ?? value}
                onChange={(e) => {
                  setEntry(e.currentTarget.value);
                  if (e.currentTarget.validity.valid && e.currentTarget.value)
                    onChange(e.currentTarget.valueAsNumber);
                }}
                onBlur={finishEntry}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.currentTarget.blur();
                    panel.current?.hidePopover();
                  }
                }}
              />
              {unit}
            </label>
            {presets.map((n) => (
              <button
                key={n}
                aria-label={n + " " + units}
                aria-pressed={value === n}
                onClick={() => {
                  onChange(n);
                  panel.current?.hidePopover();
                }}
              >
                {n}
              </button>
            ))}
          </div>
        </div>
      </div>
    </>
  );
}
