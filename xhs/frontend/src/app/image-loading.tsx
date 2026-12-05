import { useEffect } from "react";

const STATE_ATTR = "data-img-state";

function setState(img: HTMLImageElement, state: "loading" | "loaded" | "error") {
  if (img.getAttribute(STATE_ATTR) !== state) {
    img.setAttribute(STATE_ATTR, state);
  }
}

function syncImage(img: HTMLImageElement) {
  if (img.complete) {
    setState(img, img.naturalWidth > 0 ? "loaded" : "error");
  } else {
    setState(img, "loading");
  }
}

/**
 * 为页面内所有图片标记加载状态，配合 global.css 显示加载图标，
 * 避免图片加载过程中出现空白区域让人误以为没有图片。
 */
export function ImageLoadingWatcher() {
  useEffect(() => {
    const scan = () => {
      document.querySelectorAll("img").forEach((node) => syncImage(node as HTMLImageElement));
    };

    const handleLoad = (event: Event) => {
      const target = event.target;
      if (target instanceof HTMLImageElement) setState(target, "loaded");
    };

    const handleError = (event: Event) => {
      const target = event.target;
      if (target instanceof HTMLImageElement) setState(target, "error");
    };

    let scheduled = 0;
    const scheduleScan = () => {
      if (scheduled) return;
      scheduled = window.requestAnimationFrame(() => {
        scheduled = 0;
        scan();
      });
    };

    document.addEventListener("load", handleLoad, true);
    document.addEventListener("error", handleError, true);

    scan();

    const observer = new MutationObserver((records) => {
      let needsScan = false;
      for (const record of records) {
        if (record.type === "attributes") {
          const target = record.target;
          if (target instanceof HTMLImageElement) setState(target, "loading");
          needsScan = true;
        } else if (record.addedNodes.length) {
          needsScan = true;
        }
      }
      if (needsScan) scheduleScan();
    });

    observer.observe(document.documentElement, {
      childList: true,
      subtree: true,
      attributes: true,
      attributeFilter: ["src"],
    });

    return () => {
      if (scheduled) window.cancelAnimationFrame(scheduled);
      observer.disconnect();
      document.removeEventListener("load", handleLoad, true);
      document.removeEventListener("error", handleError, true);
    };
  }, []);

  return null;
}
