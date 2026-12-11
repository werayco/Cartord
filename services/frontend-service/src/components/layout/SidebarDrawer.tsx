import { useEffect, useRef, type ReactNode } from "react";

export function SidebarDrawer({ open, label, onClose, children }: {
  open: boolean;
  label: string;
  onClose: () => void;
  children: ReactNode;
}) {
  const panel = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const previous = document.activeElement;
    panel.current?.focus();
    return () => {
      if (previous instanceof HTMLElement && previous.isConnected) previous.focus();
    };
  }, [open]);

  return (
    <div
      className="sidebar-drawer fixed inset-0 z-50 lg:hidden"
      data-open={open}
      aria-hidden={!open}
      {...(!open && { inert: "" })}
    >
      <div className="absolute inset-0 bg-fixed-ink/45" onClick={onClose} />
      <div
        ref={panel}
        role="dialog"
        aria-modal={open ? true : undefined}
        aria-label={label}
        tabIndex={-1}
        className="sidebar-drawer-panel absolute inset-y-0 left-0 w-64 max-w-[85vw] focus:outline-none"
        onKeyDown={(event) => {
          if (event.key === "Escape") onClose();
        }}
      >
        {children}
      </div>
    </div>
  );
}
