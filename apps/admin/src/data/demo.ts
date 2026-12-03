/**
 * Demo fixtures for screens whose backend endpoints do not exist yet.
 * Every value here is invented for layout and states. Pages must show the
 * DemoNotice when they read from this file. Never import these into live flows.
 */
import type { Tone } from "../components/ui";

export const DEMO_KPIS = {
  interactions: { value: 2486, delta: 12.8, previous: 2204, definition: "Customer interactions detected in the selected range, after segmentation." },
  avgDurationSec: { value: 272, delta: 3.4, previous: 263, definition: "Mean length of detected interactions. Excludes recordings that failed processing." },
  greetingCompliance: { value: 86.4, delta: 5.2, previous: 82.1, definition: "Share of interactions where the salesperson greeted the customer within the first 15 seconds." },
  objectionRate: { value: 23.8, delta: -2.1, previous: 24.3, definition: "Share of interactions where a price, timing or fit objection was detected. Detection, not a sale outcome." },
} as const;

export const DEMO_VOLUME = [
  { day: "Mon", interactions: 352 }, { day: "Tue", interactions: 402 }, { day: "Wed", interactions: 381 },
  { day: "Thu", interactions: 512 }, { day: "Fri", interactions: 464 }, { day: "Sat", interactions: 584 },
  { day: "Sun", interactions: 654 }, { day: "Mon 2", interactions: 738 }, { day: "Tue 2", interactions: 701 },
  { day: "Wed 2", interactions: 796 }, { day: "Thu 2", interactions: 860 }, { day: "Fri 2", interactions: 812 },
  { day: "Sat 2", interactions: 905 }, { day: "Sun 2", interactions: 938 },
];

export interface DemoInsight {
  id: string;
  title: string;
  explanation: string;
  severity: "high" | "medium" | "low";
  scope: string;
  observed: string;
  interactions: number;
  firstSeen: string;
  lastSeen: string;
  status: "new" | "reviewing" | "actioned" | "dismissed";
  kind: "observed" | "interpreted";
  action: string;
}

export const DEMO_INSIGHTS: DemoInsight[] = [
  { id: "i1", title: "Price objections rising", explanation: "Price or discount questions appeared in more interactions this week than last.", severity: "high", scope: "North region · 4 stores", observed: "Customers asked about discounts before the product was explained.", interactions: 74, firstSeen: "27 Nov", lastSeen: "2 Dec", status: "new", kind: "observed", action: "Review value framing" },
  { id: "i2", title: "Product availability gap", explanation: "Customers asked for a product that was not on the shelf and no alternative was offered.", severity: "medium", scope: "Store 08 · Indiranagar", observed: "31 mentions of the same missing SKU.", interactions: 31, firstSeen: "29 Nov", lastSeen: "2 Dec", status: "reviewing", kind: "observed", action: "Check stock communication" },
  { id: "i3", title: "Greeting compliance improved", explanation: "The greeting-within-15-seconds rate rose after the coaching round on 24 Nov.", severity: "low", scope: "South region · 3 stores", observed: "Compliance up 8.2 points over the period.", interactions: 412, firstSeen: "24 Nov", lastSeen: "2 Dec", status: "actioned", kind: "observed", action: "Share successful practices" },
  { id: "i4", title: "Competitor mentions increased", explanation: "The model linked a rival brand to these conversations. Treat it as a hypothesis until a person confirms the mention.", severity: "medium", scope: "Mysuru · Central", observed: "Rival brand named in 19 transcripts.", interactions: 19, firstSeen: "30 Nov", lastSeen: "2 Dec", status: "new", kind: "interpreted", action: "Confirm against transcripts" },
];

export const DEMO_STORE_PERF = [
  { store: "Bengaluru — Indiranagar", interactions: 428, greeting: 91, trend: 12 },
  { store: "Bengaluru — Koramangala", interactions: 392, greeting: 87, trend: 8 },
  { store: "Mysuru — Central", interactions: 316, greeting: 82, trend: 4 },
];

export const DEMO_PROCESSING = [
  { label: "Recordings uploaded", value: 1284, tone: "ok" as Tone },
  { label: "Awaiting transcription", value: 18, tone: "warn" as Tone },
  { label: "Analysis completed", value: 1196, tone: "ok" as Tone },
  { label: "Failed jobs", value: 4, tone: "bad" as Tone },
];

export const DEMO_DEVICES = [
  { id: "REC-0142", store: "Indiranagar", kind: "Recorder", lastSeen: "2 min ago", lastUpload: "1 h ago", battery: null, storage: "62%", firmware: "2.4.1", state: "Healthy" as const },
  { id: "REC-0151", store: "Koramangala", kind: "Recorder", lastSeen: "3 h ago", lastUpload: "3 h ago", battery: "18%", storage: "91%", firmware: "2.3.0", state: "Attention" as const },
  { id: "HUB-0007", store: "Mysuru Central", kind: "Hub", lastSeen: "2 days ago", lastUpload: "2 days ago", battery: null, storage: null, firmware: null, state: "Offline" as const },
];

export const DEMO_INTERACTIONS = [
  { id: "INT-20412", store: "Indiranagar", salesperson: "Priya N.", at: "2 Dec, 11:14", duration: "04:32", language: "English / Hindi", processing: "Completed", outcome: "Unverified" },
  { id: "INT-20411", store: "Koramangala", salesperson: "Arjun K.", at: "2 Dec, 10:52", duration: "02:10", language: "English", processing: "Completed", outcome: "Unverified" },
  { id: "INT-20406", store: "Mysuru Central", salesperson: "Meera S.", at: "2 Dec, 09:40", duration: "06:05", language: "Kannada / English", processing: "Analysing", outcome: "Pending" },
  { id: "INT-20399", store: "Indiranagar", salesperson: "Priya N.", at: "1 Dec, 18:03", duration: "01:48", language: "English", processing: "Failed", outcome: "Unavailable" },
];

export const DEMO_TRANSCRIPT = [
  { t: 0, end: 6.2, speaker: "Salesperson", confidence: 0.94, text: "Good afternoon, welcome in. Are you looking for anything in particular today?", tags: ["greeting"] },
  { t: 6.4, end: 11.8, speaker: "Customer", confidence: 0.88, text: "Yes, I need a lightweight jacket for the monsoon, something that won't feel heavy.", tags: ["needs"] },
  { t: 12.1, end: 19.0, speaker: "Salesperson", confidence: 0.91, text: "This one is our most popular. It is light and water resistant. Would you like to try the medium?", tags: ["product"] },
  { t: 19.4, end: 25.3, speaker: "Customer", confidence: 0.79, text: "It looks nice, but the price is a bit more than I planned to spend.", tags: ["objection:price"] },
  { t: 25.6, end: 33.0, speaker: "Salesperson", confidence: 0.6, text: "I understand. There is a cheaper option in the same range, and it has the same water resistance.", tags: ["objection:handled"] },
];

export const DEMO_COACHING = [
  { salesperson: "Priya N.", store: "Indiranagar", opportunity: "Acknowledge price concerns before offering a cheaper option", evidence: "INT-20412 · 00:19", status: "Open", progress: 40 },
  { salesperson: "Arjun K.", store: "Koramangala", opportunity: "Ask one discovery question before showing products", evidence: "INT-20411 · 00:08", status: "In progress", progress: 65 },
  { salesperson: "Meera S.", store: "Mysuru Central", opportunity: "Confirm the product is in stock before promising it", evidence: "INT-20406 · 03:41", status: "Done", progress: 100 },
];
