import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { useApp } from "../store.jsx";

const tone = (s) => ({ resolved: "green", in_progress: "blue", assigned: "amber", open: "amber" }[s] || "gray");

export default function Tickets() {
  const { openChat, notify } = useApp();
  const [list, setList] = useState(null);
  const [open, setOpen] = useState(null);
  const [detail, setDetail] = useState({});
  const [reply, setReply] = useState({});
  const [demoOpen, setDemoOpen] = useState({});

  const load = useCallback(() => api.get("/tickets").then(setList), []);
  useEffect(() => { load(); }, [load]);

  const toggle = async (id) => {
    if (open === id) return setOpen(null);
    setOpen(id);
    setDetail((d) => ({ ...d, [id]: null }));
    setDetail((d) => ({ ...d, [id]: null }));
    api.get(`/tickets/${id}`).then((t) => setDetail((d) => ({ ...d, [id]: t })));
  };
  const simulate = async (id, resolve, customMsg) => {
    const message = customMsg ?? (resolve ? "We have resolved this issue. Thank you for your patience." : "Our team is working on this and will update you shortly.");
    await api.post(`/dev/tickets/${id}/update`, { message, status: resolve ? "resolved" : "in_progress" });
    if (customMsg) setReply((r) => ({ ...r, [id]: "" }));
    notify("Team update added (simulated)");
    await load();
    api.get(`/tickets/${id}`).then((t) => setDetail((d) => ({ ...d, [id]: t })));
  };
  const hubAct = async (id, action) => {
    const msg = (reply[id] || "").trim() || undefined;
    try {
      await api.post(`/dev/tickets/${id}/hub-action`, { action, days: 2, message: msg });
      if (msg) setReply((r) => ({ ...r, [id]: "" }));
      notify(`Hub action (${action}) applied`);
      await load();
      api.get(`/tickets/${id}`).then((t) => setDetail((d) => ({ ...d, [id]: t })));
    } catch (x) { notify(x.message, "err"); }
  };

  if (!list) return <div className="center-page"><div className="spinner" /></div>;
  return (
    <>
      <div className="row between"><h2>Support tickets</h2><button className="btn btn-primary btn-sm" onClick={() => openChat("I want to raise a complaint")}>Raise via chat</button></div>
      {!list.length ? (
        <div className="empty"><div>🎫</div><h3>No tickets</h3><p>If something goes wrong with an order, ask Maya in the chat and she'll raise a ticket for you.</p></div>
      ) : (
        <div className="stack">
          {list.map((t) => (
            <div className="card ticket" key={t.ticket_id}>
              <button className="t-head" onClick={() => toggle(t.ticket_id)}>
                <div className="grow left">
                  <b>{t.category}</b> <span className="muted">· {t.ticket_id}</span>
                  <div className="muted">Order <Link to={`/orders/${t.order_id}`} onClick={(e) => e.stopPropagation()}>{t.order_id}</Link> · raised {t.raised_on}</div>
                </div>
                <span className={`tag ${tone(t.status)}`}>{t.status.replace("_", " ")}</span>
                {t.sla_breached && <span className="tag red">Overdue</span>}
              </button>
              {open === t.ticket_id && (
                <div className="t-body">
                  {!detail[t.ticket_id] ? <div className="spinner sm" /> : (
                    <>
                      <p className="muted">Assigned to <b>{detail[t.ticket_id].assigned_to}</b>{detail[t.ticket_id].resolution_expected_by && <> · response expected by {detail[t.ticket_id].resolution_expected_by}</>}</p>
                      <ol className="timeline">
                        {[...detail[t.ticket_id].updates].reverse().map((u, i) => <li key={i} className={i === 0 ? "now" : ""}><b>{u.by}</b><span>{u.at}</span><em>{u.message}</em></li>)}
                      </ol>
                      {t.status !== "resolved" && (
                        <div className="stack-sm">
                          <div className="row gap wrap">
                            <button className="btn btn-ghost btn-sm" onClick={() => setDemoOpen((d) => ({ ...d, [t.ticket_id]: !d[t.ticket_id] }))}>
                              {demoOpen[t.ticket_id] ? "Hide hub demo" : "🧪 Hub demo"}
                            </button>
                            <button className="btn btn-outline btn-sm" onClick={() => openChat(`What's the status of ticket ${t.ticket_id}?`)}>Ask Maya</button>
                          </div>
                          {demoOpen[t.ticket_id] && (
                            <div className="stack-sm demo-row">
                              <div className="row gap wrap">
                                <span className="muted small">Order action:</span>
                                <button className="btn btn-ghost btn-sm" onClick={() => hubAct(t.ticket_id, "hold")}>Hold order</button>
                                <button className="btn btn-ghost btn-sm" onClick={() => hubAct(t.ticket_id, "reschedule")}>Reschedule (+2d)</button>
                                <button className="btn btn-ghost btn-sm" onClick={() => hubAct(t.ticket_id, "cancel")}>Cancel order</button>
                              </div>
                              <div className="row gap wrap">
                                <span className="muted small">Reply:</span>
                                <button className="btn btn-ghost btn-sm" onClick={() => simulate(t.ticket_id, false)}>Hub replies</button>
                                <button className="btn btn-ghost btn-sm" onClick={() => simulate(t.ticket_id, true)}>Mark resolved</button>
                              </div>
                              <form className="row gap wrap" onSubmit={(e) => { e.preventDefault(); const m = (reply[t.ticket_id] || "").trim(); if (m) simulate(t.ticket_id, false, m); }}>
                                <input className="grow" value={reply[t.ticket_id] || ""} onChange={(e) => setReply((r) => ({ ...r, [t.ticket_id]: e.target.value }))} placeholder="Custom hub reply (optional for order actions)…" />
                                <button type="submit" className="btn btn-ghost btn-sm" disabled={!(reply[t.ticket_id] || "").trim()}>Send reply</button>
                                <button type="button" className="btn btn-ghost btn-sm" disabled={!(reply[t.ticket_id] || "").trim()} onClick={() => simulate(t.ticket_id, true, (reply[t.ticket_id] || "").trim())}>Send & resolve</button>
                              </form>
                            </div>
                          )}
                        </div>
                      )}
                    </>
                  )}
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </>
  );
}
