# DIY Page Engine

The DIY page engine (`utils/diy-page.js`) allows server-driven page composition. Admins can build custom pages from reusable components, and clients render them dynamically.

## Components

| Type | Description | Key Props |
|------|-------------|-----------|
| `tabs` | Horizontal tab bar that switches between component blocks | `items[]` (each with `blockId`, `label`) |
| `nav` | Icon navigation grid (2-4 columns) | `items[]` (each with `icon`, `label`, `url`, `target`) |
| `banner` | Carousel banner with images and links | `images[]` (each with `url`, `link`) |
| `search` | Search input that navigates to search page | `placeholder` |
| `album_grid` | Grid of album cards | `albums[]` (bound via `attachBlockAlbums`) |
| `album_list` | Vertical list of album cards | `albums[]` |
| `section_title` | Section heading with optional action | `title`, `actionText`, `actionUrl` |
| `notice_bar` | Scrolling or static notice | `text`, `link` |
| `profile` | User profile card (avatar, name, UID) | — |
| `points_card` | Points balance and check-in card | — |
| `diy_embed` | Embed a sub-block of components | `blockId` |
| `diy_columns` | Two-column layout embedding sub-blocks | `columns[]` (each with `blockId`) |

## Rendering Flow

1. `fetchPageVersion(pageKey)` — GET `/api/wechat/mini/diy/page/{key}/version`
2. Client fetches full page data via `GET /api/wechat/mini/diy/page/{key}`
3. `normalizeComponents(raw, theme, depth)` — normalizes server response into renderable component list
4. `attachBlockAlbums(components, albums)` — binds album data to album-type components
5. Components rendered in WXML via `wx:for` with type-specific templates

## Theme Resolution

`resolveTheme(theme)` maps a theme string to a color object:
- `light` / `default` → light palette
- `dark` → dark palette
- `blue` → blue-tinted palette
- Custom hex values pass through via `mapColor()`

## Usage Stats

`trackDiyEvent(pageKey, eventType, componentType)` records local usage events to `wx.setStorageSync('diy_stat_v1', ...)`. Events are capped at 200 entries. Use `getDiyStats()` to read accumulated data.

## Constraints

- Max nesting depth: 3 (enforced by `depth` parameter in `normalizeComponents`)
- WXML must not use array index bindings
- JS must avoid optional chaining (`?.`) and nullish coalescing (`??`) for compatibility
