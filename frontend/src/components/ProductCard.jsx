import { Link, useNavigate } from "react-router-dom";
import { api, inr } from "../api";
import { useApp } from "../store.jsx";

const TONES = {
  Electronics: ["#e0e7ff", "#c7d2fe"],
  Fashion: ["#fce7f3", "#fbcfe8"],
  "Home & Kitchen": ["#dcfce7", "#bbf7d0"],
  Beauty: ["#ffedd5", "#fed7aa"],
  Books: ["#fef9c3", "#fde68a"],
  Sports: ["#cffafe", "#a5f3fc"],
};
export const tone = (c) => TONES[c] || ["#f1f5f9", "#e2e8f0"];

export function Thumb({ p, size = "md" }) {
  const [a, b] = tone(p.category);
  return <div className={`thumb thumb-${size}`} style={{ background: `linear-gradient(135deg, ${a}, ${b})` }}><span>{p.image}</span></div>;
}

export default function ProductCard({ p }) {
  const { user, setQty, notify } = useApp();
  const nav = useNavigate();
  const off = Math.round(((p.mrp - p.price) / p.mrp) * 100);
  const add = async (e) => {
    e.preventDefault();
    if (!user) return nav("/login");
    await setQty(p.id, 1);
    notify(`Added “${p.name}” to cart`);
  };
  return (
    <Link to={`/product/${p.id}`} className="card product">
      <Thumb p={p} />
      <div className="p-body">
        <div className="p-brand">{p.brand}</div>
        <div className="p-name">{p.name}</div>
        <div className="p-rating"><span className="rate">{p.rating} ★</span>{p.stock < 10 && p.stock > 0 && <span className="low">Only {p.stock} left</span>}</div>
        <div className="p-price"><b>{inr(p.price)}</b><s>{inr(p.mrp)}</s><span className="off">{off}% off</span></div>
        <button className="btn btn-primary btn-block" disabled={p.stock === 0} onClick={add}>{p.stock === 0 ? "Out of stock" : "Add to cart"}</button>
      </div>
    </Link>
  );
}
