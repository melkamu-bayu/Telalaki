import type { Metadata } from "next";

import { fetchSiteConfig } from "@/lib/site";

export const metadata: Metadata = {
  title: "Telalaki — send goods with the right vehicle | ተላላኪ",
  description:
    "Book a motorcycle, car, cargo three-wheeler or pickup for your goods, see the price before you book, and follow your delivery to the door.",
};

function Bi({ en, am, as: Tag = "p", className }: { en: string; am: string; as?: "p" | "h2" | "h3" | "li"; className?: string }) {
  return (
    <Tag className={className}>
      <span className="block">{en}</span>
      <span className="block" lang="am">
        {am}
      </span>
    </Tag>
  );
}

// DOC-01: the categories active at launch; trucks are built but activated later.
const VEHICLES: [string, string, string][] = [
  ["Motorcycle courier", "የሞተር ሳይክል መልእክተኛ", "Documents and small parcels"],
  ["Car (sedan/hatchback)", "መኪና (ሴዳን/ሃችባክ)", "Boxes and bags that fit in a boot"],
  ["SUV / station wagon", "SUV / ስቴሽን ዋገን", "Larger boxes, small appliances"],
  ["Cargo three-wheeler", "የጭነት ባጃጅ", "Furniture pieces, market goods"],
  ["Pickup", "ፒክአፕ", "Appliances, furniture, building materials"],
];
const USE_AM: Record<string, string> = {
  "Documents and small parcels": "ሰነዶች እና ትናንሽ እሽጎች",
  "Boxes and bags that fit in a boot": "በመኪና ኮፈን የሚገቡ ሳጥኖችና ቦርሳዎች",
  "Larger boxes, small appliances": "ትልልቅ ሳጥኖች፣ ትናንሽ የቤት እቃዎች",
  "Furniture pieces, market goods": "የቤት እቃ ቁርጥራጮች፣ የገበያ እቃዎች",
  "Appliances, furniture, building materials": "የቤት መገልገያዎች፣ የቤት እቃዎች፣ የግንባታ እቃዎች",
};

const STEPS: [string, string][] = [
  ["Tell us what you are sending and where", "ምን እንደሚልኩ እና ወዴት እንደሆነ ይንገሩን"],
  [
    "See the suitable vehicles and the full price before you book",
    "ከማዘዝዎ በፊት ተስማሚ ተሽከርካሪዎችን እና ሙሉ ዋጋውን ይመልከቱ",
  ],
  [
    "A checked driver picks up; you and the receiver follow the goods live",
    "የተረጋገጠ ሾፌር ይጭናል፤ እርስዎ እና ተቀባዩ እቃውን በቀጥታ ይከታተላሉ",
  ],
  [
    "The receiver confirms with a code, and you rate the delivery",
    "ተቀባዩ በኮድ ያረጋግጣል፤ እርስዎም አገልግሎቱን ይገመግማሉ",
  ],
];

async function Cities() {
  const config = await fetchSiteConfig();
  if (!config || config.cities.length === 0) return null;
  return (
    <Bi
      className="text-sm text-gray-700"
      en={`Now serving: ${config.cities.map((c) => c.en).join(", ")}`}
      am={`አሁን የምንሰራበት፦ ${config.cities.map((c) => c.am).join("፣ ")}`}
    />
  );
}

async function Support() {
  const config = await fetchSiteConfig();
  if (!config?.supportPhone) return null;
  return (
    <p>
      <span className="block">Support</span>
      <span className="block" lang="am">
        ድጋፍ
      </span>
      <a className="font-semibold text-primary underline" href={`tel:${config.supportPhone}`}>
        {config.supportPhone}
      </a>
    </p>
  );
}

export default async function Home({ searchParams }: PageProps<"/">) {
  const invalid = (await searchParams).track === "invalid";
  return (
    <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col gap-12 p-6 sm:p-8">
      <header className="flex flex-col gap-3 pt-6">
        <p className="text-xl font-semibold text-primary">
          Telalaki <span lang="am">ተላላኪ</span>
        </p>
        <h1 className="text-3xl font-bold leading-tight sm:text-4xl">
          <span className="block">Send goods with the right vehicle.</span>
          <span className="block" lang="am">
            እቃዎን በትክክለኛው ተሽከርካሪ ይላኩ።
          </span>
        </h1>
        <Bi
          className="text-lg leading-relaxed text-gray-700"
          en="From a document to a sofa: book a driver whose vehicle can carry your goods safely, know the price first, and follow the delivery to the door."
          am="ከሰነድ እስከ ሶፋ፦ እቃዎን በደህና መሸከም የሚችል ተሽከርካሪ ያለው ሾፌር ይዘዙ፣ ዋጋውን አስቀድመው ይወቁ፣ እስከ በሩ ድረስ ይከታተሉ።"
        />
        <Cities />
      </header>

      <section aria-labelledby="track" className="rounded-xl border border-gray-300 p-5" id="track">
        <Bi as="h2" className="text-xl font-semibold" en="Track a delivery" am="እቃ ይከታተሉ" />
        <form action="/track" method="get" className="mt-3 flex flex-col gap-2 sm:flex-row">
          <label className="sr-only" htmlFor="link">
            Tracking link from the SMS / ከኤስኤምኤስ የመጣ የመከታተያ ሊንክ
          </label>
          <input
            id="link"
            name="link"
            required
            maxLength={500}
            autoComplete="off"
            placeholder="Paste the link from the SMS / ሊንኩን ይለጥፉ"
            className="min-h-12 flex-1 rounded-lg border border-gray-400 px-3"
            aria-invalid={invalid || undefined}
            aria-describedby={invalid ? "track-error" : undefined}
          />
          <button type="submit" className="min-h-12 rounded-lg bg-primary px-5 font-semibold text-white">
            Track / ተከታተል
          </button>
        </form>
        {invalid ? (
          <p id="track-error" role="alert" className="mt-2 text-red-700">
            <span className="block">That is not a Telalaki tracking link. Check the SMS and try again.</span>
            <span className="block" lang="am">
              ይህ የተላላኪ የመከታተያ ሊንክ አይደለም። ኤስኤምኤሱን አረጋግጠው እንደገና ይሞክሩ።
            </span>
          </p>
        ) : null}
      </section>

      <section aria-labelledby="how">
        <h2 id="how" className="text-2xl font-semibold">
          <span className="block">How it works</span>
          <span className="block" lang="am">
            እንዴት ይሰራል
          </span>
        </h2>
        <ol className="mt-4 flex list-decimal flex-col gap-3 pl-6">
          {STEPS.map(([en, am]) => (
            <Bi key={en} as="li" en={en} am={am} />
          ))}
        </ol>
      </section>

      <section aria-labelledby="vehicles">
        <h2 id="vehicles" className="text-2xl font-semibold">
          <span className="block">Vehicles</span>
          <span className="block" lang="am">
            ተሽከርካሪዎች
          </span>
        </h2>
        <ul className="mt-4 grid gap-3 sm:grid-cols-2">
          {VEHICLES.map(([en, am, use]) => (
            <li key={en} className="rounded-lg bg-gray-100 p-4">
              <p className="font-semibold">
                {en} · <span lang="am">{am}</span>
              </p>
              <p className="text-sm text-gray-700">
                {use} · <span lang="am">{USE_AM[use]}</span>
              </p>
            </li>
          ))}
        </ul>
        <Bi
          className="mt-3 text-sm text-gray-700"
          en="The app only offers vehicles that can carry your goods. Goods only: Telalaki never carries passengers, and dangerous or illegal goods are refused."
          am="መተግበሪያው እቃዎን መሸከም የሚችሉ ተሽከርካሪዎችን ብቻ ያቀርባል። ለእቃ ብቻ፦ ተላላኪ ሰዎችን አያጓጉዝም፤ አደገኛ ወይም ሕገ-ወጥ እቃዎች አይቀበሉም።"
        />
      </section>

      <section aria-labelledby="drivers">
        <h2 id="drivers" className="text-2xl font-semibold">
          <span className="block">Drive with Telalaki</span>
          <span className="block" lang="am">
            ከተላላኪ ጋር ይስሩ
          </span>
        </h2>
        <Bi
          className="mt-3"
          en="Own a motorcycle, car, three-wheeler or pickup? Register in the Telalaki Driver app with your licence and vehicle documents. After a review you choose when you are online, see each job's earnings before accepting, and request payouts to your bank or mobile wallet."
          am="ሞተር ሳይክል፣ መኪና፣ ባጃጅ ወይም ፒክአፕ አለዎት? በተላላኪ ሾፌር መተግበሪያ በመንጃ ፈቃድዎ እና በተሽከርካሪ ሰነዶችዎ ይመዝገቡ። ከግምገማ በኋላ መቼ መስመር ላይ እንደሚሆኑ ይመርጣሉ፣ ከመቀበልዎ በፊት የእያንዳንዱን ስራ ገቢ ያያሉ፣ ክፍያዎን ወደ ባንክ ወይም የሞባይል ቦርሳ ይጠይቃሉ።"
        />
      </section>

      <section aria-labelledby="apps">
        <h2 id="apps" className="text-2xl font-semibold">
          <span className="block">Get the apps</span>
          <span className="block" lang="am">
            መተግበሪያዎቹን ያግኙ
          </span>
        </h2>
        <Bi
          className="mt-3"
          en="The Telalaki and Telalaki Driver apps for Android and iPhone are being prepared for release. Download links will appear here."
          am="የተላላኪ እና የተላላኪ ሾፌር መተግበሪያዎች ለአንድሮይድ እና ለአይፎን በመዘጋጀት ላይ ናቸው። የማውረጃ ሊንኮች እዚህ ይታያሉ።"
        />
      </section>

      <footer className="mt-auto border-t border-gray-300 pt-6 text-sm text-gray-700">
        <Support />
        <p className="mt-2">© Telalaki</p>
      </footer>
    </main>
  );
}
