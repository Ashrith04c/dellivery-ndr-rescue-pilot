import React, { useState, useEffect, useRef } from "react";
import { Send, Truck } from "lucide-react";
export function Customer() {
  const [, id, key] = location.hash.split("/");
  const [data, set] = useState<any>(),
    [text, type] = useState(""),
    [busy, wait] = useState(false),
    [err, error] = useState(false);
  const end = useRef<HTMLDivElement>(null);
  async function sync(value?: string) {
    try {
      const res = await fetch("/api/customer/" + encodeURIComponent(id), {
        headers: { "X-Chat": key, "Content-Type": "application/json" },
        method: value ? "POST" : "GET",
        body: value ? JSON.stringify({ text: value }) : undefined,
      });
      if (!res.ok) throw Error();
      const v = await res.json();
      set((prev: any) => (prev?.history.length > v.history.length ? prev : v));
      if (value) type("");
      error(false);
    } catch {
      error(true);
    } finally {
      if (value) wait(false);
    }
  }
  useEffect(() => {
    sync();
    const i = setInterval(() => sync(), 4000);
    return () => clearInterval(i);
  }, []);
  useEffect(() => {
    end.current?.scrollIntoView();
  }, [data?.history.length]);
  return (
    <div className="mx-auto max-w-lg h-dvh flex flex-col bg-[#efece6] shadow-xl">
      <div className="flex items-center gap-3 p-5 bg-[#075e54] text-white">
        <Truck />
        <div>
          <b>Dellivery</b>
          <div className="text-xs">
            {data?.human ? "Delivery specialist" : "Delivery assistant"}
          </div>
        </div>
      </div>
      <div className="flex-1 overflow-y-auto p-5">
        {data?.history.map((m: any, i: number) => (
          <div
            key={i}
            className={
              "my-3 p-3 shadow-sm w-fit max-w-[85%] rounded-xl break-words " +
              (m.role === "customer" ? "ml-auto bg-[#dcf8c6]" : "bg-white")
            }
          >
            {m.text}
            <div className="text-right text-[10px] text-slate-500">
              {new Date(m.time * 1000).toLocaleTimeString()}
            </div>
          </div>
        ))}
        <div ref={end} />
      </div>
      {err && (
        <p role="alert" className="p-3">
          Could not connect. Check your chat link.
        </p>
      )}
      {data?.blocked ? (
        <p className="p-4 text-center">Chat closed</p>
      ) : (
        <form
          className="mx-4"
          onSubmit={(e) => {
            e.preventDefault();
            wait(true);
            sync(text);
          }}
        >
          <input
            className="flex-1"
            placeholder="Message"
            maxLength={1500}
            value={text}
            onChange={(e) => type(e.target.value)}
          />
          <button
            aria-label="Send"
            disabled={!data || busy || !text.trim()}
            className="bg-[#075e54] text-white rounded-full p-3"
          >
            <Send size={18} />
          </button>
        </form>
      )}
    </div>
  );
}
