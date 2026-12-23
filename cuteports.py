import asyncio
import json
import sys

import pydle
from aiohttp import web

endpoint = sys.argv[1]
network = sys.argv[2]
channel = sys.argv[3]

loop = asyncio.new_event_loop()
asyncio.set_event_loop(loop)


class CommitBot(pydle.MinimalClient):
    async def send_commit(self, cmt):
        await self.message(channel, cmt)

    async def on_connect(self):
        await super().on_connect()
        await self.join(channel)


# init the client and spawn
bot = CommitBot("cuteports", realname="nyabot")


async def web_cb(req):
    try:
        evtype = req.headers["X-Github-Event"]
        _ = req.headers["Content-Type"]
    except KeyError:
        return web.Response(status=400, text="Missing header")

    try:
        data = await req.json()
    except json.JSONDecodeError:
        return web.Response(status=400, text="Request body must be JSON")

    if evtype != "push":
        return web.Response(status=204)

    msgl = []

    # only commits on the master branch
    if data.get("ref") != "refs/heads/master":
        return web.Response(status=204)
    # we only want our repo...
    if data.get("repository", {}).get("full_name") != "chimera-linux/cports":
        return web.Response(status=204)
    # get the commits
    cmts = data.get("commits", [])
    # ???
    if len(cmts) == 0:
        return web.Response(status=204)
    # initial line
    msgl.append(
        f"\x037{data.get('pusher', {}).get('name', '')}\x03 pushed \x0303{len(cmts)}\x03 commit{'s' if len(cmts) > 1 else ''} to \x033master\x03 {data.get('compare', '')}"
    )
    # then for each commit...
    for cmt in cmts[0:4] if len(cmts) <= 4 else cmts[0:3]:
        author = cmt.get("author")
        if not author:
            continue
        aname = author.get("username", author.get("name", ""))
        msg = cmt.get("message", "")
        if len(msg) > 256:
            msg = msg[0:256] + "..."
        # take the first line and format it
        msgs = msg.split("\n")
        msgl.append(f"\x037{aname}\x03 \x0303{cmt.get('id', '')[0:7]}\x03 - {msgs[0]}")
        # remove the first line + newlines
        msgs = msgs[1:]
        while len(msgs) > 0 and len(msgs[0]) == 0:
            msgs = msgs[1:]
        # format the rest of it
        msgl += msgs
    if len(cmts) > 4:
        msgl.append(f"... and {len(cmts) - 3} more commits.")

    if len(msgl) == 0:
        return web.Response(status=204)

    # now handle the commit...
    await bot.send_commit("\n".join([f"[\x032cports\x03] {v}" for v in msgl]))

    return web.Response(status=204)


webapp = web.Application(loop=loop)
webapp.add_routes([web.post(f"/{endpoint}", web_cb)])

# irc client on our loop
asyncio.ensure_future(bot.connect(network, tls=False, tls_verify=False), loop=loop)

# and run the web app which will take the submissions
web.run_app(webapp, loop=loop)
