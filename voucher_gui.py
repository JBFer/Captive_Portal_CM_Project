#!/usr/bin/env python3
import base64
import html
import json
import os
import ssl
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

OPNSENSE_URL = os.environ.get("OPNSENSE_URL", "https://192.168.128.2:8443").rstrip("/")
PROVIDER = os.environ.get("OPNSENSE_PROVIDER", "Voucher_Captive_Portal")
API_KEY = os.environ["OPNSENSE_API_KEY"]
API_SECRET = os.environ["OPNSENSE_API_SECRET"]
BIND_HOST = os.environ.get("BIND_HOST", "0.0.0.0")
PORT = int(os.environ.get("PORT", "8080"))
VERIFY_TLS = os.environ.get("VERIFY_TLS", "0") == "1"

SSL_CTX = None if VERIFY_TLS else ssl._create_unverified_context()
AUTH_HEADER = "Basic " + base64.b64encode(f"{API_KEY}:{API_SECRET}".encode()).decode()
PROV_ENC = urllib.parse.quote(PROVIDER, safe="")


def api_call(method, path, payload=None):
    url = f"{OPNSENSE_URL}/api/captiveportal/voucher/{path}"
    headers = {"Authorization": AUTH_HEADER}
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    elif method == "POST":
        data = b"{}"
        headers["Content-Type"] = "application/json"

    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, context=SSL_CTX, timeout=10) as resp:
            raw = resp.read().decode("utf-8", errors="replace").strip()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"OPNsense HTTP {e.code} on {path}: {body}") from e
    except Exception as e:
        raise RuntimeError(f"OPNsense request failed on {path}: {e}") from e


def fmt_duration(seconds):
    try:
        s = int(float(seconds))
    except (TypeError, ValueError):
        return "-"
    if s <= 0:
        return "Unlimited"
    if s % 86400 == 0:
        return f"{s // 86400}d"
    if s % 3600 == 0:
        return f"{s // 3600}h"
    if s % 60 == 0:
        return f"{s // 60}m"
    return f"{s}s"


def fmt_ts(ts):
    try:
        val = float(ts)
    except (TypeError, ValueError):
        return "-"
    if val <= 0:
        return "-"
    return datetime.fromtimestamp(val, tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def render_page(created=None, message=None, error=None):
    parts = ["""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Voucher Manager</title>
<style>
  body { font-family: system-ui, sans-serif; max-width: 980px; margin: 24px auto; padding: 0 16px; color: #1f2937; background: #f9fafb; }
  h1, h2, h3 { margin-bottom: 8px; }
  .card { background: #fff; border: 1px solid #e5e7eb; border-radius: 8px; padding: 16px; margin-bottom: 20px; }
  .msg { background: #ecfdf5; border: 1px solid #6ee7b7; color: #065f46; padding: 10px 14px; border-radius: 6px; margin-bottom: 16px; }
  .err { background: #fef2f2; border: 1px solid #fca5a5; color: #991b1b; padding: 10px 14px; border-radius: 6px; margin-bottom: 16px; white-space: pre-wrap; }
  table { width: 100%; border-collapse: collapse; margin-top: 8px; font-size: 14px; }
  th, td { border-bottom: 1px solid #e5e7eb; text-align: left; padding: 8px 6px; }
  th { background: #f3f4f6; }
  form.inline { display: inline; margin: 0; }
  .row { display: flex; flex-wrap: wrap; gap: 12px; align-items: end; }
  label { display: flex; flex-direction: column; font-size: 13px; font-weight: 600; gap: 4px; }
  input, select { padding: 6px 8px; border: 1px solid #d1d5db; border-radius: 4px; font-size: 14px; }
  button { padding: 7px 12px; border: 1px solid #d1d5db; border-radius: 4px; background: #2563eb; color: #fff; cursor: pointer; font-size: 13px; }
  button.warn { background: #d97706; border-color: #b45309; }
  button.danger { background: #dc2626; border-color: #b91c1c; }
  button.ghost { background: #fff; color: #1f2937; }
  .group-hdr { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px; }
  code { background: #f3f4f6; padding: 2px 5px; border-radius: 4px; }
  .badge { font-size: 12px; padding: 2px 6px; border-radius: 4px; background: #e5e7eb; }
  .badge.unused { background: #dbeafe; color: #1e40af; }
  .badge.valid { background: #d1fae5; color: #065f46; }
  .badge.expired { background: #fee2e2; color: #991b1b; }
</style>
</head>
<body>
<h1>OPNsense Voucher Manager</h1>
<p>Provider: <code>""" + html.escape(PROVIDER) + """</code> · <a href="/">Refresh list</a></p>
"""]

    if message:
        parts.append(f'<div class="msg">{html.escape(message)}</div>')
    if error:
        parts.append(f'<div class="err">{html.escape(error)}</div>')

    if created:
        parts.append('<div class="card" style="border-color:#6ee7b7;background:#ecfdf5;">')
        parts.append("<h3>Newly Created Vouchers (copy passwords now — OPNsense will not display them again)</h3>")
        parts.append("<table><tr><th>Username</th><th>Password</th><th>Group</th><th>Validity</th></tr>")
        for v in created:
            parts.append(
                "<tr>"
                f"<td><code>{html.escape(str(v.get('username', '')))}</code></td>"
                f"<td><code>{html.escape(str(v.get('password', '')))}</code></td>"
                f"<td>{html.escape(str(v.get('vouchergroup', '')))}</td>"
                f"<td>{html.escape(fmt_duration(v.get('validity')))}</td>"
                "</tr>"
            )
        parts.append("</table></div>")

    parts.append("""<div class="card">
  <h2>Create Vouchers</h2>
  <form method="post" action="/create" class="row">
    <label>Count
      <input type="number" name="count" value="1" min="1" max="100" required style="width:80px;">
    </label>
    <label>Validity
      <select name="validity">
        <option value="3600">1 hour (3600s)</option>
        <option value="14400" selected>4 hours (14400s)</option>
        <option value="28800">8 hours (28800s)</option>
        <option value="86400">24 hours (86400s)</option>
        <option value="604800">7 days (604800s)</option>
      </select>
    </label>
    <label>Group / Label
      <input type="text" name="group" placeholder="e.g. demo_event" required>
    </label>
    <label>Unused Expiry (0 = never)
      <input type="number" name="expirytime" value="0" min="0" style="width:140px;">
    </label>
    <button type="submit">Generate</button>
  </form>
</div>
""")

    try:
        groups = api_call("GET", f"list_voucher_groups/{PROV_ENC}")
        if not isinstance(groups, list):
            groups = []
    except Exception as e:
        groups = []
        parts.append(f'<div class="err">{html.escape(str(e))}</div>')

    parts.append("<h2>Existing Voucher Groups</h2>")
    if not groups:
        parts.append('<div class="card">No voucher groups found.</div>')
    else:
        for grp in groups:
            grp_str = str(grp)
            grp_esc = html.escape(grp_str)
            try:
                grp_enc = urllib.parse.quote(grp_str, safe="")
                vouchers = api_call("GET", f"list_vouchers/{PROV_ENC}/{grp_enc}/")
                if not isinstance(vouchers, list):
                    vouchers = []
                grp_err = None
            except Exception as e:
                vouchers = []
                grp_err = str(e)

            parts.append('<div class="card">')
            parts.append('<div class="group-hdr">')
            parts.append(f'<h3>{grp_esc} <span class="badge">{len(vouchers)} vouchers</span></h3>')
            parts.append("<div>")
            parts.append(
                f'<form method="post" action="/drop_expired" class="inline">'
                f'<input type="hidden" name="group" value="{grp_esc}">'
                f'<button type="submit" class="warn">Delete Expired</button></form> '
            )
            parts.append(
                f'<form method="post" action="/drop_group" class="inline" '
                f'onsubmit="return confirm(\'Delete ALL vouchers in this group?\');">'
                f'<input type="hidden" name="group" value="{grp_esc}">'
                f'<button type="submit" class="danger">Delete Group</button></form>'
            )
            parts.append("</div></div>")

            if grp_err:
                parts.append(f'<div class="err">{html.escape(grp_err)}</div>')
            elif not vouchers:
                parts.append("<p><em>No vouchers in this group.</em></p>")
            else:
                parts.append(
                    "<table><tr><th>Username</th><th>State</th><th>Validity</th>"
                    "<th>First Login</th><th>Unused Expiry</th><th>Action</th></tr>"
                )
                for v in vouchers:
                    uname = str(v.get("username", ""))
                    uname_esc = html.escape(uname)
                    state = str(v.get("state", "unknown")).lower()
                    state_cls = state if state in ("unused", "valid", "expired") else ""
                    parts.append("<tr>")
                    parts.append(f"<td><code>{uname_esc}</code></td>")
                    parts.append(f'<td><span class="badge {state_cls}">{html.escape(state)}</span></td>')
                    parts.append(f"<td>{html.escape(fmt_duration(v.get('validity')))}</td>")
                    parts.append(f"<td>{html.escape(fmt_ts(v.get('starttime')))}</td>")
                    parts.append(f"<td>{html.escape(fmt_ts(v.get('expirytime')))}</td>")
                    if state != "expired":
                        parts.append(
                            f'<td><form method="post" action="/expire" class="inline">'
                            f'<input type="hidden" name="username" value="{uname_esc}">'
                            f'<button type="submit" class="ghost">Expire</button></form></td>'
                        )
                    else:
                        parts.append("<td>-</td>")
                    parts.append("</tr>")
                parts.append("</table>")
            parts.append("</div>")

    parts.append("</body></html>")
    return "".join(parts).encode("utf-8")


class Handler(BaseHTTPRequestHandler):
    def send_html(self, body, status=200):
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if urllib.parse.urlsplit(self.path).path not in ("/", "/index.html"):
            self.send_response(404)
            self.end_headers()
            return
        self.send_html(render_page())

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length).decode("utf-8", errors="replace")
        form = urllib.parse.parse_qs(raw, keep_blank_values=True)
        get_f = lambda k, d="": form.get(k, [d])[0].strip()

        try:
            if self.path == "/create":
                group = get_f("group")
                if not group:
                    raise RuntimeError("Group name is required.")
                payload = {
                    "count": str(int(get_f("count", "1"))),
                    "validity": str(int(get_f("validity", "14400"))),
                    "expirytime": str(int(get_f("expirytime", "0"))),
                    "vouchergroup": group,
                }
                res = api_call("POST", f"generate_vouchers/{PROV_ENC}/", payload)
                created = res if isinstance(res, list) else []
                self.send_html(render_page(created=created, message=f"Created {len(created)} voucher(s) in '{group}'."))
                return

            if self.path == "/expire":
                username = get_f("username")
                res = api_call("POST", f"expire_voucher/{PROV_ENC}/", {"username": username})
                self.send_html(render_page(message=f"Expired voucher '{username}' (response: {res})."))
                return

            if self.path == "/drop_expired":
                group = get_f("group")
                grp_enc = urllib.parse.quote(group, safe="")
                res = api_call("POST", f"drop_expired_vouchers/{PROV_ENC}/{grp_enc}/")
                self.send_html(render_page(message=f"Deleted expired vouchers in '{group}' (response: {res})."))
                return

            if self.path == "/drop_group":
                group = get_f("group")
                grp_enc = urllib.parse.quote(group, safe="")
                res = api_call("POST", f"drop_voucher_group/{PROV_ENC}/{grp_enc}/")
                self.send_html(render_page(message=f"Deleted voucher group '{group}' (response: {res})."))
                return

            self.send_response(404)
            self.end_headers()
        except Exception as e:
            self.send_html(render_page(error=str(e)), status=500)


if __name__ == "__main__":
    print(f"Serving Voucher Manager on http://{BIND_HOST}:{PORT} -> {OPNSENSE_URL} ({PROVIDER})")
    ThreadingHTTPServer((BIND_HOST, PORT), Handler).serve_forever()