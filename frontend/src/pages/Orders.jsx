import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, inr } from "../api";

export const statusTone = (s) =>
  ({ delivered: "green", cancelled: "red", returned: "gray", return_requested: "amber", return_picked: "amber", out_for_delivery: "blue" }[s] || "indigo");

export default function Orders() {
  const [orders, setOrders] = useState(null);
  useEffect(() => { api.get("/orders").then(setOrders); }, []);
  if (!orders) return <div className="center-page"><div className="spinner" /></div>;
  if (!orders.length) return <div className="empty"><div>📦</div><h3>No orders yet</h3><Link to="/" className="btn btn-primary">Start shopping</Link></div>;
  return (
    <>
      <h2>My orders</h2>
      <div className="stack">
        {orders.map((o) => (
          <Link to={`/orders/${o.id}`} key={o.id} className="card order">
            <div className="o-emojis">{o.items.slice(0, 3).map((i, k) => <span key={k}>{i.image}</span>)}</div>
            <div className="grow">
              <div className="o-items">{o.items.map((i) => `${i.name}${i.qty > 1 ? ` ×${i.qty}` : ""}`).join(", ")}</div>
              <div className="muted">Order {o.id} · placed {o.placed_on} · {inr(o.total)} · {o.payment_method}</div>
              <div className="muted">{o.status === "delivered" ? `Delivered on ${o.delivered_on}` : o.expected_delivery ? `Expected by ${o.expected_delivery}` : ""}</div>
            </div>
            <div className="o-right">
              <span className={`tag ${statusTone(o.status)}`}>{o.status_label}</span>
              {o.delayed && <span className="tag red">Delayed</span>}
              {o.on_hold && <span className="tag amber">On Hold</span>}
              {o.rescheduled && !o.on_hold && !["delivered", "cancelled"].includes(o.status) && <span className="tag blue">Rescheduled</span>}
            </div>
          </Link>
        ))}
      </div>
    </>
  );
}
