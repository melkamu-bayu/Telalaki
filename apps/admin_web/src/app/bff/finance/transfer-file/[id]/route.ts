import type { NextRequest, NextResponse } from "next/server";

import { handleTransferFile } from "@/lib/server/transfer-file";

/** POST /bff/finance/transfer-file/{batch id}: the payout transfer CSV (step-up). */
export async function POST(request: NextRequest, ctx: RouteContext<"/bff/finance/transfer-file/[id]">): Promise<NextResponse> {
  return handleTransferFile(request, (await ctx.params).id);
}
