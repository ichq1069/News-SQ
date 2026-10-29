import { useEffect, useRef } from "react";

import { sanitizeRichHtml } from "../../lib/rich-text";

type UEditorInstance = {
  setContent: (html: string, isAppendTo?: boolean) => void;
  getContent: () => string;
  addListener: (name: string, handler: () => void) => void;
  removeListener: (name: string, handler: () => void) => void;
  destroy: () => void;
  isReady?: boolean;
  ready: (handler: () => void) => void;
};

type UEditorWindow = Window & {
  UEDITOR_HOME_URL?: string;
  UE?: { getEditor: (id: string, options?: Record<string, unknown>) => UEditorInstance };
};

const BASE = "/ueditor/";
let loader: Promise<void> | null = null;

function loadScript(src: string): Promise<void> {
  return new Promise((resolve, reject) => {
    const existing = document.querySelector<HTMLScriptElement>(`script[data-ueditor="${src}"]`);
    if (existing) {
      existing.addEventListener("load", () => resolve());
      existing.addEventListener("error", () => reject(new Error("UEditor 加载失败")));
      if (existing.dataset.loaded === "1") resolve();
      return;
    }
    const script = document.createElement("script");
    script.src = src;
    script.dataset.ueditor = src;
    script.onload = () => {
      script.dataset.loaded = "1";
      resolve();
    };
    script.onerror = () => reject(new Error("UEditor 加载失败"));
    document.body.appendChild(script);
  });
}

function loadUEditor(): Promise<void> {
  if (!loader) {
    loader = (async () => {
      if (!(window as UEditorWindow).UE) {
        (window as UEditorWindow).UEDITOR_HOME_URL = BASE;
        await loadScript(`${BASE}ueditor.config.js`);
        await loadScript(`${BASE}ueditor.all.min.js`);
      }
      if (!(window as UEditorWindow).UE) {
        loader = null;
        throw new Error("UEditor 未正确初始化");
      }
    })();
  }
  return loader;
}

export function RichTextEditor({
  value,
  onChange,
  height = 320,
}: {
  value: string;
  onChange: (html: string) => void;
  height?: number;
}) {
  const holderRef = useRef<HTMLDivElement | null>(null);
  const editorRef = useRef<UEditorInstance | null>(null);
  const valueRef = useRef(value);
  const changeRef = useRef(onChange);
  const readyRef = useRef(false);
  valueRef.current = value;
  changeRef.current = onChange;

  useEffect(() => {
    const holder = holderRef.current;
    if (!holder) return;
    let disposed = false;
    const instanceId = `ueditor-${Math.random().toString(36).slice(2, 10)}`;
    holder.id = instanceId;

    const listener = () => {
      const editor = editorRef.current;
      if (!editor) return;
      const html = sanitizeRichHtml(editor.getContent());
      if (html !== valueRef.current) {
        valueRef.current = html;
        changeRef.current(html);
      }
    };

    loadUEditor()
      .then(() => {
        if (disposed) return;
        const UE = (window as UEditorWindow).UE;
        if (!UE) return;
        if (holder.dataset.inited === "1") return;
        holder.dataset.inited = "1";
        const editor = UE.getEditor(instanceId, {
          serverUrl: "",
          initialFrameWidth: "100%",
          initialFrameHeight: height,
          autoFloatEnabled: false,
          elementPathEnabled: false,
          wordCount: false,
          enableAutoSave: false,
          pasteplain: false,
        });
        editorRef.current = editor;
        editor.ready(() => {
          if (disposed) return;
          readyRef.current = true;
          editor.setContent(valueRef.current || "");
          editor.addListener("contentChange", listener);
        });
      })
      .catch(() => {
        // 加载失败时保留容器，由外层提示重试
      });

    return () => {
      disposed = true;
      const editor = editorRef.current;
      editorRef.current = null;
      if (editor) {
        try {
          editor.removeListener("contentChange", listener);
        } catch {
          /* 编辑器可能已销毁 */
        }
        try {
          editor.destroy();
        } catch {
          /* 忽略销毁异常 */
        }
      }
      readyRef.current = false;
      holder.dataset.inited = "";
      holder.innerHTML = "";
    };
  }, [height]);

  useEffect(() => {
    const editor = editorRef.current;
    if (!editor || !readyRef.current) return;
    const current = sanitizeRichHtml(editor.getContent());
    if (value !== current) {
      editor.setContent(value || "");
    }
  }, [value]);

  return (
    <div className="ueditor-wrap">
      <div ref={holderRef} />
      <style>{`
        .ueditor-wrap .edui-default { font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft YaHei", sans-serif; }
        .ueditor-wrap .edui-editor { width: 100% !important; border-radius: 8px; }
        .ueditor-wrap .edui-editor-body { border-radius: 0 0 8px 8px; }
      `}</style>
    </div>
  );
}
