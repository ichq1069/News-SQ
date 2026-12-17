from __future__ import annotations

import io

try:
    import pikepdf
except ImportError:  # pragma: no cover
    pikepdf = None


class PdfCryptoError(ValueError):
    pass


def _require_pikepdf():
    if pikepdf is None:
        raise PdfCryptoError("服务器缺少 PDF 加解密组件")
    return pikepdf


def _password(value: str) -> str:
    text = str(value or "")
    if not text.strip():
        raise PdfCryptoError("APP 模块 PDF 密码不能为空")
    return text


def _encrypted_bytes(content: bytes, password: str) -> bytes:
    pike = _require_pikepdf()
    out = io.BytesIO()
    try:
        with pike.open(io.BytesIO(content)) as pdf:
            pdf.save(
                out,
                encryption=pike.Encryption(
                    user=password,
                    owner=password,
                    R=6,
                    allow=pike.Permissions(
                        accessibility=True,
                        extract=True,
                        modify_annotation=True,
                        modify_assembly=False,
                        modify_form=True,
                        modify_other=True,
                        print_lowres=True,
                        print_highres=True,
                    ),
                ),
            )
    except pike.PasswordError as exc:
        raise PdfCryptoError("PDF 已有密码保护，无法直接重新加密") from exc
    except PdfCryptoError:
        raise
    except Exception as exc:
        raise PdfCryptoError(f"PDF 加密失败：{exc}") from exc
    return out.getvalue()


def prepare_upload_pdf(content: bytes, password: str) -> bytes:
    """上传前处理：未加密的 PDF 使用设置密码加密；已加密的 PDF 必须匹配设置密码。"""
    pike = _require_pikepdf()
    pwd = _password(password)
    if not content or not content.startswith(b"%PDF"):
        raise PdfCryptoError("PDF 文件格式不正确")
    try:
        with pike.open(io.BytesIO(content)):
            pass
    except pike.PasswordError:
        try:
            with pike.open(io.BytesIO(content), password=pwd):
                pass
        except pike.PasswordError as exc:
            raise PdfCryptoError(
                "PDF 已加密且密码与 APP 模块 PDF 密码不一致，请先解除密码或修改 APP 设置密码"
            ) from exc
        except Exception as exc:
            raise PdfCryptoError(f"PDF 文件无法解析：{exc}") from exc
        return content
    except Exception as exc:
        raise PdfCryptoError(f"PDF 文件无法解析：{exc}") from exc
    return _encrypted_bytes(content, pwd)


def decrypt_pdf(content: bytes, password: str) -> bytes:
    """把加密 PDF 解密为可在线渲染的 PDF；未加密 PDF 原样返回。"""
    pike = _require_pikepdf()
    pwd = _password(password)
    try:
        with pike.open(io.BytesIO(content)) as pdf:
            if not bool(getattr(pdf, "is_encrypted", False)):
                return content
            out = io.BytesIO()
            pdf.save(out)
            return out.getvalue()
    except pike.PasswordError:
        pass
    except PdfCryptoError:
        raise
    except Exception as exc:
        raise PdfCryptoError(f"PDF 文件无法解析：{exc}") from exc
    try:
        with pike.open(io.BytesIO(content), password=pwd) as pdf:
            out = io.BytesIO()
            pdf.save(out)
            return out.getvalue()
    except pike.PasswordError as exc:
        raise PdfCryptoError("PDF 解密失败，请检查 APP 模块 PDF 密码设置") from exc
    except Exception as exc:
        raise PdfCryptoError(f"PDF 解密失败：{exc}") from exc


def reencrypt_pdf(content: bytes, old_password: str, new_password: str) -> bytes:
    """把已用旧密码加密（或未加密）的 PDF 转为新密码加密；已是新密码时原样返回。"""
    pike = _require_pikepdf()
    old_pwd = str(old_password or "")
    new_pwd = _password(new_password)
    try:
        with pike.open(io.BytesIO(content)):
            pass
    except pike.PasswordError:
        for pwd in (old_pwd, new_pwd):
            try:
                with pike.open(io.BytesIO(content), password=str(pwd or "")) as pdf:
                    if pwd == new_pwd:
                        return content
                    out = io.BytesIO()
                    pdf.save(
                        out,
                        encryption=pike.Encryption(user=new_pwd, owner=new_pwd, R=6),
                    )
                    return out.getvalue()
            except pike.PasswordError:
                continue
            except Exception as exc:
                raise PdfCryptoError(f"PDF 重新加密失败：{exc}") from exc
        raise PdfCryptoError("PDF 无法用原密码解密，未更新密码")
    except Exception as exc:
        raise PdfCryptoError(f"PDF 文件无法解析：{exc}") from exc
    return _encrypted_bytes(content, new_pwd)
