// Polar → SupplyMap: marks a user Pro when their subscription is active, and free when it ends.
// Deploy in Supabase → Edge Functions (name: polar-webhook, "Verify JWT" OFF).
// Needs one secret in Edge Functions → Secrets: POLAR_WEBHOOK_SECRET (from Polar → Settings → Webhooks).
import { createClient } from "npm:@supabase/supabase-js@2";

const enc = new TextEncoder();

// returns "" when the request really comes from Polar, otherwise the reason it was refused
async function verified(req: Request, body: string): Promise<string> {
  const secret = (Deno.env.get("POLAR_WEBHOOK_SECRET") || "").trim();
  const id = req.headers.get("webhook-id"), ts = req.headers.get("webhook-timestamp"), sig = req.headers.get("webhook-signature");
  if (!secret) return "POLAR_WEBHOOK_SECRET is not set in Edge Functions > Secrets";
  if (!id || !ts || !sig) return "missing webhook headers";
  // a week: Polar's redeliveries keep the original time; each event id still only changes one row
  if (Math.abs(Date.now() / 1000 - Number(ts)) > 7 * 86400) return "too old";
  const raw = secret.startsWith("whsec_") ? Uint8Array.from(atob(secret.slice(6)), (c) => c.charCodeAt(0)) : enc.encode(secret);
  const key = await crypto.subtle.importKey("raw", raw, { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  const mac = new Uint8Array(await crypto.subtle.sign("HMAC", key, enc.encode(`${id}.${ts}.${body}`)));
  const expected = btoa(String.fromCharCode(...mac));
  const ok = sig.split(" ").some((part) => {
    const v = part.split(",")[1] || "";
    if (v.length !== expected.length) return false;
    let d = 0;
    for (let i = 0; i < v.length; i++) d |= v.charCodeAt(i) ^ expected.charCodeAt(i);
    return d === 0;
  });
  return ok ? "" : "bad signature: the secret in Supabase does not match the one in Polar";
}

Deno.serve(async (req) => {
  if (req.method !== "POST") return new Response("ok");
  const body = await req.text();
  const why = await verified(req, body);
  if (why) return new Response(why, { status: 401 });

  const event = JSON.parse(body);
  if (!String(event.type || "").startsWith("subscription.")) return new Response("ignored");
  const s = event.data || {};
  const email = String(s.customer?.email || s.user?.email || "").toLowerCase();
  if (!email) return new Response("no email", { status: 202 });

  const active = ["active", "trialing"].includes(s.status);
  const row = {
    plan: active ? "pro" : "free",
    pro_until: active ? s.current_period_end ?? null : null,
    polar_customer_id: s.customer?.id ?? s.customer_id ?? null,
    polar_subscription_id: s.id ?? null,
    updated_at: new Date().toISOString(),
  };

  const db = createClient(Deno.env.get("SUPABASE_URL")!, Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!);
  const { data, error } = await db.from("profiles").update(row).eq("email", email).select("id");
  if (error) return new Response(error.message, { status: 500 });
  if (!data?.length) {
    // paid before signing in: keep it until they sign in with this email
    const { error: e2 } = await db.from("pending_subscriptions").upsert({ email, ...row });
    if (e2) return new Response(e2.message, { status: 500 });
  }
  return new Response("ok");
});
