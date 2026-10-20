import { BrowserLoginModal } from "../../../components/browser-login-modal";
import type { BrowserLoginApi } from "../../../components/browser-login-modal";
import {
  cancelWeiboBrowserLogin,
  fetchWeiboBrowserFrame,
  finishWeiboBrowserLogin,
  sendWeiboBrowserInput,
  startWeiboBrowserLogin,
} from "../../../lib/api";
import type { PlatformAccount } from "../../../types";

const weiboApi: BrowserLoginApi = {
  start: startWeiboBrowserLogin,
  frame: fetchWeiboBrowserFrame,
  input: sendWeiboBrowserInput,
  finish: finishWeiboBrowserLogin,
  cancel: cancelWeiboBrowserLogin,
};

type Props = {
  open: boolean;
  proxy: string;
  onClose: () => void;
  onImported: (account: PlatformAccount) => void;
};

export function WeiboBrowserLoginModal({ open, proxy, onClose, onImported }: Props) {
  return (
    <BrowserLoginModal
      open={open}
      title="微博浏览器登录"
      proxy={proxy}
      requireProxy={false}
      proxyPlaceholder="代理（可选，留空直连），例如 http://127.0.0.1:7890"
      hint="这是运行在服务器上的浏览器。请在画面中完成微博登录（支持扫码/账号密码/短信验证），然后点击“我已完成登录”。如果页面打不开，请填写代理后重新打开。"
      api={weiboApi}
      onClose={onClose}
      onImported={onImported}
    />
  );
}
