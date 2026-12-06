import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { useEffect } from "react";
import { useApp } from "./store.jsx";
import Navbar from "./components/Navbar.jsx";
import SupportChat from "./components/SupportChat.jsx";
import Home from "./pages/Home.jsx";
import Product from "./pages/Product.jsx";
import Auth from "./pages/Auth.jsx";
import Cart from "./pages/Cart.jsx";
import Checkout from "./pages/Checkout.jsx";
import Orders from "./pages/Orders.jsx";
import OrderDetail from "./pages/OrderDetail.jsx";
import Tickets from "./pages/Tickets.jsx";
import Profile from "./pages/Profile.jsx";

function Protected({ children }) {
  const { user, ready } = useApp();
  const loc = useLocation();
  if (!ready) return <div className="center-page"><div className="spinner" /></div>;
  return user ? children : <Navigate to="/login" state={{ from: loc.pathname }} replace />;
}

export default function App() {
  const { toast, user } = useApp();
  const loc = useLocation();
  useEffect(() => { window.scrollTo(0, 0); }, [loc.pathname]);
  return (
    <>
      <Navbar />
      <main className="container">
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/product/:id" element={<Product />} />
          <Route path="/login" element={<Auth mode="login" />} />
          <Route path="/register" element={<Auth mode="register" />} />
          <Route path="/cart" element={<Protected><Cart /></Protected>} />
          <Route path="/checkout" element={<Protected><Checkout /></Protected>} />
          <Route path="/orders" element={<Protected><Orders /></Protected>} />
          <Route path="/orders/:id" element={<Protected><OrderDetail /></Protected>} />
          <Route path="/tickets" element={<Protected><Tickets /></Protected>} />
          <Route path="/profile" element={<Protected><Profile /></Protected>} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
      <footer className="footer">© Cartly · A demo store for testing AI customer support</footer>
      {user && <SupportChat />}
      {toast && <div className={`toast ${toast.kind}`} key={toast.id}>{toast.text}</div>}
    </>
  );
}
