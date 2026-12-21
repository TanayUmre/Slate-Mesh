export const base = import.meta.env.VITE_API_URL || "";
export async function api(path: string, method = "GET", data?: unknown) {
  const r = await fetch(base + "/api/v1" + path, {
    method,
    headers: {
      "Content-Type": "application/json",
      Authorization: "Bearer " + sessionStorage.token,
    },
    body: JSON.stringify(data),
  });
  if (r.status === 401 && sessionStorage.token) {
    sessionStorage.removeItem("token");
    location.reload();
  }
  const obj = await r.json();
  if (!r.ok) throw Error(obj.detail);
  return obj;
}
export type Board = {
  id: string;
  title: string;
  role: string;
  description: string;
  room_code: string;
  is_locked: boolean;
  current_revision: number;
  updated_at: string;
};
export type Drawing = {
  x: number;
  y: number;
  w: number;
  h: number;
  sx: number;
  sy: number;
  color: string;
  stroke: number;
  opacity?: number;
  text: string;
  points: number[];
  breaks?: number[];
};
export type Shape = {
  id: string;
  object_type: string;
  version: number;
  data: Drawing;
};
export type Member = { user_id: string; username: string; role: string };
export function tint(id: string) {
  return "hsl(" + (parseInt(id.slice(0, 6), 16) % 360) + " 65% 46%)";
}
