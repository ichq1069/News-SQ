import type { RequestInstanceState } from './type';

/** Read the legacy stb session JSON (plain localStorage, no prefix) */
export function getStbSession(): Record<string, any> {
  try {
    return JSON.parse(localStorage.getItem('stb') || '{}');
  } catch {
    return {};
  }
}

/**
 * Get Authorization header from the stb session (legacy semantics)
 *
 * The legacy frontend keeps login state in localStorage key `stb` as a JSON object.
 */
export function getAuthorization() {
  const { token } = getStbSession();

  return token ? `Bearer ${token}` : null;
}

export function showErrorMsg(state: RequestInstanceState, message: string) {
  if (!state.errMsgStack?.length) {
    state.errMsgStack = [];
  }

  const isExist = state.errMsgStack.includes(message);

  if (!isExist) {
    state.errMsgStack.push(message);

    window.$message?.error(message, {
      onLeave: () => {
        state.errMsgStack = state.errMsgStack.filter(msg => msg !== message);

        setTimeout(() => {
          state.errMsgStack = [];
        }, 5000);
      }
    });
  }
}
