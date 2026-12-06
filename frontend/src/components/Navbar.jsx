import { Link, NavLink, useNavigate, useSearchParams } from "react-router-dom";
import { useState } from "react";
import { useApp } from "../store.jsx";

export default function Navbar() {
  const { user, cart, logout, openChat } = useApp();
  const nav = useNavigate();
  const [params] = useSearchParams();
  const [q, setQ] = useState(params.get("q") || "");
  const [menu, setMenu] = useState(false);

  const submit = (e) => {
    e.preventDefault();
    nav(q.trim() ? `/?q=${encodeURIComponent(q.trim())}` : "/");
  };

  return (
    <header className="nav">
      <div className="container nav-inner">
        <Link to="/" className="logo"><span className="logo-mark">C</span>artly</Link>
        <form className="search" onSubmit={submit}>
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5" /></svg>
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search for headphones, shoes, books…" />
        </form>
        <nav className="nav-links">
          {user ? (
            <>
              <NavLink to="/orders">Orders</NavLink>
              <NavLink to="/tickets">Tickets</NavLink>
              <button className="link-btn" onClick={() => openChat()}>Help</button>
              <Link to="/cart" className="cart-btn" aria-label="Cart">
                <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><circle cx="9" cy="20" r="1.5" /><circle cx="18" cy="20" r="1.5" /><path d="M2 3h3l2.7 11.4a2 2 0 0 0 2 1.6h7.7a2 2 0 0 0 2-1.5L21 7H6" /></svg>
                {cart.count > 0 && <span className="badge">{cart.count}</span>}
              </Link>
              <div className="user-menu" onMouseLeave={() => setMenu(false)}>
                <button className="avatar" onClick={() => setMenu(!menu)}>{user.name[0].toUpperCase()}</button>
                {menu && (
                  <div className="dropdown">
                    <div className="dd-head"><b>{user.name}</b><span>{user.email}</span></div>
                    <Link to="/profile" onClick={() => setMenu(false)}>My profile</Link>
                    <Link to="/orders" onClick={() => setMenu(false)}>My orders</Link>
                    <button onClick={() => { logout(); nav("/"); }}>Log out</button>
                  </div>
                )}
              </div>
            </>
          ) : (
            <>
              <NavLink to="/login">Log in</NavLink>
              <Link to="/register" className="btn btn-primary btn-sm">Sign up</Link>
            </>
          )}
        </nav>
      </div>
    </header>
  );
}
