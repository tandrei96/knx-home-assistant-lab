"""Upload a .knxproj to Home Assistant's KNX panel (file_upload + knx/project_file_process).
Usage: HA_TOKEN=... python ha_knx_upload.py <host> <file.knxproj> [--check-only]
"""
import asyncio, json, os, sys, uuid, urllib.request
import websockets

host, path = sys.argv[1], sys.argv[2]
check_only = "--check-only" in sys.argv
token = os.environ["HA_TOKEN"]


def upload_file():
    boundary = uuid.uuid4().hex
    data = open(path, "rb").read()
    name = os.path.basename(path)
    body = (
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{name}\"\r\n"
        f"Content-Type: application/octet-stream\r\n\r\n"
    ).encode() + data + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(
        f"http://{host}/api/file_upload", data=body, method="POST",
        headers={"Authorization": f"Bearer {token}",
                 "Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)["file_id"]


async def main():
    async with websockets.connect(f"ws://{host}/api/websocket", max_size=None) as ws:
        await ws.recv()
        await ws.send(json.dumps({"type": "auth", "access_token": token}))
        auth = json.loads(await ws.recv())
        if auth["type"] != "auth_ok":
            sys.exit(f"auth failed: {auth}")
        n = 0

        async def call(msg):
            nonlocal n
            n += 1
            msg["id"] = n
            await ws.send(json.dumps(msg))
            while True:
                r = json.loads(await ws.recv())
                if r.get("id") == n and r.get("type") == "result":
                    return r

        info = await call({"type": "knx/info"})
        print("before:", json.dumps(info.get("result", info).get("project"), ensure_ascii=False))
        if check_only:
            return
        file_id = upload_file()
        print("uploaded, file_id", file_id)
        res = await call({"type": "knx/project_file_process", "file_id": file_id, "password": ""})
        print("process:", "success" if res["success"] else res.get("error"))
        info = await call({"type": "knx/info"})
        print("after:", json.dumps(info.get("result", info).get("project"), ensure_ascii=False))

asyncio.run(main())
