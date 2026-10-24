import bcrypt from 'bcryptjs'
import mongoose from 'mongoose'

const username = process.env.ADMIN_USERNAME || 'admin'
const email = process.env.ADMIN_EMAIL || 'admin@example.com'
const password = process.env.ADMIN_PASSWORD || ''

if (!password) {
  console.error('ADMIN_PASSWORD is required')
  process.exit(1)
}

await mongoose.connect(process.env.MONGODB_URI)
const { default: User } = await import('./src/models/User.js')

const passwordHash = await bcrypt.hash(password, 10)
const existing = await User.findOne({ $or: [{ username }, { email }] })

if (existing) {
  existing.username = username
  existing.email = email
  existing.password = passwordHash
  existing.role = 'admin'
  existing.status = 'active'
  existing.founder = true
  await existing.save()
  console.log(`updated admin: ${username}`)
} else {
  await User.create({
    username,
    email,
    password: passwordHash,
    role: 'admin',
    founder: true,
    status: 'active',
    socialType: 'email',
    createdAt: Date.now(),
    lastLogin: Date.now(),
  })
  console.log(`created admin: ${username}`)
}

await mongoose.disconnect()
