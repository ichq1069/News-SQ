export const checkRole = (roles) => {
  return (req, res, next) => {
    if (!req.user) {
      return res.status(401).json({ error: '未授权' })
    }
    const allowed = roles.includes(req.user.role) || (req.user.founder && roles.includes('admin'))
    if (!allowed) {
      return res.status(403).json({ error: '权限不足' })
    }
    next()
  }
} 