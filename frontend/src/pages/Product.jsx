import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, inr } from "../api";
import { useApp } from "../store.jsx";
import { Thumb } from "../components/ProductCard.jsx";

export default function Product() {
  const { id } = useParams();
  const { user, setQty, notify } = useApp();
  const nav = useNavigate();
  const [p, setP] = useState(null);
  const [qty, setQ] = useState(1);
  const [err, setErr] = useState("");

  useEffect(() => { api.get(`/products/${id}`).then(setP).catch((e) => setErr(e.message)); }, [id]);
  if (err) return <div className="empty"><h3>{err}</h3><Link to="/" className="btn btn-primary">Back to shop</Link></div>;
  if (!p) return <div className="center-page"><div className="spinner" /></div>;

  const off = Math.round(((p.mrp - p.price) / p.mrp) * 100);
  const add = async (buy) => {
    if (!user) return nav("/login", { state: { from: `/product/${id}` } });
    await setQty(p.id, qty);
    notify("Added to cart");
    if (buy) nav("/cart");
  };

  return (
    <div className="pdp">
      <Link to="/" className="back">← Back</Link>
      <div className="pdp-grid">
        <Thumb p={p} size="xl" />
        <div>
          <div className="p-brand">{p.brand} · {p.category}</div>
          <h1>{p.name}</h1>
          <div className="p-rating"><span className="rate">{p.rating} ★</span></div>
          <div className="pdp-price"><b>{inr(p.price)}</b><s>{inr(p.mrp)}</s><span className="off">{off}% off</span></div>
          <p className="muted">{p.description}</p>
          <ul className="perks">
            <li>🚚 Free delivery on orders ₹499+ · arrives in about 5 days</li>
            <li>{p.returnable ? `↩️ ${p.return_window_days}-day easy returns` : "🚫 Non-returnable (hygiene / personal care)"}</li>
            <li>🛡️ Secure payments · UPI, cards, net banking, COD</li>
          </ul>
          {p.stock === 0 ? <div className="stock out">Out of stock</div> : (
            <>
              <div className={`stock ${p.stock < 10 ? "low" : ""}`}>{p.stock < 10 ? `Hurry, only ${p.stock} left` : "In stock"}</div>
              <div className="row gap">
                <div className="stepper">
                  <button onClick={() => setQ(Math.max(1, qty - 1))}>−</button><span>{qty}</span><button onClick={() => setQ(Math.min(10, p.stock, qty + 1))}>+</button>
                </div>
                <button className="btn btn-outline" onClick={() => add(false)}>Add to cart</button>
                <button className="btn btn-primary" onClick={() => add(true)}>Buy now</button>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
