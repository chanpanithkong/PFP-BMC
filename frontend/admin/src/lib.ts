import type { Lot } from "@pfe/shared/api";

interface Party {
  id: string;
  name: string;
  phone: string;
  confirmed: boolean;
}

export interface Console {
  reservations: { id: string; since: string; paused: boolean; listing: { id: string; title: string }; buyer: Party; seller: Party }[];
  queue: {
    sellers: { id: string; name: string; contact: string; phone: string; created_at: string }[];
    listings: Lot[];
  };
  reports: {
    id: string;
    reason: string;
    dispute: boolean;
    at: string;
    reporter: { id: string; name: string };
    listing: { id: string; title: string; status: string };
  }[];
  rules: { custom: { id: string; text: string; at: string }[]; built_in: string[] };
  counts: {
    accounts: Record<string, number>;
    sellers: Record<string, number>;
    listings: Record<string, number>;
    offers: Record<string, number>;
    sold_lots: number;
    sold_usd: string;
    trend: { day: string; submitted: number; sold: number }[];
  };
}
