/** Fotogramas -> `mm:ss:ff` (o `h:mm:ss:ff`). */
export function timecode(frames: number, fps: number): string {
  const rate = Math.max(1, Math.round(fps));
  const f = Math.max(0, Math.round(frames));
  const ff = f % rate;
  const total = Math.floor(f / rate);
  const ss = total % 60;
  const mm = Math.floor(total / 60) % 60;
  const hh = Math.floor(total / 3600);
  const two = (n: number) => String(n).padStart(2, "0");
  return `${hh > 0 ? `${hh}:` : ""}${two(mm)}:${two(ss)}:${two(ff)}`;
}
