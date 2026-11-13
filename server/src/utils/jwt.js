import jwt from 'jsonwebtoken'

export const JWT_AUDIENCE = process.env.JWT_AUDIENCE || 'stb-web'
export const JWT_ISSUER = process.env.JWT_ISSUER || 'stb'

const secret = () => process.env.JWT_SECRET

export const signAccessToken = (payload, expiresIn = '7d') =>
  jwt.sign(payload, secret(), {
    expiresIn,
    audience: JWT_AUDIENCE,
    issuer: JWT_ISSUER
  })

export const verifyAccessToken = (token) =>
  jwt.verify(token, secret(), {
    audience: JWT_AUDIENCE,
    issuer: JWT_ISSUER
  })
