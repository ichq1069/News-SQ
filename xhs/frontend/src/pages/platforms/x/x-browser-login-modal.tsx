import { BrowserLoginModal } from "../../../components/browser-login-modal";
import type { BrowserLoginApi } from "../../../components/browser-login-modal";
import {
  cancelXBrowserLogin,
  fetchXBrowserFrame,
  finishXBrowserLogin,
  sendXBrowserInput,
  startXBrowserLogin,
} from "../../../lib/api";
import type { PlatformAccount } from "../../../types";

const xApi: BrowserLoginApi = {
  start: startXBrowserLogin,
  frame: fetchXBrowserFrame,
  input: sendXBrowserInput,
  finish: finishXBrowserLogin,
  cancel: cancelXBrowserLogin,
};

type Props = {
  open: boolean;
  proxy: string;
  onClose: () => void;
  onImported: (account: PlatformAccount) => void;
};

export function XBrowserLoginModal({ open, proxy, onClose, onImported }: Props) {
  return (
    <BrowserLoginModal
      open={open}
      title="X 浏览器登录"
      proxy={proxy}
      requireProxy={false}
      proxyPlaceholder="代理（可选，留空直连），例如 http://127.0.0.1:7890"
      hint="这是运行在服务器上的浏览器。请在画面中完成 X 登录（含验证码/两步验证），然后点击“我已完成登录”。X 通常可以直连；如果页面打不开，请填写代理后重新打开。"
      api={xApi}
      onClose={onClose}
      onImported={onImported}
    />
  );
}
