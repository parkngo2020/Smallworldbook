// Cloudflare Worker: gives a PDF only to someone whose Stripe payment is confirmed.
//  GET /order?session_id=cs_live_...                   -> {"files":["nino-fr", ...]}   (what this payment unlocks)
//  GET /download?session_id=cs_live_...&file=nino-fr   -> the PDF
// Secrets / settings: see wrangler.toml and README.md. The Stripe key never leaves the Worker.

const JSON_HEADERS = { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" };

export default {
  async fetch(req, env) {
    const cors = { "Access-Control-Allow-Origin": env.ALLOWED_ORIGIN, "Vary": "Origin" };
    if (req.method === "OPTIONS") {
      return new Response(null, { headers: { ...cors, "Access-Control-Allow-Methods": "GET", "Access-Control-Max-Age": "86400" } });
    }
    if (req.method !== "GET") return reply({ error: "method_not_allowed" }, 405, cors);

    const url = new URL(req.url);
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

// Asks Stripe about the Checkout Session and works out which files the payment unlocks.
async function entitlement(sid, env) {
  const r = await fetch("https://api.stripe.com/v1/checkout/sessions/" + sid, {
    headers: { Authorization: "Bearer " + env.STRIPE_KEY },
  });
  if (r.status === 404) return { ok: false, reason: "session_not_found", status: 404 };
  if (!r.ok) return { ok: false, reason: "stripe_error", status: 502 };
  const s = await r.json();

  if (s.payment_status !== "paid") return { ok: false, reason: "not_paid", status: 402 };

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
