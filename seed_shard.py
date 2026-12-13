import os, json, asyncio, httpx, pymupdf

async def main():
    items = json.load(open("shard_urls.json", encoding="utf-8"))
    sem = asyncio.Semaphore(32)
    limits = httpx.Limits(max_connections=48, max_keepalive_connections=24)
    ok = 0
    miss = []

    async with httpx.AsyncClient(timeout=25.0, follow_redirects=True, limits=limits, headers={"User-Agent": "Mozilla/5.0"}) as client:
        async def fetch_one(fn, urls):
            nonlocal ok
            if os.path.exists(fn) and os.path.getsize(fn) > 500:
                ok += 1
                return
            async with sem:
                for u in urls:
                    try:
                        r = await client.get(u)
                        if r.status_code == 200 and r.content.startswith(b"%PDF"):
                            with open(fn, "wb") as f:
                                f.write(r.content)
                            # Normalize upright (/Rotate 90/270 -> 0) to match exact slice coordinates!
                            doc = pymupdf.open(fn)
                            changed = False
                            for pg in doc:
                                if pg.rotation != 0:
                                    pg.remove_rotation()
                                    changed = True
                            if changed:
                                tmp = fn + ".norm"
                                doc.save(tmp, garbage=2, deflate=True)
                                doc.close()
                                os.replace(tmp, fn)
                            else:
                                doc.close()
                            ok += 1
                            return
                    except Exception:
                        pass
                miss.append(fn)

        await asyncio.gather(*(fetch_one(it["file"], it["urls"]) for it in items))

    print(f"Downloaded & normalized: {ok}/{len(items)} PDFs | Missed: {len(miss)}")
    if miss:
        with open("missed_files.json", "w", encoding="utf-8") as mf:
            json.dump(miss, mf, indent=2)

if __name__ == "__main__":
    asyncio.run(main())
