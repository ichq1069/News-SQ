import mongoose from 'mongoose'
import { AlbumAccessRequest } from '../src/models/AlbumAccessRequest.js'
import { AlbumFollow } from '../src/models/AlbumFollow.js'
import { Album } from '../src/models/Album.js'
import { Config } from '../src/models/Config.js'

const uri = process.env.MONGODB_URI
if (!uri) {
  console.error('FOLLOW_MIGRATION missing MONGODB_URI')
  process.exit(2)
}

await mongoose.connect(uri)

const cfg = await Config.findOne()
if (cfg?.system?.followMigrationDone) {
  console.log('FOLLOW_MIGRATION already done')
  await mongoose.disconnect()
  process.exit(0)
}

const approved = await AlbumAccessRequest.find({ status: 'approved' })
let created = 0
for (const r of approved) {
  const exists = await AlbumFollow.findOne({ user: r.user, album: r.album })
  if (!exists) {
    await AlbumFollow.create({ user: r.user, album: r.album })
    await Album.updateOne({ _id: r.album }, { $inc: { followerCount: 1 } })
    created++
  }
}

await Config.updateOne({}, { $set: { 'system.followMigrationDone': new Date() } })
console.log(`FOLLOW_MIGRATION created=${created} total=${approved.length}`)
await mongoose.disconnect()