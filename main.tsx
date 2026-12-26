import { Customer } from "./Customer";
import React, { useState, useEffect } from "react";
import { createRoot } from "react-dom/client";
import {
  LayoutDashboard,
  Package,
  Truck,
  MessagesSquare,
  Bot,
  Workflow,
  ChartColumn,
  Settings,
  ArrowUpRight,
  ChevronRight,
  Search,
  Send,
  Layers,
  RefreshCw,
  ShieldCheck,
} from "lucide-react";
import { Button } from "./button";
import "./style.css";
const pages = [
  "Overview",
  "NDR Management",
  "Shipment Details",
  "AI Conversations",
  "Customer Chat Simulator",
  "Workflow Studio",
  "Analytics",
  "Settings",
];
const icons = [
  LayoutDashboard,
  Package,
  Truck,
  MessagesSquare,
  Bot,
  Workflow,
  ChartColumn,
  Settings,
];
type EventRow = {
  awb: string;
  ndr_id: string;
  brand: string;
  address: { city: string; line1: string; pincode: string };
  customer: { name: string };
  reason_code: string;
  payment_mode: string;
  attempt_no: number;
  attempted_at: string;
  cod_amount: number;
  courier_remark: string;
};
type Chat = {
  channel: string;
  resolved?: number;
  created: number;
  events?: { time: number; text: string }[];
  id: string;
  awb: string;
  action: string;
  live: boolean;
  blocked: boolean;
  human: boolean;
  retry: boolean;
  tokens: number;
  event: EventRow;
  history: { role: string; text: string; time: number }[];
};
const label = (s: string) => s.toLowerCase().replaceAll("_", " ");
async function api(path: string, data?: object) {
  const r = await fetch("/api/" + path, {
    headers: {
      Authorization: "Bearer " + (sessionStorage.token || ""),
      "Content-Type": "application/json",
    },
    method: data ? "POST" : "GET",
    body: JSON.stringify(data),
  });
  if (!r.ok) throw Error((await r.json()).detail || r.statusText);
  return r.json();
}
function Desk() {
  const [page, go] = useState(0),
    [pilot, setPilot] = useState<EventRow[]>([]),
    [desk, set] = useState<any>(),
    [live, source] = useState(false),
    [q, search] = useState(""),
    [offset, move] = useState(0),
    [selected, pick] = useState<EventRow>(),
    [id, choose] = useState(""),
    [msg, type] = useState(""),
    [lang, language] = useState("en"),
    [err, error] = useState(""),
    [timeline, track] = useState<any>(),
    [busy, wait] = useState(false);
  async function refresh() {
    try {
      set(await api("desk"));
      if (!pilot.length) setPilot(await api("pilot"));
    } catch (e) {
      error(String(e));
    }
  }
  useEffect(() => {
    refresh();
    const i = setInterval(refresh, 15000);
    return () => clearInterval(i);
  }, [pilot.length]);
  async function run(fn: () => Promise<void>) {
    wait(true);
    error("");
    try {
      await fn();
      await refresh();
    } catch (e) {
      error(String(e));
    } finally {
      wait(false);
    }
  }
  const login = (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        sessionStorage.token = new FormData(e.currentTarget).get("token");
        location.reload();
      }}
    >
      <input name="token" type="password" placeholder="Desk token" />
      <Button>Connect</Button>
    </form>
  );
  if (!desk || !pilot.length)
    return (
      <main>
        {err ? (
          <section>
            {err}
            {login}
          </section>
        ) : (
          "Loading rescue desk…"
        )}
      </main>
    );
  const rows: EventRow[] = live ? desk.live : pilot;
  const chats: Chat[] = desk.chats.filter((c: Chat) => c.live === live);
  const contacted = new Set(
    chats.filter((c) => c.history.length).map((c) => c.awb),
  ).size;
  const resolved = chats.filter((c) => c.resolved && c.action !== "opt_out");
  const times = resolved
    .map((c) => Math.max(0, c.resolved! - c.created))
    .sort((a, b) => a - b);
  const median = times.length
    ? (
        (times[Math.floor(times.length / 2)] +
          times[Math.floor((times.length - 1) / 2)]) /
        120
      ).toFixed(1) + " min"
    : "—";
  const chat = chats.find((c) => c.id === id) || chats[0];
  const item = selected || rows[0];
  const filtered = rows.filter((r) =>
    [r.awb, r.brand, r.address.city, r.customer.name, r.reason_code]
      .join(" ")
      .toLowerCase()
      .includes(q.toLowerCase()),
  );
  const rescued = new Set(
    chats
      .filter(
        (c) =>
          !c.retry &&
          ["address_update", "prepaid", "reattempt"].includes(c.action),
      )
      .map((c) => c.awb),
  ).size;
  const tokens = chats.reduce((s, c) => s + (c.tokens || 0), 0);
  const counts = (field: "reason_code" | "brand") =>
    Object.entries(
      rows.reduce<Record<string, number>>((o, r) => {
        o[r[field]] = (o[r[field]] || 0) + 1;
        return o;
      }, {}),
    ).sort((a, b) => b[1] - a[1]);
  const bars = (field: "brand" | "reason_code") => (
    <section>
      <h2>{field === "brand" ? "Top brands" : "Failure reasons"}</h2>
      {counts(field)
        .slice(0, 6)
        .map(([k, v], i) => (
          <div key={k} className="my-4">
            <div className="flex justify-between capitalize">
              {label(k)}
              <b>{v}</b>
            </div>
            <div className="bg-slate-100 rounded h-2 mt-2">
              <div
                className="rounded h-full"
                style={{
                  width: (v / counts(field)[0][1]) * 100 + "%",
                  background: [
                    "#6041da",
                    "#8e74fc",
                    "#22b69c",
                    "#ffad66",
                    "#5aa4ef",
                    "#b9acce",
                  ][i],
                }}
              />
            </div>
          </div>
        ))}
    </section>
  );
  const open = (r: EventRow) => {
    pick(r);
    go(2);
    track(null);
    run(async () => track(await api("shipments/" + r.awb)));
  };
  const start = () =>
    run(async () => {
      const a = await api("sim/conversations", {
        awb: item.awb,
        language: lang,
      });
      choose(a.conversation_id);
      go(4);
    });
  const operate = (message: string) =>
    run(async () => {
      await api("desk/" + chat.id, { message });
      type("");
    });
  return (
    <div className="md:flex">
      <aside>
        <div className="flex items-center gap-2 text-xl font-bold mb-9">
          <Layers className="text-violet-400" />
          Dellivery
        </div>
        <small>WORKSPACE</small>
        {pages.map((p, i) => {
          const Icon = icons[i];
          return (
            <button
              key={i}
              className={page === i ? "active" : ""}
              onClick={() => go(i)}
            >
              <Icon size={17} />
              {p}
            </button>
          );
        })}
        <div className="mt-12 border-t border-white/10 pt-6">
          <small>OPERATIONS</small>
          <p className="mt-3">Gurugram desk</p>
          <p className="text-slate-400">India · IST</p>
        </div>
      </aside>
      <main>
        <header>
          <div>
            Rescue AI　 /　 <b>{pages[page]}</b>
          </div>
          <div className="flex gap-3 items-center">
            <select
              value={+live}
              onChange={(e) => {
                source(!!+e.target.value);
                pick(undefined);
                move(0);
                search("");
                track(null);
              }}
            >
              <option value="0">Pilot dataset</option>
              <option value="1">Live TMS</option>
            </select>
            <button aria-label="Refresh" onClick={refresh}>
              <RefreshCw size={17} />
            </button>
            <strong className="avatar">OP</strong>
          </div>
        </header>
        <div className="py-7">
          <div className="flex flex-wrap justify-between items-center gap-4">
            <div>
              <h1>{pages[page]}</h1>
              <p className="text-slate-500">
                {live ? desk.sync : "Pilot workspace · Simulated actions only"}
              </p>
            </div>
            {page < 3 && item && (
              <Button
                onClick={() => {
                  go(4);
                }}
              >
                Chat simulator <ArrowUpRight />
              </Button>
            )}
          </div>
        </div>
        {err && <section role="alert">{err}</section>}
        {(page === 0 || page === 6) && (
          <>
            <div className="grid grid-cols-2 xl:grid-cols-4 gap-4">
              {[
                ["NDR events", rows.length.toLocaleString()],
                ["Conversations", chats.length],
                ["Rescue actions", rescued],
                ["Contacted", contacted],
                ["Resolved", new Set(resolved.map((c) => c.awb)).size],
                [
                  "Rescued / contacted",
                  contacted
                    ? ((100 * rescued) / contacted).toFixed(1) + "%"
                    : "—",
                ],
                ["Median resolution", median],
                [
                  "AI cost / rescue",
                  rescued && desk.price && tokens
                    ? "₹" + ((tokens * desk.price) / 1000 / rescued).toFixed(2)
                    : "—",
                ],
              ].map(([k, v], i) => {
                const Icon = [Package, MessagesSquare, ShieldCheck, Bot][i];
                return (
                  <section key={k} className={i === 0 ? "hero" : ""}>
                    <div className="flex justify-between">
                      {k}
                      <Icon size={19} />
                    </div>
                    <div className="text-3xl mt-4 font-semibold">{v}</div>
                  </section>
                );
              })}
            </div>
            <div className="grid lg:grid-cols-2 gap-4">
              {bars("reason_code")}
              {page === 6 ? (
                bars("brand")
              ) : (
                <section>
                  <h2>Delivery attempts</h2>
                  <div className="flex justify-evenly items-center mt-8 flex-wrap gap-5">
                    <div
                      className="ringchart"
                      style={{
                        background:
                          "conic-gradient(#694ae9 " +
                          (100 *
                            rows.filter((r) => r.attempt_no === 1).length) /
                            (rows.length || 1) +
                          "%,#31c6ad 0)",
                      }}
                    >
                      <div>
                        <b className="text-2xl">{rows.length}</b>
                        <p>Shipments</p>
                      </div>
                    </div>
                    <div>
                      {["First attempt", "Repeat attempt"].map((p, i) => (
                        <p key={p} className="mb-4">
                          <span style={{ color: i ? "#31c6ad" : "#694ae9" }}>
                            ●
                          </span>{" "}
                          {p}　
                          <b>
                            {
                              rows.filter((r) =>
                                i ? r.attempt_no !== 1 : r.attempt_no === 1,
                              ).length
                            }
                          </b>
                        </p>
                      ))}
                    </div>
                  </div>
                </section>
              )}
            </div>
            {page === 6 && (
              <section>
                <h2>Offline evaluation</h2>
                {desk.report.exact} / {desk.report.total} structured matches ·{" "}
                {(100 * desk.report.accuracy).toFixed(2)}%. Rescue actions count
                distinct AWBs with accepted recovery requests. Final delivery is
                unverified.
              </section>
            )}
          </>
        )}
        {page < 2 && (
          <section>
            <div className="flex flex-wrap items-center justify-between gap-2 mb-5">
              <h2>Shipment queue</h2>
              <label className="flex items-center gap-2">
                <Search size={16} />
                <input
                  placeholder="Search shipments"
                  value={q}
                  onChange={(e) => {
                    search(e.target.value);
                    move(0);
                  }}
                />
              </label>
            </div>
            <div className="overflow-auto">
              <table>
                <thead>
                  <tr>
                    {["AWB", "Customer", "Brand", "Reason", "Attempt", ""].map(
                      (h) => (
                        <th key={h}>{h}</th>
                      ),
                    )}
                  </tr>
                </thead>
                <tbody>
                  {filtered.slice(offset, offset + 10).map((r) => (
                    <tr key={r.awb} onClick={() => open(r)}>
                      <td>
                        <button className="font-semibold text-violet-700">
                          {r.awb}
                        </button>
                      </td>
                      <td>
                        {r.customer.name}
                        <p className="text-xs text-slate-500">
                          {r.address.city}
                        </p>
                      </td>
                      <td>{r.brand}</td>
                      <td>
                        <span className="badge">{label(r.reason_code)}</span>
                      </td>
                      <td>#{r.attempt_no}</td>
                      <td>
                        <ChevronRight size={15} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <footer>
              {filtered.length ? offset + 1 : 0}–
              {Math.min(offset + 10, filtered.length)} of {filtered.length}
              <Button
                variant="outline"
                disabled={!offset}
                onClick={() => move(offset - 10)}
              >
                Previous
              </Button>
              <Button
                disabled={offset + 10 >= filtered.length}
                onClick={() => move(offset + 10)}
              >
                Next
              </Button>
            </footer>
          </section>
        )}
        {page === 2 &&
          (item ? (
            <section>
              <h2>
                {item.awb} · {item.brand}
              </h2>
              <p>
                {item.customer.name} · {item.payment_mode} · ₹{item.cod_amount}
              </p>
              <p>
                {item.address.line1}, {item.address.city} {item.address.pincode}
              </p>
              <h2 className="mt-8">Shipment timeline</h2>
              <p>
                {new Date(item.attempted_at).toLocaleString()} —{" "}
                {item.courier_remark}
              </p>
              {chats
                .filter((c) => c.awb === item.awb)
                .flatMap((c) => [
                  ...(c.events || []),
                  ...c.history.map((m) => ({
                    time: m.time,
                    text: m.role + " · " + m.text,
                  })),
                ])
                .sort((a, b) => a.time - b.time)
                .map((e, i) => (
                  <p className="border-l-2 border-violet-200 py-2 pl-4" key={i}>
                    {new Date(e.time * 1000).toLocaleString()} — {e.text}
                  </p>
                ))}
              {live && (
                <pre className="whitespace-pre-wrap">
                  {JSON.stringify(timeline?.timeline || timeline, null, 2)}
                </pre>
              )}
              {chats
                .filter((c) => c.awb === item.awb)
                .map((c) => (
                  <button
                    key={c.id}
                    onClick={() => {
                      choose(c.id);
                      go(3);
                    }}
                  >
                    {c.action} ↗
                  </button>
                ))}
            </section>
          ) : (
            <section>No shipment selected</section>
          ))}
        {page === 4 && item && (
          <section className="flex gap-3 flex-wrap">
            <select
              value={item.awb}
              onChange={(e) => pick(rows.find((r) => r.awb === e.target.value))}
            >
              {rows.map((r) => (
                <option key={r.awb}>{r.awb}</option>
              ))}
            </select>
            <select value={lang} onChange={(e) => language(e.target.value)}>
              {["en", "hi", "hinglish", "ta"].map((k) => (
                <option key={k}>{k}</option>
              ))}
            </select>
            <Button disabled={busy || live} onClick={start}>
              Start simulation
            </Button>
            {live && "Switch to pilot mode to simulate."}
          </section>
        )}
        {(page === 3 || page === 4) && (
          <div className="grid lg:grid-cols-[280px_1fr] gap-4">
            <section className="max-h-[560px] overflow-auto">
              <h2>Inbox · {chats.length}</h2>
              {chats.map((c) => (
                <button
                  className={
                    "block text-left w-full p-3 rounded-lg " +
                    (chat === c ? "bg-violet-50" : "")
                  }
                  key={c.id}
                  onClick={() => choose(c.id)}
                >
                  {c.event.customer.name}
                  <p className="text-xs">
                    {c.awb} ·{" "}
                    {c.retry ? "TMS pending" : c.human ? "Operator" : c.action}
                  </p>
                </button>
              ))}
            </section>
            <section>
              {chat ? (
                <>
                  <div className="flex justify-between">
                    <h2>{chat.awb}</h2>
                    {!chat.blocked && (
                      <Button
                        variant="outline"
                        onClick={() =>
                          operate(chat.human ? "/resume" : "/take")
                        }
                      >
                        {chat.human ? "Resume AI" : "Take over"}
                      </Button>
                    )}
                  </div>
                  {chat.channel && !chat.blocked && (
                    <a
                      target="_blank"
                      rel="noreferrer"
                      className="inline-block my-2 font-semibold text-violet-700"
                      href={"#chat/" + chat.id + "/" + chat.channel}
                    >
                      Open customer chat ↗
                    </a>
                  )}
                  {chat.history.map((m, i) => (
                    <div
                      key={i}
                      className={
                        "w-fit max-w-[85%] rounded-xl p-3 my-4 " +
                        (m.role === "customer"
                          ? "ml-auto bg-violet-600 text-white"
                          : "bg-slate-100")
                      }
                    >
                      <div className="text-xs opacity-75">
                        {m.role} ·{" "}
                        {new Date(m.time * 1000).toLocaleTimeString()}
                      </div>
                      {m.text}
                    </div>
                  ))}
                  {!chat.blocked &&
                    ((page === 4 && !live) || (page === 3 && chat.human)) && (
                      <form
                        onSubmit={(e) => {
                          e.preventDefault();
                          if (page === 3) operate(msg);
                          else
                            run(async () => {
                              await api(
                                "sim/conversations/" + chat.id + "/messages",
                                { message: msg },
                              );
                              type("");
                            });
                        }}
                      >
                        <input
                          className="flex-1"
                          value={msg}
                          placeholder={
                            page === 4
                              ? "Write as customer"
                              : "Reply as operator"
                          }
                          onChange={(e) => type(e.target.value)}
                        />
                        <Button disabled={busy || !msg.trim()}>
                          <Send />
                          Send
                        </Button>
                      </form>
                    )}
                </>
              ) : (
                "Start a conversation in the simulator."
              )}
            </section>
          </div>
        )}
        {page === 5 && (
          <section>
            <h2>Unanswered delivery</h2>
            <p>First contact → One reminder → Human takeover</p>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                const n = new FormData(e.currentTarget).get("n");
                run(async () => {
                  await api("workflow?minutes=" + n, {});
                });
              }}
            >
              <label>
                Wait between steps (minutes){" "}
                <input
                  name="n"
                  type="number"
                  min="1"
                  max="1440"
                  defaultValue={desk.minutes}
                />
              </label>
              <Button>Save workflow</Button>
            </form>
            Current interval · {desk.minutes} min
          </section>
        )}
        {page === 7 && (
          <section>
            <h2>Connections</h2>
            <p>TMS · {desk.sync}</p>
            <p>Inference · {desk.model}</p>
            <p>INR per thousand tokens · {desk.price || "Unset"}</p>
            {login}
          </section>
        )}
      </main>
    </div>
  );
}
createRoot(document.getElementById("root")!).render(
  location.hash.startsWith("#chat/") ? <Customer /> : <Desk />,
);
