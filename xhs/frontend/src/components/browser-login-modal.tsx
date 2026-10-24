import { Alert, Button, Input, Modal, Space, Spin, Typography, message } from "antd";
import axios from "axios";
import type { MouseEvent as ReactMouseEvent } from "react";
import { useCallback, useEffect, useRef, useState } from "react";

import type {
  BrowserLoginFrame,
  BrowserLoginInput,
  BrowserLoginSession,
} from "../lib/api";
import type { PlatformAccount } from "../types";

const { Text } = Typography;

const SPECIAL_KEYS = new Set([
  "Enter",
  "Tab",
  "Backspace",
  "Escape",
  "Delete",
  "ArrowUp",
  "ArrowDown",
  "ArrowLeft",
  "ArrowRight",
  "Home",
  "End",
  "PageUp",
  "PageDown",
]);

export type BrowserLoginApi = {
  start: (proxy: string) => Promise<BrowserLoginSession>;
  frame: (sessionId: string, after: number) => Promise<BrowserLoginFrame>;
  input: (sessionId: string, payload: BrowserLoginInput) => Promise<void>;
  finish: (sessionId: string) => Promise<PlatformAccount>;
  cancel: (sessionId: string) => Promise<void>;
};

function errText(caught: unknown): string {
  if (axios.isAxiosError(caught)) {
    const detail = caught.response?.data?.detail;
    if (typeof detail === "string" && detail) {
      return detail;
    }
  }
  return "请求失败，请稍后重试。";
}

type Props = {
  open: boolean;
  title: string;
  proxy: string;
  requireProxy: boolean;
  proxyPlaceholder?: string;
  hint: string;
  api: BrowserLoginApi;
  onClose: () => void;
  onImported: (account: PlatformAccount) => void;
};

export function BrowserLoginModal({
  open,
  title,
  proxy,
  requireProxy,
  proxyPlaceholder = "代理地址，例如 http://127.0.0.1:7890",
  hint,
  api,
  onClose,
  onImported,
}: Props) {
  const [proxyValue, setProxyValue] = useState(proxy);
  const [addressValue, setAddressValue] = useState("");
  const [sessionId, setSessionId] = useState("");
  const [frame, setFrame] = useState("");
  const [frameSize, setFrameSize] = useState({ w: 1200, h: 850 });
  const [starting, setStarting] = useState(false);
  const [finishing, setFinishing] = useState(false);
  const [error, setError] = useState("");
  const [cursor, setCursor] = useState<{ x: number; y: number } | null>(null);

  const aliveRef = useRef(false);
  const sessionRef = useRef("");
  const afterRef = useRef(0);
  const pollTimer = useRef<number | null>(null);
  const lastMoveRef = useRef(0);
  const boxRef = useRef<HTMLDivElement | null>(null);

  const stop = useCallback(() => {
    aliveRef.current = false;
    if (pollTimer.current !== null) {
      window.clearTimeout(pollTimer.current);
      pollTimer.current = null;
    }
    const sid = sessionRef.current;
    sessionRef.current = "";
    setSessionId("");
    setCursor(null);
    if (sid) {
      void api.cancel(sid).catch(() => undefined);
    }
  }, [api]);

  const poll = useCallback(
    async (sid: string) => {
      if (!aliveRef.current) return;
      try {
        const res = await api.frame(sid, afterRef.current);
        if (!aliveRef.current) return;
        if (res.img) {
          afterRef.current = res.seq;
          setFrame(`data:image/jpeg;base64,${res.img}`);
          if (res.w && res.h) {
            setFrameSize({ w: res.w, h: res.h });
          }
        }
        if (res.closed) {
          if (res.error) {
            setError(res.error);
          }
          return;
        }
        pollTimer.current = window.setTimeout(() => void poll(sid), res.img ? 120 : 400);
      } catch (caught) {
        if (!aliveRef.current) return;
        const status = axios.isAxiosError(caught) ? caught.response?.status ?? 0 : 0;
        if (status === 401) {
          aliveRef.current = false;
          sessionRef.current = "";
          setSessionId("");
          setError("登录状态已失效，请关闭窗口并重新登录 SQ 后再打开浏览器。");
          return;
        }
        if (status === 404) {
          setError(errText(caught));
          return;
        }
        pollTimer.current = window.setTimeout(() => void poll(sid), 1000);
      }
    },
    [api]
  );

  const start = useCallback(
    async (proxyArg: string) => {
      stop();
      if (requireProxy && !proxyArg.trim()) {
        setError("请先填写代理地址（例如 http://127.0.0.1:7890），再点击“打开”。");
        return;
      }
      setStarting(true);
      setError("");
      setFrame("");
      afterRef.current = 0;
      try {
        const session = await api.start(proxyArg);
        sessionRef.current = session.session_id;
        setSessionId(session.session_id);
        setFrameSize({ w: session.width, h: session.height });
        aliveRef.current = true;
        setStarting(false);
        void poll(session.session_id);
        window.setTimeout(() => boxRef.current?.focus(), 300);
      } catch (caught) {
        setStarting(false);
        setError(errText(caught));
      }
    },
    [api, poll, requireProxy, stop]
  );

  useEffect(() => {
    if (!open) {
      stop();
      return;
    }
    setProxyValue(proxy);
    if (requireProxy && !proxy.trim()) {
      setError("请先填写代理地址（例如 http://127.0.0.1:7890），再点击“打开”。");
      return;
    }
    void start(proxy);
    return () => {
      stop();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  const send = (payload: BrowserLoginInput) => {
    const sid = sessionRef.current;
    if (!sid) return;
    void api.input(sid, payload).catch(() => undefined);
  };

  const navigate = () => {
    const raw = addressValue.trim();
    if (!raw) return;
    const target = /^https?:\/\//i.test(raw) ? raw : `https://${raw}`;
    try {
      new URL(target);
    } catch {
      setError("网址格式不正确，请输入例如 instagram.com 或 https://www.instagram.com/");
      return;
    }
    setError("");
    send({ type: "navigate", url: target });
    boxRef.current?.focus();
  };

  const viewportPoint = (event: ReactMouseEvent<HTMLImageElement>) => {
    const rect = event.currentTarget.getBoundingClientRect();
    if (!rect.width || !rect.height) return { x: 0, y: 0 };
    return {
      x: Math.round(((event.clientX - rect.left) / rect.width) * frameSize.w),
      y: Math.round(((event.clientY - rect.top) / rect.height) * frameSize.h),
    };
  };

  const buttonName = (button: number) =>
    button === 2 ? "right" : button === 1 ? "middle" : "left";

  const handleMove = (event: ReactMouseEvent<HTMLImageElement>) => {
    const rect = event.currentTarget.getBoundingClientRect();
    setCursor({ x: event.clientX - rect.left, y: event.clientY - rect.top });
    const now = Date.now();
    if (now - lastMoveRef.current < (event.buttons ? 40 : 80)) return;
    lastMoveRef.current = now;
    const point = viewportPoint(event);
    send({ type: "mouse_move", x: point.x, y: point.y });
  };

  const handleFinish = async () => {
    const sid = sessionRef.current;
    if (!sid) return;
    setFinishing(true);
    try {
      const account = await api.finish(sid);
      aliveRef.current = false;
      if (pollTimer.current !== null) {
        window.clearTimeout(pollTimer.current);
        pollTimer.current = null;
      }
      sessionRef.current = "";
      setSessionId("");
      message.success(account.action === "updated" ? "账号已更新" : "账号登录成功");
      onImported(account);
    } catch (caught) {
      message.error(errText(caught));
    } finally {
      setFinishing(false);
    }
  };

  const handleClose = () => {
    stop();
    onClose();
  };

  return (
    <Modal
      title={title}
      open={open}
      onCancel={handleClose}
      width={1240}
      maskClosable={false}
      footer={[
        <Button key="cancel" onClick={handleClose}>
          取消
        </Button>,
        <Button
          key="finish"
          type="primary"
          loading={finishing}
          disabled={!sessionId}
          onClick={() => void handleFinish()}
        >
          我已完成登录
        </Button>,
      ]}
    >
      <Space direction="vertical" size={12} style={{ width: "100%" }}>
        <Space.Compact style={{ width: "100%" }}>
          <Input
            value={proxyValue}
            onChange={(event) => setProxyValue(event.target.value)}
            placeholder={proxyPlaceholder}
          />
          <Button loading={starting} onClick={() => void start(proxyValue.trim())}>
            {sessionId ? "重新打开" : "打开"}
          </Button>
        </Space.Compact>
        <Space.Compact style={{ width: "100%" }}>
          <Input
            value={addressValue}
            onChange={(event) => setAddressValue(event.target.value)}
            onPressEnter={navigate}
            placeholder="输入网址，例如 instagram.com 或 https://www.instagram.com/"
            disabled={!sessionId}
          />
          <Button onClick={navigate} disabled={!sessionId || !addressValue.trim()}>
            前往
          </Button>
        </Space.Compact>
        <Alert type="info" showIcon message={hint} />
        {error ? <Alert type="error" showIcon message={error} /> : null}
        <div
          ref={boxRef}
          tabIndex={0}
          onKeyDown={(event) => {
            if (!sessionRef.current || event.altKey || event.metaKey) return;
            if (event.ctrlKey) return;
            if (event.key.length === 1) {
              event.preventDefault();
              send({ type: "text", text: event.key });
            } else if (SPECIAL_KEYS.has(event.key)) {
              event.preventDefault();
              send({ type: "key", key: event.key });
            }
          }}
          onPaste={(event) => {
            const text = event.clipboardData.getData("text");
            if (!text) return;
            event.preventDefault();
            send({ type: "text", text });
          }}
          onWheel={(event) => {
            send({ type: "wheel", delta_y: Math.round(event.deltaY) });
          }}
          style={{
            position: "relative",
            background: "#000",
            borderRadius: 8,
            outline: "none",
            overflow: "hidden",
            overscrollBehavior: "contain",
            minHeight: 320,
          }}
        >
          {frame ? (
            <div style={{ position: "relative", width: "fit-content", margin: "0 auto" }}>
              <img
                src={frame}
                alt="登录画面"
                draggable={false}
                onMouseMove={handleMove}
                onMouseDown={(event) => {
                  event.preventDefault();
                  boxRef.current?.focus();
                  const point = viewportPoint(event);
                  send({
                    type: "mouse_down",
                    x: point.x,
                    y: point.y,
                    button: buttonName(event.button),
                  });
                }}
                onMouseUp={(event) => {
                  const point = viewportPoint(event);
                  send({
                    type: "mouse_up",
                    x: point.x,
                    y: point.y,
                    button: buttonName(event.button),
                  });
                }}
                onContextMenu={(event) => event.preventDefault()}
                style={{
                  display: "block",
                  maxWidth: "100%",
                  maxHeight: "70vh",
                  cursor: "default",
                  userSelect: "none",
                }}
              />
              {cursor ? (
                <span
                  style={{
                    position: "absolute",
                    left: cursor.x - 4,
                    top: cursor.y - 4,
                    width: 8,
                    height: 8,
                    borderRadius: "50%",
                    background: "rgba(255, 64, 64, 0.9)",
                    pointerEvents: "none",
                  }}
                />
              ) : null}
            </div>
          ) : (
            <div style={{ height: 480, display: "flex", alignItems: "center", justifyContent: "center" }}>
              <Spin tip={starting ? "正在启动浏览器..." : "正在等待画面..."}>
                <div style={{ width: 1, height: 1 }} />
              </Spin>
            </div>
          )}
        </div>
        <Text type="secondary">登录成功后点击“我已完成登录”，系统会读取浏览器 Cookie 并保存账号。</Text>
      </Space>
    </Modal>
  );
}
