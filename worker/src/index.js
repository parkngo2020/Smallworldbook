// Cloudflare Worker: gives a PDF only to someone whose Stripe payment is confirmed.
//  POST /webhook                                       <- called by Stripe when a payment succeeds (signature checked)
//  GET  /order?session_id=cs_live_...                  -> {"files":["nino-fr", ...]}   (what this payment unlocks)
//  GET  /download?session_id=cs_live_...&file=nino-fr  -> the PDF
// Paid sessions are recorded in the R2 bucket under orders/<session_id>.json by the webhook.
// No Stripe API key is needed: only the webhook signing secret (WEBHOOK_SECRET).

const JSON_HEADERS = { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" };
const EVENTS = ["checkout.session.completed", "checkout.session.async_payment_succeeded"];

export default {
  async fetch(req, env) {
    const cors = { "Access-Control-Allow-Origin": env.ALLOWED_ORIGIN, "Vary": "Origin" };
    const url = new URL(req.url);

    if (url.pathname === "/webhook") {
      if (req.method !== "POST") return reply({ error: "method_not_allowed" }, 405, {});
      return webhook(req, env);
    }

    if (req.method === "OPTIONS") {
      return new Response(null, { headers: { ...cors, "Access-Control-Allow-Methods": "GET", "Access-Control-Max-Age": "86400" } });
    }
    if (req.method !== "GET") return reply({ error: "method_not_allowed" }, 405, cors);
    if (url.pathname !== "/order" && url.pathname !== "/download") return reply({ error: "not_found" }, 404, cors);

    const sid = url.searchParams.get("session_id") || "";
    if (!/^cs_(live|test)_[A-Za-z0-9]{10,250}$/.test(sid)) return reply({ error: "bad_session" }, 400, cors);

    const ent = await entitlement(sid, env);
    if (!ent.ok) return reply({ error: ent.reason }, ent.status || 403, cors);

    if (url.pathname === "/order") return reply({ files: ent.files }, 200, cors);

    const file = url.searchParams.get("file") || "";
    if (!ent.files.includes(file)) return reply({ error: "forbidden" }, 403, cors);
    const obj = await env.BOOKS.get("pdf/" + file + ".pdf");
    if (!obj) return reply({ error: "file_missing" }, 404, cors);
    return new Response(obj.body, {
      headers: {
        ...cors,
        "Content-Type": "application/pdf",
        "Content-Disposition": 'attachment; filename="' + file + '.pdf"',
        "Cache-Control": "private, no-store",
      },
    });
  },
};

function reply(body, status, cors) {
  return new Response(JSON.stringify(body), { status, headers: { ...JSON_HEADERS, ...cors } });
}

// ---- Stripe webhook -------------------------------------------------------

async function webhook(req, env) {
  const raw = await req.text();
  const ok = await verifySignature(raw, req.headers.get("Stripe-Signature") || "", env.WEBHOOK_SECRET || "");
  if (!ok) return reply({ error: "bad_signature" }, 400, {});
  let ev;
  try { ev = JSON.parse(raw); } catch (e) { return reply({ error: "bad_json" }, 400, {}); }
  if (!EVENTS.includes(ev.type)) return reply({ ignored: ev.type }, 200, {});
  const s = (ev.data || {}).object || {};
  if (s.payment_status !== "paid" || !/^cs_(live|test)_[A-Za-z0-9]{10,250}$/.test(s.id || "")) return reply({ ignored: "not_paid" }, 200, {});
  await env.BOOKS.put("orders/" + s.id + ".json", JSON.stringify({
    payment_link: s.payment_link || null,
    client_reference_id: s.client_reference_id || null,
    paid: true,
    at: Date.now(),
  }), { httpMetadata: { contentType: "application/json" } });
  return reply({ stored: true }, 200, {});
}

async function verifySignature(body, header, secret) {
  if (!secret) return false;
  const parts = {};
  header.split(",").forEach((p) => { const i = p.indexOf("="); if (i > 0) (parts[p.slice(0, i).trim()] = parts[p.slice(0, i).trim()] || []).push(p.slice(i + 1).trim()); });
  const t = (parts.t || [])[0], sigs = parts.v1 || [];
  if (!t || !sigs.length) return false;
  if (Math.abs(Date.now() / 1000 - Number(t)) > 300) return false;
  const key = await crypto.subtle.importKey("raw", new TextEncoder().encode(secret), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const mac = new Uint8Array(await crypto.subtle.sign("HMAC", key, new TextEncoder().encode(t + "." + body)));
  const hex = Array.from(mac).map((b) => b.toString(16).padStart(2, "0")).join("");
  return sigs.some((s) => safeEqual(s, hex));
}

function safeEqual(a, b) {
  if (a.length !== b.length) return false;
  let r = 0;
  for (let i = 0; i < a.length; i++) r |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return r === 0;
}

// ---- Which files does a paid session unlock? ---------------------------------

async function entitlement(sid, env) {
  const o = await env.BOOKS.get("orders/" + sid + ".json");
  if (!o) return { ok: false, reason: "not_paid", status: 402 };   // not paid, or the webhook has not arrived yet
  const s = await o.json();
  if (!s.paid) return { ok: false, reason: "not_paid", status: 402 };

  const kind = s.payment_link === env.PLINK_PACK ? "pack" : s.payment_link === env.PLINK_BOOK ? "book" : null;
  if (!kind) return { ok: false, reason: "unknown_product" };

  // client_reference_id is "<bookId>-<lang>", added by the shop to the payment link
  const m = /^([A-Za-z0-9_-]+)-(fr|en|it)$/.exec(s.client_reference_id || "");
  if (!m) return { ok: false, reason: "bad_reference" };
  const lang = m[2];

  if (kind === "pack") {
    const ids = (env.PACK_IDS || "").split(",").map((x) => x.trim()).filter(Boolean);
    return { ok: true, files: ids.map((id) => id + "-" + lang) };
  }
  return { ok: true, files: [m[1] + "-" + lang] };
}
