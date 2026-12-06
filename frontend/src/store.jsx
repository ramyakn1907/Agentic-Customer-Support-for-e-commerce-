import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, getToken, setToken } from "./api";

const Ctx = createContext(null);
export const useApp = () => useContext(Ctx);

export function AppProvider({ children }) {
  const [user, setUser] = useState(null);
  const [ready, setReady] = useState(false);
  const [cart, setCart] = useState({ items: [], count: 0, subtotal: 0, delivery_fee: 0, total: 0 });
  const [toast, setToast] = useState(null);
  const [chat, setChat] = useState({ open: false, prefill: null });

  const notify = useCallback((text, kind = "ok") => {
    setToast({ text, kind, id: Date.now() });
    setTimeout(() => setToast((t) => (t && Date.now() - t.id >= 3400 ? null : t)), 3500);
  }, []);

  const refreshCart = useCallback(async () => {
    if (!getToken()) return setCart({ items: [], count: 0, subtotal: 0, delivery_fee: 0, total: 0 });
    try { setCart(await api.get("/cart")); } catch { /* ignored */ }
  }, []);

  const login = useCallback(async (res) => {
    setToken(res.token);
    setUser(res.user);
    await refreshCart();
  }, [refreshCart]);

  const logout = useCallback(() => {
    setToken(null);
    setUser(null);
    setCart({ items: [], count: 0, subtotal: 0, delivery_fee: 0, total: 0 });
    setChat({ open: false, prefill: null });
  }, []);

  useEffect(() => {
    (async () => {
      if (getToken()) {
        try { setUser(await api.get("/me")); await refreshCart(); } catch { setToken(null); }
      }
      setReady(true);
    })();
    const onLogout = () => logout();
    window.addEventListener("cartly-logout", onLogout);
    return () => window.removeEventListener("cartly-logout", onLogout);
  }, [refreshCart, logout]);

  const setQty = async (product_id, qty) => {
    try { setCart(await api.put("/cart", { product_id, qty })); } catch (e) { notify(e.message, "err"); }
  };

  const openChat = (prefill = null) => setChat({ open: true, prefill });
  const closeChat = () => setChat({ open: false, prefill: null });

  return (
    <Ctx.Provider value={{ user, setUser, ready, login, logout, cart, refreshCart, setQty, toast, notify, chat, openChat, closeChat }}>
      {children}
    </Ctx.Provider>
  );
}
