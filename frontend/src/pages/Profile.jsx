import { useState } from "react";
import { api } from "../api";
import { useApp } from "../store.jsx";

const FIELDS = [["name", "Full name"], ["email", "Email"], ["phone", "Mobile number"]];

export default function Profile() {
  const { user, setUser, notify } = useApp();
  const [edit, setEdit] = useState(null); // {field, value, sent, code}
  const [err, setErr] = useState("");
  const [sms, setSms] = useState(null);
  const [busy, setBusy] = useState(false);

  const sendOtp = async () => {
    setErr(""); setBusy(true);
    try {
      const r = await api.post("/me/otp/request", { purpose: "profile_update", payload: { field: edit.field, value: edit.value } });
      setEdit({ ...edit, sent: r.sent_to });
      setSms({ to: r.sent_to, text: r.sms?.[0]?.text });
    } catch (e) { setErr(e.message); } finally { setBusy(false); }
  };
  const verify = async () => {
    setErr(""); setBusy(true);
    try {
      const r = await api.post("/me/otp/verify", { code: edit.code });
      setUser(r.user); setEdit(null); setSms(null); notify(r.applied);
    } catch (e) { setErr(e.message); } finally { setBusy(false); }
  };
  const delAddr = async (id) => {
    await api.del(`/me/addresses/${id}`);
    setUser({ ...user, addresses: user.addresses.filter((a) => a.id !== id) });
  };

  return (
    <div className="narrow stack">
      <h2>My profile</h2>
      <section className="card pad">
        <h3>Personal details</h3>
        <p className="muted small">Changes are verified with an OTP sent to your registered mobile number. You can also ask Maya in the chat to update them.</p>
        {FIELDS.map(([k, label]) => (
          <div className="p-field" key={k}>
            <div className="grow"><div className="muted small">{label}</div><b>{user[k]}</b></div>
            <button className="btn btn-outline btn-sm" onClick={() => { setEdit({ field: k, value: "", sent: null, code: "" }); setErr(""); setSms(null); }}>Edit</button>
          </div>
        ))}
      </section>

      {edit && (
        <div className="overlay" onClick={() => setEdit(null)}>
          <div className="modal card" onClick={(e) => e.stopPropagation()}>
            <h3>Update {FIELDS.find((f) => f[0] === edit.field)[1].toLowerCase()}</h3>
            {err && <div className="alert err">{err}</div>}
            {!edit.sent ? (
              <>
                <label>New value<input autoFocus value={edit.value} onChange={(e) => setEdit({ ...edit, value: e.target.value })} /></label>
                <div className="row gap end"><button className="btn btn-ghost" onClick={() => setEdit(null)}>Cancel</button><button className="btn btn-primary" disabled={busy || !edit.value.trim()} onClick={sendOtp}>Send OTP</button></div>
              </>
            ) : (
              <>
                <div className="alert ok">{sms}. In this demo, find the code in the support chat's SMS panel — or just ask Maya to "update my {edit.field}".</div>
                <label>Enter 6-digit OTP<input autoFocus inputMode="numeric" maxLength={6} value={edit.code} onChange={(e) => setEdit({ ...edit, code: e.target.value })} /></label>
                <div className="row gap end"><button className="btn btn-ghost" onClick={() => setEdit(null)}>Cancel</button><button className="btn btn-primary" disabled={busy || edit.code.length !== 6} onClick={verify}>Verify & save</button></div>
              </>
            )}
          </div>
        </div>
      )}

      <section className="card pad">
        <h3>Saved addresses</h3>
        {user.addresses.length === 0 && <p className="muted">No saved addresses yet. You can add one at checkout.</p>}
        {user.addresses.map((a) => (
          <div className="p-field" key={a.id}>
            <div className="grow"><b>{a.label}</b> · {a.name} · {a.phone}<div className="muted">{a.line1}, {a.city}, {a.state} – {a.pincode}</div></div>
            <button className="link-btn danger" onClick={() => delAddr(a.id)}>Remove</button>
          </div>
        ))}
      </section>
    </div>
  );
}
