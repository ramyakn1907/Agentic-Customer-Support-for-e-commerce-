import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import { useApp } from "../store.jsx";

const SUGGESTIONS = [
  "Where is my order?",
  "My order is delayed",
  "I want to cancel an order",
  "When will I get my refund?",
  "Change my phone number",
  "What is the return policy?",
];

const GREETING = {
  role: "assistant",
  content: "Hi! I'm Maya from Cartly support 👋 I can track orders, help with cancellations, returns and refunds, raise complaints, or update your details. What can I help you with?",
  local: true,
};

export default function SupportChat() {
  const { user, chat, openChat, closeChat, refreshCart, notify } = useApp();
  const [msgs, setMsgs] = useState([GREETING]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const bottom = useRef(null);
  const input = useRef(null);

  useEffect(() => {
    if (!chat.open || loaded) return;
    api.get("/chat/history").then((h) => { if (h.messages.length) setMsgs([GREETING, ...h.messages]); setLoaded(true); }).catch(() => setLoaded(true));
  }, [chat.open, loaded]);

  useEffect(() => { bottom.current?.scrollIntoView({ behavior: "smooth" }); }, [msgs, busy, chat.open]);
  useEffect(() => { if (chat.open) setTimeout(() => input.current?.focus(), 100); }, [chat.open]);

  const send = async (content) => {
    content = content.trim();
    if (!content || busy) return;
    setMsgs((m) => [...m, { role: "user", content }]);
    setText("");
    setBusy(true);
    try {
      const r = await api.post("/chat", { message: content });
      setMsgs((m) => [...m, { role: "assistant", content: r.reply, agents: r.agents, trace: r.trace, sms: r.sms }]);
      refreshCart();
    } catch (e) {
      setMsgs((m) => [...m, { role: "assistant", content: e.message, error: true }]);
    } finally {
      setBusy(false);
    }
  };

  // Pre-filled message from "Get help with this order"
  useEffect(() => {
    if (chat.open && chat.prefill && loaded) { send(chat.prefill); openChat(null); }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [chat.prefill, chat.open, loaded]);

  const reset = async () => {
    await api.del("/chat/history").catch(() => {});
    setMsgs([GREETING]);
    notify("Started a new conversation");
  };

  const fresh = msgs.length === 1;

  if (!chat.open)
    return (
      <button className="chat-fab" onClick={() => openChat()} aria-label="Open support chat">
        <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12Z" /></svg>
        <span>Help</span>
      </button>
    );

  return (
    <div className="chat" role="dialog" aria-label="Customer support chat">
      <div className="chat-head">
        <div className="agent-av">M<i /></div>
        <div className="grow"><b>Maya · Cartly Support</b><span>Online · replies in seconds</span></div>
        <button className="icon-btn" title="New conversation" onClick={reset}>↻</button>
        <button className="icon-btn" title="Close" onClick={closeChat}>✕</button>
      </div>
      <div className="chat-body">
        {msgs.map((m, i) => (
          <div key={i}>
            <div className={`bubble-row ${m.role}`}>
              <div className={`bubble ${m.role} ${m.error ? "error" : ""}`}>{m.content}</div>
            </div>
            {m.sms?.map((s, j) => (
              <div className="sms" key={j}>
                <div className="sms-top"><span>📱 SMS · Cartly</span><span>now</span></div>
                <div className="sms-text">{s.text}</div>
                <div className="sms-note">Simulated SMS (dev mode) sent to {s.to}</div>
              </div>
            ))}
            {m.trace?.length > 0 && <Trace m={m} />}
          </div>
        ))}
        {busy && <div className="bubble-row assistant"><div className="bubble assistant typing"><i /><i /><i /></div></div>}
        {fresh && !busy && (
          <div className="chips">{SUGGESTIONS.map((s) => <button key={s} onClick={() => send(s)}>{s}</button>)}</div>
        )}
        <div ref={bottom} />
      </div>
      <form className="chat-input" onSubmit={(e) => { e.preventDefault(); send(text); }}>
        <input ref={input} value={text} onChange={(e) => setText(e.target.value)} placeholder="Type your message…" maxLength={1000} />
        <button className="send" disabled={busy || !text.trim()} aria-label="Send">➤</button>
      </form>
    </div>
  );
}

function Trace({ m }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="trace">
      <button onClick={() => setOpen(!open)}>
        🔎 {m.agents?.join(" + ")} · {m.trace.length} lookup{m.trace.length > 1 ? "s" : ""} {open ? "▴" : "▾"}
      </button>
      {open && (
        <ul>
          {m.trace.map((t, i) => (
            <li key={i} className={t.error ? "bad" : ""}>
              <code>{t.tool}</code> <span>{t.args}</span> <em>{t.result_chars} chars to AI</em>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
