import { useCallback, useEffect, useRef, useState } from "react";

export type DragSelectBox = { x: number; y: number; w: number; h: number };

/**
 * 网格多选增强：划拉框选 + 拖拽后抑制 click。
 * 用法：容器 div 绑 ref + {...ds.handlers} + position:relative，子卡片根元素加 data-ds-key。
 */
export function useDragSelect(onCommit: (keys: string[], additive: boolean) => void) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [box, setBox] = useState<DragSelectBox | null>(null);
  const [active, setActive] = useState(false);
  const startRef = useRef<{ x: number; y: number } | null>(null);
  const draggingRef = useRef(false);
  const suppressRef = useRef(false);

  const getPos = (clientX: number, clientY: number) => {
    const rect = containerRef.current!.getBoundingClientRect();
    return { x: clientX - rect.left, y: clientY - rect.top };
  };

  const finish = useCallback(
    (additive: boolean) => {
      if (draggingRef.current && box && containerRef.current) {
        const cRect = containerRef.current.getBoundingClientRect();
        const els = containerRef.current.querySelectorAll<HTMLElement>("[data-ds-key]");
        const keys: string[] = [];
        els.forEach((el) => {
          const r = el.getBoundingClientRect();
          const left = r.left - cRect.left;
          const top = r.top - cRect.top;
          if (
            left < box.x + box.w &&
            left + r.width > box.x &&
            top < box.y + box.h &&
            top + r.height > box.y
          ) {
            const k = el.dataset.dsKey;
            if (k) keys.push(k);
          }
        });
        if (keys.length) onCommit(keys, additive);
        suppressRef.current = true;
        setTimeout(() => {
          suppressRef.current = false;
        }, 0);
      }
      startRef.current = null;
      draggingRef.current = false;
      setBox(null);
      setActive(false);
    },
    [box, onCommit]
  );

  const onMouseDown = (e: React.MouseEvent) => {
    if (e.button !== 0 || !containerRef.current) return;
    const t = e.target as HTMLElement;
    if (t.closest("input, button, a, .ant-checkbox-wrapper, .ant-popover, .ant-btn, .ant-dropdown, .ant-select")) return;
    startRef.current = getPos(e.clientX, e.clientY);
    draggingRef.current = false;
    setActive(true);
  };

  const onMouseMove = (e: React.MouseEvent) => {
    if (!startRef.current || !containerRef.current) return;
    const cur = getPos(e.clientX, e.clientY);
    const dx = cur.x - startRef.current.x;
    const dy = cur.y - startRef.current.y;
    if (!draggingRef.current && Math.hypot(dx, dy) < 8) return;
    draggingRef.current = true;
    setBox({
      x: Math.min(startRef.current.x, cur.x),
      y: Math.min(startRef.current.y, cur.y),
      w: Math.abs(dx),
      h: Math.abs(dy),
    });
  };

  const onMouseUp = (e: React.MouseEvent) => {
    if (!active) return;
    finish(e.shiftKey);
  };

  useEffect(() => {
    if (!active) return;
    const onDocUp = () => finish(false);
    document.addEventListener("mouseup", onDocUp);
    return () => document.removeEventListener("mouseup", onDocUp);
  }, [active, finish]);

  const consumeDragged = () => {
    if (suppressRef.current) {
      suppressRef.current = false;
      return true;
    }
    return false;
  };

  return {
    containerRef,
    box,
    handlers: { onMouseDown, onMouseMove, onMouseUp },
    consumeDragged,
  };
}

/** Shift 区间选：返回 anchorKey 到 currentKey（含两端）在 allKeys 中的连续区间。 */
export function rangeKeys(allKeys: string[], anchorKey: string | null, currentKey: string): string[] {
  if (!anchorKey || anchorKey === currentKey) return [currentKey];
  const a = allKeys.indexOf(anchorKey);
  const b = allKeys.indexOf(currentKey);
  if (a < 0 || b < 0) return [currentKey];
  const [s, e] = a <= b ? [a, b] : [b, a];
  return allKeys.slice(s, e + 1);
}

export function DragSelectOverlay({ box }: { box: DragSelectBox | null }) {
  if (!box) return null;
  return (
    <div
      style={{
        position: "absolute",
        left: box.x,
        top: box.y,
        width: box.w,
        height: box.h,
        background: "rgba(24,140,255,0.12)",
        border: "1px dashed #1677ff",
        borderRadius: 2,
        pointerEvents: "none",
        zIndex: 5,
      }}
    />
  );
}
