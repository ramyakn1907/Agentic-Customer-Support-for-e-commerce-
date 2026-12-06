import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { api } from "../api";
import { useApp } from "../store.jsx";

export default function Auth({ mode }) {
  const isReg = mode === "register";
  const { login, notify } = useApp();
  const nav = useNavigate();
  const loc = useLocation();
  const [f, setF] = useState({ name: "", email: "", phone: "", password: "" });
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const on = (k) => (e) => setF({ ...f, [k]: e.target.value });

  const submit = async (e) => {
    e.preventDefault();
    setErr(""); setBusy(true);
    try {
      const res = await api.post(isReg ? "/auth/register" : "/auth/login", isReg ? f : { email: f.email, password: f.password });
      await login(res);
      notify(isReg ? "Welcome to Cartly!" : `Welcome back, ${res.user.name.split(" ")[0]}`);
      nav(loc.state?.from || "/", { replace: true });
    } catch (e2) { setErr(e2.message); } finally { setBusy(false); }
  };
  const fillDemo = () => setF({ ...f, email: "demo@cartly.com", password: "Demo@123" });

  return (
    <div className="auth">
      <div className="auth-side">
        <h2>{isReg ? "Join Cartly" : "Welcome back"}</h2>
        <p>Track orders, return items and get help from our support assistant any time.</p>
        <ul><li>✓ Easy 7–10 day returns</li><li>✓ Fast refunds to your original payment method</li><li>✓ 24×7 chat support</li></ul>
      </div>
      <form className="card auth-card" onSubmit={submit}>
        <h3>{isReg ? "Create your account" : "Log in"}</h3>
        {err && <div className="alert err">{err}</div>}
        {isReg && <label>Full name<input required value={f.name} onChange={on("name")} placeholder="Asha Rao" /></label>}
        <label>Email<input required type="email" value={f.email} onChange={on("email")} placeholder="you@example.com" /></label>
        {isReg && <label>Mobile number<input required inputMode="numeric" maxLength={10} value={f.phone} onChange={on("phone")} placeholder="10-digit number (OTPs are sent here)" /></label>}
        <label>Password<input required type="password" minLength={6} value={f.password} onChange={on("password")} placeholder="At least 6 characters" /></label>
        <button className="btn btn-primary btn-block" disabled={busy}>{busy ? "Please wait…" : isReg ? "Create account" : "Log in"}</button>
        {!isReg && <button type="button" className="btn btn-ghost btn-block" onClick={fillDemo}>Use demo account</button>}
        <p className="muted center">{isReg ? <>Already registered? <Link to="/login">Log in</Link></> : <>New here? <Link to="/register">Create an account</Link></>}</p>
      </form>
    </div>
  );
}
