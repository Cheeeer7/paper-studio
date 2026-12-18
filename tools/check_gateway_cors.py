"""Reproduce the fixed shelf's preflight without a key, a prompt, or an inference call."""
from datetime import datetime, timezone
import http.client
import sys

ORIGIN = "http://127.0.0.1:8765"
HOST, PATH = "api.openai.com", "/v1/responses"


def main():
    print(f"UTC {datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S}\nOPTIONS https://{HOST}{PATH}\nOrigin: {ORIGIN}")
    conn = http.client.HTTPSConnection(HOST, timeout=15)
    try:
        conn.request("OPTIONS", PATH, headers={
            "Origin": ORIGIN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type",
        })
        res = conn.getresponse()
        names = ("Access-Control-Allow-Origin", "Access-Control-Allow-Methods",
                 "Access-Control-Allow-Headers", "X-Request-Id")
        for line in [f"HTTP {res.status} {res.reason}", *[f"{n}: {res.getheader(n) or '（无）'}" for n in names]]:
            print(line)
        allowed = {x.strip().lower() for x in (res.getheader(names[2]) or "").split(",")}
        ok = (200 <= res.status < 300 and res.getheader(names[0]) in {ORIGIN, "*"}
              and "authorization" in allowed and ("content-type" in allowed or "*" in allowed))
        if not ok:
            print("预检未获许可。请供应商核查此来源对该接口的OPTIONS，允许含Authorization、Content-Type的POST。不要发送Key。")
            return 1
        print("预检具备所需许可。还需在书架发送真实问题并收到流式回答，才能确认直连可用。")
        return 0
    except (OSError, http.client.HTTPException) as exc:
        print(f"未取得网关HTTP响应：{type(exc).__name__}。无法据此判断Key或跨域许可。")
        return 2
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
