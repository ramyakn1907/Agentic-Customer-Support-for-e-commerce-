import { Link } from "react-router-dom";
import { inr } from "../api";
import { useApp } from "../store.jsx";
import { Thumb } from "../components/ProductCard.jsx";

export default function Cart() {
  const { cart, setQty } = useApp();
  if (!cart.items.length)
    return <div className="empty"><div>🛒</div><h3>Your cart is empty</h3><p>Add something you like.</p><Link to="/" className="btn btn-primary">Start shopping</Link></div>;
  return (
    <div className="two-col">
      <div>
        <h2>Shopping cart <small>({cart.count} items)</small></h2>
        <div className="card list">
          {cart.items.map((i) => (
            <div className="line" key={i.id}>
              <Thumb p={i} size="sm" />
              <div className="grow">
                <Link to={`/product/${i.id}`} className="l-name">{i.name}</Link>
                <div className="muted">{i.brand} · {inr(i.price)} each</div>
                <button className="link-btn danger" onClick={() => setQty(i.id, 0)}>Remove</button>
              </div>
              <div className="stepper">
                <button onClick={() => setQty(i.id, i.qty - 1)}>−</button><span>{i.qty}</span><button onClick={() => setQty(i.id, i.qty + 1)}>+</button>
              </div>
              <b className="l-total">{inr(i.line_total)}</b>
            </div>
          ))}
        </div>
      </div>
      <Summary cart={cart}><Link to="/checkout" className="btn btn-primary btn-block">Proceed to checkout</Link></Summary>
    </div>
  );
}

export function Summary({ cart, children }) {
  return (
    <aside className="card summary">
      <h3>Price details</h3>
      <div className="s-row"><span>Subtotal</span><span>{inr(cart.subtotal)}</span></div>
      <div className="s-row"><span>Delivery</span><span>{cart.delivery_fee ? inr(cart.delivery_fee) : <em className="free">FREE</em>}</span></div>
      <div className="s-row total"><span>Total</span><span>{inr(cart.total)}</span></div>
      {cart.delivery_fee > 0 && <div className="hint">Add {inr(499 - cart.subtotal)} more for free delivery</div>}
      {children}
    </aside>
  );
}
