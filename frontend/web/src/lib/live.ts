"use client";

import { useEffect, useRef, useState } from "react";
import { getToken, refreshSession } from "@pfe/shared/api";

const POLL_MS = 15_000;

/** Run `onChange` on each live signal. While the socket is down, poll and keep reconnecting (FR-11). */
export function useLive(enabled: boolean, onChange: () => void): boolean {
  const [online, setOnline] = useState(false);
  const handler = useRef(onChange);
  handler.current = onChange;

  useEffect(() => {
    if (!enabled) return;
    let stopped = false;
    let socket: WebSocket | null = null;
    let retry: number | undefined;
    let wait = 1000;
    let up = false;

    const connect = () => {
      if (stopped) return;
      const ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/api/ws`);
      socket = ws;
      // The token goes in the first frame, never in the URL.
      ws.onopen = () => ws.send(JSON.stringify({ token: getToken() }));
      ws.onmessage = (e) => {
        if (JSON.parse(e.data as string).type === "ready") {
          up = true;
          wait = 1000;
          setOnline(true);
        }
        handler.current(); // also after "ready": reload whatever was missed while offline
      };
      ws.onclose = async (e) => {
        up = false;
        setOnline(false);
        if (stopped) return;
        if (e.code === 4401) await refreshSession().catch(() => null);
        retry = window.setTimeout(connect, wait);
        wait = Math.min(wait * 2, 30_000);
      };
    };
    connect();
    const poll = window.setInterval(() => !up && handler.current(), POLL_MS);
    return () => {
      stopped = true;
      window.clearTimeout(retry);
      window.clearInterval(poll);
      socket?.close();
    };
  }, [enabled]);

  return online;
}
