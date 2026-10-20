import { BrowserLoginModal } from "../../../components/browser-login-modal";
import type { BrowserLoginApi } from "../../../components/browser-login-modal";
import {
  cancelInsBrowserLogin,
  fetchInsBrowserFrame,
  finishInsBrowserLogin,
  sendInsBrowserInput,
  startInsBrowserLogin,
} from "../../../lib/api";
import type { PlatformAccount } from "../../../types";

const insApi: BrowserLoginApi = {
  start: startInsBrowserLogin,
  frame: fetchInsBrowserFrame,
  input: sendInsBrowserInput,
  finish: finishInsBrowserLogin,
  cancel: cancelInsBrowserLogin,
};

type Props = {
  open: boolean;
  proxy: string;
  onClose: () => void;
  onImported: (account: PlatformAccount) => void;
};

export function InsBrowserLoginModal({ open, proxy, onClose, onImported }: Props) {
  return (
    <BrowserLoginModal
      open={open}
      title="Instagram 浏览器登录"
      proxy={proxy}
      requireProxy
      hint="这是运行在服务器上的浏览器。请在画面中完成 Instagram 登录（含验证码/两步验证），然后点击“我已完成登录”。点击画面后可直接输入，支持粘贴。"
      api={insApi}
      onClose={onClose}
      onImported={onImported}
    />
  );
}
