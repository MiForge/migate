import json
import hmac
import hashlib
from base64 import b64encode, b64decode
import pyaes
import requests


def _aes(data, key, iv, encrypt):
    mode = pyaes.AESModeOfOperationCBC(key, iv=iv)
    f = mode.encrypt if encrypt else mode.decrypt
    return b"".join(f(data[i:i + 16]) for i in range(0, len(data), 16))


def _encrypt(data, key, iv):
    n = 16 - len(data) % 16
    return b64encode(_aes(data + bytes([n]) * n, key, iv, True)).decode()


def _decrypt(text, key, iv):
    plain = _aes(b64decode(text), key, iv, False)
    return plain[:-plain[-1]]


def send(path, params, domain, ssecurity, serviceToken, key, user_agent, iv, encrypt=True):
    skey = b64decode(ssecurity)
    params = dict(params)
    if "data" in params:
        params["data"] = b64encode(json.dumps(params["data"]).encode()).decode()
    order = sorted(params)

    sign_str = f"POST\n{path}\n" + "&".join(f"{k}={params[k]}" for k in order)
    sign = hmac.new(key, sign_str.encode(), hashlib.sha1).hexdigest()

    if encrypt:
        sign = _encrypt(sign.encode(), skey, iv)
        enc = {k: _encrypt(params[k].encode(), skey, iv) for k in order}
        sha_input = f"POST&{path}&" + "&".join([f"{k}={enc[k]}" for k in order] + [f"sign={sign}", ssecurity])
        enc["sign"] = sign
        enc["signature"] = b64encode(hashlib.sha1(sha_input.encode()).digest()).decode()
    else:
        enc = {k: params[k] for k in order}
        enc["sign"] = sign

    kw = {"params": enc} if encrypt else {"data": enc}
    try:
        r = requests.post(domain + path, cookies=serviceToken, headers={"User-Agent": user_agent}, timeout=30, **kw)
        r.raise_for_status()
    except requests.RequestException:
        return {"error": "network request failed"}

    try:
        if encrypt:
            res = b64decode(_decrypt(r.text, skey, iv)).decode("utf-8")
            try:
                res = json.loads(res)
            except ValueError:
                pass
        else:
            try:
                res = r.json()
            except ValueError:
                res = r.text
    except Exception:
        return {"error": "invalid response"}

    return res if isinstance(res, dict) and "code" in res else {"error": res}
