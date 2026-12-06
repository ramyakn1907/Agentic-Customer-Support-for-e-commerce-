import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api } from "../api";
import { useApp } from "../store.jsx";
import { Summary } from "./Cart.jsx";

const PAY = [
  ["upi", "UPI", "Pay with any UPI app · refund in 2 days"],
  ["card", "Credit / Debit card", "Visa, Mastercard, RuPay · refund in 7 days"],
  ["netbanking", "Net banking", "All major banks · refund in 7 days"],
  ["wallet", "Cartly Wallet", "Instant refunds"],
  ["cod", "Cash on delivery", "Pay when it arrives"],
];
const EMPTY = { label: "Home", name: "", phone: "", line1: "", city: "", state: "", pincode: "" };

export default function Checkout() {
  const { user, setUser, cart, refreshCart, notify } = useApp();
  const nav = useNavigate();
  const [addrId, setAddrId] = useState(user.addresses[0]?.id || "");
  const [pay, setPay] = useState("upi");
  const [adding, setAdding] = useState(user.addresses.length === 0);
  const [f, setF] = useState({ ...EMPTY, name: user.name, phone: user.phone });
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const on = (k) => (e) => setF({ ...f, [k]: e.target.value });

  if (!cart.items.length) return <div className="empty"><h3>Your cart is empty</h3><Link to="/" className="btn btn-primary">Shop now</Link></div>;

  const saveAddr = async (e) => {
    e.preventDefault(); setErr("");
    try {
      const a = await api.post("/me/addresses", f);
      setUser({ ...user, addresses: [...user.addresses, a] });
      setAddrId(a.id); setAdding(false);
    } catch (e2) { setErr(e2.message); }
  };
  const place = async () => {
    setBusy(true); setErr("");
    try {
      const o = await api.post("/orders", { address_id: addrId, payment_method: pay });
      await refreshCart();
      notify(`Order ${o.id} placed!`);
      nav(`/orders/${o.id}`, { replace: true });
    } catch (e) { setErr(e.message); } finally { setBusy(false); }
  };

  return (
    <div className="two-col">
      <div className="stack">
        <h2>Checkout</h2>
        <section className="card pad">
          <h3>1 · Delivery address</h3>
          {user.addresses.map((a) => (
            <label key={a.id} className={`opt ${addrId === a.id ? "on" : ""}`}>
              <input type="radio" checked={addrId === a.id} onChange={() => setAddrId(a.id)} />
              <div><b>{a.label}</b> · {a.name} · {a.phone}<div className="muted">{a.line1}, {a.city}, {a.state} – {a.pincode}</div></div>
            </label>
          ))}
          {adding ? (
            <form className="form-grid" onSubmit={saveAddr}>
              <label>Name<input required value={f.name} onChange={on("name")} /></label>
              <label>Mobile<input required value={f.phone} onChange={on("phone")} maxLength={10} /></label>
              <label className="span2">Address<input required value={f.line1} onChange={on("line1")} placeholder="House no., street, area" /></label>
              <label>City<input required value={f.city} onChange={on("city")} placeholder="Bengaluru, Hyderabad, Mumbai, Delhi, Chennai…" /></label>
              <label>State<input required value={f.state} onChange={on("state")} /></label>
              <label>Pincode<input required value={f.pincode} onChange={on("pincode")} maxLength={6} /></label>
              <label>Label<select value={f.label} onChange={on("label")}><option>Home</option><option>Office</option><option>Other</option></select></label>
              <div className="span2 row gap"><button className="btn btn-primary">Save address</button>{user.addresses.length > 0 && <button type="button" className="btn btn-ghost" onClick={() => setAdding(false)}>Cancel</button>}</div>
            </form>
          ) : <button className="link-btn" onClick={() => setAdding(true)}>+ Add a new address</button>}
        </section>
        <section className="card pad">
          <h3>2 · Payment method</h3>
          {PAY.map(([k, t, d]) => (
            <label key={k} className={`opt ${pay === k ? "on" : ""}`}>
              <input type="radio" checked={pay === k} onChange={() => setPay(k)} />
              <div><b>{t}</b><div className="muted">{d}</div></div>
            </label>
          ))}
          <p className="muted small">This is a demo store: no real payment is taken.</p>
        </section>
        {err && <div className="alert err">{err}</div>}
      </div>
      <Summary cart={cart}>
        <button className="btn btn-primary btn-block" disabled={!addrId || busy} onClick={place}>{busy ? "Placing order…" : pay === "cod" ? "Place order" : `Pay & place order`}</button>
        {!addrId && <div className="hint">Select or add an address</div>}
      </Summary>
    </div>
  );
}
