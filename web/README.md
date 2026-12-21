# Sadhan website

The Next.js App Router builds the homepage and documentation as static pages. Fonts ship with the site. The frontend needs no provider credentials or Python agent process.

## Local development

Run these commands from `web/` with Node.js 22 or newer and npm.

```sh
npm ci
npm run dev
```

Open http://localhost:3000. The homepage lives in `app/page.tsx`, the doodles in `components/doodles.tsx` and the articles in `components/field-notes.tsx`.

Documentation routes are under `app/docs/`. When adding a topic, add its slug, title and search keywords to `app/docs/topics.ts`. The sidebar and previous/next links follow that order.

## Checks and deployment

```sh
npm run lint
npm run typecheck
npm run build
npx playwright install chromium
npm test
```

The browser tests serve the latest `out/` build locally with Python 3 on port 3173. Rebuild after changing pages. If Chromium is already installed, set `CHROMIUM_PATH` to its executable instead of downloading another copy.

Serve `out/` at the site root on a static host with directory index support. Use `404.html` for missing routes.

## Production URLs

Search metadata, social cards and crawler files use Vercel’s production domain at build time, including on previews. To override it or deploy elsewhere, set `SITE_URL` to the full public origin with HTTPS before building. Rebuild after a domain change. Without either setting, local builds use `http://localhost:3000`.
