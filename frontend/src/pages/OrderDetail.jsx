import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, inr } from "../api";
import { useApp } from "../store.jsx";
import { statusTone } from "./Orders.jsx";

const REASONS = {
  damaged: "Product arrived damaged", defective: "Product is defective / not working", wrong_item: "Received a different item",
  missing_parts: "Parts or accessories missing", not_as_described: "Product not as described", size_fit: "Size or fit issue", changed_mind: "No longer needed",
};

export default function OrderDetail() {
  const { id } = useParams();
  const { notify, openChat } = useApp();
  const [o, setO] = useState(null);
  const [err, setErr] = useState("");
  const [modal, setModal] = useState(null); // 'cancel' | 'return'
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => api.get(`/orders/${id}`).then(setO).catch((e) => setErr(e.message)), [id]);
  useEffect(() => { load(); }, [load]);

  if (err) return <div className="empty"><h3>{err}</h3><Link to="/orders" className="btn btn-primary">My orders</Link></div>;
  if (!o) return <div className="center-page"><div className="spinner" /></div>;

  const e = o.eligibility;
  const act = async () => {
    setBusy(true);
    try {
      if (modal === "cancel") { await api.post(`/orders/${id}/cancel`, { reason }); notify("Order cancelled"); }
      else { await api.post(`/orders/${id}/return`, { reason: reason || "changed_mind" }); notify("Return requested"); }
      setModal(null); setReason(""); await load();
    } catch (x) { notify(x.message, "err"); } finally { setBusy(false); }
  };
  const dev = async (path, msg) => { try { await api.post(path); notify(msg); await load(); } catch (x) { notify(x.message, "err"); } };
  const terminal = ["delivered", "cancelled", "returned"].includes(o.status);

  return (
    <div className="stack">
      <Link to="/orders" className="back">← My orders</Link>
      <div className="row between wrap gap">
        <div>
          <h2 className="m0">Order {o.id}</h2>
          <div className="muted">Placed on {o.placed_on} · {o.payment_method} ({o.payment_status.replace("_", " ")})</div>
        </div>
        <div className="row gap">
          <span className={`tag lg ${statusTone(o.status)}`}>{o.status_label}</span>
          {o.delayed && <span className="tag lg red">Delayed</span>}
          {o.on_hold && <span className="tag lg amber">On Hold</span>}
          {o.rescheduled && !o.on_hold && !terminal && <span className="tag lg blue">Rescheduled</span>}
        </div>
      </div>

      {o.delayed && (
        <div className="alert warn">
          <b>This order is running late.</b> It was expected by {o.expected_delivery}. We're sorry for the wait.
          <button className="link-btn" onClick={() => openChat(`My order ${o.id} is delayed`)}>Get help from support →</button>
        </div>
      )}
      {o.on_hold && (
        <div className="alert warn">
          <b>This order is currently on hold at the hub.</b>
          <button className="link-btn" onClick={() => openChat(`My order ${o.id} is on hold`)}>Get help from support →</button>
        </div>
      )}
      {o.rescheduled && !o.on_hold && !terminal && (
        <div className="alert ok">
          <b>Delivery rescheduled.</b> New expected delivery date: <b>{o.expected_delivery}</b>.
        </div>
      )}

      <div className="two-col">
        <div className="stack">
          <section className="card pad">
            <h3>Items</h3>
            {o.items.map((i) => (
              <div className="line" key={i.product_id}>
                <div className="emoji-box">{i.image}</div>
                <div className="grow"><b>{i.name}</b><div className="muted">Qty {i.qty} · {inr(i.price)}</div></div>
                <b>{inr(i.price * i.qty)}</b>
              </div>
            ))}
            <div className="s-row"><span>Delivery fee</span><span>{o.delivery_fee ? inr(o.delivery_fee) : "FREE"}</span></div>
            <div className="s-row total"><span>Total</span><span>{inr(o.total)}</span></div>
          </section>

          {(o.refund || o.return) && (
            <section className="card pad">
              <h3>Return & refund</h3>
              {o.return && <p><b>Return {o.return.return_id}</b> · {o.return.status} · {o.return.reason}<br /><span className="muted">Requested {o.return.requested_on}{o.return.pickup_by && o.status === "return_requested" ? ` · pickup by ${o.return.pickup_by}` : ""}</span></p>}
              {o.refund && (
                <p>
                  <b>Refund {o.refund.refund_id}</b> · {inr(o.refund.amount)} · <span className={`tag ${o.refund.status === "completed" ? "green" : "amber"}`}>{o.refund.status}</span><br />
                  <span className="muted">To {o.refund.credited_to} · initiated {o.refund.initiated_on} · expected by {o.refund.expected_by}</span>
                </p>
              )}
            </section>
          )}

          <section className="card pad">
            <h3>Tracking</h3>
            <ol className="timeline">
              {[...o.timeline].reverse().map((t, i) => (
                <li key={i} className={i === 0 ? "now" : ""}><b>{t.label}</b><span>{t.at}</span>{t.note && <em>{t.note}</em>}</li>
              ))}
            </ol>
          </section>
        </div>

        <aside className="stack">
          <section className="card pad">
            <h3>Delivery</h3>
            <p className="m0">{o.address.line1}<br />{o.address.city}, {o.address.state} – {o.address.pincode}</p>
            <p className="muted">Contact: {o.contact_phone}</p>
            {o.status !== "delivered" && o.expected_delivery && <p className="muted">Expected by <b>{o.expected_delivery}</b></p>}
          </section>

          <section className="card pad">
            <h3>Manage order</h3>
            <div className="stack-sm">
              <button className="btn btn-outline btn-block" disabled={!e.cancel} onClick={() => setModal("cancel")}>Cancel order</button>
              <button className="btn btn-outline btn-block" disabled={!e.return} onClick={() => setModal("return")}>Return items</button>
              <button className="btn btn-primary btn-block" onClick={() => openChat(`I need help with my order ${o.id}`)}>💬 Get help with this order</button>
            </div>
            {!e.cancel && !terminal && <p className="muted small">Cancellation is only possible before the order ships.</p>}
            {!e.return && e.return_blocked_reason && <p className="muted small">{e.return_blocked_reason}</p>}
          </section>

          <section className="card pad demo">
            <h4>🧪 Demo controls</h4>
            <p className="muted small">Simulates warehouse, courier and bank systems so you can test support scenarios.</p>
            <div className="stack-sm">
              <button className="btn btn-ghost btn-sm" disabled={["cancelled", "returned"].includes(o.status) || (o.status === "delivered")} onClick={() => dev(`/dev/orders/${o.id}/advance`, "Order moved to next stage")}>Advance order status →</button>
              <button className="btn btn-ghost btn-sm" disabled={terminal || ["return_requested", "return_picked"].includes(o.status)} onClick={() => dev(`/dev/orders/${o.id}/delay`, "Order marked as delayed")}>Simulate delivery delay ⏰</button>
              {o.status === "delivered" && <button className="btn btn-ghost btn-sm" disabled={!!o.return} onClick={() => notify("Use 'Return items' to start a return", "ok")}>(Delivered)</button>}
              {["return_requested", "return_picked"].includes(o.status) && <button className="btn btn-ghost btn-sm" onClick={() => dev(`/dev/orders/${o.id}/advance`, "Return moved to next stage")}>Advance return →</button>}
              {o.refund?.status === "initiated" && <button className="btn btn-ghost btn-sm" onClick={() => dev(`/dev/orders/${o.id}/complete-refund`, "Refund marked as credited")}>Mark refund credited</button>}
            </div>
          </section>
        </aside>
      </div>

      {modal && (
        <div className="overlay" onClick={() => setModal(null)}>
          <div className="modal card" onClick={(ev) => ev.stopPropagation()}>
            <h3>{modal === "cancel" ? "Cancel this order?" : "Return items"}</h3>
            {modal === "cancel" ? (
              <>
                <p className="muted">{o.payment_status === "paid" ? `Your ${inr(o.total)} will be refunded to the original payment method.` : "No payment has been collected, so nothing needs to be refunded."}</p>
                <label>Reason (optional)<input value={reason} onChange={(x) => setReason(x.target.value)} placeholder="e.g. ordered by mistake" /></label>
              </>
            ) : (
              <>
                <p className="muted">A pickup will be arranged within 2 days. Your refund starts after the item passes our quality check.</p>
                <label>Why are you returning it?<select value={reason} onChange={(x) => setReason(x.target.value)}><option value="">Select a reason</option>{Object.entries(REASONS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
              </>
            )}
            <div className="row gap end">
              <button className="btn btn-ghost" onClick={() => setModal(null)}>Keep it</button>
              <button className="btn btn-primary" disabled={busy || (modal === "return" && !reason)} onClick={act}>{busy ? "Please wait…" : modal === "cancel" ? "Yes, cancel" : "Request return"}</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
