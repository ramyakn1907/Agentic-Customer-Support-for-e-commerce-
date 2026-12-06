import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "../api";
import ProductCard from "../components/ProductCard.jsx";

const ICONS = { Electronics: "🎧", Fashion: "👕", "Home & Kitchen": "🏠", Beauty: "💄", Books: "📚", Sports: "🏏" };

export default function Home() {
  const [params, setParams] = useSearchParams();
  const q = params.get("q") || "";
  const category = params.get("category") || "";
  const sort = params.get("sort") || "relevance";
  const [items, setItems] = useState(null);
  const [cats, setCats] = useState([]);

  useEffect(() => { api.get("/categories").then(setCats).catch(() => {}); }, []);
  useEffect(() => {
    setItems(null);
    const qs = new URLSearchParams({ q, category, sort }).toString();
    api.get(`/products?${qs}`).then(setItems).catch(() => setItems([]));
  }, [q, category, sort]);

  const set = (k, v) => { const p = new URLSearchParams(params); v ? p.set(k, v) : p.delete(k); setParams(p); };
  const browsing = q || category;

  return (
    <>
      {!browsing && (
        <section className="hero">
          <div>
            <span className="pill">Free delivery on orders ₹499+</span>
            <h1>Everything you need,<br />delivered in 5 days.</h1>
            <p>Easy returns, quick refunds and a support team that actually answers.</p>
          </div>
          <div className="hero-art"><span>🎧</span><span>👟</span><span>⌚</span><span>📚</span></div>
        </section>
      )}

      <div className="cat-row">
        <button className={`cat ${!category ? "on" : ""}`} onClick={() => set("category", "")}>All</button>
        {cats.map((c) => (
          <button key={c} className={`cat ${category === c ? "on" : ""}`} onClick={() => set("category", c)}><span>{ICONS[c] || "🛍️"}</span>{c}</button>
        ))}
      </div>

      <div className="bar">
        <h2>{q ? <>Results for “{q}”</> : category || "Popular products"}{items && <small> · {items.length} items</small>}</h2>
        <select value={sort} onChange={(e) => set("sort", e.target.value)}>
          <option value="relevance">Sort: Featured</option>
          <option value="price_asc">Price: low to high</option>
          <option value="price_desc">Price: high to low</option>
          <option value="rating">Top rated</option>
        </select>
      </div>

      {items === null ? (
        <div className="grid">{Array.from({ length: 8 }).map((_, i) => <div key={i} className="card skeleton" />)}</div>
      ) : items.length === 0 ? (
        <div className="empty"><div>🔍</div><h3>No products found</h3><p>Try a different search or browse a category.</p></div>
      ) : (
        <div className="grid">{items.map((p) => <ProductCard key={p.id} p={p} />)}</div>
      )}
    </>
  );
}
