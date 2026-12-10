import { useLayoutEffect, useRef, type ReactNode } from "react";
import { useLocation } from "react-router-dom";

export function RouteContent({ children, className }: { children: ReactNode; className?: string }) {
  const { pathname } = useLocation();
  const content = useRef<HTMLDivElement>(null);

  useLayoutEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const animation = content.current?.animate?.(
      [{ opacity: 0.45 }, { opacity: 1 }],
      { duration: 220, easing: "cubic-bezier(0.2, 0.65, 0.25, 1)" },
    );
    return () => animation?.cancel();
  }, [pathname]);

  return <div ref={content} className={className}>{children}</div>;
}
