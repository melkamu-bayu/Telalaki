import { getRequestConfig } from "next-intl/server";

// English only at MVP (DOC-13 §1, A-10); Amharic can be added as messages/am.json.
export default getRequestConfig(async () => ({
  locale: "en",
  timeZone: "Africa/Addis_Ababa",
  messages: (await import("../../messages/en.json")).default,
}));
