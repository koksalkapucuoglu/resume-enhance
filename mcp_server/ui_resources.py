"""
MCP Apps view (extension io.modelcontextprotocol/ui, spec 2026-01-26).

`preview_resume` and `share_resume` point at ``ui://resustack/preview``. Hosts
that support MCP Apps (Claude, Claude Desktop, VS Code Copilot, Goose...) load
this HTML into a sandboxed iframe and post the tool result to it; hosts that
do not (Claude Code, opencode) ignore it and show the text result, which
always carries the links.

The view does the JSON-RPC handshake over postMessage by hand (no SDK, no
external script), then:
  * fetches the bare design HTML of the preview link and draws it inside a
    shadow root, scaled to the panel (needs ``connectDomains`` to allow our
    origin; if the host refuses, the card still works without it);
  * offers "Open preview" and "Download PDF", sent as ``ui/open-link`` because
    plain links and downloads do nothing inside the sandbox.
"""

URI = "ui://resustack/preview"
MIME_TYPE = "text/html;profile=mcp-app"

_HTML = r"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<style>
  :root { color-scheme: light dark; }
  body { margin: 0; font: 14px/1.4 system-ui, -apple-system, Segoe UI, sans-serif; }
  .card { border: 1px solid rgba(127,127,127,.3); border-radius: 12px; overflow: hidden; }
  .bar { display: flex; gap: 8px; align-items: center; justify-content: space-between; padding: 10px 12px; }
  .bar b { font-size: 14px; } .muted { opacity: .7; font-size: 12px; }
  button { font: inherit; border-radius: 8px; padding: 6px 12px; cursor: pointer;
           border: 1px solid rgba(127,127,127,.4); background: transparent; color: inherit; }
  button.primary { background: #2563eb; border-color: #2563eb; color: #fff; }
  #paper { background: #e2e8f0; padding: 12px; max-height: 640px; overflow: auto; display: none; }
  #page { background: #fff; color: #000; transform-origin: top left; width: 794px; }
</style></head>
<body>
<div class="card">
  <div class="bar">
    <div><b id="title">ResuStack preview</b><div class="muted" id="sub">Waiting for the resume…</div></div>
    <div><button id="open" class="primary" disabled>Open preview</button> <button id="pdf" disabled>Download PDF</button></div>
  </div>
  <div id="paper"><div id="holder"><div id="page"></div></div></div>
</div>
<script>
(function () {
  var nextId = 1, pending = {}, links = null;
  function send(msg) { window.parent.postMessage(msg, "*"); }
  function request(method, params) {
    var id = nextId++;
    send({ jsonrpc: "2.0", id: id, method: method, params: params || {} });
    return new Promise(function (resolve) { pending[id] = resolve; });
  }
  function notify(method, params) { send({ jsonrpc: "2.0", method: method, params: params || {} }); }
  function openLink(url) { if (url) request("ui/open-link", { url: url }); }

  function fit() {
    var paper = document.getElementById("paper"), page = document.getElementById("page");
    var holder = document.getElementById("holder");
    var scale = Math.min(1, (paper.clientWidth - 24) / 794);
    page.style.transform = "scale(" + scale + ")";
    holder.style.height = (page.scrollHeight * scale) + "px";
    notify("ui/notifications/size-changed", { height: document.body.scrollHeight });
  }

  function drawInline(url) {
    fetch(url, { credentials: "omit" }).then(function (r) {
      if (!r.ok) throw new Error(r.status);
      return r.text();
    }).then(function (html) {
      var doc = new DOMParser().parseFromString(html, "text/html");
      doc.querySelectorAll("script").forEach(function (s) { s.remove(); });
      var page = document.getElementById("page");
      var root = page.attachShadow ? page.attachShadow({ mode: "open" }) : page;
      var styles = Array.prototype.map.call(doc.querySelectorAll("style"), function (s) { return s.outerHTML; }).join("");
      root.innerHTML = styles + doc.body.innerHTML;
      document.getElementById("paper").style.display = "block";
      setTimeout(fit, 50);
    }).catch(function () { /* host blocked the fetch: the buttons still work */ });
  }

  function show(result) {
    var data = (result && result.structuredContent) || {};
    if (!data.preview_url) {
      document.getElementById("sub").textContent = "No preview in this result.";
      return;
    }
    links = data;
    var when = data.expires_at ? new Date(data.expires_at) : null;
    document.getElementById("title").textContent = data.kind === "share" ? "Share link ready" : "Resume preview";
    document.getElementById("sub").textContent = (data.template || "") + (when ? " · expires " + when.toLocaleString() : "");
    document.getElementById("open").disabled = false;
    document.getElementById("pdf").disabled = false;
    if (data.embed_url) drawInline(data.embed_url);
    notify("ui/notifications/size-changed", { height: document.body.scrollHeight });
  }

  document.getElementById("open").onclick = function () { openLink(links && links.preview_url); };
  document.getElementById("pdf").onclick = function () { openLink(links && links.pdf_url); };
  window.addEventListener("resize", fit);

  window.addEventListener("message", function (event) {
    var msg = event.data;
    if (!msg || msg.jsonrpc !== "2.0") return;
    if (msg.id !== undefined && pending[msg.id]) {
      pending[msg.id](msg.result || msg.error);
      delete pending[msg.id];
      return;
    }
    if (msg.method === "ui/notifications/tool-result") show(msg.params);
  });

  request("ui/initialize", {
    appInfo: { name: "resustack-preview", version: "1.0.0" },
    appCapabilities: { availableDisplayModes: ["inline"] },
    protocolVersion: "2026-01-26"
  }).then(function () { notify("ui/notifications/initialized", {}); });
})();
</script>
</body></html>
"""


def descriptor():
    """The entry in `resources/list`."""
    return {
        "uri": URI,
        "name": "resume-preview",
        "title": "Resume preview",
        "description": "Inline card for preview_resume and share_resume results.",
        "mimeType": MIME_TYPE,
    }


def read(origin):
    """The `resources/read` result. `origin` is this site, e.g. https://resustackapp.com."""
    return {
        "contents": [
            {
                "uri": URI,
                "mimeType": MIME_TYPE,
                "text": _HTML,
                "_meta": {
                    "ui": {
                        "csp": {
                            "connectDomains": [origin],
                            "resourceDomains": [origin],
                        },
                        "prefersBorder": False,
                    }
                },
            }
        ]
    }
