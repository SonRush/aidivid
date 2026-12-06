import { useEffect, useRef } from "react";

/** Abre/cierra un `<dialog>` modal según `open` (da trampa de foco y Esc gratis). */
export function useDialog(open: boolean) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (open && !el.open) el.showModal();
    if (!open && el.open) el.close();
  }, [open]);
  return ref;
}
