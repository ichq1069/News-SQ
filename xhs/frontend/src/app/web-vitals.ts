type MetricEvent = { metric: string; value: number; rating?: string };

export function initWebVitals(): void {
  if (typeof window === "undefined" || typeof PerformanceObserver === "undefined") return;

  const path = window.location.pathname || "/";
  const events: MetricEvent[] = [];
  let lcp = 0;
  let clsValue = 0;
  let clsSession = 0;
  let clsSessionStart = 0;
  let clsSessionLast = 0;
  let flushed = false;

  const push = (metric: string, value: number, rating?: string) => {
    if (!Number.isFinite(value) || value < 0) return;
    events.push({
      metric,
      value: Math.round(value * 100) / 100,
      ...(rating ? { rating } : {}),
    });
  };

  try {
    const observer = new PerformanceObserver((list) => {
      const entries = list.getEntries();
      const last = entries[entries.length - 1];
      if (last) lcp = last.startTime;
    });
    observer.observe({ type: "largest-contentful-paint", buffered: true } as unknown as PerformanceObserverInit);
  } catch {
    /* ignore */
  }

  try {
    const observer = new PerformanceObserver((list) => {
      for (const entry of list.getEntries()) {
        const item = entry as PerformanceEntry & { value?: number; hadRecentInput?: boolean };
        if (item.hadRecentInput || typeof item.value !== "number") continue;
        const at = item.startTime || 0;
        if (clsSession && at - clsSessionLast < 1000 && at - clsSessionStart < 5000) {
          clsSession += item.value;
          clsSessionLast = at;
        } else {
          clsSession = item.value;
          clsSessionStart = at;
          clsSessionLast = at;
        }
        clsValue = Math.max(clsValue, clsSession);
      }
    });
    observer.observe({ type: "layout-shift", buffered: true } as unknown as PerformanceObserverInit);
  } catch {
    /* ignore */
  }

  const collectNavigation = () => {
    try {
      const nav = performance.getEntriesByType("navigation")[0] as PerformanceNavigationTiming | undefined;
      if (!nav) return;
      if (nav.responseStart > 0) {
        const ttfb = Math.max(0, nav.responseStart - (nav.startTime || 0));
        push("ttfb", ttfb, ttfb <= 800 ? "good" : ttfb <= 1800 ? "needs-improvement" : "poor");
      }
      if (nav.domContentLoadedEventEnd > 0) push("dcl", nav.domContentLoadedEventEnd - (nav.startTime || 0));
      if (nav.loadEventEnd > 0) push("load", nav.loadEventEnd - (nav.startTime || 0));
    } catch {
      /* ignore */
    }
    try {
      const fcpEntry = performance.getEntriesByType("paint").find((item) => item.name === "first-contentful-paint");
      if (fcpEntry) {
        const fcp = fcpEntry.startTime;
        push("fcp", fcp, fcp <= 1800 ? "good" : fcp <= 3000 ? "needs-improvement" : "poor");
      }
    } catch {
      /* ignore */
    }
  };

  const flush = () => {
    if (flushed) return;
    flushed = true;
    collectNavigation();
    if (lcp > 0) push("lcp", lcp, lcp <= 2500 ? "good" : lcp <= 4000 ? "needs-improvement" : "poor");
    push("cls", clsValue, clsValue <= 0.1 ? "good" : clsValue <= 0.25 ? "needs-improvement" : "poor");
    if (!events.length) return;
    const payload = JSON.stringify({ path, events: events.slice(0, 12) });
    try {
      const blob = new Blob([payload], { type: "application/json" });
      if (navigator.sendBeacon && navigator.sendBeacon("/api/client-metrics", blob)) return;
    } catch {
      /* fallback fetch */
    }
    try {
      void fetch("/api/client-metrics", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: payload,
        keepalive: true,
      });
    } catch {
      /* ignore */
    }
  };

  window.addEventListener("pagehide", flush, { once: true });
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "hidden") flush();
  });
}
